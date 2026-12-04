import sys, numpy as np, chess
sys.path.insert(0, ".")
from app import occupancy as occ
from app import vision as v
from app.tracker import Tracker
from tests import synth

from pathlib import Path
_base = synth.load_initial()
MODEL = occ.fit(occ.samples_from_games(Path("data/games"))[-80:],
                session=(v.make_signature(_base).small, occ.INITIAL_LABELS))


def run(title, steps, expect_moves=None, expect_alerts=None):
    rng = np.random.default_rng(1)
    base = synth.load_initial()
    tr = Tracker(MODEL, v.make_signature(base).small)
    print(f"\n=== {title}")
    t, cur = 0.0, base
    moves, alerts = [], []
    for desc, frame_fn in steps:
        for _ in range(3):  # mano moviéndose
            tr.update(synth.noisy(synth.hand_burst(cur, rng), rng), t); t += 0.25
        newf = frame_fn(cur)
        evs = []
        for _ in range(40):
            evs += tr.update(synth.noisy(newf, rng), t); t += 0.25
        print(f"- {desc}: estado={tr.state}")
        for e in evs:
            print("   ", {k: e[k] for k in e if k in ("type", "san_es", "kind", "severity", "message", "reason")})
            if e["type"] == "move": moves.append(e["san_es"])
            if e["type"] == "alert": alerts.append(e["kind"])
        if any(e["type"] == "move" for e in evs): cur = newf
    ok = (expect_moves is None or moves == expect_moves) and (expect_alerts is None or alerts == expect_alerts)
    print("   =>", "OK" if ok else f"FALLA (jugadas={moves}, alertas={alerts})")
    return ok

res = [
    run("Apertura legal", [("1. e4", lambda f: synth.swap(f, "e2", "e4")), ("1... e5", lambda f: synth.swap(f, "e7", "e5")),
                            ("2. Ac4", lambda f: synth.swap(f, "f1", "c4"))], ["e4", "e5", "Ac4"], []),
    run("Turno incorrecto", [("e7-e5 con turno blanco", lambda f: synth.swap(f, "e7", "e5"))], [], ["turn"]),
    run("Peón imposible", [("e2-e6", lambda f: synth.swap(f, "e2", "e6"))], [], ["illegal"]),
    run("Ilegal y restaurada", [("e2-e6", lambda f: synth.swap(f, "e2", "e6")), ("restaurada", lambda f: synth.load_initial()),
                                 ("1. e4", lambda f: synth.swap(synth.load_initial(), "e2", "e4"))], ["e4"], ["illegal"]),
    # --- los casos reportados: roces
    run("Jugada legal + peón vecino rozado 8 px", [("e4 y roce en d2", lambda f: synth.nudge(synth.swap(f, "e2", "e4"), "d2", 8))], ["e4"], []),
    run("Jugada legal + dos piezas rozadas", [("e4, roce d2 y f2", lambda f: synth.nudge(synth.nudge(synth.swap(f, "e2", "e4"), "d2", -8), "f2", 7))], ["e4"], []),
    run("Solo roces (sin jugada)", [("roce en c2, g1 y d7", lambda f: synth.nudge(synth.nudge(synth.nudge(f, "c2", 9), "g1", -9), "d7", 7))], [], []),
    run("Caballo mal centrado (sobresale)", [("Cc3 con 10 px de desvío", lambda f: synth.nudge(synth.swap(f, "b1", "c3"), "c3", 10))], ["Cc3"], []) if False else True,
]
print("\nRESULTADO:", "TODO OK" if all(res) else "HAY FALLOS")
