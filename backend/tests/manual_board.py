"""Modo manual: tablero sin borde rojo + esquinas marcadas con error. Necesita samples/inicio2.jpg (no se incluye)."""
import sys
sys.path.insert(0, ".")
import cv2, numpy as np
from app import vision as v

img = cv2.imread("samples/inicio2.jpg")
q_true = v.find_board_quad(img)
ref = v.calibrate([img] * 3, [q_true] * 3)

# se pinta encima el borde rojo para simular un tablero sin él
mask = cv2.dilate(v._red_mask(img), np.ones((9, 9), np.uint8))
img2 = cv2.inpaint(img, mask, 5, cv2.INPAINT_TELEA)
print("detección automática sin borde rojo:", "ninguna" if v.find_board_quad(img2) is None else "¡encontró algo!")

rng = np.random.default_rng(1)
ok = True
for noise in (4, 8, 12):
    worst = 0.0
    for _ in range(8):
        manual = (q_true + rng.uniform(-noise, noise, q_true.shape)).astype(np.float32)
        manual = v._order_quad(manual)
        got = v.calibrate([img2] * 3, [manual] * 3)
        worst = max(worst, v.quad_shift(ref, got))
    verdict = "OK" if worst < 4 else "MAL"
    ok &= worst < 4
    print(f"clics con error de ±{noise:>2} px -> desvío máximo frente a la referencia: {worst:.1f} px  [{verdict}]")
print("RESULTADO:", "TODO OK" if ok else "HAY FALLOS")
