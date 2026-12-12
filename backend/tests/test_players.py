"""Pruebas de jugadores y ELO (sin cámara). Ejecutar: ./.venv/bin/python tests/test_players.py"""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, ".")
from app import players as pl

with tempfile.TemporaryDirectory() as d:
    st = pl.PlayerStore(Path(d))
    a, b = st.create("Ana"), st.create("Beto")
    for bad in ("", "  ", "ana", "x" * 31):
        try: st.create(bad); raise SystemExit(f"debió fallar: {bad!r}")
        except pl.PlayerError: pass
    assert pl.PlayerStore(Path(d)).list() == st.list(), "persistencia"

    G = lambda i, w, bl, r, ranked=True, **k: {"id": f"20260101-00000{i}", "started_at": f"2026-01-01T00:00:0{i}", "white": w, "black": bl,
                                               "result": r, "ranked": ranked, **k}
    games = [G(1, "Ana", "Beto", "1-0"),                         # puntúa: 1200 vs 1200 -> +16/-16
             G(2, "beto", "ANA", "1/2-1/2"),                      # nombre sin distinguir mayúsculas
             G(3, "Ana", "Beto", "1-0", ranked=False),            # amistosa: no mueve el ELO
             G(4, "Ana", "Blancas", "1-0"),                       # rival sin registrar: no puntúa
             G(5, "Ana", "Beto", "*"),                            # sin resultado: no puntúa
             G(6, "Ana", "Ana", "1-0")]                           # contra sí mismo: no puntúa
    c = pl.compute(st.list(), games)
    assert set(c["by_game"]) == {"20260101-000001", "20260101-000002"}, c["by_game"].keys()
    g1 = c["by_game"]["20260101-000001"]
    assert (g1["white"]["delta"], g1["black"]["delta"]) == (16, -16), g1
    r = c["ratings"]
    assert abs(r[a["id"]] + r[b["id"]] - 2400) < 1e-9, "el ELO debe conservarse"
    assert r[a["id"]] > r[b["id"]]
    # tablas con ventaja de ELO: el favorito pierde puntos
    g2 = c["by_game"]["20260101-000002"]
    assert g2["black"]["delta"] < 0 < g2["white"]["delta"], g2   # Ana (negras, favorita) baja

    s = pl.summary(a["id"], st.list(), games, c)
    assert (s["games"], s["wins"], s["draws"], s["losses"], s["ranked"]) == (5, 3, 1, 0, 2), s
    assert s["streak"] == 0 or s["streak"] > 0
    assert pl._streak([1, 1, 0, 0, 0]) == -3 and pl._streak([0, 1, 1]) == 2 and pl._streak([1, .5]) == 0
    assert pl.k_factor(2100) == 16 and pl.k_factor(1999) == 32
    det = pl.detail(a["id"], st.list(), games, c)
    assert det["versus"][0]["name"] == "Beto" and len(det["history"]) == 2 and len(det["recent"]) == 5

    # renombrar no desliga las partidas antiguas (alias), y el nombre viejo sigue ocupado
    st.rename(b["id"], "Roberto")
    c2 = pl.compute(st.list(), games)
    assert c2["by_game"].keys() == c["by_game"].keys() and abs(c2["ratings"][b["id"]] - r[b["id"]]) < 1e-9
    try: st.create("Beto"); raise SystemExit("el alias debe seguir ocupado")
    except pl.PlayerError: pass
    st.rename(b["id"], "beto"); assert st.get(b["id"])["name"] == "beto"

    # id explícito manda sobre el nombre
    g = G(7, "Otro nombre", "Beto", "0-1", white_id=a["id"], black_id=b["id"])
    assert pl.counts_for_rating(g, pl.resolver(st.list()))
    g["white_id"] = "p99"
    assert not pl.counts_for_rating(g, pl.resolver(st.list()))
print("OK")
