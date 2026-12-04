"""Validación con partidas reales guardadas, entrenando sin la partida evaluada (leave-one-game-out)."""
import sys, json, glob, os, cv2, chess, numpy as np
sys.path.insert(0, ".")
from pathlib import Path
from app import occupancy as occ
from app import vision as v
from app.tracker import Tracker

root = Path("data/games")
games = {}
for gdir in sorted(glob.glob(str(root / "*"))):
    g = json.load(open(gdir + "/game.json")); games[os.path.basename(gdir)] = (gdir, g)

def samples_excluding(skip):
    out = []
    for gid, (gdir, g) in games.items():
        if gid == skip: continue
        for snap in sorted(glob.glob(gdir + "/snap_*.jpg")):
            k = int(os.path.basename(snap)[5:-4])
            if k > len(g["moves"]): continue
            fen = chess.STARTING_FEN if k == 0 else g["moves"][k - 1]["fen"]
            out.append((v.realign(cv2.resize(cv2.imread(snap),(v.SIG,v.SIG))), occ.labels_from_board(chess.Board(fen))))
    return out

tot_moves = ok_moves = 0; false_alert = 0; alert_cases = 0; alert_ok = 0
for gid, (gdir, g) in games.items():
    snap0 = f"{gdir}/snap_0.jpg"
    session = (v.realign(cv2.resize(cv2.imread(snap0), (v.SIG, v.SIG))), occ.INITIAL_LABELS) if os.path.exists(snap0) else None
    model = occ.fit(samples_excluding(gid), session=session)
    def prep(path): return v.realign(cv2.resize(cv2.imread(path), (v.SIG, v.SIG)))
    def evaluate(ply, img):
        b = chess.Board() if ply == 0 else chess.Board(g["moves"][ply - 1]["fen"])
        tr = Tracker(model, None, board=b)
        P = model.predict_proba(img)
        L = [occ.labels_from_board(b)[i] for i in range(64)]
        obs = P.argmax(1); conf = P[np.arange(64), obs]
        diff = [i for i in range(64) if obs[i] != L[i] and conf[i] >= tr.cfg.diff_conf]
        mv = tr._match_legal(P, L, obs, conf) if diff else None
        return mv, diff, tr
    line = []
    # 1) cada jugada real: estado k-1 -> imagen k
    for k in range(1, len(g["moves"]) + 1):
        f = f"{gdir}/snap_{k}.jpg"
        if not os.path.exists(f): continue
        mv, diff, tr = evaluate(k - 1, prep(f))
        tot_moves += 1
        good = mv is not None and mv.uci() == g["moves"][k - 1]["uci"]
        ok_moves += good
        if not good: line.append(f"jugada {k} ({g['moves'][k-1]['san_es']}): detectó {mv} diff={[chess.square_name(v.chess_sq(i)) for i in diff]}")
    # 2) los momentos que antes dieron alerta falsa
    for e in g["log"]:
        if e["type"] != "alert" or not e.get("snapshot"): continue
        ply = e["ply"]; mv, diff, tr = evaluate(ply, prep(f"{gdir}/{e['snapshot']}"))
        alert_cases += 1
        nxt = g["moves"][ply]["uci"] if ply < len(g["moves"]) else None
        names = [chess.square_name(v.chess_sq(i)) for i in diff]
        if mv is not None:
            res = f"ahora detecta {mv.uci()}" + (" (= la jugada real siguiente)" if mv.uci() == nxt else f" (¡real siguiente: {nxt}!)")
            alert_ok += (mv.uci() == nxt)
        elif not diff:
            res = "ahora: sin diferencias (no alerta)"; alert_ok += 1
        else:
            an = tr._explain(diff); res = f"ahora: {an.kind} {an.squares} ({'pendiente' if an.pending else 'alerta'})"
        print(f"  {gid} ply={ply} antes={e['squares']} -> {res}")
    if line: print(f"[{gid}] fallos de jugada:", *line, sep="\n   ")
print(f"\nJugadas reales detectadas (modelo sin ver la partida): {ok_moves}/{tot_moves}")
print(f"Casos que antes dieron alerta falsa resueltos: {alert_ok}/{alert_cases}")
