import copy
import json
import os
import shutil
import sqlite3

import pytest

from observatory import analysis, frontier, ingest, records, report, site

REG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "registry")


@pytest.fixture
def reg_dir(tmp_path):
    d = tmp_path / "registry"
    shutil.copytree(REG, d)
    return str(d)


def _claims(rep, pid):
    return {c["id"]: c for a in rep["audits"] if a["id"] == pid for c in a["claims"]}


def test_registry_loads_and_e1_verdicts_match_the_lab():
    rep = report.build(records.load(REG))
    c = _claims(rep, "e1-confirm")
    assert c["primary-0.75MB"]["verdict"] == "superiority"
    # the imported per-seed counts (e1-confirm.json @ 47c7319) supersede the summary cards
    assert c["primary-0.75MB"]["detail"]["winner"] == "e1/cand-200"
    assert c["primary-1.00MB"]["verdict"] == "superiority"
    assert c["primary-1.25MB"]["verdict"] == "inconclusive"
    assert c["primary-1.50MB"]["verdict"] == "inconclusive"
    assert c["primary-1.25MB"]["detail"]["threshold"] == pytest.approx(26.83, abs=0.05)   # lab's file: 26.83
    assert c["primary-0.75MB"]["detail"]["holm"]["survives"]
    assert any(f["level"] == "warn" and f["check"] == "seed-consistency" for f in c["primary-0.75MB"]["findings"])


def test_findings_recompute_from_the_registry(reg_dir):
    rep = report.build(records.load(REG))
    f = {x["id"]: x for x in rep["findings"]}
    assert f["e1-screening-rank-unreliable"]["status"] == "ok"
    assert f["e1-screening-rank-unreliable"]["computed"] == {"rank_changed": 10, "models": 14, "groups": 4, "leader_kept": 2}
    assert f["e1-no-noninferior-finalist"]["computed"]["pass"] == 0
    # a finding whose recorded numbers no longer match the evidence is flagged, not kept silently
    path = os.path.join(reg_dir, "findings", "e1-confirmation.json")
    data = json.load(open(path))
    data[0]["check"]["expect"]["rank_changed"] = 3
    json.dump(data, open(path, "w"))
    rep = report.build(records.load(reg_dir))
    g = {x["id"]: x for x in rep["findings"]}["e1-screening-rank-unreliable"]
    assert g["status"] == "changed" and g["mismatch"]["rank_changed"] == {"recorded": 3, "now": 10}


