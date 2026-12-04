"""Análisis de partidas con Stockfish (a través de python-chess).

Para cada posición de la partida se pide al motor una evaluación y su mejor jugada. Comparando la
evaluación antes y después de cada jugada se clasifica (mejor, buena, imprecisión, error, error grave)
con los mismos umbrales que usa Lichess, medidos en probabilidad de ganar.
"""
from __future__ import annotations

import math
import os
import shutil
from typing import Callable

import chess
import chess.engine

from .tracker import san_es

DEPTH = 14
TIME_LIMIT = 0.5  # segundos máximos por posición
MATE_CP = 10000

# Umbrales de caída de probabilidad de ganar (en puntos porcentuales), como en Lichess
INACCURACY, MISTAKE, BLUNDER = 5.0, 10.0, 15.0


def engine_path() -> str | None:
    p = os.environ.get("STOCKFISH_PATH") or shutil.which("stockfish")
    return p if p and os.access(p, os.X_OK) else None


def engine_name() -> str | None:
    p = engine_path()
    if not p:
        return None
    try:
        with chess.engine.SimpleEngine.popen_uci(p) as eng:
            return eng.id.get("name")
    except Exception:  # noqa: BLE001
        return None


def _open(path: str) -> chess.engine.SimpleEngine:
    eng = chess.engine.SimpleEngine.popen_uci(path)
    eng.configure({"Threads": 1, "Hash": 64})  # poco impacto en la lectura de la cámara
    return eng


def win_pct(cp: float) -> float:
    """Probabilidad de ganar (0-100) para quien tiene `cp` centipeones de ventaja."""
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def move_accuracy(loss: float) -> float:
    return max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * loss) - 3.1669))


def _eval_dict(score: chess.engine.PovScore) -> dict:
    w = score.white()
    mate = w.mate()
    if mate is not None:
        return {"cp": None, "mate": mate}
    return {"cp": w.score(), "mate": None}


def _cp(ev: dict) -> int:
    if ev["mate"] is not None:
        return MATE_CP if ev["mate"] > 0 else -MATE_CP
    return int(ev["cp"])


def terminal_eval(board: chess.Board) -> dict | None:
    """Evaluación de una posición ya terminada (el motor no la analiza)."""
    if board.is_checkmate():
        # con jaque mate, gana quien acaba de mover
        return {"cp": None, "mate": 0, "winner": "white" if board.turn == chess.BLACK else "black"}
    if board.is_game_over(claim_draw=False):
        return {"cp": 0, "mate": None}
    return None


def evaluate_fen(fen: str, path: str | None = None) -> dict | None:
    """Evaluación puntual (para la barra en vivo): {cp, mate, best_san, best_uci}."""
    path = path or engine_path()
    if not path:
        return None
    board = chess.Board(fen)
    t = terminal_eval(board)
    if t:
        return {**t, "best_san": None, "best_uci": None}
    with _open(path) as eng:
        info = eng.analyse(board, chess.engine.Limit(depth=DEPTH, time=TIME_LIMIT))
    pv = info.get("pv") or []
    best = board.san(pv[0]) if pv else None
    return {**_eval_dict(info["score"]),
            "best_uci": pv[0].uci() if pv else None,
            "best_san": best, "best_san_es": san_es(best) if best else None}


def analyze_game(moves: list[dict], progress: Callable[[int, int], None] | None = None) -> dict:
    """Analiza una partida completa. `moves` = lista de jugadas del game.json (con 'uci' y 'color')."""
    path = engine_path()
    if not path:
        raise RuntimeError("Stockfish no está instalado.")
    n = len(moves)
    boards = [chess.Board()]
    for m in moves:
        b = boards[-1].copy()
        b.push_uci(m["uci"])
        boards.append(b)

    evals: list[dict] = []
    bests: list[str | None] = []
    with _open(path) as eng:
        name = eng.id.get("name", "Stockfish")
        for k, b in enumerate(boards):
            t = terminal_eval(b)
            if t:
                evals.append(t)
                bests.append(None)
            else:
                info = eng.analyse(b, chess.engine.Limit(depth=DEPTH, time=TIME_LIMIT))
                evals.append(_eval_dict(info["score"]))
                pv = info.get("pv") or []
                bests.append(pv[0].uci() if pv else None)
            if progress:
                progress(k + 1, n + 1)

    def cp_for(k: int) -> int:
        ev = evals[k]
        if ev.get("winner"):
            return MATE_CP if ev["winner"] == "white" else -MATE_CP
        return _cp(ev)

    out_moves = []
    acc: dict[str, list[float]] = {"white": [], "black": []}
    counts = {c: {"inaccuracy": 0, "mistake": 0, "blunder": 0} for c in ("white", "black")}
    for k, m in enumerate(moves, start=1):
        color = m["color"]
        sign = 1 if color == "white" else -1
        before = win_pct(sign * cp_for(k - 1))
        after = win_pct(sign * cp_for(k))
        best_uci = bests[k - 1]
        is_best = best_uci == m["uci"]
        loss = 0.0 if is_best else max(0.0, before - after)
        if is_best:
            klass = "best"
        elif loss >= BLUNDER:
            klass = "blunder"
        elif loss >= MISTAKE:
            klass = "mistake"
        elif loss >= INACCURACY:
            klass = "inaccuracy"
        else:
            klass = "good"
        if klass in counts[color]:
            counts[color][klass] += 1
        a = move_accuracy(loss)
        acc[color].append(a)
        best_san = boards[k - 1].san(chess.Move.from_uci(best_uci)) if best_uci else None
        out_moves.append({
            "ply": k, "class": klass, "loss": round(loss, 1), "accuracy": round(a, 1),
            "best_uci": best_uci,
            "best_san": best_san, "best_san_es": san_es(best_san) if best_san else None,
        })

    return {
        "engine": name,
        "depth": DEPTH,
        "evals": evals,
        "moves": out_moves,
        "accuracy": {c: (round(sum(v) / len(v), 1) if v else None) for c, v in acc.items()},
        "counts": counts,
    }
