"""Static dashboard (one self-contained HTML file, no server, works on a phone)."""

from __future__ import annotations

import html
import json
import math

FLOOR = -400.0     # Elo below this is drawn at the floor with a down arrow

CSS = """
.viz-root{color-scheme:light;--surface-1:#fff;--surface-2:#f6f6f6;--border:#e2e2e2;--text-primary:#191919;
--text-secondary:#666;--grid:#ececec;--series-1:#257de0;--series-2:#f47230;--muted:#a9a9a9;
--good:#0aac23;--warning:#fbb315;--critical:#dc3c3d;--serious:#f18a59}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
--surface-1:#191919;--surface-2:#222;--border:#333;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#2a2a2a;
--series-1:#338ced;--series-2:#e76624;--muted:#6b6b6b}}
:root[data-theme="dark"] .viz-root{color-scheme:dark;
--surface-1:#191919;--surface-2:#222;--border:#333;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#2a2a2a;
--series-1:#338ced;--series-2:#e76624;--muted:#6b6b6b}
body{margin:0;font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif}
.viz-root{background:var(--surface-1);color:var(--text-primary);min-height:100vh;padding:16px;box-sizing:border-box}
main{max-width:1100px;margin:0 auto}
h1{font-size:22px;margin:0 0 4px}h2{font-size:18px;margin:28px 0 8px}h3{font-size:15px;margin:18px 0 6px}
.sub{color:var(--text-secondary);margin:0 0 12px}
.card{background:var(--surface-2);border:1px solid var(--border);border-radius:10px;padding:12px 14px;margin:10px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.tile .v{font-size:22px;font-weight:600}.tile .k{color:var(--text-secondary);font-size:12px}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:5px 6px;border-bottom:1px solid var(--border);vertical-align:top}
th{color:var(--text-secondary);font-weight:600}td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.scroll{overflow-x:auto}
.badge{display:inline-block;padding:1px 7px;border-radius:9px;font-size:12px;border:1px solid var(--border);white-space:nowrap}
.b-superiority::before{content:"▲ ";color:var(--good)}.b-non-inferiority::before{content:"≥ ";color:var(--good)}
.b-equivalence::before{content:"= ";color:var(--good)}.b-failed::before{content:"✖ ";color:var(--critical)}
.b-inconclusive::before{content:"◐ ";color:var(--serious)}.b-pending::before{content:"… "}
.note{font-size:12px;color:var(--text-secondary);margin:6px 0 0}
.lv-pass::before{content:"✔ ";color:var(--good)}.lv-fail::before{content:"✖ ";color:var(--critical)}
.lv-warn::before{content:"⚠ ";color:var(--serious)}.lv-info::before{content:"ℹ ";color:var(--text-secondary)}
ul.f{margin:4px 0;padding-left:18px}ul.f li{margin:2px 0;list-style:none;margin-left:-18px}
svg text{fill:var(--text-secondary);font-size:11px}svg .axis{stroke:var(--border)}svg .grid{stroke:var(--grid)}
svg .ref{stroke:var(--text-secondary);stroke-dasharray:4 3}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--text-secondary);margin:4px 0}
.sw{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;vertical-align:-1px}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);color:var(--text-primary);border:1px solid var(--border);
border-radius:8px;padding:6px 8px;font-size:12px;box-shadow:0 2px 8px rgba(0,0,0,.15);display:none;max-width:280px;z-index:9}
details summary{cursor:pointer;color:var(--text-secondary)}
"""

JS = """
const tip=document.getElementById('tip');
document.querySelectorAll('[data-tip]').forEach(el=>{
 el.addEventListener('mouseenter',e=>{tip.innerHTML=el.dataset.tip;tip.style.display='block'});
 el.addEventListener('mousemove',e=>{tip.style.left=Math.min(e.clientX+12,innerWidth-290)+'px';tip.style.top=(e.clientY+12)+'px'});
 el.addEventListener('mouseleave',()=>tip.style.display='none');
 el.addEventListener('click',e=>{tip.innerHTML=el.dataset.tip;tip.style.display='block';
   tip.style.left=Math.min(e.clientX+12,innerWidth-290)+'px';tip.style.top=(e.clientY+12)+'px'});
});
"""

E = html.escape


def _fmt_size(b):
    return f"{b / 1e6:.2f} MB" if b >= 1e6 else f"{b / 1e3:.0f} KB"


def _elo(r):
    if r["elo"] is None:
        return "unmeasurable"
    return f"{r['elo']:+.0f}" + (f" ± {r['err']:.0f}" if r["err"] is not None else "")


