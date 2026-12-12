"""Pruebas de la base de datos SQLite. Ejecutar: ./.venv/bin/python tests/test_db.py"""
import json, sys, tempfile, threading
from pathlib import Path
sys.path.insert(0, ".")
from app import db as dbm, players as pl, study
from app.storage import Storage, valid_id


def rec(i, **k):
    return {"id": f"20260101-0000{i:02d}", "started_at": f"2026-01-01T00:00:{i:02d}", "white": "A", "black": "B", "result": "*",
            "moves": [{"ply": 1, "uci": "e2e4", "color": "white", "fen": "x"}], "log": [{"type": "alert"}], **k}


with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    # --- archivos antiguos: se importan una sola vez y no se tocan
    (root / "20260101-000001").mkdir()
    (root / "20260101-000001" / "game.json").write_text(json.dumps(rec(1, result="1-0")), encoding="utf-8")
    (root / "20260101-000001" / "snap_0.jpg").write_bytes(b"jpg")
    (root / "players.json").write_text(json.dumps({"players": [{"id": "p1", "name": "Ana", "created_at": "x", "aliases": ["Anita"]}]}), encoding="utf-8")
    (root / "study.json").write_text(json.dumps({"profiles": {"p1": {"rating": 1300, "solved": 5, "failed": 1, "streak": 2, "best_streak": 3, "recent": [], "themes": {}, "lessons": {}}}}), encoding="utf-8")
    st, ps, ss = Storage(root), pl.PlayerStore(root), study.StudyStore(root)
    assert (root / "ajedrank.db").exists()
    assert [g["id"] for g in st.list()] == ["20260101-000001"] and st.list()[0]["alerts"] == 1 and st.list()[0]["result"] == "1-0"
    assert ps.list() == [{"id": "p1", "name": "Ana", "created_at": "x", "aliases": ["Anita"]}]
    assert ss.get("p1")["rating"] == 1300
    assert (root / "20260101-000001" / "game.json").exists(), "los archivos originales no se tocan"

    # --- guardar, actualizar (upsert), cargar, borrar
    st.save(rec(2)); st.save(rec(2, result="0-1", analysis={"accuracy": {"white": 90, "black": 80}}))
    assert len(st.list()) == 2 and st.load("20260101-000002")["result"] == "0-1"
    assert st.list()[0]["id"] == "20260101-000002" and st.list()[0]["accuracy"] == {"white": 90, "black": 80}, "orden: más reciente primero"
    assert st.load("20260101-000099") is None
    st.save_image("20260101-000001", "snap_1.jpg", b"x")
    assert st.delete("20260101-000001") and not (root / "20260101-000001").exists() and not st.delete("20260101-000001")
    assert [g["id"] for g in st.list()] == ["20260101-000002"]
    for bad in ("../x", "x", ""):
        try: st.load(bad); raise SystemExit("debió fallar")
        except ValueError: pass
    assert st.new_id() not in ("20260101-000002",) and valid_id(st.new_id())

    # --- jugadores y estudio persisten tras «reiniciar» (nueva conexión)
    b = ps.create("Beto"); ps.rename(b["id"], "Beto R")
    res = ss.puzzle_result("p1", {"id": "z1", "rating": 1400, "themes": ["mate"]}, True); ss.lesson_progress("p1", "l1", 2, False)
    dbm._open.clear()  # fuerza una conexión nueva, como al reiniciar el servidor
    ps2, ss2 = pl.PlayerStore(root), study.StudyStore(root)
    assert [p["name"] for p in ps2.list()] == ["Ana", "Beto R"] and ps2.get(b["id"])["aliases"] == ["Beto"]
    assert ss2.get("p1")["rating"] == res["after"] and ss2.get("p1")["lessons"]["l1"]["step"] == 2 and ss2.get("")["solved"] == 0
    assert Storage(root).load("20260101-000002")["result"] == "0-1"
    ps2.delete(b["id"]); assert len(pl.PlayerStore(root).list()) == 1
    # el archivo antiguo no se vuelve a importar tras borrar
    assert len(Storage(root).list()) == 1

    # --- varios hilos escribiendo a la vez
    st = Storage(root)
    errs = []
    def work(n):
        try:
            for j in range(15): st.save(rec(10 + n, moves=[{"ply": j, "uci": "e2e4", "color": "white", "fen": "x"}]))
        except Exception as e: errs.append(e)
    ts = [threading.Thread(target=work, args=(n,)) for n in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert not errs, errs[:1]
    assert len(st.list()) == 9 and all(len(st.load(f"20260101-0000{10+n}")["moves"]) == 1 for n in range(8))
print("OK db")
