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
from . import openings, players as pl
from .session import Session, SessionError
from .storage import Storage, to_pgn, valid_id, valid_snap

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("AJEDRANK_DATA", ROOT / "data" / "games"))
DIST = ROOT.parent / "frontend" / "dist"

storage = Storage(DATA_DIR)
player_store = pl.PlayerStore(DATA_DIR)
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
    white_id: str | None = None  # jugadores registrados (opcional)
    black_id: str | None = None
    ranked: bool = False  # solo las ranked mueven el ELO; piden dos jugadores registrados distintos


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
    white, black = body.white, body.black
    for color, pid in (("white", body.white_id), ("black", body.black_id)):
        if pid:
            p = player_store.get(pid)
            if p is None:
                raise HTTPException(status_code=400, detail="Jugador no encontrado.")
            if color == "white":
                white = p["name"]
            else:
                black = p["name"]
    if body.ranked:
        if not (body.white_id and body.black_id):
            raise HTTPException(status_code=400, detail="Una partida ranked necesita dos jugadores registrados.")
        if body.white_id == body.black_id:
            raise HTTPException(status_code=400, detail="Las blancas y las negras no pueden ser el mismo jugador.")
    return _call(session.start_game, white, black, body.force, body.clock, body.white_id, body.black_id, body.ranked)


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


def _all_games() -> list[dict]:
    """Resúmenes de las partidas guardadas (sin la que está en curso) para las estadísticas."""
    return storage.list()


def _calc(games: list[dict] | None = None) -> dict:
    return pl.compute(player_store.list(), games if games is not None else _all_games())


@app.get("/api/games")
def list_games():
    games = storage.list()
    by_game = _calc(games)["by_game"]
    for g in games:
        g["rating"] = by_game.get(g["id"])
    cur = session.game()
    if cur and session.mode == "playing":
        games = [g for g in games if g["id"] != cur["id"]]
        games.insert(0, {
            "id": cur["id"], "started_at": cur["started_at"], "ended_at": None, "result": "*",
            "termination": "en curso", "white": cur["white"], "black": cur["black"],
            "moves": len(cur["moves"]), "clock": cur.get("clock"), "opening": cur.get("opening"), "accuracy": None, "alerts": sum(1 for e in cur["log"] if e.get("type") == "alert"),
            "white_id": cur.get("white_id"), "black_id": cur.get("black_id"), "ranked": bool(cur.get("ranked")),
            "live": True,
        })
    return {"games": games}


@app.get("/api/games/{game_id}")
def get_game(game_id: str):
    rec = _load(game_id)
    rec["rating"] = _calc()["by_game"].get(game_id)
    return rec


# --------------------------------------------------------------------------- #
# Jugadores y ELO
# --------------------------------------------------------------------------- #
class PlayerBody(BaseModel):
    name: str


def _player_call(fn, *a):
    try:
        return fn(*a)
    except pl.PlayerError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/players")
def list_players():
    games = _all_games()
    players = player_store.list()
    return {"players": pl.leaderboard(players, games, pl.compute(players, games)), "start_rating": pl.START_RATING}


@app.post("/api/players")
def create_player(body: PlayerBody):
    return _player_call(player_store.create, body.name)


@app.patch("/api/players/{pid}")
def rename_player(pid: str, body: PlayerBody):
    return _player_call(player_store.rename, pid, body.name)


@app.get("/api/players/{pid}")
def get_player(pid: str):
    games, players = _all_games(), player_store.list()
    if not any(p["id"] == pid for p in players):
        raise HTTPException(status_code=404, detail="Jugador no encontrado.")
    return pl.detail(pid, players, games, pl.compute(players, games))


@app.delete("/api/players/{pid}")
def delete_player(pid: str):
    games, players = _all_games(), player_store.list()
    if pl.player_games(pid, players, games):
        raise HTTPException(status_code=400, detail="El jugador tiene partidas: no se puede borrar.")
    cur = session.game()
    if cur and session.mode == "playing" and pid in (cur.get("white_id"), cur.get("black_id")):
        raise HTTPException(status_code=400, detail="El jugador está en la partida en curso.")
    _player_call(player_store.delete, pid)
    return {"ok": True}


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
    if view not in ("raw", "board"):
        raise HTTPException(status_code=400, detail="view debe ser raw o board")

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
    data = session.preview_jpeg(view if view in ("raw", "board") else "raw")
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
