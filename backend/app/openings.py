"""Reconocimiento de aperturas (código ECO y nombre) a partir de las jugadas.

Usa la base pública lichess-org/chess-openings (dominio público), en data/openings/*.tsv.
Se busca por *posición* y no por secuencia de jugadas, así que reconoce también las transposiciones.
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

import chess
import chess.pgn

DIR = Path(__file__).resolve().parent.parent / "data" / "openings"

# Traducción por frases (de lo más específico a lo más general). Lo que no esté aquí queda en inglés.
_ES = [
    ("Queen's Gambit Declined", "Gambito de Dama Rehusado"), ("Queen's Gambit Accepted", "Gambito de Dama Aceptado"),
    ("Queen's Gambit", "Gambito de Dama"), ("King's Gambit Accepted", "Gambito de Rey Aceptado"),
    ("King's Gambit Declined", "Gambito de Rey Rehusado"), ("King's Gambit", "Gambito de Rey"),
    ("King's Indian Defense", "Defensa India de Rey"), ("Queen's Indian Defense", "Defensa India de Dama"),
    ("King's Indian Attack", "Ataque Índico de Rey"), ("Nimzo-Indian Defense", "Defensa Nimzoindia"),
    ("Grünfeld Defense", "Defensa Grünfeld"), ("Benoni Defense", "Defensa Benoni"), ("Dutch Defense", "Defensa Holandesa"),
    ("Sicilian Defense", "Defensa Siciliana"), ("French Defense", "Defensa Francesa"),
    ("Caro-Kann Defense", "Defensa Caro-Kann"), ("Scandinavian Defense", "Defensa Escandinava"),
    ("Pirc Defense", "Defensa Pirc"), ("Modern Defense", "Defensa Moderna"), ("Alekhine's Defense", "Defensa Alekhine"),
    ("Philidor Defense", "Defensa Philidor"), ("Petrov's Defense", "Defensa Petrov"), ("Russian Game", "Defensa Rusa"),
    ("Italian Game", "Apertura Italiana"), ("Giuoco Piano", "Giuoco Piano"), ("Two Knights Defense", "Defensa de los Dos Caballos"),
    ("Scotch Game", "Apertura Escocesa"), ("Four Knights Game", "Apertura de los Cuatro Caballos"),
    ("Vienna Game", "Apertura Viena"), ("Ruy Lopez", "Apertura Española (Ruy López)"), ("Bishop's Opening", "Apertura del Alfil"),
    ("Center Game", "Apertura de Centro"), ("Danish Gambit", "Gambito Danés"), ("English Opening", "Apertura Inglesa"),
    ("Réti Opening", "Apertura Réti"), ("Catalan Opening", "Apertura Catalana"), ("London System", "Sistema Londres"),
    ("Trompowsky Attack", "Ataque Trompowsky"), ("Colle System", "Sistema Colle"), ("Slav Defense", "Defensa Eslava"),
    ("Semi-Slav Defense", "Defensa Semieslava"), ("Bird Opening", "Apertura Bird"), ("Larsen Opening", "Apertura Larsen"),
    ("Polish Opening", "Apertura Polaca"), ("Zukertort Opening", "Apertura Zukertort"), ("Owen Defense", "Defensa Owen"),
    ("Englund Gambit", "Gambito Englund"), ("Budapest Defense", "Defensa Budapest"), ("Old Indian Defense", "Defensa India Antigua"),
    ("Evans Gambit", "Gambito Evans"), ("Elephant Gambit", "Gambito del Elefante"), ("Latvian Gambit", "Gambito Letón"),
    ("Ponziani Opening", "Apertura Ponziani"), ("Hungarian Opening", "Apertura Húngara"), ("Pterodactyl Defense", "Defensa Pterodáctilo"),
    ("King's Pawn Game", "Apertura de Peón de Rey"), ("Queen's Pawn Game", "Apertura de Peón de Dama"),
    ("Indian Defense", "Defensa India"), ("King's Pawn", "Peón de Rey"), ("Queen's Pawn", "Peón de Dama"),
    ("Defense", "Defensa"), ("Opening", "Apertura"), ("Gambit", "Gambito"), ("Attack", "Ataque"), ("Variation", "Variante"),
    ("Accepted", "Aceptado"), ("Declined", "Rehusado"), ("Game", "Partida"), ("Counterattack", "Contraataque"),
    ("System", "Sistema"), ("Line", "Línea"), ("Main Line", "Línea principal"), ("Exchange", "Cambio"),
    ("Advance", "Avance"), ("Classical", "Clásica"), ("Modern", "Moderna"), ("Open", "Abierta"), ("Closed", "Cerrada"),
]


_TYPE_FIRST = {"Defense": "Defensa", "Opening": "Apertura", "Gambit": "Gambito", "Attack": "Ataque",
               "Game": "Apertura", "System": "Sistema", "Variation": "Variante"}
_TYPE_RE = re.compile(r"^(.+?)(?:'s)? (Defense|Opening|Gambit|Attack|Game|System|Variation)$")
_SPECIFIC = _ES[: next(i for i, (en, _) in enumerate(_ES) if en == "Defense")]
_GENERIC = _ES[len(_SPECIFIC):]


def translate(name: str) -> str:
    """Traduce el nombre de una apertura. Cada segmento ('Ruy Lopez: Morphy Defense') se trata por separado."""
    out = []
    for seg in name.split(": "):
        for en, es in _SPECIFIC:
            seg = re.sub(rf"\b{re.escape(en)}\b", es, seg)
        m = _TYPE_RE.match(seg)
        if m:  # 'Mikenas Defense' -> 'Defensa Mikenas'
            seg = f"{_TYPE_FIRST[m.group(2)]} {m.group(1)}"
        else:
            for en, es in _GENERIC:
                seg = re.sub(rf"\b{re.escape(en)}\b", es, seg)
        out.append(seg)
    return ": ".join(out)


_BOOK: dict[str, tuple[str, str]] | None = None  # epd -> (eco, nombre inglés)


def _load() -> dict[str, tuple[str, str]]:
    global _BOOK
    if _BOOK is not None:
        return _BOOK
    book: dict[str, tuple[str, str]] = {}
    for f in sorted(DIR.glob("*.tsv")):
        for row in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8")), delimiter="\t"):
            game = chess.pgn.read_game(io.StringIO(row["pgn"]))
            if game is None:
                continue
            b = game.board()
            for mv in game.mainline_moves():
                b.push(mv)
            # varias líneas pueden llegar a la misma posición: se queda con la de nombre más corto (más general)
            key = b.epd()
            cur = book.get(key)
            if cur is None or len(row["name"]) < len(cur[1]):
                book[key] = (row["eco"], row["name"])
    _BOOK = book
    return book


_ES_TO_EN: dict[str, str] | None = None


def names_es_to_en() -> dict[str, str]:
    """Nombre en español -> nombre original (inglés) de todas las aperturas; lo usa el cliente en inglés."""
    global _ES_TO_EN
    if _ES_TO_EN is None:
        out: dict[str, str] = {}
        for _eco, en in _load().values():
            out.setdefault(translate(en), en)
        _ES_TO_EN = out
    return _ES_TO_EN


def identify(ucis: list[str]) -> dict | None:
    """Apertura más específica alcanzada en las jugadas dadas, o None si no coincide con ninguna."""
    book = _load()
    b = chess.Board()
    found = None
    for ply, u in enumerate(ucis[:40], start=1):  # las aperturas no pasan de unas decenas de jugadas
        try:
            b.push_uci(u)
        except ValueError:
            break
        hit = book.get(b.epd())
        if hit:
            found = {"eco": hit[0], "name": translate(hit[1]), "name_en": hit[1], "ply": ply}
    return found


def annotate_game(rec: dict) -> dict:
    """Rellena rec['opening'] y el campo 'opening' de cada jugada (la apertura vigente en ese momento)."""
    moves = rec.get("moves", [])
    ucis = [m["uci"] for m in moves]
    cur = None
    for i, m in enumerate(moves):
        hit = identify(ucis[: i + 1])
        if hit:
            cur = {"eco": hit["eco"], "name": hit["name"]}
        m["opening"] = cur
    rec["opening"] = cur
    return rec
