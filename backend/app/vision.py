"""Visión: detección del tablero, enderezado y detección de cambios por casilla.

Convención del tablero canónico (después de enderezar y orientar):
  fila 0 = rango 8 (arriba), fila 7 = rango 1 (abajo)
  col 0  = columna a (izquierda), col 7 = columna h (derecha)
  -> las blancas quedan abajo, como en un diagrama normal.
Índice de casilla de la visión = fila * 8 + col  (0 = a8 ... 63 = h1).
python-chess usa otro índice (0 = a1); ver `chess_sq` / `vision_idx`.
"""
from __future__ import annotations

from dataclasses import dataclass

import chess
import cv2
import numpy as np

WARP = 800  # lado del tablero enderezado, en píxeles
SIG = 400  # lado con que se calculan las firmas (más rápido)
CELL = SIG // 8


def chess_sq(idx: int) -> int:
    """Índice de visión (0 = a8) -> casilla python-chess (0 = a1)."""
    r, c = divmod(idx, 8)
    return chess.square(c, 7 - r)


def vision_idx(sq: int) -> int:
    """Casilla python-chess -> índice de visión."""
    return (7 - chess.square_rank(sq)) * 8 + chess.square_file(sq)


# --------------------------------------------------------------------------- #
# Detección del tablero (borde rojo)
# --------------------------------------------------------------------------- #
def sample_border_color(img: np.ndarray, x: int, y: int, r: int = 5) -> list[int]:
    """Color [H, S, V] (OpenCV) del borde, a partir del punto donde se hizo clic.

    El parche suele incluir píxeles de transición con otras cosas, así que la saturación y el brillo se toman
    de los más intensos (percentil 75), que son los del borde.
    """
    h, w = img.shape[:2]
    # el clic puede caer en un píxel de transición: se busca el punto más intenso (saturación × brillo) cerca
    R = 12
    x0, y0, x1, y1 = max(0, x - R), max(0, y - R), min(w, x + R + 1), min(h, y + R + 1)
    win = cv2.GaussianBlur(cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2HSV).astype(np.float32), (5, 5), 0)
    iy, ix = np.unravel_index(np.argmax(win[..., 1] * win[..., 2]), win.shape[:2])
    x, y = x0 + int(ix), y0 + int(iy)
    patch = img[max(0, y - r):min(h, y + r + 1), max(0, x - r):min(w, x + r + 1)]
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(np.float32)
    strong = hsv[hsv[:, 1] >= np.percentile(hsv[:, 1], 50)]  # el tono se promedia entre los más saturados
    ang = strong[:, 0] * (2 * np.pi / 180)  # el tono es circular (el rojo está en ambos extremos)
    hue = (np.arctan2(np.sin(ang).mean(), np.cos(ang).mean()) % (2 * np.pi)) * 180 / (2 * np.pi)
    return [int(round(hue)) % 180, int(np.percentile(hsv[:, 1], 75)), int(np.percentile(hsv[:, 2], 75))]