def chart(board: dict) -> str:
    rows = [r for r in board["rows"] if r["elo"] is not None or r["frontier"] == "unmeasurable"]
    if not rows:
        return ""
    W, H, L, R, T, B = 760, 380, 56, 16, 16, 46
    sizes = [r["size"] for r in rows] + ([board["reference_size"]] if board["reference_size"] else [])
    x0, x1 = math.log10(min(sizes) * 0.8), math.log10(max(sizes) * 1.25)
    ys = [r["elo"] for r in rows if r["elo"] is not None]
    hi = max([0.0] + [r["hi"] for r in rows if r.get("hi") is not None and r["elo"] is not None
                      and r["elo"] >= FLOOR]) + 20
    lo = max(FLOOR, min([0.0] + ys) - 30)
    y0, y1 = lo - 25, hi

    def X(b):
        return L + (math.log10(b) - x0) / (x1 - x0) * (W - L - R)

    def Y(e):
        return T + (y1 - max(e, y0 + 10)) / (y1 - y0) * (H - T - B)

    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Strength versus size">']
    step = 50 if (y1 - y0) < 400 else 100
    v = math.ceil(y0 / step) * step
    while v <= y1:
        out.append(f'<line class="grid" x1="{L}" x2="{W - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/>'
                   f'<text x="{L - 6}" y="{Y(v) + 4:.1f}" text-anchor="end">{v:+.0f}</text>')
        v += step
    for d in range(int(math.floor(x0)), int(math.ceil(x1)) + 1):
        for m in (1, 2, 3, 5):
            b = m * 10 ** d
            if x0 <= math.log10(b) <= x1:
                out.append(f'<line class="grid" x1="{X(b):.1f}" x2="{X(b):.1f}" y1="{T}" y2="{H - B}"/>'
                           f'<text x="{X(b):.1f}" y="{H - B + 15}" text-anchor="middle">{_fmt_size(b)}</text>')
    out.append(f'<line class="ref" x1="{L}" x2="{W - R}" y1="{Y(0):.1f}" y2="{Y(0):.1f}"/>'
               f'<text x="{W - R}" y="{Y(0) - 5:.1f}" text-anchor="end">original = 0</text>')
    out.append(f'<text x="{(L + W - R) / 2}" y="{H - 8}" text-anchor="middle">size (log scale)</text>'
               f'<text transform="translate(13,{(T + H - B) / 2}) rotate(-90)" text-anchor="middle">Elo vs original</text>')
    fr = sorted([r for r in rows if r["frontier"] == "frontier" and r["elo"] is not None], key=lambda r: r["size"])
    if board["reference_size"]:
        fr_pts = [(board["reference_size"], 0.0)]
    else:
        fr_pts = []
    pts = sorted([(r["size"], r["elo"]) for r in fr] + fr_pts)
    if len(pts) >= 2:
        d, best = [], None
        for s, e in pts:
            if best is None:
                d.append(f"M{X(s):.1f},{Y(e):.1f}")
            else:
                d.append(f"H{X(s):.1f}V{Y(max(e, best)):.1f}")
            best = e if best is None else max(best, e)
        out.append(f'<path d="{"".join(d)}" fill="none" stroke="var(--series-1)" stroke-width="2" opacity=".55"/>')
    colour = {"frontier": "var(--series-1)", "tied": "var(--series-2)", "dominated": "var(--muted)",
              "unmeasurable": "var(--muted)"}
    for r in sorted(rows, key=lambda r: {"dominated": 0, "unmeasurable": 0, "tied": 1, "frontier": 2}[r["frontier"]]):
        c = colour[r["frontier"]]
        x = X(r["size"])
        filled = r["stage"] in ("confirmation", "final")
        tipt = (f"<b>{E(r['label'])}</b><br>{_fmt_size(r['size'])}{'' if r['size_exact'] else ' (budget)'} · "
                f"{E(r['method'] or 'original')}<br>Elo {E(_elo(r))} ({E(r['stage'])}, seeds {E(', '.join(map(str, r['seeds'])))})"
                f"<br>Pareto: {E(r['frontier_label'])}{(' by ' + E(r['dominated_by'])) if r['dominated_by'] else ''}"
                f"{('<br>claim: ' + E(r['verdict'])) if r['verdict'] else ''}")
        if r["elo"] is None or r["elo"] < FLOOR:
            y = Y(y0 + 10)
            out.append(f'<g data-tip="{E(tipt)}"><circle cx="{x:.1f}" cy="{y:.1f}" r="12" fill="transparent"/>'
                       f'<path d="M{x - 5:.1f},{y - 6:.1f}L{x + 5:.1f},{y - 6:.1f}L{x:.1f},{y + 3:.1f}Z" fill="{c}"/></g>')
            continue
        y = Y(r["elo"])
        bar = ""
        if r["err"] is not None:
            ya, yb = Y(min(r["elo"] + r["err"], y1)), Y(r["elo"] - r["err"])
            bar = f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{ya:.1f}" y2="{yb:.1f}" stroke="{c}" stroke-width="2" opacity=".7"/>'
        dot = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{c if filled else "var(--surface-1)"}" stroke="{c}" '
               f'stroke-width="2" style="paint-order:stroke"/>')
        out.append(f'<g data-tip="{E(tipt)}">{bar}<circle cx="{x:.1f}" cy="{y:.1f}" r="12" fill="transparent"/>{dot}</g>')
    if board["reference_size"]:
        x, y = X(board["reference_size"]), Y(0)
        out.append(f'<g data-tip="<b>{E(board["reference_label"])}</b><br>the original ({_fmt_size(board["reference_size"])})">'
                   f'<rect x="{x - 5:.1f}" y="{y - 5:.1f}" width="10" height="10" transform="rotate(45 {x:.1f} {y:.1f})" '
                   f'fill="var(--text-primary)"/><circle cx="{x:.1f}" cy="{y:.1f}" r="12" fill="transparent"/></g>')
    out.append("</svg>")
    legend = ('<div class="legend"><span><span class="sw" style="background:var(--series-1)"></span>Pareto-optimal</span>'
              '<span><span class="sw" style="background:var(--series-2)"></span>tied with a smaller model (not significant)</span>'
              '<span><span class="sw" style="background:var(--muted)"></span>dominated (significantly)</span>'
              '<span>● fresh seeds (confirmation/final) · ○ screening only</span>'
              f'<span>▼ below {FLOOR:+.0f} Elo</span><span>◆ original</span></div>')
    note = ('<p class="note">Pareto classification only: a point on the line means no smaller-or-equal model is '
            'stronger. It is not a claim that the model is as strong as the original; only a preregistered '
            'non-inferiority or equivalence claim says that.</p>')
    return legend + "".join(out) + note


