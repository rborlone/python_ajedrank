"""Apartado de estudio: tácticas (puzzles), partidas clásicas, lecciones y explicación de jugadas.

Los puzzles vienen de la base abierta de Lichess (licencia CC0), recortada por `tools/build_puzzles.py`.
El progreso de cada persona (puntaje de tácticas, rachas, lecciones) se guarda en la tabla `study_profiles` de SQLite.
"""
from __future__ import annotations

import csv
import json
import math
import random
import threading
import time
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

import chess
import chess.engine
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from . import analysis, db as db_mod
from .db import study_profiles
from .tracker import san_es

DATA = Path(__file__).resolve().parent / "data"
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
START_RATING = 1000
GUEST = "guest"

THEMES_ES = {
    "mate": "Jaque mate", "mateIn1": "Mate en 1", "mateIn2": "Mate en 2", "mateIn3": "Mate en 3", "mateIn4": "Mate en 4",
    "mateIn5": "Mate en 5 o más", "fork": "Horquilla", "pin": "Clavada", "skewer": "Rayos X (enfilada)",
    "discoveredAttack": "Ataque descubierto", "doubleCheck": "Jaque doble", "sacrifice": "Sacrificio",
    "hangingPiece": "Pieza colgada", "trappedPiece": "Pieza atrapada", "attraction": "Atracción", "deflection": "Desviación",
    "clearance": "Despeje", "interference": "Interferencia", "intermezzo": "Jugada intermedia", "quietMove": "Jugada tranquila",
    "xRayAttack": "Ataque de rayos X", "zugzwang": "Zugzwang", "capturingDefender": "Capturar al defensor",
    "backRankMate": "Mate del pasillo", "smotheredMate": "Mate ahogado", "anastasiaMate": "Mate de Anastasia",
    "arabianMate": "Mate árabe", "bodenMate": "Mate de Boden", "doubleBishopMate": "Mate de dos alfiles",
    "dovetailMate": "Mate de cola de milano", "hookMate": "Mate del gancho", "kingsideAttack": "Ataque al flanco de rey",
    "queensideAttack": "Ataque al flanco de dama", "attackingF2F7": "Ataque a f2/f7", "exposedKing": "Rey expuesto",
    "advancedPawn": "Peón avanzado", "promotion": "Coronación", "underPromotion": "Subpromoción", "enPassant": "Al paso",
    "castling": "Enroque", "defensiveMove": "Jugada defensiva", "opening": "Apertura", "middlegame": "Medio juego",
    "endgame": "Final", "rookEndgame": "Final de torres", "pawnEndgame": "Final de peones", "queenEndgame": "Final de damas",
    "bishopEndgame": "Final de alfiles", "knightEndgame": "Final de caballos", "queenRookEndgame": "Final de dama y torre",
    "advantage": "Ventaja", "crushing": "Ventaja decisiva", "equality": "Igualdad",
}
HIDDEN = {"master", "masterVsMaster", "superGM", "oneMove", "short", "long", "veryLong"}


# --------------------------------------------------------------------------- #
# Motor para análisis (propio, para no competir con el de las partidas vs CPU)
# --------------------------------------------------------------------------- #
_engine: chess.engine.SimpleEngine | None = None
_lock = threading.Lock()
_cache: OrderedDict[str, dict] = OrderedDict()
THINK = 0.35  # segundos por posición


def close_engine() -> None:
    global _engine
    with _lock:
        if _engine is not None:
            try:
                _engine.quit()
            except Exception:  # noqa: BLE001
                pass
            _engine = None


def _analyse(board: chess.Board) -> dict:
    """Evalúa una posición (cacheado). cp/mate desde el punto de vista de las blancas."""
    global _engine
    key = board.fen()
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    t = analysis.terminal_eval(board)
    if t:
        res = {**t, "pv": []}
    else:
        path = analysis.engine_path()
        if not path:
            raise RuntimeError("Stockfish no está instalado.")
        with _lock:
            for attempt in (1, 2):
                try:
                    if _engine is None:
                        _engine = analysis._open(path)
                    info = _engine.analyse(board, chess.engine.Limit(time=THINK))
                    break
                except (chess.engine.EngineError, chess.engine.EngineTerminatedError, OSError):
                    _engine = None
                    if attempt == 2:
                        raise RuntimeError("El motor de ajedrez dejó de responder.")
        res = {**analysis._eval_dict(info["score"]), "pv": [m.uci() for m in (info.get("pv") or [])[:6]]}
    _cache[key] = res
    while len(_cache) > 4000:
        _cache.popitem(last=False)
    return res


