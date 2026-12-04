"""Corrección de la distorsión de la lente (gran angular).

Un solo coeficiente radial k1: se busca el valor que deja más rectos los cuatro lados del borde rojo
del tablero. Si con k1 = 0 los lados ya son rectos (o la mejora es pequeña), se considera que no hay
curvatura apreciable y no se corrige nada.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import cv2
import numpy as np

from . import vision as v

K_RANGE = (-0.6, 0.3)
MIN_GAIN = 0.15  # mejora relativa mínima del error de rectitud para dar la curvatura por real


def camera_matrix(w: int, h: int) -> np.ndarray:
    f = float(w)  # focal aproximada; k1 se ajusta en esa escala
    return np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]], np.float64)


class Undistorter:
    """Aplica la corrección con mapas precalculados (rápido en 1080p)."""

    def __init__(self, k1: float):
        self.k1 = k1
        self._size: tuple[int, int] | None = None
        self._maps: tuple[np.ndarray, np.ndarray] | None = None
        self._lock = threading.Lock()

    def apply(self, frame: np.ndarray) -> np.ndarray:
        if self.k1 == 0:
            return frame
        h, w = frame.shape[:2]
        with self._lock:
            if self._size != (w, h):
                K = camera_matrix(w, h)
                self._maps = cv2.initUndistortRectifyMap(K, np.array([self.k1, 0, 0, 0], np.float64), None, K, (w, h), cv2.CV_16SC2)
                self._size = (w, h)
            m1, m2 = self._maps  # type: ignore[misc]
        return cv2.remap(frame, m1, m2, cv2.INTER_LINEAR)


def _border_points(frame: np.ndarray) -> list[np.ndarray] | None:
    """Píxeles rojos del borde, agrupados por lado del tablero (4 arreglos Nx2)."""
    quad = v.find_board_quad(frame)
    if quad is None:
        return None
    quad = np.asarray(quad, np.float32)
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    m = (((hsv[..., 0] < 8) | (hsv[..., 0] > 172)) & (hsv[..., 1] > 120) & (hsv[..., 2] > 80)).astype(np.uint8)
    ys, xs = np.nonzero(m)
    pts = np.stack([xs, ys], 1).astype(np.float32)
    sides = []
    for i in range(4):
        a, b = quad[i], quad[(i + 1) % 4]
        d = b - a
        L = float(np.linalg.norm(d))
        n = np.array([-d[1], d[0]], np.float32) / L
        t = ((pts - a) @ d) / L ** 2
        dist = (pts - a) @ n
        sel = (t > 0.04) & (t < 0.96) & (np.abs(dist) < 0.05 * L)
        sides.append(pts[sel][:: max(1, int(sel.sum() // 4000))])
    return sides if all(len(s) >= 300 for s in sides) else None


def straightness(sides: list[np.ndarray], k1: float, size: tuple[int, int]) -> float:
    """Error medio (px) de los lados respecto a su mejor recta tras corregir con k1."""
    w, h = size
    K = camera_matrix(w, h)
    dist = np.array([k1, 0, 0, 0], np.float64)
    errs = []
    for s in sides:
        u = cv2.undistortPoints(s.reshape(-1, 1, 2).astype(np.float64), K, dist, P=K).reshape(-1, 2).astype(np.float32)
        vx, vy, x0, y0 = cv2.fitLine(u, cv2.DIST_L2, 0, 0.01, 0.01).ravel()
        # línea central: se promedia el desvío por tramos para que el grosor del borde no cuente como curvatura
        t = (u[:, 0] - x0) * vx + (u[:, 1] - y0) * vy
        r = (u[:, 0] - x0) * vy - (u[:, 1] - y0) * vx
        bins = np.clip(((t - t.min()) / max(float(np.ptp(t)), 1e-6) * 24).astype(int), 0, 23)
        cnt = np.bincount(bins, minlength=24)
        mean = np.bincount(bins, weights=r, minlength=24) / np.maximum(cnt, 1)
        ok = cnt >= 8
        errs.append(float(np.sqrt((mean[ok] ** 2).mean())) if ok.sum() >= 8 else 0.0)
    return float(np.mean(errs))


def estimate(frames: list[np.ndarray]) -> dict:
    """Mide la curvatura con varios fotogramas crudos. Devuelve k1, errores y si hay curvatura apreciable."""
    data = [(sd, f.shape[1], f.shape[0]) for f in frames for sd in [_border_points(f)] if sd is not None]
    if len(data) < 3:
        raise ValueError("No detecto bien el borde rojo del tablero. Debe verse completo y con buena luz.")

    def cost(k: float) -> float:
        return float(np.mean([straightness(sd, k, (w, h)) for sd, w, h in data[:6]]))

    ks = np.linspace(*K_RANGE, 31)
    cs = [cost(k) for k in ks]
    j = int(np.argmin(cs))
    lo, hi = ks[max(0, j - 1)], ks[min(len(ks) - 1, j + 1)]
    for _ in range(14):  # refinamiento por sección áurea
        m1, m2 = lo + (hi - lo) * 0.382, lo + (hi - lo) * 0.618
        if cost(m1) < cost(m2):
            hi = m2
        else:
            lo = m1
    k = float((lo + hi) / 2)
    before, after = cost(0.0), cost(k)
    gain = (before - after) / before if before > 0 else 0.0
    curved = gain >= MIN_GAIN and abs(k) >= 0.02
    return {"k1": round(k, 4) if curved else 0.0, "estimated_k1": round(k, 4), "error_before": round(before, 2),
            "error_after": round(after, 2), "gain": round(gain, 3), "curved": bool(curved), "frames": len(data)}


# --------------------------------------------------------------------------- #
# Persistencia: un archivo junto a las partidas (no se sube a git)
# --------------------------------------------------------------------------- #
def load_k1(path: Path, index: int) -> float:
    try:
        return float(json.loads(path.read_text(encoding="utf-8")).get(str(index), {}).get("k1", 0.0))
    except (OSError, ValueError):
        return 0.0


def save_k1(path: Path, index: int, k1: float) -> None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data[str(index)] = {"k1": k1}
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