def _badges(claims):
    if not claims:
        return "—"
    return " ".join(f"<span class='badge b-{E(c['verdict'])}' title='{E(c['protocol'] + ' / ' + c['claim'])}'>"
                    f"{E(c['verdict'])}</span><br><small>{E(c['label'])}</small>" for c in claims)


def board_table(board):
    h = ['<div class="scroll"><table><tr><th>Model</th><th>Size</th><th>Method / allocation</th><th>Training</th>'
         '<th>Evidence</th><th class="num">Elo ± 95%</th><th>Pareto</th><th>Claim verdict</th></tr>']
    for r in board["rows"]:
        h.append(
            f"<tr><td>{E(r['label'])}</td><td class='num'>{_fmt_size(r['size'])}{'' if r['size_exact'] else ' ≤'}</td>"
            f"<td>{E(r['method'])}<br><small>{E(str(r['allocation']))}</small></td><td>{E(r['training'])}</td>"
            f"<td>{E(r['evidence'])}<br><small>seeds {E(', '.join(map(str, r['seeds'])))}"
            f"{' · summary' if r['summary_only'] else ''}</small></td>"
            f"<td class='num'>{E(_elo(r))}</td><td>{E(r['frontier_label'])}"
            f"{('<br><small>by ' + E(r['dominated_by']) + '</small>') if r['dominated_by'] else ''}</td>"
            f"<td>{_badges(r['claims'])}</td></tr>")
    h.append("</table></div>")
    return "".join(h)