def _san_line(board: chess.Board, ucis: list[str]) -> list[str]:
    b, out = board.copy(), []
    for u in ucis:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append(san_es(b.san(m)))
        b.push(m)
    return out


def evaluate(fen: str) -> dict:
    board = chess.Board(fen)
    r = _analyse(board)
    best = r["pv"][0] if r["pv"] else None
    return {"cp": r.get("cp"), "mate": r.get("mate"), "winner": r.get("winner"), "best_uci": best,
            "best_san_es": _san_line(board, [best])[0] if best else None, "pv_es": _san_line(board, r["pv"])}


def _material(board: chess.Board, color: bool) -> int:
    return sum(VALUES.get(p.piece_type, 0) * (1 if p.color == color else -1) for p in board.piece_map().values())


def _mover_cp(r: dict, mover: bool) -> int:
    v = analysis._cp(r) if "cp" in r else 0
    return v if mover == chess.WHITE else -v


def _pts(n: int) -> str:
    return f"{n} punto{'s' if n != 1 else ''}"


CLASS_ES = {"best": "Mejor jugada", "good": "Buena jugada", "inaccuracy": "Imprecisión", "mistake": "Error", "blunder": "Error grave"}


def explain(fen: str, uci: str) -> dict:
    """Evalúa una jugada y explica en español por qué es buena o mala."""
    board = chess.Board(fen)
    try:
        move = chess.Move.from_uci(uci)
    except ValueError as e:
        raise ValueError("Jugada inválida.") from e
    if move not in board.legal_moves:
        raise ValueError("Jugada ilegal.")
    mover = board.turn
    before = _analyse(board)
    best_uci = before["pv"][0] if before["pv"] else None
    played_san = san_es(board.san(move))
    captured = board.piece_at(move.to_square)
    if board.is_en_passant(move):
        captured = chess.Piece(chess.PAWN, not mover)
    gives_check = board.gives_check(move)
    after_board = board.copy()
    after_board.push(move)
    after = _analyse(after_board)

    wp_before = analysis.win_pct(_mover_cp(before, mover))
    wp_after = analysis.win_pct(_mover_cp(after, mover))
    loss = 0.0 if after_board.is_checkmate() else max(0.0, wp_before - wp_after)
    if uci == best_uci or loss < 1:
        cls = "best"
    elif loss < analysis.INACCURACY:
        cls = "good"
    elif loss < analysis.MISTAKE:
        cls = "inaccuracy"
    elif loss < analysis.BLUNDER:
        cls = "mistake"
    else:
        cls = "blunder"

    # ¿se escapó un mate que sí se podía dar?
    before_mate = before.get("mate")
    own_mate = None if before_mate is None else (before_mate if mover == chess.WHITE else -before_mate)
    missed = None
    if not after_board.is_checkmate() and own_mate is not None and own_mate > 0:
        am = after.get("mate")
        am_mover = None if am is None else (am if mover == chess.WHITE else -am)
        if am_mover is None or am_mover < 0:
            missed = own_mate
            if cls in ("best", "good", "inaccuracy"):
                cls = "mistake"

    lines: list[str] = []
    if after_board.is_checkmate():
        lines.append("¡Jaque mate! Es la mejor jugada posible.")
        cls = "best"
    else:
        if captured:
            lines.append(f"Capturas {_PIECE_ES[captured.piece_type]}.")
        if gives_check:
            lines.append("Das jaque.")
        if move.promotion:
            lines.append(f"Coronas el peón: se convierte en {_PIECE_ES[move.promotion]}.")
        if board.is_castling(move):
            lines.append("Enrocas: pones el rey a salvo y activas la torre.")

        reply = after["pv"][0] if after["pv"] else None
        # material que se juega a lo largo de la línea que propone el motor (unas 4 jugadas)
        line = chess.Board(after_board.fen())
        for u in after["pv"][:4]:
            line.push_uci(u)
        swing = _material(line, mover) - _material(after_board, mover)
        mate_after = after.get("mate")
        mover_mate = None if mate_after is None else (mate_after if mover == chess.WHITE else -mate_after)
        if mover_mate is not None and mover_mate < 0 and cls != "best":
            lines.append(f"Permite mate al rival en {abs(mover_mate)}.")
        elif mover_mate is not None and mover_mate > 0:
            lines.append(f"Fuerza mate en {mover_mate}.")
        elif reply and swing <= -2 and cls in ("mistake", "blunder", "inaccuracy"):
            lines.append(f"Tras {_san_line(after_board, [reply])[0]} pierdes unos {_pts(-swing)} de material.")
        elif reply and swing >= 2 and cls == "best":
            lines.append(f"Gana unos {_pts(swing)} de material en las jugadas siguientes.")

        if missed:
            lines.append(f"Se te escapó un mate en {missed}.")
        if best_uci and uci != best_uci and cls == "best":
            lines.append(f"Muy buena jugada. El motor prefiere {_san_line(board, [best_uci])[0]}, pero la diferencia es mínima.")
        elif best_uci and uci != best_uci:
            best_san = _san_line(board, [best_uci])[0]
            bm = chess.Move.from_uci(best_uci)
            why = ""
            bb = board.copy()
            bb.push(bm)
            if bb.is_checkmate():
                why = " (daba mate)"
            elif before.get("mate") is not None and ((before["mate"] > 0) == (mover == chess.WHITE)):
                why = f" (llevaba a mate en {abs(before['mate'])})"
            elif board.piece_at(bm.to_square) or board.is_en_passant(bm):
                why = " (captura y mantiene la ventaja)"
            lines.append(f"Era mejor {best_san}{why}." if cls != "good" else f"También era buena {best_san}.")
        if cls == "best" and not lines:
            lines.append("Es de las mejores jugadas de la posición.")
        if cls == "good" and not lines:
            lines.append("Jugada razonable, aunque hay alguna ligeramente mejor.")

    return {
        "class": cls, "class_es": CLASS_ES[cls], "san_es": played_san, "loss": round(loss, 1),
        "best_uci": best_uci, "best_san_es": _san_line(board, [best_uci])[0] if best_uci else None,
        "eval_before": {k: before.get(k) for k in ("cp", "mate", "winner")},
        "eval_after": {k: after.get(k) for k in ("cp", "mate", "winner")},
        "reply_uci": after["pv"][0] if after["pv"] else None,
        "text": lines,
    }


