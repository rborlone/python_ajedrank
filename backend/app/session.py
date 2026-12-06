"""Sesión: une cámara + visión + tracker + persistencia y publica eventos a la web."""
from __future__ import annotations

import asyncio
import copy
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import chess
import cv2
import numpy as np

from . import analysis
from .clock import ChessClock, other as other_color
from . import lens
from . import occupancy as occ
from . import openings
from . import vision as v
from .camera import Camera, default_camera, list_cameras
from .storage import Storage
from .tracker import Tracker, TrackerConfig

PROCESS_FPS = 8
DRIFT_CHECK_S = 6.0
DRIFT_PX = 4.0


class SessionError(Exception):
    """Error esperable (se muestra al usuario tal cual)."""


class Session:
    def __init__(self, storage: Storage, camera_index: int | None = None):
        self.storage = storage
        self.camera_index = camera_index if camera_index is not None else default_camera()
        self.camera: Camera | None = None
        self.mode = "idle"  # idle | playing | finished
        self.quad: np.ndarray | None = None  # calibración fijada de la partida
        self.rot = 0
        self.detected_quad: np.ndarray | None = None  # detección de vista previa (modo idle)
        self._board_cfg = self._load_board_cfg()  # {'mode': 'auto'|'manual', 'corners': [[x, y] * 4] normalizados 0..1}
        self.tracker: Tracker | None = None
        self.clock: ChessClock | None = None
        self.rec: dict | None = None
        self._t0 = 0.0
        self._n_alerts = 0
        self._lock = threading.RLock()
        self._subs: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
        self._thread: threading.Thread | None = None
        self._running = False
        self._last_seq = -1
        self._last_status = ""
        self._last_status_t = 0.0
        self._last_detect = 0.0
        self._last_drift = 0.0
        self._preview_cache: dict[str, tuple[int, bytes]] = {}
        self._start_warnings: list[str] = []
        self.engine_ok = analysis.engine_path() is not None
        self.live_eval = False
        self.analyses: dict[str, dict] = {}  # id de partida -> progreso del análisis
        self._eval_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="eval")

    # ------------------------------------------------------------------ #
    # Ciclo de vida
    # ------------------------------------------------------------------ #
    def start(self) -> None:
        self._open_camera()
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="session", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self.camera:
            self.camera.stop()
        with self._lock:
            if self.mode == "playing" and self.rec:
                self._finish("*", "interrumpida", analyze=False)

    def _open_camera(self) -> None:
        if self.camera:
            self.camera.stop()
            self.camera = None
        if self.camera_index is None:
            return
        self.camera = Camera(self.camera_index, k1=lens.load_k1(self._lens_file, self.camera_index))
        self.camera.start()

    # ------------------------------------------------------------------ #
    # Detección del tablero: automática (borde rojo) o con las 4 esquinas marcadas a mano
    # ------------------------------------------------------------------ #
    @property
    def _board_file(self):
        return self.storage.root / "board.json"

    def _load_board_cfg(self) -> dict:
        try:
            cfg = json.loads(self._board_file.read_text(encoding="utf-8")).get(str(self.camera_index))
            if cfg and cfg.get("mode") == "manual" and len(cfg.get("corners", [])) == 4:
                return {"mode": "manual", "corners": cfg["corners"]}
            if cfg and cfg.get("mode") == "color" and len(cfg.get("color", [])) == 3:
                return {"mode": "color", "color": [int(c) for c in cfg["color"]]}
        except (OSError, ValueError, AttributeError):
            pass
        return {"mode": "auto"}

    def _save_board_cfg(self) -> None:
        try:
            data = json.loads(self._board_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data[str(self.camera_index)] = self._board_cfg
        self._board_file.write_text(json.dumps(data, indent=1), encoding="utf-8")

    def _find_quad(self, frame: np.ndarray) -> np.ndarray | None:
        """Cuadrilátero del tablero en el fotograma: el marcado a mano o el detectado por el borde rojo."""
        if self._board_cfg["mode"] == "manual":
            h, w = frame.shape[:2]
            pts = np.array(self._board_cfg["corners"], np.float32) * np.array([w, h], np.float32)
            return v._order_quad(pts)
        if self._board_cfg["mode"] == "color":
            return v.find_board_quad(frame, self._board_cfg["color"])
        return v.find_board_quad(frame)

    def set_board_color(self, x: float, y: float) -> list[int]:
        """Aprende el color del borde del tablero a partir de un clic (coordenadas normalizadas 0..1)."""
        with self._lock:
            if self.mode == "playing":
                raise SessionError("No se puede cambiar el tablero durante una partida.")
        got = self.camera.latest() if self.camera else None
        if got is None:
            raise SessionError("No hay imagen de la cámara.")
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise SessionError("El clic debe estar dentro de la imagen.")
        frame = got[0]
        h, w = frame.shape[:2]
        color = v.sample_border_color(frame, int(x * w), int(y * h))
        if color[1] < 70 or color[2] < 70:
            raise SessionError("Ese punto no tiene un color vivo (parece negro, blanco, gris o muy oscuro). Haz clic sobre un borde "
                               "de color (rojo, azul, verde, amarillo…) o, si tu tablero no lo tiene, marca las 4 esquinas.")
        quad = v.find_board_quad(frame, color)
        if quad is None:
            raise SessionError("Con ese color no logro detectar el tablero. Haz clic justo sobre el borde "
                               "(que se vea entero en la imagen) o marca las 4 esquinas a mano.")
        q = np.asarray(quad, np.float32).reshape(-1, 1, 2)
        side = float(np.sqrt(cv2.contourArea(q)))
        dist = abs(cv2.pointPolygonTest(q, (float(x * w), float(y * h)), True))
        if dist > 0.12 * side:  # el clic cae lejos del contorno detectado: no era el borde del tablero
            raise SessionError("Ese punto no está sobre el borde del tablero. Haz clic justo sobre el borde de color.")
        self._board_cfg = {"mode": "color", "color": color}
        self._save_board_cfg()
        self.detected_quad = None
        return color

    def set_board_corners(self, corners: list) -> None:
        """Fija las 4 esquinas del área de juego (coordenadas normalizadas 0..1 sobre la imagen de la cámara)."""
        with self._lock:
            if self.mode == "playing":
                raise SessionError("No se puede cambiar el tablero durante una partida.")
        try:
            pts = np.array(corners, np.float32).reshape(4, 2)
        except (ValueError, TypeError) as e:
            raise SessionError("Hacen falta exactamente 4 esquinas.") from e
        if not np.isfinite(pts).all() or (pts < 0).any() or (pts > 1).any():
            raise SessionError("Las esquinas deben estar dentro de la imagen.")
        quad = v._order_quad(pts)
        if not cv2.isContourConvex(quad.reshape(-1, 1, 2)) or cv2.contourArea(quad) < 0.04:
            raise SessionError("Las 4 esquinas no forman un cuadrilátero válido. Márcalas alrededor del tablero.")
        self._board_cfg = {"mode": "manual", "corners": [[round(float(x), 5), round(float(y), 5)] for x, y in quad]}
        self._save_board_cfg()
        self.detected_quad = None

    def use_auto_board(self) -> None:
        with self._lock:
            if self.mode == "playing":
                raise SessionError("No se puede cambiar el tablero durante una partida.")
        self._board_cfg = {"mode": "auto"}
        self._save_board_cfg()
        self.detected_quad = None

    @property
    def _lens_file(self):
        return self.storage.root / "camera.json"

    def calibrate_lens(self) -> dict:
        """Mide la curvatura de la lente con el borde del tablero y, si es apreciable, la corrige."""
        with self._lock:
            if self.mode == "playing":
                raise SessionError("No se puede calibrar la lente durante una partida.")
            cam = self.camera
        if not cam or not cam.connected:
            raise SessionError("La cámara no está conectada.")
        if self._board_cfg["mode"] == "manual":
            raise SessionError("La calibración de la lente necesita detectar el borde del tablero: "
                               "usa el modo automático o «Seleccionar el borde».")
        cam.set_lens(0.0)  # se mide siempre sobre la imagen sin corregir
        try:
            res = lens.estimate(cam.raw_frames(8), self._board_cfg.get("color"))
        except ValueError as e:
            cam.set_lens(lens.load_k1(self._lens_file, self.camera_index))
            raise SessionError(str(e)) from e
        cam.set_lens(res["k1"])
        lens.save_k1(self._lens_file, self.camera_index, res["k1"])
        self.detected_quad = None
        return res

    def reset_lens(self) -> None:
        with self._lock:
            if self.mode == "playing":
                raise SessionError("No se puede cambiar la lente durante una partida.")
        if self.camera:
            self.camera.set_lens(0.0)
        lens.save_k1(self._lens_file, self.camera_index, 0.0)
        self.detected_quad = None

    def set_camera(self, index: int) -> None:
        with self._lock:
            if self.mode == "playing":
                raise SessionError("No se puede cambiar la cámara durante una partida.")
            self.camera_index = index
            self.detected_quad = None
            self._board_cfg = self._load_board_cfg()
            self._open_camera()

    # ------------------------------------------------------------------ #
    # Suscripción de clientes (WebSocket)
    # ------------------------------------------------------------------ #
    def subscribe(self, loop: asyncio.AbstractEventLoop) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        self._subs.append((loop, q))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs = [(lp, qq) for lp, qq in self._subs if qq is not q]

    def _push(self, ev: dict) -> None:
        for loop, q in list(self._subs):
            try:
                loop.call_soon_threadsafe(self._put, q, ev)
            except RuntimeError:
                pass

    @staticmethod
    def _put(q: asyncio.Queue, ev: dict) -> None:
        try:
            q.put_nowait(ev)
        except asyncio.QueueFull:
            pass

    # ------------------------------------------------------------------ #
    # Estado
    # ------------------------------------------------------------------ #
    def status(self) -> dict:
        cam = self.camera
        cams = {c["index"]: c["name"] for c in list_cameras()}
        with self._lock:
            return {
                "mode": self.mode,
                "camera": {
                    "index": self.camera_index,
                    "name": cams.get(self.camera_index, ""),
                    "connected": bool(cam and cam.connected),
                    "error": cam.error if cam else "No hay cámaras disponibles",
                },
                "board_detected": self.detected_quad is not None if self.mode != "playing" else True,
                "tracker": self.tracker.snapshot() if self.tracker else None,
                "game_id": self.rec["id"] if self.rec else None,
                "moves": len(self.rec["moves"]) if self.rec else 0,
                "warnings": self._start_warnings,
                "engine": {"available": self.engine_ok, "live_eval": self.live_eval},
                "lens": {"k1": cam.undistorter.k1 if cam else 0.0},
                "board": dict(self._board_cfg),
                "clock": self.clock.snapshot(time.monotonic()) if self.clock and self.mode != "idle" else None,
            }

    def game(self) -> dict | None:
        with self._lock:
            return json.loads(json.dumps(self.rec)) if self.rec else None

    # ------------------------------------------------------------------ #
    # Iniciar / terminar partida
    # ------------------------------------------------------------------ #
    def _collect_frames(self, n: int = 12, timeout: float = 8.0) -> list[np.ndarray]:
        if not self.camera or not self.camera.connected:
            raise SessionError("La cámara no está disponible. Revisa que esté conectada y que ningún otro programa la use.")
        frames: list[np.ndarray] = []
        seen = -1
        t0 = time.monotonic()
        while len(frames) < n and time.monotonic() - t0 < timeout:
            got = self.camera.latest()
            if got and got[2] != seen:
                seen = got[2]
                frames.append(got[0].copy())
                time.sleep(0.15)
            else:
                time.sleep(0.02)
        if len(frames) < n:
            raise SessionError("La cámara no entrega imágenes.")
        return frames

    def start_game(self, white: str = "", black: str = "", force: bool = False, clock: dict | None = None) -> dict:
        with self._lock:
            if self.mode == "playing":
                raise SessionError("Ya hay una partida en curso. Termínala antes de empezar otra.")
        base_s = inc_s = 0.0
        if clock:
            try:
                base_s, inc_s = float(clock.get("minutes", 0)) * 60, float(clock.get("increment", 0))
            except (TypeError, ValueError) as e:
                raise SessionError("Control de tiempo inválido.") from e
            if base_s < 0 or inc_s < 0 or base_s > 6 * 3600 or inc_s > 600 or (base_s == 0 and clock):
                raise SessionError("Control de tiempo inválido: los minutos deben ser entre 0,1 y 360 y el incremento hasta 600 s.")
        frames = self._collect_frames()

        quads = [q for q in (self._find_quad(f) for f in frames) if q is not None]
        if len(quads) < 8:
            raise SessionError("No detecto el tablero. Debe verse completo, con su borde rojo, y con buena luz. "
                               "Si tu tablero no tiene borde rojo, usa «Configurar tablero» (clic sobre el borde o marcar las 4 esquinas).")
        stack = np.stack(quads)
        med = np.median(stack, axis=0).astype(np.float32)
        if float(np.linalg.norm(stack - med, axis=2).max()) > 15:
            raise SessionError("La detección del tablero es inestable. ¿Algo se está moviendo en la imagen?")
        quad = v.calibrate(frames, quads)

        warps = [v.warp_board(f, quad).astype(np.float32) for f in frames]
        mean_warp = np.mean(warps, axis=0).astype(np.uint8)
        if v.hand_fraction(mean_warp) > 0.012:
            raise SessionError("Hay una mano sobre el tablero. Retírala y vuelve a intentar.")
        k, info = v.orient_board(mean_warp)
        if info["contrast"] < 12:
            raise SessionError("No distingo el lado de las blancas del de las negras. Coloca la posición inicial.")
        if not info["corner_ok"]:
            raise SessionError(
                "El tablero está mal orientado: desde las blancas, la casilla de abajo a la izquierda (a1) debe ser oscura."
            )
        oriented = v.rotate(mean_warp, k)
        small = cv2.resize(oriented, (v.SIG, v.SIG), interpolation=cv2.INTER_AREA)
        warnings: list[str] = []
        past = occ.samples_from_games(self.storage.root)[-80:]
        if not past:
            warnings.append("Es la primera partida: el reconocimiento mejorará a medida que juegues más.")
        if past:
            # Se verifica con un modelo que NO ha visto el tablero de hoy; si no, daría siempre por buena la posición.
            problems = self._check_initial(occ.fit(past, n_aug=1), small)
            if problems and not force:
                raise SessionError(
                    "Tablero desordenado: no veo la posición inicial. " + "; ".join(problems)
                    + ". Ordena las piezas y vuelve a pulsar «Iniciar partida»."
                )
            if problems:
                warnings.append("Iniciada con el tablero desordenado (" + "; ".join(problems) + "). Las jugadas pueden detectarse mal.")
        model = occ.fit(past, session=(small, occ.INITIAL_LABELS))

        with self._lock:
            self.quad, self.rot = quad, k
            self.tracker = Tracker(model, small, TrackerConfig())
            now = datetime.now()
            self.rec = {
                "id": self.storage.new_id(),
                "started_at": now.isoformat(timespec="seconds"),
                "ended_at": None,
                "white": white.strip() or "Blancas",
                "black": black.strip() or "Negras",
                "result": "*",
                "termination": None,
                "moves": [],
                "log": [],
            }
            self.clock = ChessClock(base_s, inc_s) if base_s > 0 else None
            if self.clock:
                self.rec["clock"] = {"base": base_s, "inc": inc_s}
            self._t0 = time.monotonic()
            self._n_alerts = 0
            self.mode = "playing"
            self._start_warnings = warnings
            self._last_drift = time.monotonic()
            self._log({"type": "info", "message": "Partida iniciada. Detecté el tablero y la posición inicial."})
            for w in warnings:
                self._log({"type": "info", "severity": "warning", "message": w})
            self._save_snapshot("snap_0.jpg", small)
            self.storage.save(self.rec)
            self._push({"type": "game_started", "game": self.game()})
            return self.game()  # type: ignore[return-value]

    @staticmethod
    def _check_initial(model: occ.OccupancyModel, small: np.ndarray) -> list[str]:
        """Casillas donde lo visto no coincide con la posición inicial (con descripción)."""
        P = model.predict_proba(small)
        obs = P.argmax(1)
        name = {occ.EMPTY: "vacía", occ.WHITE: "pieza blanca", occ.BLACK: "pieza negra"}
        out = []
        for i in range(64):
            if obs[i] != occ.INITIAL_LABELS[i] and P[i, obs[i]] >= 0.8:
                out.append(f"{chess.square_name(v.chess_sq(i))}: veo {name[int(obs[i])]}, debería haber {name[occ.INITIAL_LABELS[i]]}")
        return out

    def end_game(self, result: str | None = None) -> dict:
        with self._lock:
            if self.mode != "playing" or not self.rec:
                raise SessionError("No hay una partida en curso.")
            result = result or "*"
            if result not in ("1-0", "0-1", "1/2-1/2", "*"):
                raise SessionError("Resultado inválido.")
            reason = {"1-0": "las blancas ganan", "0-1": "las negras ganan", "1/2-1/2": "tablas acordadas", "*": "partida terminada"}[result]
            self._finish(result, reason)
            return self.game()  # type: ignore[return-value]

    def _finish(self, result: str, termination: str, analyze: bool = True) -> None:
        assert self.rec is not None
        self.rec["result"] = result
        self.rec["termination"] = termination
        self.rec["ended_at"] = datetime.now().isoformat(timespec="seconds")
        self.mode = "finished"
        if self.clock:
            self.clock.pause(time.monotonic())
        self._log({"type": "info", "message": f"Partida terminada: {result} ({termination})."})
        self.storage.save(self.rec)
        self._push({"type": "game_ended", "game": self.game()})
        if analyze and self.engine_ok and self.rec["moves"]:
            self.analyze(self.rec["id"])

    # ------------------------------------------------------------------ #
    # Stockfish: análisis de partidas y evaluación en vivo
    # ------------------------------------------------------------------ #
    def set_live_eval(self, enabled: bool) -> None:
        with self._lock:
            if enabled and not self.engine_ok:
                raise SessionError("Stockfish no está instalado.")
            self.live_eval = enabled
            if enabled and self.mode == "playing" and self.rec and self.rec["moves"]:
                last = self.rec["moves"][-1]
                self._eval_pool.submit(self._run_eval, self.rec["id"], last["ply"], last["fen"])

    def _run_eval(self, game_id: str, ply: int, fen: str) -> None:
        try:
            res = analysis.evaluate_fen(fen)
        except Exception as exc:  # noqa: BLE001
            print(f"[eval] error: {exc!r}", flush=True)
            return
        if res is None:
            return
        ev = {k: res[k] for k in ("cp", "mate", "winner") if k in res}
        with self._lock:
            if not self.rec or self.rec["id"] != game_id or ply > len(self.rec["moves"]):
                return
            self.rec["moves"][ply - 1]["eval"] = ev
            self.storage.save(self.rec)
        self._push({"type": "eval", "ply": ply, "eval": ev, "best_san_es": res.get("best_san_es")})

    def analyze(self, game_id: str) -> dict:
        """Analiza una partida terminada con Stockfish, en segundo plano."""
        if not self.engine_ok:
            raise SessionError("Stockfish no está instalado.")
        with self._lock:
            if self.mode == "playing" and self.rec and self.rec["id"] == game_id:
                raise SessionError("Termina la partida antes de analizarla.")
            if self.analyses.get(game_id, {}).get("state") == "running":
                return self.analyses[game_id]
            current = bool(self.rec and self.rec["id"] == game_id)
            rec = self.rec if current else self.storage.load(game_id)
            if rec is None:
                raise SessionError("Partida no encontrada.")
            if not rec["moves"]:
                raise SessionError("La partida no tiene jugadas que analizar.")
            moves = copy.deepcopy(rec["moves"])
            state = {"state": "running", "done": 0, "total": len(moves) + 1}
            self.analyses[game_id] = state

        def progress(done: int, total: int) -> None:
            state["done"], state["total"] = done, total

        def work() -> None:
            try:
                result = analysis.analyze_game(moves, progress)
                with self._lock:
                    target = self.rec if (self.rec and self.rec["id"] == game_id) else self.storage.load(game_id)
                    if target is None or len(target["moves"]) != len(moves):
                        state["state"] = "error"
                        state["error"] = "La partida cambió durante el análisis."
                        return
                    target["analysis"] = result
                    self.storage.save(target)
                    state["state"] = "done"
                    self._push({"type": "analysis_done", "game_id": game_id, "game": json.loads(json.dumps(target))})
            except Exception as exc:  # noqa: BLE001
                state["state"], state["error"] = "error", str(exc)
                print(f"[analysis] error: {exc!r}", flush=True)

        threading.Thread(target=work, name="analysis", daemon=True).start()
        return state

    def analysis_status(self, game_id: str) -> dict:
        st = self.analyses.get(game_id)
        if st:
            return dict(st)
        rec = self.game() if self.rec and self.rec["id"] == game_id else self.storage.load(game_id)
        return {"state": "done" if rec and rec.get("analysis") else "none"}

    def new_game_screen(self) -> None:
        """Vuelve a 'idle' tras terminar para poder iniciar otra partida."""
        with self._lock:
            if self.mode == "playing":
                raise SessionError("Termina la partida en curso primero.")
            self.mode = "idle"
            self.tracker = None
            self.clock = None
            self.rec = None
            self.quad = None
            self._start_warnings = []

    # ------------------------------------------------------------------ #
    # Correcciones manuales
    # ------------------------------------------------------------------ #
    def _current_signature(self) -> v.Signature | None:
        got = self.camera.latest() if self.camera else None
        if not got or self.quad is None:
            return None
        return v.make_signature(v.rotate(v.warp_board(got[0], self.quad), self.rot))

    def force_move(self, move: str) -> dict:
        with self._lock:
            tr = self._need_game()
            sig = self._current_signature()
            if sig is not None:
                tr.prev = sig
            res = tr.force_move(move.strip())
            if res is None:
                raise SessionError(f"'{move}' no es una jugada legal en la posición actual.")
            for ev in res["events"]:
                ev["manual"] = True
                self._handle(ev)
            self._push({"type": "alert_cleared", "message": "Jugada indicada manualmente."})
            return self.game()  # type: ignore[return-value]

    def undo(self) -> dict:
        with self._lock:
            tr = self._need_game()
            was_finished = self.mode == "finished"
            if not tr.undo():
                raise SessionError("No hay jugadas para deshacer.")
            assert self.rec is not None
            removed = self.rec["moves"].pop()
            if self.clock:  # el reloj vuelve a como estaba antes de esa jugada
                prev = self.rec["moves"][-1].get("clock") if self.rec["moves"] else None
                base = self.clock.base_s
                self.clock.restore((prev or {}).get("white", base), (prev or {}).get("black", base),
                                   "white" if tr.board.turn else "black", time.monotonic())
                if was_finished:  # se reabre una partida terminada (p. ej. por tiempo): el reloj sigue
                    self.clock.resume(time.monotonic())
            self.rec.pop("analysis", None)
            openings.annotate_game(self.rec)
            self.mode = "playing"
            self.rec["result"], self.rec["termination"], self.rec["ended_at"] = "*", None, None
            self._log({"type": "info", "message": f"Jugada {removed['san_es']} deshecha manualmente."})
            self.storage.save(self.rec)
            self._push({"type": "undo", "ply": len(self.rec["moves"]), "game": self.game()})
            return self.game()  # type: ignore[return-value]

    def resync(self) -> None:
        with self._lock:
            tr = self._need_game()
            sig = self._current_signature()
            if sig is not None:
                tr.prev = sig
            tr.resync()
            self._log({"type": "info", "message": "Posición física re-sincronizada manualmente."})
            self._push({"type": "alert_cleared", "message": "Re-sincronizado."})

    def set_promotion(self, piece: str) -> dict:
        with self._lock:
            tr = self._need_game()
            ev = tr.set_promotion(piece)
            if ev is None:
                raise SessionError("La última jugada no es una promoción.")
            assert self.rec is not None
            self.rec["moves"][-1].update({k: ev[k] for k in ("san", "san_es", "uci", "fen", "check")})
            self.rec["moves"][-1]["promotion_assumed"] = False
            self.rec.pop("analysis", None)
            self.rec["moves"][-1].pop("eval", None)
            openings.annotate_game(self.rec)
            self._log({"type": "info", "message": f"Promoción corregida: {ev['san_es']}."})
            self.storage.save(self.rec)
            self._push({"type": "move_replaced", **ev, "game": self.game()})
            return self.game()  # type: ignore[return-value]

    def _need_game(self) -> Tracker:
        if not self.tracker or not self.rec:
            raise SessionError("No hay una partida en curso.")
        return self.tracker

    # ------------------------------------------------------------------ #
    # Bucle principal
    # ------------------------------------------------------------------ #
    def _loop(self) -> None:
        period = 1.0 / PROCESS_FPS
        while self._running:
            t_start = time.monotonic()
            try:
                self._tick()
            except Exception as exc:  # noqa: BLE001 - el bucle no debe morir
                print(f"[session] error en el bucle: {exc!r}", flush=True)
            time.sleep(max(0.0, period - (time.monotonic() - t_start)))

    def _tick(self) -> None:
        got = self.camera.latest() if self.camera else None
        now = time.monotonic()
        if got is not None and got[2] != self._last_seq:
            frame, _, seq = got
            self._last_seq = seq
            if self.mode == "playing" and self.quad is not None and self.tracker is not None:
                warp = v.rotate(v.warp_board(frame, self.quad), self.rot)
                with self._lock:
                    if self.mode == "playing":
                        for ev in self.tracker.update(warp, now):
                            self._handle(ev)
                        self._maybe_check_drift(now)
            elif self.mode == "idle" and now - self._last_detect > 1.0:
                self._last_detect = now
                self.detected_quad = self._find_quad(frame)
        if self.clock and self.mode == "playing":
            flagged = self.clock.tick(now)
            if flagged:
                with self._lock:
                    if self.mode == "playing" and self.rec and self.tracker:
                        self._flag_fell(flagged)
        if now - self._last_status_t > 0.5:
            self._last_status_t = now
            st = self.status()
            enc = json.dumps(st, sort_keys=True)
            if enc != self._last_status:
                self._last_status = enc
                self._push({"type": "status", "status": st})

    # ------------------------------------------------------------------ #
    # Eventos del tracker -> registro, capturas y web
    # ------------------------------------------------------------------ #
    def _handle(self, ev: dict) -> None:
        assert self.rec is not None and self.tracker is not None
        t = ev["type"]
        if t == "move":
            ev["t"] = round(time.monotonic() - self._t0, 1)
            self.rec["moves"].append({k: ev[k] for k in ("ply", "number", "color", "san", "san_es", "uci", "fen", "check", "t")}
                                     | {"promotion_assumed": ev.get("promotion_assumed", False)})
            if self.clock:
                now = time.monotonic()
                # la jugada se hizo cuando la mano soltó la pieza, no cuando la cámara la confirmó
                at = now if ev.get("manual") or self.tracker.stable_since is None else self.tracker.stable_since
                self.clock.moved(ev["color"], at, now)
                self.rec["moves"][-1]["clock"] = self.clock.times(max(at, self.clock._t))
            openings.annotate_game(self.rec)
            self.rec.pop("analysis", None)
            self._save_snapshot(f"snap_{ev['ply']}.jpg", self.tracker.last_small)
            self._log({"type": "move", **{k: ev[k] for k in ("ply", "number", "color", "san", "san_es", "uci", "check")},
                       "manual": ev.get("manual", False)})
            self._push({"type": "move", "move": self.rec["moves"][-1]})
            if self.live_eval:
                self._eval_pool.submit(self._run_eval, self.rec["id"], ev["ply"], ev["fen"])
        elif t == "alert":
            self._n_alerts += 1
            name = f"alert_{self._n_alerts}.jpg"
            prev = self.tracker.prev
            if prev is not None:
                self._save_snapshot(name, v.annotate(prev.small, self.tracker.last_diff))
            entry = self._log({"type": "alert", "ply": len(self.rec["moves"]), "kind": ev["kind"], "severity": ev["severity"],
                               "message": ev["message"], "squares": ev["squares"], "snapshot": name})
            self._push({"type": "alert", "entry": entry})
        elif t == "alert_cleared":
            entry = self._log({"type": "info", "message": ev["message"], "cleared": True})
            self._push({"type": "alert_cleared", "message": ev["message"], "entry": entry})
        elif t == "disturbance":
            self._on_disturbance(ev)
        elif t == "game_over":
            self._finish(ev["result"], ev["reason"])
        self.storage.save(self.rec)

    def _flag_fell(self, color: str) -> None:
        """A `color` se le acabó el tiempo: pierde, salvo que el rival no pueda dar mate con su material."""
        assert self.tracker is not None
        opp = other_color(color)
        board = self.tracker.board
        name = "blancas" if color == "white" else "negras"
        if board.has_insufficient_material(opp == "white"):
            self._finish("1/2-1/2", "tiempo agotado, pero el rival no puede dar mate")
        else:
            self._finish("0-1" if color == "white" else "1-0", f"tiempo agotado de las {name}")
        self.storage.save(self.rec)  # type: ignore[arg-type]

    def pause_clock(self, paused: bool) -> dict:
        with self._lock:
            if self.mode != "playing" or not self.clock:
                raise SessionError("No hay un reloj en marcha.")
            now = time.monotonic()
            if paused:
                self.clock.pause(now)
            else:
                self.clock.resume(now)
            self._log({"type": "info", "message": "Reloj en pausa." if paused else "Reloj reanudado."})
            self.storage.save(self.rec)  # type: ignore[arg-type]
            return self.clock.snapshot(now)

    def _log(self, entry: dict) -> dict:
        assert self.rec is not None
        entry = {"t": round(time.monotonic() - self._t0, 1), "at": datetime.now().isoformat(timespec="seconds"), **entry}
        self.rec["log"].append(entry)
        if entry["type"] != "move":
            self._push({"type": "log", "entry": entry})
        return entry

    def _save_snapshot(self, name: str, img: np.ndarray) -> None:
        assert self.rec is not None
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            self.storage.save_image(self.rec["id"], name, buf.tobytes())

    # ------------------------------------------------------------------ #
    # Deriva de la cámara / tablero movido
    # ------------------------------------------------------------------ #
    def _relock(self, quiet: bool = False) -> bool:
        """Re-detecta el tablero; si se movió, fija el nuevo cuadrilátero y re-sincroniza."""
        try:
            frames = self._collect_frames(n=7, timeout=4.0)
        except SessionError:
            return False
        quads = [q for q in (self._find_quad(f) for f in frames) if q is not None]
        if len(quads) < 5 or self.quad is None or self.tracker is None:
            return False
        new = v.calibrate(frames, quads)
        if v.quad_shift(self.quad, new) < DRIFT_PX:
            return False
        self.quad = new
        if not quiet:
            self._log({"type": "info", "message": "El tablero o la cámara se movieron: recalibrado automáticamente."})
        return True

    def _maybe_check_drift(self, now: float) -> None:
        tr = self.tracker
        if tr is None or tr.state != "stable" or tr.alert is not None or now - self._last_drift < DRIFT_CHECK_S:
            return
        self._last_drift = now
        if not tr.last_diff.any():  # solo si el tablero coincide con la partida
            self._relock()

    def _on_disturbance(self, ev: dict) -> None:
        if not self._relock():
            entry = self._log({"type": "alert", "ply": len(self.rec["moves"]) if self.rec else 0, "kind": "disturbance",
                               "severity": "warning", "message": ev["message"], "squares": ev["squares"]})
            self._push({"type": "alert", "entry": entry})

    # ------------------------------------------------------------------ #
    # Vista previa (MJPEG)
    # ------------------------------------------------------------------ #
    def preview_jpeg(self, view: str = "raw") -> bytes | None:
        got = self.camera.latest() if self.camera else None
        if got is None:
            return None
        frame, _, seq = got
        cached = self._preview_cache.get(view)
        if cached and cached[0] == seq:
            return cached[1]
        img = self._render_preview(frame, view)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if not ok:
            return None
        data = buf.tobytes()
        self._preview_cache[view] = (seq, data)
        return data

    def _render_preview(self, frame: np.ndarray, view: str) -> np.ndarray:
        if view == "clean":  # sin cuadrícula dibujada: para marcar las esquinas del tablero a mano
            h, w = frame.shape[:2]
            return cv2.resize(frame, (1280, int(round(1280 * h / w))), interpolation=cv2.INTER_AREA)
        quad = self.quad if self.mode == "playing" else self.detected_quad
        locked = self.mode == "playing"
        diff = self.tracker.last_diff if self.tracker else None
        if view == "board":
            if quad is None:
                return cv2.resize(frame, (640, 360))
            warp = v.warp_board(frame, quad)
            warp = v.rotate(warp, self.rot if locked else 0)
            return v.annotate(cv2.resize(warp, (v.SIG, v.SIG)), diff if locked else None)
        img = frame.copy()
        if quad is not None:
            color = (0, 200, 0) if locked else (0, 220, 255)
            dst = np.array([[0, 0], [v.WARP, 0], [v.WARP, v.WARP], [0, v.WARP]], np.float32)
            Hm = cv2.getPerspectiveTransform(dst, quad)
            step = v.WARP / 8

            def proj(x, y):
                p = Hm @ np.array([x, y, 1.0])
                return int(p[0] / p[2]), int(p[1] / p[2])

            for i in range(9):
                th = 3 if i in (0, 8) else 1
                cv2.line(img, proj(i * step, 0), proj(i * step, v.WARP), color, th)
                cv2.line(img, proj(0, i * step), proj(v.WARP, i * step), color, th)
            if locked and diff is not None:
                # índice orientado (r, c) -> celda del warp sin rotar: g(i,j) = (7-j, i), k veces
                for idx in np.where(diff)[0]:
                    r, c = divmod(int(idx), 8)
                    for _ in range(self.rot % 4):
                        r, c = 7 - c, r
                    pts = np.array([proj(c * step, r * step), proj((c + 1) * step, r * step),
                                    proj((c + 1) * step, (r + 1) * step), proj(c * step, (r + 1) * step)], np.int32)
                    cv2.polylines(img, [pts], True, (0, 0, 255), 4)
        h, w = img.shape[:2]
        return cv2.resize(img, (960, int(960 * h / w)), interpolation=cv2.INTER_AREA)