def audit_html(a):
    h = [f"<div class='card'><h3>{E(a['title'] or a['id'])}</h3><p class='sub'>Protocol <code>{E(a['path'] or '')}</code>, "
         f"judged at the {E(a['stage'])} stage.</p><ul class='f'>"]
    h += [f"<li class='lv-{E(f['level'])}'><b>{E(f['check'])}</b>: {E(f['text'])}</li>" for f in a["findings"]]
    h.append("</ul><div class='scroll'><table><tr><th>Claim</th><th>Family</th><th>Result</th><th>Verdict</th><th>Holm within family</th></tr>")
    for c in a["claims"]:
        d = c["detail"]
        if c["kind"] == "difference" and "diff" in d:
            res = (f"diff {d['diff']:+.1f} vs ±{d['threshold']:.1f}; per seed "
                   + ", ".join(f"{v:+.0f}" for v in d.get("per_seed_diff", {}).values()))
        elif "ci90" in d:
            res = f"Elo {d['elo']:+.1f}, 90% CI {d['ci90'][0]:+.1f} … {d['ci90'][1]:+.1f} (margin ±{d['margin']})"
        elif "lo" in d:
            res = f"Elo {d['elo']:+.1f} [{d['lo']:+.1f}, {d['hi']:+.1f}] vs {d['threshold']:+g}"
        else:
            res = "no data yet"
        hm = d.get("holm")
        hcell = "" if not hm else f"{hm['p_adj']:.4f} {'✔' if hm['survives'] else '✖'} (of {hm['family_size']})"
        notes = "".join(f"<li class='lv-{E(f['level'])}'>{E(f['text'])}</li>" for f in c["findings"])
        warns = [f for f in c["findings"] if f["level"] in ("warn", "fail")]
        flag = "".join(f"<div class='lv-{E(f['level'])}'><small>{E(f['text'])}</small></div>" for f in warns
                       if f["check"] != "evidence")
        h.append(f"<tr><td>{E(c['statement'] or c['id'])}<details><summary>checks</summary><ul class='f'>{notes}</ul>"
                 f"</details></td><td>{E(d.get('family', ''))}</td><td>{E(res)}{flag}</td>"
                 f"<td><span class='badge b-{E(c['verdict'])}'>{E(c['verdict'])}</span>"
                 f"{('<br><small>' + E(d['label']) + '</small>') if d.get('label') and d['label'] != c['verdict'] else ''}</td>"
                 f"<td class='num'>{E(hcell)}</td></tr>")
    h.append("</table></div></div>")
    return "".join(h)


def _val(v):
    if isinstance(v, str):
        return E(v)
    if isinstance(v, list):
        return "<ul class='f'>" + "".join(f"<li>• {_val(x)}</li>" for x in v) + "</ul>"
    if isinstance(v, dict):
        return "".join(f"<div><b>{E(str(k))}</b>: {_val(x)}</div>" for k, x in v.items())
    return E(json.dumps(v, ensure_ascii=False))


_KIND_MARK = {"methodological": "◆", "negative": "✖", "positive": "▲", "descriptive": "●"}
_CHECK_LABEL = {"ok": "evidence re-checked: matches", "changed": "evidence changed since recorded",
                "incomplete": "evidence missing from registry", "unchecked": "no automatic check"}


def finding_html(f):
    lv = {"ok": "pass", "changed": "fail", "incomplete": "warn"}.get(f["status"], "info")
    h = [f"<div class='card'><h3>{E(_KIND_MARK.get(f['kind'], ''))} {E(f.get('title', f['id']))}</h3>"
         f"<p class='sub'><span class='badge'>{E(f['kind'])}</span> <span class='lv-{lv}'>{E(_CHECK_LABEL[f['status']])}</span>"
         f" · decided by {E(f['decided_by'])}, {E(f['decided_at'])}</p><p>{E(f['statement'])}</p>"]
    if f.get("consequence"):
        h.append(f"<p><b>Consequence:</b> {E(f['consequence'])}</p>")
    for k, v in f.get("mismatch", {}).items():
        h.append(f"<p class='lv-fail'>{E(k)}: recorded {E(str(v['recorded']))}, registry now gives {E(str(v['now']))}</p>")
    if f.get("missing"):
        h.append(f"<p class='lv-warn'>Not in the registry: {E(', '.join(f['missing']))}</p>")
    rows = f.get("rows") or []
    if rows and "screening_rank" in rows[0]:
        t = "".join(f"<tr><td class='num'>{r['group'] / 1e6:.2f} MB</td><td>{E(r['label'])}</td>"
                    f"<td class='num'>{r['screening_elo']:+.0f}</td><td class='num'>{r['screening_rank']}</td>"
                    f"<td class='num'>{r['confirmation_elo']:+.0f}</td><td class='num'>{r['confirmation_rank']}"
                    f"{'' if r['screening_rank'] == r['confirmation_rank'] else ' ↕'}</td></tr>" for r in rows)
        h.append("<details><summary>Ranks per budget</summary><div class='scroll'><table><tr><th class='num'>Budget</th>"
                 "<th>Model</th><th class='num'>Screening Elo</th><th class='num'>Rank</th><th class='num'>Confirmation Elo</th>"
                 f"<th class='num'>Rank</th></tr>{t}</table></div></details>")
    elif rows:
        t = "".join(f"<tr><td>{E(r['label'])}</td><td class='num'>{r['elo']:+.0f} ± {r['err']:.0f}</td>"
                    f"<td class='num'>{r['lo']:+.0f} … {r['hi']:+.0f}</td><td class='num'>{r['pairs']}</td>"
                    + (f"<td>{'clears' if r['passes'] else 'does not clear'}</td>" if "passes" in r else "") + "</tr>"
                    for r in rows)
        extra = "<th>Lower bound vs margin</th>" if "passes" in rows[0] else ""
        h.append("<details><summary>Estimates</summary><div class='scroll'><table><tr><th>Model</th><th class='num'>Elo</th>"
                 f"<th class='num'>95% interval</th><th class='num'>Pairs</th>{extra}</tr>{t}</table></div></details>")
    if f.get("evidence"):
        h.append(f"<p class='note'>Evidence: {E(f['evidence'])}</p>")
    h.append("</div>")
    return "".join(h)