def border_mask(img: np.ndarray, color: list[int] | None = None) -> np.ndarray:
    """Máscara de los píxeles del borde: rojo por defecto o el color [H, S, V] aprendido con un clic."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    if color is None:
        m = cv2.inRange(hsv, (0, 90, 90), (14, 255, 255)) | cv2.inRange(hsv, (168, 90, 90), (180, 255, 255))
    else:
        h0, s0, v0 = (int(c) for c in color)
        smin, vmin = int(np.clip(0.8 * s0, 60, 90)), int(np.clip(0.5 * v0, 60, 90))  # tope = umbrales del rojo
        lo, hi = h0 - 12, h0 + 12  # tono ± 12 (circular)
        if lo < 0:
            m = cv2.inRange(hsv, (0, smin, vmin), (hi, 255, 255)) | cv2.inRange(hsv, (180 + lo, smin, vmin), (180, 255, 255))
        elif hi > 179:
            m = cv2.inRange(hsv, (lo, smin, vmin), (180, 255, 255)) | cv2.inRange(hsv, (0, smin, vmin), (hi - 180, 255, 255))
        else:
            m = cv2.inRange(hsv, (lo, smin, vmin), (hi, 255, 255))
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))


def _red_mask(img: np.ndarray) -> np.ndarray:
    return border_mask(img)


def _order_quad(q: np.ndarray) -> np.ndarray:
    s = q.sum(1)
    d = np.diff(q, axis=1).ravel()
    return np.array([q[s.argmin()], q[d.argmin()], q[s.argmax()], q[d.argmax()]], np.float32)


def _intersect(l1, l2) -> np.ndarray | None:
    """Intersección de dos rectas dadas como (vx, vy, x0, y0)."""
    a = np.array([[l1[0], -l2[0]], [l1[1], -l2[1]]], np.float64)
    if abs(np.linalg.det(a)) < 1e-6:
        return None
    t = np.linalg.solve(a, np.array([l2[2] - l1[2], l2[3] - l1[3]], np.float64))
    return np.array([l1[2] + t[0] * l1[0], l1[3] + t[0] * l1[1]], np.float32)


def find_board_quad(img: np.ndarray, color: list[int] | None = None) -> np.ndarray | None:
    """Devuelve las 4 esquinas (tl, tr, br, bl) del borde del tablero o None.

    Se apoya en el borde (rojo, o el color indicado en `color`). Pasos: (1) píxeles rojos del grupo más grande (descarta restos
    lejanos como la mano), (2) rectángulo mínimo como estimación inicial, (3) una recta robusta
    por cada lado con los píxeles más cercanos a ese lado, (4) esquinas = intersecciones.
    Es estable aunque piezas tapen parte del borde (p. ej. el lado izquierdo).
    """
    m = border_mask(img, color)
    # descarta manchas pequeñas (madera, reflejos): el borde del tablero son tramos largos y finos
    n0, lab0, st0, _ = cv2.connectedComponentsWithStats(m)
    big_ids = [i for i in range(1, n0) if st0[i, cv2.CC_STAT_AREA] >= 70]
    m = (np.isin(lab0, big_ids) * 255).astype(np.uint8)
    if cv2.countNonZero(m) < 2000:
        return None
    k = max(51, int(min(img.shape[:2]) * 0.14) | 1)
    big = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, lab, _, _ = cv2.connectedComponentsWithStats(big)
    if n < 2:
        return None
    best = max(range(1, n), key=lambda i: int(((lab == i) & (m > 0)).sum()))
    pts = cv2.findNonZero(((lab == best) & (m > 0)).astype(np.uint8))
    if pts is None or len(pts) < 2000:
        return None
    pts = pts.reshape(-1, 2).astype(np.float32)

    box = _order_quad(cv2.boxPoints(cv2.minAreaRect(pts)).astype(np.float32))
    sides = [np.linalg.norm(box[i] - box[(i + 1) % 4]) for i in range(4)]
    if min(sides) / max(sides) < 0.6 or cv2.contourArea(box) < 0.15 * img.shape[0] * img.shape[1]:
        return None
    mean_side = float(np.mean(sides))

    # distancia de cada píxel a cada lado del rectángulo inicial
    d = np.empty((len(pts), 4), np.float32)
    for i in range(4):
        a, b = box[i], box[(i + 1) % 4]
        e = (b - a) / max(np.linalg.norm(b - a), 1e-6)
        nrm = np.array([-e[1], e[0]], np.float32)
        d[:, i] = np.abs((pts - a) @ nrm)
    owner = d.argmin(1)

    # una recta robusta por lado con los píxeles más cercanos a ese lado
    fitted: list[np.ndarray] = []
    for i in range(4):
        sel = pts[(owner == i) & (d[:, i] < 0.12 * mean_side)]
        if len(sel) < 60:
            return None
        fitted.append(cv2.fitLine(sel, cv2.DIST_HUBER, 0, 0.01, 0.01).ravel())
    corners = []
    for i in range(4):
        c = _intersect(fitted[(i - 1) % 4], fitted[i])  # lado anterior ∩ lado actual = esquina i
        if c is None or np.linalg.norm(c - box[i]) > 0.15 * mean_side:
            return None
        corners.append(c)
    return _order_quad(np.array(corners, np.float32))


# --------------------------------------------------------------------------- #
# Afinado de la calibración con la propia cuadrícula del tablero
# --------------------------------------------------------------------------- #
def _comb_fit(profile: np.ndarray, n: int) -> tuple[float, float]:
    """Mejor (offset, paso) de un peine de 7 líneas internas sobre un perfil de gradiente."""
    step0 = n / 8
    best = (-1.0, 0.0, step0)
    xs = np.arange(len(profile))
    for s in np.arange(step0 * 0.94, step0 * 1.06 + 1e-6, step0 * 0.005):
        for o in np.arange(-0.06 * n, 0.06 * n, max(0.5, n / 800)):
            pts = o + np.arange(1, 8) * s
            if pts[0] < 0 or pts[-1] >= len(profile) - 1:
                continue
            sc = float(np.interp(pts, xs, profile).sum())
            if sc > best[0]:
                best = (sc, float(o), float(s))
    return best[1], best[2]


def fit_grid(img: np.ndarray) -> tuple[float, float, float, float]:
    """Posición (ox, paso_x, oy, paso_y) de las líneas entre casillas en un tablero enderezado cuadrado.

    Usa los bordes negro/blanco de las casillas; las piezas casi no influyen porque se mira la parte
    central del tablero. Ideal: offset 0 y paso n/8.
    """
    n = img.shape[0]
    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32), (5, 5), 0)
    gx = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))
    a, b = int(0.25 * n), int(0.75 * n)
    k = np.ones(3) / 3
    px = np.convolve(gx[a:b, :].sum(0), k, "same")
    py = np.convolve(gy[:, a:b].sum(1), k, "same")
    ox, sx = _comb_fit(px, n)
    oy, sy = _comb_fit(py, n)
    return ox, sx, oy, sy


def refine_quad(warp: np.ndarray, quad: np.ndarray) -> np.ndarray:
    """Corrige el cuadrilátero para que el área de juego ocupe exactamente todo el tablero enderezado."""
    ox, sx, oy, sy = fit_grid(warp)
    n = warp.shape[0]
    pts = np.array([[[ox, oy], [ox + 8 * sx, oy], [ox + 8 * sx, oy + 8 * sy], [ox, oy + 8 * sy]]], np.float32)
    dst = np.array([[0, 0], [n, 0], [n, n], [0, n]], np.float32)
    H = cv2.getPerspectiveTransform(quad.astype(np.float32), dst)
    new = cv2.perspectiveTransform(pts, np.linalg.inv(H))[0].astype(np.float32)
    if quad_shift(quad, new) > 0.12 * float(np.mean([np.linalg.norm(quad[i] - quad[(i + 1) % 4]) for i in range(4)])):
        return quad  # corrección sospechosamente grande: se descarta
    return new


def realign(img: np.ndarray) -> np.ndarray:
    """Reencuadra un tablero enderezado (p. ej. una captura antigua) para que la cuadrícula quede centrada."""
    n = img.shape[0]
    ox, sx, oy, sy = fit_grid(img)
    fx, fy = n / (8 * sx), n / (8 * sy)
    M = np.array([[fx, 0, -ox * fx], [0, fy, -oy * fy]], np.float32)
    return cv2.warpAffine(img, M, (n, n), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def calibrate(frames: list[np.ndarray], quads: list[np.ndarray]) -> np.ndarray:
    """Cuadrilátero final a partir de varios fotogramas: mediana de los bordes + afinado con la cuadrícula."""
    quad = np.median(np.stack(quads), axis=0).astype(np.float32)
    mean = np.mean([warp_board(f, quad).astype(np.float32) for f in frames], axis=0).astype(np.uint8)
    return refine_quad(mean, quad)


def warp_board(img: np.ndarray, quad: np.ndarray) -> np.ndarray:
    dst = np.array([[0, 0], [WARP, 0], [WARP, WARP], [0, WARP]], np.float32)
    H = cv2.getPerspectiveTransform(quad, dst)
    return cv2.warpPerspective(img, H, (WARP, WARP))


def quad_shift(a: np.ndarray, b: np.ndarray) -> float:
    """Desplazamiento máximo (px) entre dos cuadriláteros."""
    return float(np.linalg.norm(a - b, axis=1).max())


# --------------------------------------------------------------------------- #
# Orientación
# --------------------------------------------------------------------------- #
def orient_board(warp: np.ndarray) -> tuple[int, dict]:
    """Calcula cuántas rotaciones de 90° horarias dejan las blancas abajo.

    Se asume la posición inicial: el borde con piezas blancas es el más claro.
    Devuelve (rotaciones, info). info["corner_ok"] indica si a3 resulta oscura (tablero bien puesto).
    """
    gray = cv2.cvtColor(warp, cv2.COLOR_BGR2GRAY).astype(np.float32)
    scores = []
    cur = gray
    for _ in range(4):
        bottom = cur[int(WARP * 0.75):, :].mean()
        top = cur[: int(WARP * 0.25), :].mean()
        scores.append(float(bottom - top))
        cur = np.rot90(cur, -1)  # 90° horario
    k = int(np.argmax(scores))
    oriented = rotate(warp, k)
    cs = WARP // 8
    m = int(cs * 0.25)

    def lum(r: int, c: int) -> float:
        cell = oriented[r * cs:(r + 1) * cs, c * cs:(c + 1) * cs]
        return float(cv2.cvtColor(cell[m:-m, m:-m], cv2.COLOR_BGR2GRAY).mean())

    a3, b3 = lum(5, 0), lum(5, 1)
    contrast = max(scores) - sorted(scores)[-2]
    return k, {"scores": scores, "a3": a3, "b3": b3, "corner_ok": a3 < b3, "contrast": contrast}


def rotate(img: np.ndarray, k: int) -> np.ndarray:
    for _ in range(k % 4):
        img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    return img


# --------------------------------------------------------------------------- #
# Firmas y cambios por casilla
# --------------------------------------------------------------------------- #
@dataclass
class Signature:
    gray: np.ndarray  # (SIG, SIG) float32, desenfocado
    grad: np.ndarray  # (SIG, SIG) float32, magnitud del gradiente
    small: np.ndarray  # imagen BGR reducida (para snapshots)


def make_signature(oriented_warp: np.ndarray) -> Signature:
    small = cv2.resize(oriented_warp, (SIG, SIG), interpolation=cv2.INTER_AREA)
    g = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    grad = cv2.GaussianBlur(cv2.magnitude(gx, gy), (7, 7), 0)
    return Signature(g, grad, small)


def _cell_mean(img: np.ndarray, crop: float) -> np.ndarray:
    """Media por casilla del recorte central -> vector (64,) en índice de visión."""
    m = int(CELL * (1 - crop) / 2)
    out = np.empty(64, np.float32)
    for r in range(8):
        for c in range(8):
            out[r * 8 + c] = img[r * CELL + m:(r + 1) * CELL - m, c * CELL + m:(c + 1) * CELL - m].mean()
    return out


def motion(a: Signature, b: Signature) -> float:
    """Movimiento global entre dos firmas (para saber si la escena está quieta)."""
    return float(np.abs(a.gray - b.gray).mean())


def change_scores(ref: Signature, cur: Signature, crop: float = 0.62) -> np.ndarray:
    """Puntaje de cambio por casilla (64,). Compensa cambios globales de exposición."""
    med_ref = float(np.median(ref.gray))
    med_cur = float(np.median(cur.gray))
    gain = med_ref / max(med_cur, 1.0)
    d_gray = np.abs(ref.gray - cur.gray * gain)
    d_grad = np.abs(ref.grad - cur.grad * gain)
    return _cell_mean(d_gray, crop) + 1.5 * _cell_mean(d_grad, crop)


# --------------------------------------------------------------------------- #
# Mano / oclusión
# --------------------------------------------------------------------------- #
def hand_fraction(oriented_warp: np.ndarray) -> float:
    """Fracción del interior del tablero que parece piel (mano sobre el tablero)."""
    small = cv2.resize(oriented_warp, (SIG, SIG), interpolation=cv2.INTER_AREA)
    m = int(SIG * 0.05)
    inner = small[m:-m, m:-m]
    hsv = cv2.cvtColor(inner, cv2.COLOR_BGR2HSV)
    skin = cv2.inRange(hsv, (0, 45, 90), (22, 190, 255))
    skin = cv2.morphologyEx(skin, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    return float(cv2.countNonZero(skin)) / skin.size


def annotate(oriented_warp: np.ndarray, changed: np.ndarray | None = None) -> np.ndarray:
    """Imagen de depuración: cuadrícula y casillas que difieren de la partida resaltadas en rojo."""
    img = cv2.resize(oriented_warp, (SIG, SIG), interpolation=cv2.INTER_AREA).copy()
    for i in range(1, 8):
        cv2.line(img, (i * CELL, 0), (i * CELL, SIG), (255, 255, 0), 1)
        cv2.line(img, (0, i * CELL), (SIG, i * CELL), (255, 255, 0), 1)
    if changed is not None:
        for i in np.where(changed)[0]:
            r, c = divmod(int(i), 8)
            cv2.rectangle(img, (c * CELL + 2, r * CELL + 2), ((c + 1) * CELL - 2, (r + 1) * CELL - 2), (0, 0, 255), 2)
    return img