def _write(reg_dir, rel, rows):
    with open(os.path.join(reg_dir, rel), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def test_seed_leak_and_post_hoc_are_caught(reg_dir):
    # a screening result on a reserved confirmation seed
    _write(reg_dir, "observations/zz-leak.jsonl", [{
        "id": "leak", "model": "e1c/evo-activity@0.75MB", "reference": "sf18-small/K0", "stage": "screening",
        "seed": 100001, "ptnml": [10, 10, 10, 10, 10], "conditions": {}}])
    p = os.path.join(reg_dir, "prereg", "e1-confirm.json")
    pre = json.load(open(p))
    pre["frozen_at"] = None
    json.dump(pre, open(p, "w"))
    a = analysis.audit_prereg(records.load(reg_dir), records.load(reg_dir).preregs["e1-confirm"])
    fails = [f["text"] for f in a["findings"] if f["level"] == "fail"]
    assert any("leak" in t and "reserved seeds" in t for t in fails)
    assert any("post hoc" in t for t in fails)


def test_overlapping_seed_sets_fail(reg_dir):
    p = os.path.join(reg_dir, "prereg", "e1-confirm.json")
    pre = json.load(open(p))
    pre["seeds"]["final"] = [100002, 200001]
    json.dump(pre, open(p, "w"))
    reg = records.load(reg_dir)
    a = analysis.audit_prereg(reg, reg.preregs["e1-confirm"])
    assert any(f["level"] == "fail" and "overlap" in f["text"] for f in a["findings"])


def _confirm_report(path):
    """A synthetic results/e1-confirm.json in the lab's format (reference-side counts)."""
    def m(ptn_cand, seed):
        from observatory import stats
        e = stats.pentanomial(ptn_cand)
        return {"elo": e.elo, "elo_err": e.err, "games": 2 * sum(ptn_cand), "ptnml": list(reversed(ptn_cand)), "seed": seed}
    cands = []
    for cid, pop, budget, by, p1, p2 in [
            (101, "evo-activity", 750000, 741688, [70, 60, 50, 15, 5], [65, 60, 55, 15, 5]),
            (199, "evo-sensitivity", 750000, 731496, [50, 60, 60, 20, 10], [48, 62, 60, 20, 10])]:
        cands.append({"id": cid, "population": pop, "budget": budget, "bytes": by, "net_sha256": "x" * 64,
                      "seeds": {"100001": m(p1, 100001), "100002": m(p2, 100002)}})
    json.dump({"candidates": cands, "seeds": [100001, 100002]}, open(path, "w"))


def test_full_import_supersedes_summary_and_selectors_resolve(reg_dir, tmp_path):
    src = tmp_path / "e1-confirm.json"
    _confirm_report(src)
    before = open(src, "rb").read()
    models, obs = ingest.chesslab_confirm_report(str(src), "abc1234")
    assert open(src, "rb").read() == before
    from observatory.__main__ import _write_import
    _write_import(reg_dir, "e1-confirm", models, obs)
    reg = records.load(reg_dir)
    active = {o.id for o in reg.active_observations()}
    assert not any(i.startswith("e1c-summary/") for i in active)
    a = analysis.audit_prereg(reg, reg.preregs["e1-confirm"])
    c = {x["id"]: x for x in a["claims"]}
    d = c["primary-0.75MB"]["detail"]
    assert d["a"]["model"] == "e1/cand-101" and d["b"]["model"] == "e1/cand-199"
    assert d["seed_heterogeneity"]["exact"]
    assert c["primary-1.00MB"]["verdict"] == "pending"     # its summary was superseded, no counts imported for it


def test_ambiguous_selector_fails(reg_dir):
    _write(reg_dir, "observations/zz-dupe.jsonl", [{
        "id": "dupe", "model": "e1c/evo-activity@1.00MB", "reference": "sf18-small/K0", "stage": "confirmation",
        "seeds": [100001, 100002], "elo": -100, "err": 20, "per_seed_elo": {"100001": -90, "100002": -110}}])
    m = json.load(open(os.path.join(reg_dir, "models.json")))
    twin = copy.deepcopy([x for x in m if x["id"] == "e1c/evo-activity@1.00MB"][0])
    twin["id"] = "e1c/twin"
    m.append(twin)
    json.dump(m, open(os.path.join(reg_dir, "models.json"), "w"))
    _write(reg_dir, "observations/zz-twin.jsonl", [{
        "id": "twin", "model": "e1c/twin", "reference": "sf18-small/K0", "stage": "confirmation",
        "seeds": [100001, 100002], "elo": -100, "err": 20, "per_seed_elo": {"100001": -90, "100002": -110}}])
    reg = records.load(reg_dir)
    c = {x["id"]: x for x in analysis.audit_prereg(reg, reg.preregs["e1-confirm"])["claims"]}
    assert any("ambiguous" in f["text"] for f in c["primary-1.00MB"]["findings"])


def test_labdb_import_is_read_only(tmp_path):
    lab = tmp_path / "lab"
    lab.mkdir()
    db = sqlite3.connect(lab / "lab.db")
    db.executescript("""
    create table candidates(id integer primary key, population text, parents text, genome text unique,
        bytes integer, budget integer, stage text, status text, note text, created real);
    create table jobs(id integer primary key, cand integer, stage text, kind text, seed integer,
        need text, status text, worker text, started real, finished real, error text, metrics text);""")
    from observatory import stats
    e = stats.pentanomial([10, 20, 40, 20, 10])
    db.execute("insert into candidates values (7,'evo-sensitivity','[]','{}',990000,1000000,'','','',0)")
    db.execute("insert into jobs values (1,7,'confirm','match',100001,'','done','w',0,1766170000,null,?)",
               (json.dumps({"elo": e.elo, "elo_err": e.err, "ptnml": [10, 20, 40, 20, 10], "games": 200}),))
    db.execute("insert into jobs values (2,7,'confirm','match',100002,'','running','w',0,null,null,null)")
    db.commit()
    db.close()
    before = open(lab / "lab.db", "rb").read()
    models, obs = ingest.chesslab_labdb(str(lab))
    assert open(lab / "lab.db", "rb").read() == before
    assert len(obs) == 1 and obs[0]["stage"] == "confirmation" and obs[0]["model"] == "e1/cand-7"


def test_orientation_check_refuses_inconsistent_records():
    assert ingest.candidate_side([1, 1, 12, 18, 68], -342.04441457492413) == [68, 18, 12, 1, 1]
    with pytest.raises(ingest.ImportRefused):
        ingest.candidate_side([1, 1, 12, 18, 68], +50.0)


def test_frontier_classification():
    from observatory import stats
    pts = [{"model": m, "size": s, "conditions": "c", "est": stats.from_summary(e, err)}
           for m, s, e, err in [("big-strong", 3e6, 0, 10), ("small-ok", 1e6, -20, 15),
                                ("mid-bad", 2e6, -150, 20), ("mid-close", 1.5e6, -28, 20)]]
    frontier.classify(pts)
    st = {p["model"]: p["frontier_status"] for p in pts}
    assert st == {"big-strong": "frontier", "small-ok": "frontier", "mid-bad": "dominated", "mid-close": "tied"}


def test_report_and_site_render():
    rep = report.build(records.load(REG))
    md = report.markdown(rep)
    html = site.render(rep)
    assert "Strength vs SF18 small net (original)" in md
    assert html.startswith("<!DOCTYPE html>") and "<svg" in html
    assert {p["id"] for p in rep["plans"]} == {"distill-v1", "n1a"}
    assert {a["id"] for a in rep["audits"]} == {"e1-confirm", "e1-distill", "e1-ladder"}


def _plan(reg_dir, looks=True):
    proto = {"id": "toy-seq", "stage": "confirmation", "reference": "sf18-small/K0",
             "seeds": {"screening": [], "confirmation": [300001, 300002, 300003, 300004], "final": []},
             "multiple_comparisons": "holm",
             "claims": [{"id": "primary", "kind": "superiority", "b": "e2g1/small-bigteacher", "threshold_elo": 0, "z": 2.178},
                        {"id": "eq", "kind": "equivalence", "b": "e2g1/small-bigteacher", "margin_elo": 15, "secondary": True}]}
    if looks:
        proto["looks"] = [{"after_seeds": [300001, 300002], "z": 2.178}, {"after_seeds": [300003, 300004], "z": 2.178}]
    path = os.path.join(reg_dir, "distill", "toy.json")
    json.dump({"id": "toy", "protocol": proto}, open(path, "w"))
    return path


def test_freeze_never_overwrites(reg_dir):
    from observatory.__main__ import main
    plan = _plan(reg_dir)
    main(["--registry", reg_dir, "freeze", plan])
    reg = records.load(reg_dir)
    a = analysis.audit_prereg(reg, reg.preregs["toy-seq"])
    assert any(f["check"] == "looks" for f in a["findings"])
    with pytest.raises(SystemExit):
        main(["--registry", reg_dir, "freeze", plan])


def test_sequential_protocol_judged_at_first_complete_look(reg_dir):
    from observatory.__main__ import main
    main(["--registry", reg_dir, "freeze", _plan(reg_dir)])
    rows = [{"id": f"d/{s}", "model": "e2g1/small-bigteacher", "reference": "sf18-small/K0", "stage": "confirmation",
             "seed": s, "ptnml": [40, 100, 190, 110, 60], "conditions": {}, "time": "2099-01-01T00:00:00Z"}
            for s in (300001, 300002)]
    _write(reg_dir, "observations/zz-seq.jsonl", rows)
    reg = records.load(reg_dir)
    a = analysis.audit_prereg(reg, reg.preregs["toy-seq"])
    c = {x["id"]: x for x in a["claims"]}
    assert any("look 1 of 2" in f["text"] for f in a["findings"])
    assert c["primary"]["verdict"] == "superiority" and c["primary"]["detail"]["z"] == 2.178
    assert "holm" not in c["eq"]["detail"]


def test_distill_protocol_mirrors_the_lab(reg_dir):
    m = json.load(open(os.path.join(reg_dir, "models.json")))
    for x in m:
        if x["id"] == "e2g1/small-bigteacher":
            x["size_bytes"] = 2897000
    json.dump(m, open(os.path.join(reg_dir, "models.json"), "w"))
    rows = []
    for s in (400001, 400002):
        rows.append({"id": f"d1/{s}", "model": "e2g1/small-bigteacher", "reference": "sf18-small/K0", "stage": "confirmation",
                     "seed": s, "ptnml": [40, 100, 190, 110, 60], "conditions": {}, "time": "2099-01-01T00:00:00Z"})
        for mid, p in (("e2g1/small-bigteacher", [20, 50, 110, 50, 20]), ("sf18-small/K0", [25, 55, 105, 45, 20])):
            rows.append({"id": f"so/{mid}/{s}", "model": mid, "reference": "sf18-stock", "stage": "confirmation",
                         "seed": s, "ptnml": p, "conditions": {}, "time": "2099-01-01T00:00:00Z"})
    _write(reg_dir, "observations/zz-d1.jsonl", rows)
    reg = records.load(reg_dir)
    a = analysis.audit_prereg(reg, reg.preregs["e1-distill"])
    c = {x["id"]: x for x in a["claims"]}
    assert c["primary"]["verdict"] == "superiority"         # pooled +17.4, lower bound > 0 at 1.96
    assert c["shared-opponent"]["verdict"] == "inconclusive"
    assert c["shared-opponent"]["detail"]["b"]["reference"] == "sf18-stock"
    assert any("before the first confirmation result" in f["text"] for f in a["findings"])
    row = [r for b in report.build(reg)["boards"] for r in b["rows"] if r["model"] == "e2g1/small-bigteacher"
           and r["opponents"] == "sf18-small/K0"][0]
    assert row["verdict"] == "superiority"
    # the original gets no verdict from the shared-opponent comparison it did not win
    k0 = report.model_claims("sf18-small/K0", [a])
    assert all(x["verdict"] != "superiority" for x in k0)


def test_ladder_noninferiority_rule():
    from observatory import stats
    from observatory.analysis import ClaimResult, Strength, _equivalence
    c = {"margin_elo": 20, "z": stats.Z95, "seeds_above_margin": True}
    def run(per, pooled):
        r = ClaimResult("x", "non_inferiority", "", "pending")
        _equivalence(r, c, Strength("m", "r", "confirmation", "", per, pooled, [], False), "non_inferiority")
        return r.verdict
    ok = {1: stats.from_summary(-5, 15), 2: stats.from_summary(-2, 15)}
    assert run(ok, stats.from_summary(-4, 11)) == "non-inferiority"
    assert run(ok, stats.from_summary(-12, 11)) == "inconclusive"     # lower end -23
    bad_seed = {1: stats.from_summary(-25, 15), 2: stats.from_summary(10, 15)}
    assert run(bad_seed, stats.from_summary(-7, 11)) == "inconclusive"
    assert run(ok, stats.from_summary(-40, 11)) == "failed"


def test_d1_miss_is_not_demonstrated(reg_dir):
    rows = [{"id": f"d1/{s}", "model": "e2g1/small-bigteacher", "reference": "sf18-small/K0", "stage": "confirmation",
             "seed": s, "ptnml": [50, 100, 200, 100, 50], "conditions": {}} for s in (400001, 400002)]
    _write(reg_dir, "observations/zz-d1.jsonl", rows)
    reg = records.load(reg_dir)
    c = {x["id"]: x for x in analysis.audit_prereg(reg, reg.preregs["e1-distill"])["claims"]}
    assert c["primary"]["verdict"] == "inconclusive"
    assert c["primary"]["detail"]["label"] == "not demonstrated"
    assert any("not evidence of no effect" in f["text"] for f in c["primary"]["findings"])


def test_holm_stays_within_declared_families(reg_dir):
    """Ladder: 4 primary differences and 8 non-inferiority claims are separate families."""
    m = json.load(open(os.path.join(reg_dir, "models.json")))
    rows = []
    for b in (1750000, 2000000, 2500000, 2900000):
        for pop, ptn in (("evo-activity", [55, 100, 190, 105, 50]), ("evo-sensitivity", [50, 100, 195, 105, 50])):
            mid = f"lad/{pop}/{b}"
            m.append({"id": mid, "size_bytes": b - 1000, "compression": {"allocation": pop, "budget_bytes": b}})
            rows += [{"id": f"{mid}/{s}", "model": mid, "reference": "sf18-small/K0", "stage": "confirmation",
                      "seed": s, "ptnml": ptn, "conditions": {}} for s in (300001, 300002)]
    json.dump(m, open(os.path.join(reg_dir, "models.json"), "w"))
    _write(reg_dir, "observations/zz-lad.jsonl", rows)
    reg = records.load(reg_dir)
    a = analysis.audit_prereg(reg, reg.preregs["e1-ladder"])
    assert a["multiple_comparisons"]["families"] == {"primary": 4, "non-inferiority": 8}
    for c in a["claims"]:
        h = c["detail"].get("holm")
        assert h and h["family_size"] == (4 if c["id"].startswith("primary") else 8)
    ni = [c for c in a["claims"] if c["kind"] == "non_inferiority" and c["verdict"] == "non-inferiority"]
    assert ni and all("not measurably weaker within -20" in c["detail"]["label"] for c in ni)


def test_equal_time_is_a_separate_board(reg_dir):
    _write(reg_dir, "observations/zz-time.jsonl", [{
        "id": "t1", "model": "sf18-small/U1", "reference": "sf18-small/K0", "stage": "screening", "seed": 5,
        "ptnml": [10, 20, 40, 20, 10], "conditions": {"tc": "10+0.1"}}])
    rep = report.build(records.load(reg_dir))
    boards = {(b["reference"], b["measure"]): b for b in rep["boards"]}
    assert ("sf18-small/K0", "equal time") in boards
    assert [r["model"] for r in boards[("sf18-small/K0", "equal time")]["rows"]] == ["sf18-small/U1"]
    nodes_u1 = [r for r in boards[("sf18-small/K0", "equal nodes")]["rows"] if r["model"] == "sf18-small/U1"][0]
    assert nodes_u1["elo"] == pytest.approx(-35.74, abs=0.01)      # not pooled with the equal-time match
