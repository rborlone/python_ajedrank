"""Pruebas del modo contra otra persona (sin cámara). Ejecutar: ./.venv/bin/python tests/test_versus.py"""
import sys, tempfile, time
from pathlib import Path
sys.path.insert(0, ".")
from app import versus as v
from app.storage import Storage


def fails(fn, *a, **k):
    try:
        fn(*a, **k)
    except v.VersusError:
        return True
    return False


with tempfile.TemporaryDirectory() as d:
    mg = v.VersusManager(Storage(Path(d)))

    # --- online: mate del pastor, con enlace y dos fichas distintas
    m, ht = mg.new(mode="online", name="Ana", player_id=None, color="white", clock={"minutes": 5, "increment": 2}, public=True)
    assert m.status == "open" and len(m.code) == 6 and mg.by_code(m.code.lower()) is m
    assert [x["code"] for x in mg.lobby("g:otro")["open"]] == [m.code]       # aparece en el lobby
    assert mg.lobby(m.host.key)["open"] == [] and len(mg.lobby(m.host.key)["mine"]) == 1
    m2, gt = mg.join(m.id, "Beto", None)
    assert m2 is m and m.status == "active" and ht != gt
    assert fails(mg.join, m.id, "Carlos", None), "no se puede unir un tercero"
    assert m.state(ht)["you"] == "white" and m.state(gt)["you"] == "black" and m.state(None)["you"] is None
    assert fails(m.play, gt, "e7e5"), "no es el turno de negras"
    assert fails(m.play, "falso", "e2e4"), "token inválido"
    assert fails(m.play, ht, "e2e5"), "jugada ilegal"
    for tok, uci in [(ht, "e2e4"), (gt, "e7e5"), (ht, "f1c4"), (gt, "b8c6"), (ht, "d1h5"), (gt, "g8f6"), (ht, "h5f7")]:
        m.play(tok, uci)
    assert m.over() and m.result() == ("1-0", "jaque mate") and m.status == "over"
    assert m.series["score"] == {"host": 1.0, "guest": 0.0}
    assert m.moves[0]["clock"]["white"] == 300 and m.moves[1]["clock"]["black"] <= 302
    rec = mg.save(m)
    assert rec and rec["vs"] == "online" and rec["result"] == "1-0" and "token" not in str(rec), rec.keys()
    assert mg.save(m) is None, "no se vuelve a guardar"

    # --- match al mejor de 3: colores invertidos y marcador
    m, ht = mg.new(mode="online", name="Ana", player_id=None, color="white", best_of=3)
    _, gt = mg.join(m.id, "Beto", None)
    m.resign(gt)
    assert m.result() == ("1-0", "abandono") and not m.series_over()
    n = mg.next_game(m.id, ht)
    assert n.id != m.id and n.host_color == "black" and n.series["game"] == 2 and n.series["score"]["host"] == 1.0
    assert mg.next_game(m.id, gt) is n, "ambos reciben la misma partida siguiente"
    n.resign(ht)                                     # Ana rinde jugando de negras → gana Beto: 1-1
    n2 = mg.next_game(n.id, gt)
    assert n2.series["game"] == 3 and n2.host_color == "white"
    n2.resign(gt)
    assert n2.series["score"] == {"host": 2.0, "guest": 1.0} and n2.series_over()
    n3 = mg.next_game(n2.id, ht)                     # match decidido: revancha = serie nueva
    assert n3.series["game"] == 1 and n3.series["score"] == {"host": 0.0, "guest": 0.0}

    # --- tablas
    m, ht = mg.new(mode="online", name="Ana", player_id=None, color="white")
    _, gt = mg.join(m.id, "Beto", None)
    m.play(ht, "e2e4")
    m.offer_draw(gt)
    assert m.draw_offer == "black" and fails(m.answer_draw, gt, True), "no puedes aceptar tu propia oferta"
    m.answer_draw(ht, False)
    assert m.draw_offer is None
    m.offer_draw(ht); m.answer_draw(gt, True)
    assert m.result() == ("1/2-1/2", "tablas pactadas")

    # --- abortar y cancelar
    m, ht = mg.new(mode="online", name="Ana", player_id=None)
    mg.cancel(m.id, ht)
    assert m.status == "cancelled" and fails(mg.join, m.id, "Beto", None)
    m, ht = mg.new(mode="online", name="Ana", player_id=None, color="white")
    _, gt = mg.join(m.id, "Beto", None)
    m.abort(gt)
    assert m.status == "cancelled" and mg.save(m) is None

    # --- reloj: se acaba el tiempo de las negras
    m, ht = mg.new(mode="online", name="Ana", player_id=None, color="white", clock={"minutes": 1, "increment": 0})
    _, gt = mg.join(m.id, "Beto", None)
    m.play(ht, "e2e4")
    assert m.clock.running and m.clock.turn == "black"
    m.clock.left["black"] = 0.05
    time.sleep(0.1)
    m.tick()
    assert m.result() == ("1-0", "tiempo agotado") and m.status == "over"
    assert fails(mg.new, mode="online", name="x", player_id=None, clock={"minutes": 0, "increment": 0})
    assert fails(mg.new, mode="online", name="x", player_id=None, clock={"minutes": 9999, "increment": 0})
    assert fails(mg.new, mode="online", name="x", player_id=None, best_of=2)

    # --- tiempo agotado sin material para el mate: tablas
    m, ht = mg.new(mode="online", name="Ana", player_id=None, color="white", clock={"minutes": 1, "increment": 0})
    _, gt = mg.join(m.id, "Beto", None)
    import chess
    m.board = chess.Board("8/8/8/4k3/8/8/8/K3N3 b - - 0 1")   # blancas: rey y caballo; negras: solo rey
    m.moves = [{}, {}]
    m.clock.running, m.clock.turn = True, "white"
    m.clock.left["white"] = 0.01
    time.sleep(0.05); m.tick()
    assert m.result()[0] == "1/2-1/2", m.result()               # las negras solo tienen rey: no pueden ganar por tiempo

    # --- ranked
    assert fails(mg.new, mode="online", name="Ana", player_id=None, ranked=True), "ranked pide jugador registrado"
    m, ht = mg.new(mode="online", name="Ana", player_id="p1", ranked=True)
    assert fails(mg.join, m.id, "Beto", None), "el rival ranked debe ser registrado"
    assert fails(mg.join, m.id, "Ana", "p1"), "no contra sí mismo"
    mg.join(m.id, "Beto", "p2")

    # --- desafío directo
    m, ht = mg.new(mode="online", name="Ana", player_id=None, to_key="g:beto")
    assert [x["code"] for x in mg.lobby("g:beto")["incoming"]] == [m.code] and mg.lobby("g:carlos")["open"] == []
    assert fails(mg.join, m.id, "Carlos", None)
    mg.join(m.id, "Beto", None)

    # --- mismo PC
    m, tok = mg.new(mode="local", name="Ana", player_id=None, opponent_name="Beto")
    assert m.status == "active" and m.state(tok)["you"] == "both"
    for uci in ["f2f3", "e7e5", "g2g4", "d8h4"]:
        m.play(tok, uci)
    assert m.result() == ("0-1", "jaque mate")                    # mate del loco
    rec = m.record()
    assert rec["white"] == "Ana" and rec["black"] == "Beto" and rec["vs"] == "local"
    assert fails(mg.new, mode="local", name="Ana", player_id=None, ranked=True, opponent_name="Beto")
    assert mg.rate_limit("x", 3) is None and mg.rate_limit("x", 3) is None and mg.rate_limit("x", 3) is None and fails(mg.rate_limit, "x", 3)
print("OK versus")
