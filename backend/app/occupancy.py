"""Clasificador de ocupación por casilla: vacía / pieza blanca / pieza negra.

Se entrena al iniciar cada partida con las capturas guardadas de partidas anteriores (cada captura
tiene su posición exacta en el game.json, así que las etiquetas salen gratis) más la posición inicial
de hoy, que se conoce con certeza y adapta el modelo a la luz y alineación de esa sesión.
A diferencia de comparar píxeles, es insensible a que una pieza esté un poco movida o torcida
dentro de su casilla: sigue estando "ocupada".

Clases: 0 = vacía, 1 = blanca, 2 = negra. Índice de casilla = índice de visión (0 = a8 ... 63 = h1).
"""
from __future__ import annotations

import glob
import json
import os
from pathlib import Path

import chess
import cv2
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from . import vision as v

EMPTY, WHITE, BLACK = 0, 1, 2
SIG = v.SIG
CELL = v.CELL
CROP = 0.74  # fracción central de la casilla que se analiza
EDGE_SHIFT = 7  # px que se mete hacia dentro el recorte de las casillas del borde


def labels_from_board(board: chess.Board) -> list[int]:
    out = []
    for i in range(64):
        p = board.piece_at(v.chess_sq(i))
        out.append(EMPTY if p is None else (WHITE if p.color == chess.WHITE else BLACK))
    return out


INITIAL_LABELS = labels_from_board(chess.Board())


def cell_features(img: np.ndarray, i: int, dx: int = 0, dy: int = 0, gain: float = 1.0) -> np.ndarray:
    """Características de la casilla i (img = tablero orientado SIG×SIG en BGR)."""
    r, c = divmod(i, 8)
    m = int(CELL * (1 - CROP) / 2)
    s = CELL - 2 * m
    # En las casillas del borde el recorte se desplaza hacia dentro para dejar fuera el marco del tablero
    # (línea blanca y borde rojo): si no, el modelo aprende «marco de la esquina = pieza» y una esquina
    # vacía (p. ej. h8 tras enrocar) se ve como ocupada.
    y0 = r * CELL + m + dy
    x0 = c * CELL + m + dx
    if c == 0: x0 = max(x0, c * CELL + m + EDGE_SHIFT)
    if c == 7: x0 = min(x0, c * CELL + m - EDGE_SHIFT)
    if r == 0: y0 = max(y0, r * CELL + m + EDGE_SHIFT)
    if r == 7: y0 = min(y0, r * CELL + m - EDGE_SHIFT)
    y0 = max(0, min(y0, SIG - s))
    x0 = max(0, min(x0, SIG - s))
    patch = img[y0:y0 + s, x0:x0 + s]
    if gain != 1.0:
        patch = np.clip(patch.astype(np.float32) * gain, 0, 255).astype(np.uint8)
    g = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).astype(np.float32)
    gs = cv2.resize(g, (8, 8), interpolation=cv2.INTER_AREA).astype(np.float32).ravel() / 255
    gf = g.astype(np.float32)
    stats = [
        gf.mean() / 255, gf.std() / 255, np.percentile(gf, 10) / 255, np.percentile(gf, 90) / 255,
        (gf < 60).mean(), (gf > 170).mean(),
        hsv[..., 1].mean() / 255, hsv[..., 2].std() / 255, hsv[..., 0].mean() / 180,
        cv2.Canny(g, 40, 120).mean() / 255,
    ]
    light = float(((r + c) % 2) == 0)
    return np.concatenate([gs, stats, [light]]).astype(np.float32)


def board_features(img: np.ndarray) -> np.ndarray:
    if img.shape[0] != SIG or img.shape[1] != SIG:
        img = cv2.resize(img, (SIG, SIG), interpolation=cv2.INTER_AREA)
    return np.stack([cell_features(img, i) for i in range(64)])


class OccupancyModel:
    def __init__(self, clf: HistGradientBoostingClassifier):
        self.clf = clf

    def predict_proba(self, img: np.ndarray) -> np.ndarray:
        """Probabilidades (64, 3) de [vacía, blanca, negra] para cada casilla."""
        raw = self.clf.predict_proba(board_features(img))
        out = np.full((raw.shape[0], 3), 1e-6, np.float32)
        for j, cls in enumerate(self.clf.classes_):
            out[:, int(cls)] = raw[:, j]
        return out / out.sum(1, keepdims=True)


def fit(samples: list[tuple[np.ndarray, list[int]]], n_aug: int = 3, seed: int = 0,
        session: tuple[np.ndarray, list[int]] | None = None, session_aug: int = 15) -> OccupancyModel:
    """Entrena con (imagen_tablero_orientado, etiquetas[64]); aumenta con desplazamientos y brillo.

    `session` es la posición inicial de la partida actual: se conoce con certeza y refleja la luz y
    la alineación de hoy, así que entra con más aumentos (más peso) para adaptar el modelo.
    """
    rng = np.random.default_rng(seed)
    X, y = [], []
    work = [(img, labels, n_aug) for img, labels in samples]
    if session is not None:
        work.append((session[0], session[1], session_aug))
    for img, labels, naug in work:
        img = cv2.resize(img, (SIG, SIG), interpolation=cv2.INTER_AREA) if img.shape[0] != SIG else img
        for i in range(64):
            X.append(cell_features(img, i))
            y.append(labels[i])
            for _ in range(naug):
                X.append(cell_features(img, i, int(rng.integers(-5, 6)), int(rng.integers(-5, 6)), float(rng.uniform(0.9, 1.1))))
                y.append(labels[i])
    clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1, random_state=seed)
    clf.fit(np.array(X), np.array(y))
    return OccupancyModel(clf)


def samples_from_games(root: Path, load=None) -> list[tuple[np.ndarray, list[int]]]:
    """Muestras (captura, ocupación) de las partidas guardadas. `load(id)` devuelve el registro de una partida
    (SQLite); sin él, se leen los game.json de cada carpeta (formato antiguo)."""
    out = []
    for gdir in sorted(glob.glob(str(root / "*"))):
        if load is not None:
            if not os.path.isdir(gdir) or not glob.glob(os.path.join(gdir, "snap_*.jpg")):
                continue
            try:
                g = load(os.path.basename(gdir))
            except ValueError:
                continue
            if not g:
                continue
        else:
            f = os.path.join(gdir, "game.json")
            if not os.path.exists(f):
                continue
            try:
                g = json.load(open(f, encoding="utf-8"))
            except (OSError, ValueError):
                continue
        for snap in sorted(glob.glob(os.path.join(gdir, "snap_*.jpg"))):
            try:
                k = int(os.path.basename(snap)[5:-4])
            except ValueError:
                continue
            if k > len(g.get("moves", [])):
                continue
            fen = chess.STARTING_FEN if k == 0 else g["moves"][k - 1]["fen"]
            img = cv2.imread(snap)
            if img is None:
                continue
            img = v.realign(cv2.resize(img, (SIG, SIG), interpolation=cv2.INTER_AREA))
            out.append((img, labels_from_board(chess.Board(fen))))
    return out
