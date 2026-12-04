"""Utilidades para generar fotogramas sintéticos a partir de una captura real del tablero inicial."""
import cv2, numpy as np, chess
from app import vision as v

CS = v.WARP // 8


def load_initial(path="samples/inicio2.jpg"):
    img = cv2.imread(path)
    quad = v.find_board_quad(img)
    w = v.warp_board(img, quad)
    k, _ = v.orient_board(w)
    return v.rotate(w, k)


def cell_slice(sq: int):
    idx = v.vision_idx(chess.parse_square(sq) if isinstance(sq, str) else sq)
    r, c = divmod(idx, 8)
    return slice(r * CS, (r + 1) * CS), slice(c * CS, (c + 1) * CS)


def swap(img, a, b):
    out = img.copy()
    ra, ca = cell_slice(a); rb, cb = cell_slice(b)
    out[ra, ca], out[rb, cb] = img[rb, cb].copy(), img[ra, ca].copy()
    return out


def paste(img, src_img, sq):
    out = img.copy(); r, c = cell_slice(sq); out[r, c] = src_img[r, c]; return out


def noisy(img, rng, sigma=2.0, gain=0.01):
    f = img.astype(np.float32) * (1 + rng.uniform(-gain, gain)) + rng.normal(0, sigma, img.shape)
    return np.clip(f, 0, 255).astype(np.uint8)


def hand_burst(img, rng):
    out = img.copy()
    for _ in range(3):
        x, y = rng.integers(0, 600, 2); out[y:y + 200, x:x + 200] = rng.integers(0, 255, 3)
    return out


def nudge(img, sq, dx, dy=0):
    """Desplaza el contenido de una casilla unos píxeles (pieza rozada / torcida)."""
    out = img.copy()
    r, c = cell_slice(sq)
    out[r, c] = np.roll(np.roll(img[r, c], dy, 0), dx, 1)
    return out