_PIECE_ES = {chess.PAWN: "un peón", chess.KNIGHT: "un caballo", chess.BISHOP: "un alfil", chess.ROOK: "una torre",
             chess.QUEEN: "la dama", chess.KING: "el rey"}


# --------------------------------------------------------------------------- #
# Puzzles
# --------------------------------------------------------------------------- #
class Puzzles:
    def __init__(self, path: Path = DATA / "puzzles.csv") -> None:
        self.rows: list[dict] = []
        if path.exists():
            with path.open(encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    self.rows.append({"id": r["id"], "fen": r["fen"], "moves": r["moves"].split(),
                                      "rating": int(r["rating"]), "themes": r["themes"].split()})
        self.rows.sort(key=lambda r: r["rating"])
        self.by_id = {r["id"]: r for r in self.rows}

    def themes(self) -> list[dict]:
        count: dict[str, int] = {}
        for r in self.rows:
            for t in r["themes"]:
                count[t] = count.get(t, 0) + 1
        return sorted(({"key": k, "name": THEMES_ES[k], "count": n} for k, n in count.items() if k in THEMES_ES and n >= 30),
                      key=lambda x: x["name"])

    def pick(self, rating: float, theme: str | None, seen: set[str]) -> dict | None:
        for spread in (100, 200, 400, 800, 4000):
            pool = [r for r in self.rows if abs(r["rating"] - rating) <= spread and r["id"] not in seen
                    and (not theme or theme in r["themes"])]
            if len(pool) >= 5 or (spread == 4000 and pool):
                return random.choice(pool)
        return None

    def daily(self, today: str) -> dict | None:
        """Puzzle del día: el mismo para todos durante el día (suave: 900-1600, con tema reconocible)."""
        pool = [r for r in self.rows if 900 <= r["rating"] <= 1600 and any(t in THEMES_ES and t not in ("advantage", "crushing", "equality") for t in r["themes"])]
        if not pool:
            return None
        return random.Random(today).choice(pool)

    @staticmethod
    def public(r: dict) -> dict:
        return {"id": r["id"], "fen": r["fen"], "moves": r["moves"], "rating": r["rating"],
                "themes": [THEMES_ES[t] for t in r["themes"] if t in THEMES_ES and t not in ("advantage", "crushing", "equality")][:4]}


# --------------------------------------------------------------------------- #
# Progreso de estudio (por jugador registrado o «invitado»)
# --------------------------------------------------------------------------- #
class StudyStore:
    """Progreso de estudio por jugador (tabla `study_profiles` de SQLite; «guest» para los invitados)."""

    def __init__(self, root: Path) -> None:
        self.db = db_mod.open_db(root)
        self._lock = threading.Lock()
        self._data: dict = {"profiles": {}}
        with self.db.engine.connect() as c:
            for r in c.execute(select(study_profiles)).mappings():
                try:
                    self._data["profiles"][r["key"]] = json.loads(r["data"])
                except ValueError:
                    pass

    def _save(self, key: str = "") -> None:
        """Guarda el perfil modificado (solo ese)."""
        key = key or GUEST
        row = {"key": key, "data": json.dumps(self._data["profiles"][key], ensure_ascii=False)}
        stmt = insert(study_profiles).values(**row).on_conflict_do_update(index_elements=[study_profiles.c.key], set_={"data": row["data"]})
        with self.db.engine.begin() as c:
            c.execute(stmt)

    def _profile(self, key: str) -> dict:
        return self._data["profiles"].setdefault(key or GUEST, {
            "rating": START_RATING, "solved": 0, "failed": 0, "streak": 0, "best_streak": 0, "recent": [], "themes": {}, "lessons": {}})

    def get(self, key: str) -> dict:
        with self._lock:
            p = json.loads(json.dumps(self._profile(key)))
        p["recent"] = p["recent"][-30:]
        return p

    def seen(self, key: str) -> set[str]:
        with self._lock:
            return {r["id"] for r in self._profile(key)["recent"][-300:]}

    def puzzle_result(self, key: str, puzzle: dict, solved: bool) -> dict:
        with self._lock:
            p = self._profile(key)
            before = p["rating"]
            exp = 1 / (1 + 10 ** ((puzzle["rating"] - before) / 400))
            k = 40 if p["solved"] + p["failed"] < 30 else 24
            after = max(100, round(before + k * ((1.0 if solved else 0.0) - exp)))
            p["rating"] = after
            p["solved" if solved else "failed"] += 1
            p["streak"] = p["streak"] + 1 if solved else 0
            p["best_streak"] = max(p["best_streak"], p["streak"])
            for t in puzzle["themes"]:
                if t in THEMES_ES:
                    s = p["themes"].setdefault(t, {"ok": 0, "fail": 0})
                    s["ok" if solved else "fail"] += 1
            p["recent"].append({"id": puzzle["id"], "solved": solved, "rating": puzzle["rating"], "after": after,
                                "date": datetime.now().isoformat(timespec="seconds")})
            p["recent"] = p["recent"][-400:]
            self._save(key)
            return {"before": before, "after": after, "delta": after - before, "streak": p["streak"]}

    def lesson_progress(self, key: str, lesson: str, step: int, done: bool) -> dict:
        with self._lock:
            ls = self._profile(key)["lessons"]
            cur = ls.get(lesson, {"step": 0, "done": False})
            ls[lesson] = {"step": max(cur["step"], step), "done": cur["done"] or done}
            self._save(key)
            return ls[lesson]


def load_json(name: str) -> list[dict]:
    f = DATA / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def _overlay(es, en):
    """Superpone la traducción `en` sobre el original `es` (misma estructura); lo que falte queda en español."""
    if isinstance(es, dict) and isinstance(en, dict):
        return {k: _overlay(v, en[k]) if k in en else v for k, v in es.items()}
    if isinstance(es, list) and isinstance(en, list):
        if es and all(isinstance(x, dict) and "id" in x for x in es):
            by_id = {x.get("id"): x for x in en if isinstance(x, dict)}
            return [_overlay(x, by_id[x["id"]]) if x["id"] in by_id else x for x in es]
        return [_overlay(x, en[i]) if i < len(en) else x for i, x in enumerate(es)] if len(es) == len(en) else es
    if isinstance(es, str) and isinstance(en, str):
        return en
    return es


_LANG_CACHE: dict[tuple[str, str], list[dict]] = {}


def load_lang(name: str, lang: str = "es") -> list[dict]:
    """Contenido de estudio (`lessons.json`...) en el idioma pedido ('es' | 'en'); cae al español si falta algo."""
    key = (name, "en" if lang == "en" else "es")
    if key not in _LANG_CACHE:
        base = load_json(name)
        if key[1] == "en":
            en = load_json(name.replace(".json", ".en.json"))
            base = _overlay(base, en) if en else base
        _LANG_CACHE[key] = base
    return _LANG_CACHE[key]


def lang_of(request) -> str:
    """Idioma de la petición según la cabecera `x-lang` ('en' o 'es')."""
    return "en" if (request.headers.get("x-lang") or "").lower().startswith("en") else "es"


def classic_games(lang: str = "es") -> list[dict]:
    """Partidas clásicas con sus jugadas ya convertidas (uci, san, fen) a partir del PGN."""
    out = []
    for g in load_lang("classics.json", lang):
        b = chess.Board()
        moves = []
        for i, san in enumerate(g["moves"].split(), start=1):
            m = b.parse_san(san)
            s = b.san(m)
            b.push(m)
            moves.append({"ply": i, "uci": m.uci(), "san": s, "san_es": san_es(s), "fen": b.fen()})
        out.append({**g, "moves": moves, "notes": {str(k): v for k, v in g.get("notes", {}).items()}})
    return out


# --------------------------------------------------------------------------- #
# Aperturas: árbol de teoría (base de Lichess) y repertorio comentado
# --------------------------------------------------------------------------- #
class OpeningTree:
    """Árbol de jugadas con las ~3.800 líneas de la base de aperturas (por secuencia de jugadas)."""

    def __init__(self) -> None:
        import re
        from . import openings

        self.root = self._node()
        self._tr = openings.translate
        for f in sorted(openings.DIR.glob("*.tsv")):
            with f.open(encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh, delimiter="\t"):
                    b = chess.Board()
                    node = self.root
                    node["n"] += 1
                    ok = True
                    for tok in re.sub(r"\d+\.", " ", row["pgn"]).split():
                        try:
                            u = b.push_san(tok).uci()
                        except ValueError:
                            ok = False
                            break
                        node = node["c"].setdefault(u, self._node())
                        node["n"] += 1
                        self._short(node, row)
                    if ok:
                        node["line"] = (row["eco"], row["name"])

    @staticmethod
    def _node() -> dict:
        return {"c": {}, "n": 0, "line": None, "short": None}

    @staticmethod
    def _short(node: dict, row: dict) -> None:
        cur = node["short"]
        if cur is None or len(row["name"]) < len(cur[1]):
            node["short"] = (row["eco"], row["name"])

    def explore(self, ucis: list[str], lang: str = "es") -> dict:
        node, current = self.root, None
        b = chess.Board()
        for u in ucis:
            nxt = node["c"].get(u)
            if nxt is None:
                return {"known": False}
            node = nxt
            b.push_uci(u)
            if node["line"]:
                current = node["line"]
        tr = (lambda n: n) if lang == "en" else self._tr  # en inglés se muestran los nombres originales de la base
        kids = []
        for u, ch in sorted(node["c"].items(), key=lambda kv: (-kv[1]["n"], kv[0])):
            eco, name = ch["line"] or ch["short"]
            san = b.san(chess.Move.from_uci(u))
            kids.append({"uci": u, "san": san, "san_es": san_es(san), "eco": eco, "name": tr(name),
                         "lines": ch["n"], "named": ch["line"] is not None})
        return {"known": True, "fen": b.fen(), "total": node["n"], "ends": node["line"] is not None,
                "opening": {"eco": current[0], "name": tr(current[1])} if current else None, "children": kids}


def repertoire(lang: str = "es") -> list[dict]:
    """Repertorio comentado con las jugadas convertidas (uci, san, fen) y las trampas."""
    out = []
    for o in load_lang("repertoire.json", lang):
        def conv(line: str) -> list[dict]:
            b, mv = chess.Board(), []
            for i, san in enumerate(line.split(), start=1):
                m = b.parse_san(san)
                s = b.san(m)
                b.push(m)
                mv.append({"ply": i, "uci": m.uci(), "san": s, "san_es": san_es(s), "fen": b.fen()})
            return mv
        out.append({**o, "moves": conv(o["moves"]), "traps": [{**t, "moves": conv(t["moves"])} for t in o["traps"]]})
    return out
