"""Reloj de ajedrez: tiempo base + incremento por jugada (Fischer).

Corre solo para el bando que tiene el turno. Cada vez que se detecta una jugada, el tiempo del que movió
se descuenta hasta el instante en que la mano soltó la pieza (no hasta que la cámara confirma la jugada),
así la espera de detección no le cuesta tiempo a nadie.
"""
from __future__ import annotations

import time

WHITE, BLACK = "white", "black"


def other(color: str) -> str:
    return BLACK if color == WHITE else WHITE


class ChessClock:
    def __init__(self, base_s: float, inc_s: float = 0.0, now: float | None = None):
        self.base_s, self.inc_s = float(base_s), float(inc_s)
        self.left = {WHITE: self.base_s, BLACK: self.base_s}  # segundos al instante `_t`
        self.turn = WHITE
        self.running = True
        self._t = time.monotonic() if now is None else now
        self.flagged: str | None = None

    # ------------------------------------------------------------------ #
    def _charge(self, until: float) -> None:
        """Descuenta el tiempo transcurrido hasta `until` al bando que tiene el turno."""
        if self.running and self.flagged is None and until > self._t:
            self.left[self.turn] = max(0.0, self.left[self.turn] - (until - self._t))
        self._t = max(self._t, until)

    def remaining(self, color: str, now: float) -> float:
        if self.running and self.flagged is None and color == self.turn:
            return max(0.0, self.left[color] - max(0.0, now - self._t))
        return self.left[color]

    def tick(self, now: float) -> str | None:
        """Devuelve el color al que se le acaba el tiempo (una sola vez), o None."""
        if self.flagged is None and self.running and self.remaining(self.turn, now) <= 0:
            self._charge(now)
            self.flagged = self.turn
            return self.flagged
        return None

    # ------------------------------------------------------------------ #
    def moved(self, mover: str, at: float, now: float) -> None:
        """Se hizo una jugada de `mover`; `at` es el instante en que la hizo (≤ now)."""
        at = min(max(at, self._t), now)
        self.turn = mover
        self._charge(at)
        if self.flagged is None:
            self.left[mover] += self.inc_s
        self.turn = other(mover)

    def pause(self, now: float) -> None:
        self._charge(now)
        self.running = False

    def resume(self, now: float) -> None:
        if self.flagged is None:
            self._t = now
            self.running = True

    def restore(self, white: float, black: float, turn: str, now: float) -> None:
        """Vuelve a un estado anterior (al deshacer una jugada)."""
        self.left = {WHITE: float(white), BLACK: float(black)}
        self.turn, self.flagged, self._t = turn, None, now

    def snapshot(self, now: float) -> dict:
        return {
            "white_ms": int(self.remaining(WHITE, now) * 1000),
            "black_ms": int(self.remaining(BLACK, now) * 1000),
            "turn": self.turn, "running": self.running and self.flagged is None,
            "base_s": self.base_s, "inc_s": self.inc_s, "flagged": self.flagged,
        }

    def times(self, now: float) -> dict:
        return {WHITE: round(self.remaining(WHITE, now), 1), BLACK: round(self.remaining(BLACK, now), 1)}