def plan_html(p):
    keys = ("status", "question", "depends_on", "conditions", "decision_rule", "power", "cost", "gpu")
    rows = "".join(f"<tr><th>{E(k.replace('_', ' '))}</th><td>{_val(p[k])}</td></tr>" for k in keys if k in p)
    return f"<div class='card'><h3>{E(p.get('title', p['id']))}</h3><div class='scroll'><table>{rows}</table></div></div>"


def render(rep: dict) -> str:
    n_conf = sum(1 for b in rep["boards"] for r in b["rows"] if r["stage"] in ("confirmation", "final"))
    tiles = (f"<div class='tiles'><div class='card tile'><div class='v'>{rep['models']}</div><div class='k'>models registered</div></div>"
             f"<div class='card tile'><div class='v'>{rep['observations']}</div><div class='k'>match results</div></div>"
             f"<div class='card tile'><div class='v'>{n_conf}</div><div class='k'>measured on fresh seeds</div></div></div>")
    # claim counts per protocol (never pooled across protocols or families)
    rows = []
    for a in rep["audits"]:
        cnt = {}
        for c in a["claims"]:
            cnt[c["verdict"]] = cnt.get(c["verdict"], 0) + 1
        cells = "".join(f"<td class='num'>{cnt.get(v, 0) or ''}</td>" for v in
                        ("superiority", "non-inferiority", "inconclusive", "failed", "pending"))
        rows.append(f"<tr><td>{E(a['title'] or a['id'])}</td>{cells}</tr>")
    tiles += ("<div class='card'><div class='scroll'><table><tr><th>Protocol</th><th class='num'>superiority</th>"
              "<th class='num'>non-inferiority</th><th class='num'>inconclusive</th><th class='num'>failed</th>"
              "<th class='num'>pending</th></tr>" + "".join(rows) + "</table></div><p class='note'>Counted per protocol; "
              "Holm is applied within each protocol's declared families, never across protocols.</p></div>")
    body = [f"<h1>Model Strength Observatory</h1><p class='sub'>Generated {E(rep['generated_at'])}. Elo is against the "
            "original net in each section's title, ± the 95% interval over colour-reversed pairs. Screening results of "
            "selected winners are biased upwards; only fresh-seed results decide. Equal nodes (evaluation quality), equal "
            "time (practical strength) and equal memory (deployment efficiency) are reported separately and never combined.</p>", tiles]
    if rep.get("findings"):
        body.append("<h2>Findings</h2><p class='sub'>Conclusions a person accepted. Each check is recomputed from the "
                    "registry on every report, so a finding whose evidence moves is flagged.</p>")
        body += [finding_html(f) for f in rep["findings"]]
    for b in rep["boards"]:
        body.append(f"<h2>Strength vs {E(b['reference_label'])}: {E(b['measure'])}</h2><div class='card'>{chart(b)}</div>")
        body.append(f"<details open><summary>Table ({len(b['rows'])} models)</summary>{board_table(b)}</details>")
    body.append("<h2>Statistical audit</h2>")
    body += [audit_html(a) for a in rep["audits"]]
    if rep["plans"]:
        body.append("<h2>Registered plans (not run)</h2>")
        body += [plan_html(p) for p in rep["plans"]]
    return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' "
            "content='width=device-width,initial-scale=1'><title>Model Strength Observatory</title>"
            "<meta name='claude:search' content='A dashboard of chess engine network strength versus size: Elo against "
            "the original net with confidence intervals, a Pareto frontier chart, a statistical audit of preregistered "
            "claims and planned distillation experiments. Similar to an experiment tracker or leaderboard.'>"
            f"<style>{CSS}</style></head><body><div class='viz-root'><main>{''.join(body)}</main></div>"
            f"<div id='tip'></div><script>{JS}</script></body></html>")
