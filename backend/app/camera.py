"""Captura de la cámara USB en un hilo propio (siempre el último fotograma disponible)."""
from __future__ import annotations

import glob
import os
import threading
import time

import cv2
import numpy as np

from .lens import Undistorter


def list_cameras() -> list[dict]:
    """Cámaras V4L2 (solo el nodo de captura de cada dispositivo, no los de metadatos)."""
    out = []
    for path in sorted(glob.glob("/sys/class/video4linux/video*")):
        node = os.path.basename(path)
        try:
            idx = int(node.replace("video", ""))
            with open(os.path.join(path, "index")) as f:
                if int(f.read().strip()) != 0:
                    continue
            with open(os.path.join(path, "name")) as f:
                name = f.read().strip()
        except (OSError, ValueError):
            continue
        out.append({"index": idx, "device": f"/dev/{node}", "name": name})
    return out


def default_camera() -> int | None:
    """Prefiere una cámara externa (no 'integrated') si hay más de una."""
    cams = list_cameras()
    if not cams:
        return None
    ext = [c for c in cams if "integrated" not in c["name"].lower()]
    return (ext or cams)[0]["index"]


class Camera:
    def __init__(self, index: int, width: int = 1920, height: int = 1080, k1: float = 0.0):
        self.index = index
        self.undistorter = Undistorter(k1)
        self._raw: np.ndarray | None = None
        self.width, self.height = width, height
        self._lock = threading.Lock()
        self._frame: np.ndarray | None = None
        self._ts = 0.0
        self._seq = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.connected = False
        self.error: str | None = None

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="camera", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def latest(self) -> tuple[np.ndarray, float, int] | None:
        with self._lock:
            if self._frame is None:
                return None
            return self._frame, self._ts, self._seq

    def set_lens(self, k1: float) -> None:
        self.undistorter = Undistorter(k1)

    def raw_frames(self, n: int, timeout: float = 6.0) -> list[np.ndarray]:
        """Fotogramas sin corregir (para calibrar la lente)."""
        out: list[np.ndarray] = []
        last, t0 = -1, time.monotonic()
        while len(out) < n and time.monotonic() - t0 < timeout:
            with self._lock:
                raw, seq = self._raw, self._seq
            if raw is not None and seq != last:
                out.append(raw.copy())
                last = seq
            time.sleep(0.12)
        return out

    def _open(self) -> cv2.VideoCapture | None:
        cap = cv2.VideoCapture(self.index, cv2.CAP_V4L2)
        if not cap.isOpened():
            self.error = f"No se pudo abrir la cámara {self.index} (¿otro programa la está usando?)"
            return None
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _run(self) -> None:
        cap = None
        fails = 0
        while not self._stop.is_set():
            if cap is None:
                cap = self._open()
                if cap is None:
                    self.connected = False
                    self._stop.wait(2.0)
                    continue
                self.error = None
                fails = 0
            ok, frame = cap.read()
            if not ok or frame is None:
                fails += 1
                if fails > 30:
                    self.connected = False
                    self.error = "Se perdió la señal de la cámara; reintentando…"
                    cap.release()
                    cap = None
                time.sleep(0.03)
                continue
            fails = 0
            self.connected = True
            fixed = self.undistorter.apply(frame)
            with self._lock:
                self._raw = frame
                self._frame, self._ts = fixed, time.monotonic()
                self._seq += 1
        if cap is not None:
            cap.release()
        self.connected = False
