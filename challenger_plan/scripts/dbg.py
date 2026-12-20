import json, chess, chess.pgn, collections
d=json.load(open('/tmp/chw/p2-losses-d1-n2k.json'))['games']
base='/tmp/chw/runs/real/place/d1-small-20261220T095603Z/'
cache={}
def games(run):
    if run not in cache:
        out={}
        with open(base+run+'/games.pgn') as fh:
            while (g:=chess.pgn.read_game(fh)) is not None:
                out[(g.headers['Round'],g.headers['White'])]=g
        cache[run]=out
    return cache[run]
off=collections.Counter()
for r in d[:120]:
    if r.get('turn') is None: continue
    wh='d1-small' if r['side']=='white' else r['opponent']
    g=games(r['run']).get((str(r['round']),wh))
    if g is None: off['nogame']+=1; continue
    b=g.board(); fens=[' '.join(b.fen().split()[:4])]
    for mv in g.mainline_moves(): b.push(mv); fens.append(' '.join(b.fen().split()[:4]))
    t=' '.join(r['fen'].split()[:4])
    hit=[i-r['turn'] for i,f in enumerate(fens) if f==t]
    off[tuple(hit[:2]) if hit else 'none']+=1
print(off)
