"""API de Ajedrank: estado en vivo (WebSocket), video, control de la partida e historial."""
from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .camera import list_cameras
from . import openings
from .session import Session, SessionError
from .storage import Storage, to_pgn, valid_id, valid_snap

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("AJEDRANK_DATA", ROOT / "data" / "games"))
DIST = ROOT.parent / "frontend" / "dist"

storage = Storage(DATA_DIR)
_env_cam = os.environ.get("CAMERA_INDEX")
session = Session(storage, int(_env_cam) if _env_cam not in (None, "") else None)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await run_in_threadpool(session.start)
    yield
    await run_in_threadpool(session.stop)


app = FastAPI(title="Ajedrank", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _call(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except SessionError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


# --------------------------------------------------------------------------- #
# Estado y control
# --------------------------------------------------------------------------- #
class StartBody(BaseModel):
    white: str = ""
    black: str = ""
    force: bool = False
    clock: dict | None = None  # {"minutes": 5, "increment": 2}; sin él, no hay reloj


class ClockBody(BaseModel):
    paused: bool


class EndBody(BaseModel):
    result: str | None = None


class MoveBody(BaseModel):
    move: str


class PromotionBody(BaseModel):
    piece: str


class LiveEvalBody(BaseModel):
    enabled: bool


class CameraBody(BaseModel):
    index: int


class BoardColorBody(BaseModel):
    x: float  # clic sobre el borde, normalizado (0..1) sobre la imagen de la cámara
    y: float


class BoardBody(BaseModel):
    corners: list[list[float]]  # 4 esquinas [x, y] normalizadas (0..1) sobre la imagen de la cámara


@app.get("/api/status")
def get_status():
    return {"status": session.status(), "game": session.game()}


@app.get("/api/cameras")
def get_cameras():
    return {"cameras": list_cameras(), "current": session.camera_index}


@app.post("/api/camera")
def post_camera(body: CameraBody):
    if body.index not in {c["index"] for c in list_cameras()}:
        raise HTTPException(status_code=400, detail="Cámara inexistente.")
    _call(session.set_camera, body.index)
    return {"ok": True}


@app.post("/api/camera/board")
def set_board(body: BoardBody):
    _call(session.set_board_corners, body.corners)
    return {"ok": True}


@app.post("/api/camera/board/color")
def set_board_color(body: BoardColorBody):
    color = _call(session.set_board_color, body.x, body.y)
    return {"ok": True, "color": color}


@app.post("/api/camera/board/auto")
def board_auto():
    _call(session.use_auto_board)
    return {"ok": True}


@app.post("/api/camera/calibrate")
def calibrate_lens():
    return _call(session.calibrate_lens)


@app.post("/api/camera/lens/reset")
def reset_lens():
    _call(session.reset_lens)
    return {"ok": True}


@app.post("/api/engine/live")
def live_eval(body: LiveEvalBody):
    _call(session.set_live_eval, body.enabled)
    return {"live_eval": session.live_eval}


@app.post("/api/game/start")
def start_game(body: StartBody):
    return _call(session.start_game, body.white, body.black, body.force, body.clock)


@app.post("/api/game/end")
def end_game(body: EndBody):
    return _call(session.end_game, body.result)


@app.post("/api/game/clock")
def game_clock(body: ClockBody):
    return _call(session.pause_clock, body.paused)


@app.post("/api/game/reset")
def reset_game():
    _call(session.new_game_screen)
    return {"ok": True}


@app.post("/api/game/undo")
def undo():
    return _call(session.undo)


@app.post("/api/game/resync")
def resync():
    _call(session.resync)
    return {"ok": True}


@app.post("/api/game/move")
def force_move(body: MoveBody):
    return _call(session.force_move, body.move)


@app.post("/api/game/promotion")
def promotion(body: PromotionBody):
    return _call(session.set_promotion, body.piece)


# --------------------------------------------------------------------------- #
# Historial
# --------------------------------------------------------------------------- #
def _load(game_id: str) -> dict:
    if not valid_id(game_id):
        raise HTTPException(status_code=404, detail="Partida no encontrada.")
    cur = session.game()
    if cur and cur["id"] == game_id:
        return cur
    rec = storage.load(game_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Partida no encontrada.")
    if "opening" not in rec:
        openings.annotate_game(rec)
    return rec


@app.get("/api/games")
def list_games():
    games = storage.list()
    cur = session.game()
    if cur and session.mode == "playing":
        games = [g for g in games if g["id"] != cur["id"]]
        games.insert(0, {
            "id": cur["id"], "started_at": cur["started_at"], "ended_at": None, "result": "*",
            "termination": "en curso", "white": cur["white"], "black": cur["black"],
            "moves": len(cur["moves"]), "clock": cur.get("clock"), "opening": cur.get("opening"), "accuracy": None, "alerts": sum(1 for e in cur["log"] if e.get("type") == "alert"),
            "live": True,
        })
    return {"games": games}


@app.get("/api/games/{game_id}")
def get_game(game_id: str):
    return _load(game_id)


@app.post("/api/games/{game_id}/analyze")
def analyze_game(game_id: str):
    if not valid_id(game_id):
        raise HTTPException(status_code=404, detail="Partida no encontrada.")
    return _call(session.analyze, game_id)


@app.get("/api/games/{game_id}/analysis")
def analysis_status(game_id: str):
    if not valid_id(game_id):
        raise HTTPException(status_code=404, detail="Partida no encontrada.")
    return session.analysis_status(game_id)


@app.get("/api/games/{game_id}/pgn")
def get_pgn(game_id: str):
    rec = _load(game_id)
    return PlainTextResponse(
        to_pgn(rec), media_type="application/x-chess-pgn",
        headers={"Content-Disposition": f'attachment; filename="ajedrank-{game_id}.pgn"'},
    )


@app.get("/api/games/{game_id}/snap/{name}")
def get_snap(game_id: str, name: str):
    if not (valid_id(game_id) and valid_snap(name)):
        raise HTTPException(status_code=404)
    f = storage.path(game_id) / name
    if not f.exists():
        raise HTTPException(status_code=404)
    return FileResponse(f, media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})


@app.delete("/api/games/{game_id}")
def delete_game(game_id: str):
    if not valid_id(game_id):
        raise HTTPException(status_code=404)
    cur = session.game()
    if cur and cur["id"] == game_id and session.mode == "playing":
        raise HTTPException(status_code=400, detail="No se puede borrar la partida en curso.")
    if not storage.delete(game_id):
        raise HTTPException(status_code=404)
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Video en vivo (MJPEG) y WebSocket
# --------------------------------------------------------------------------- #
@app.get("/video")
async def video(view: str = "raw"):
    if view not in ("raw", "board", "clean"):
        raise HTTPException(status_code=400, detail="view debe ser raw, board o clean")

    async def gen():
        while True:
            data = await run_in_threadpool(session.preview_jpeg, view)
            if data:
                yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                       + str(len(data)).encode() + b"\r\n\r\n" + data + b"\r\n")
            await asyncio.sleep(0.12)

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store"})


@app.get("/api/frame.jpg")
def frame(view: str = "raw"):
    data = session.preview_jpeg(view if view in ("raw", "board", "clean") else "raw")
    if data is None:
        raise HTTPException(status_code=503, detail="Sin imagen de la cámara.")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept()
    q = session.subscribe(asyncio.get_running_loop())
    try:
        await sock.send_json({"type": "hello", "status": session.status(), "game": session.game()})

        async def reader():
            while True:
                await sock.receive_text()  # solo para detectar la desconexión

        rtask = asyncio.create_task(reader())
        try:
            while True:
                getter = asyncio.create_task(q.get())
                done, _ = await asyncio.wait({getter, rtask}, return_when=asyncio.FIRST_COMPLETED)
                if rtask in done:
                    getter.cancel()
                    break
                await sock.send_json(getter.result())
        finally:
            rtask.cancel()
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        session.unsubscribe(q)


# --------------------------------------------------------------------------- #
# Frontend compilado (producción)
# --------------------------------------------------------------------------- #
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
