"""API de Ajedrank: estado en vivo (WebSocket), video, control de la partida e historial."""
from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware

from .camera import list_cameras
from . import accounts as acc_mod, cpu as cpu_mod, openings, players as pl, study, versus as vs_mod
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
    ticker = asyncio.create_task(_vs_ticker())
    yield
    ticker.cancel()
    await run_in_threadpool(session.stop)
    await run_in_threadpool(cpu_mod.close_engine)
    await run_in_threadpool(study.close_engine)


app = FastAPI(title="Ajedrank", lifespan=lifespan)


# --------------------------------------------------------------------------- #
# Seguridad para el modo online: quien entra desde fuera de este equipo (por un túnel o por la red) solo
# puede usar las partidas online; la cámara, el historial, los jugadores y el borrado quedan bloqueados.
# --------------------------------------------------------------------------- #
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
_PROXY_HEADERS = {b"x-forwarded-for", b"x-forwarded-host", b"forwarded", b"cf-connecting-ip", b"cf-ray", b"x-real-ip"}
_REMOTE_OPEN = ("/api/online", "/api/me")
_REMOTE_BLOCKED = ("/api", "/ws", "/video", "/docs", "/redoc", "/openapi.json")


def _hostname(h: str) -> str:
    h = h.strip().lower()
    if h.startswith("["):  # IPv6 literal
        return h[: h.find("]") + 1] if "]" in h else h
    return h.split(":")[0]


def scope_is_remote(scope) -> bool:
    headers = {k.lower(): v for k, v in scope.get("headers", [])}
    if any(h in headers for h in _PROXY_HEADERS):
        return True
    host = _hostname(headers.get(b"host", b"").decode("latin-1"))
    if host and host not in _LOCAL_HOSTS:
        return True
    client = scope.get("client")
    return bool(client) and client[0] not in ("127.0.0.1", "::1", "localhost", "testclient")


class RemoteGuard:
    """Middleware ASGI (cubre HTTP y WebSocket): a los visitantes remotos solo les deja `/api/online` y la web."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket") and scope_is_remote(scope):
            path = scope.get("path", "")
            if ".." in path or (path.startswith(_REMOTE_BLOCKED) and not path.startswith(_REMOTE_OPEN)):
                if scope["type"] == "websocket":
                    await receive()
                    await send({"type": "websocket.close", "code": 1008})
                else:
                    body = b'{"detail":"Acceso no permitido desde fuera de este equipo."}'
                    await send({"type": "http.response.start", "status": 403, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
                    await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


app.add_middleware(RemoteGuard)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


AJEDRANK_HTTPS = os.environ.get("AJEDRANK_HTTPS", "") in ("1", "true", "yes")  # cookie solo por https (producción)
app.add_middleware(
    SessionMiddleware, secret_key=acc_mod.load_secret(DATA_DIR), session_cookie="ajedrank_session",
    same_site="lax", https_only=AJEDRANK_HTTPS, max_age=30 * 24 * 3600,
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
    cpu.forget(game_id)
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
# --------------------------------------------------------------------------- #
# Estudio: tácticas, partidas clásicas, lecciones y explicación de jugadas
# --------------------------------------------------------------------------- #
puzzles = study.Puzzles()
study_store = study.StudyStore(DATA_DIR)
_lessons = study.load_json("lessons.json")  # solo para validar ids; el contenido se sirve con study.load_lang
_classics: dict[str, list[dict]] = {}


def _who(player: str | None) -> str:
    return player if player and player_store.get(player) else study.GUEST


class FenBody(BaseModel):
    fen: str


class ExplainBody(BaseModel):
    fen: str
    uci: str


class PuzzleResultBody(BaseModel):
    player: str | None = None
    id: str
    solved: bool


class LessonBody(BaseModel):
    player: str | None = None
    step: int = 0
    done: bool = False


def _study(fn, *a):
    try:
        return fn(*a)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/study/profile")
def study_profile(player: str | None = None):
    return {**study_store.get(_who(player)), "puzzles": len(puzzles.rows)}


@app.get("/api/study/puzzles/themes")
def study_themes():
    return {"themes": puzzles.themes()}


@app.get("/api/study/puzzles/next")
def study_next(player: str | None = None, theme: str | None = None):
    who = _who(player)
    p = puzzles.pick(study_store.get(who)["rating"], theme or None, study_store.seen(who))
    if not p:
        raise HTTPException(status_code=404, detail="No hay puzzles con ese filtro.")
    return puzzles.public(p)


@app.get("/api/study/puzzles/daily")
def study_daily():
    p = puzzles.daily(datetime.now().strftime("%Y-%m-%d"))
    if not p:
        raise HTTPException(status_code=404, detail="No hay puzzles.")
    return puzzles.public(p)


@app.post("/api/study/puzzles/result")
def study_result(body: PuzzleResultBody):
    p = puzzles.by_id.get(body.id)
    if not p:
        raise HTTPException(status_code=404, detail="Puzzle no encontrado.")
    return study_store.puzzle_result(_who(body.player), p, body.solved)


@app.get("/api/i18n/openings")
def i18n_openings():
    """Tabla nombre en español -> nombre en inglés de las aperturas (para la interfaz en inglés)."""
    return openings.names_es_to_en()


@app.get("/api/study/classics")
def study_classics(request: Request):
    lang = study.lang_of(request)
    if lang not in _classics:
        _classics[lang] = study.classic_games(lang)
    return {"games": [{k: v for k, v in g.items() if k not in ("moves", "notes")} | {"plies": len(g["moves"])} for g in _classics[lang]]}


@app.get("/api/study/classics/{gid}")
def study_classic(gid: str, request: Request):
    lang = study.lang_of(request)
    if lang not in _classics:
        _classics[lang] = study.classic_games(lang)
    g = next((g for g in _classics[lang] if g["id"] == gid), None)
    if not g:
        raise HTTPException(status_code=404, detail="Partida no encontrada.")
    return g


@app.get("/api/study/lessons")
def study_lessons(request: Request, player: str | None = None):
    return {"lessons": study.load_lang("lessons.json", study.lang_of(request)), "progress": study_store.get(_who(player))["lessons"]}


@app.post("/api/study/lessons/{lid}/progress")
def study_lesson_progress(lid: str, body: LessonBody):
    if not any(l["id"] == lid for l in _lessons):
        raise HTTPException(status_code=404, detail="Lección no encontrada.")
    return study_store.lesson_progress(_who(body.player), lid, body.step, body.done)


_tree: study.OpeningTree | None = None
_rep: dict[str, list[dict]] = {}


@app.get("/api/study/openings/explore")
def study_openings_explore(request: Request, moves: str = ""):
    global _tree
    if _tree is None:
        _tree = study.OpeningTree()
    return _tree.explore([m for m in moves.split(",") if m], study.lang_of(request))


@app.get("/api/study/openings/repertoire")
def study_repertoire(request: Request):
    lang = study.lang_of(request)
    if lang not in _rep:
        _rep[lang] = study.repertoire(lang)
    keys = ("id", "name", "eco", "side", "level", "style", "summary")
    return {"openings": [{k: o[k] for k in keys} | {"plies": len(o["moves"]), "traps": len(o["traps"])} for o in _rep[lang]]}


@app.get("/api/study/openings/repertoire/{oid}")
def study_repertoire_one(oid: str, request: Request):
    lang = study.lang_of(request)
    if lang not in _rep:
        _rep[lang] = study.repertoire(lang)
    o = next((o for o in _rep[lang] if o["id"] == oid), None)
    if not o:
        raise HTTPException(status_code=404, detail="Apertura no encontrada.")
    return o


@app.post("/api/study/eval")
def study_eval(body: FenBody):
    return _study(lambda: study.evaluate(body.fen))


@app.post("/api/study/explain")
def study_explain(body: ExplainBody):
    return _study(lambda: study.explain(body.fen, body.uci))


# --------------------------------------------------------------------------- #
# Jugar contra la CPU (sin cámara)
# --------------------------------------------------------------------------- #
cpu = cpu_mod.CpuManager(storage)


class CpuNewBody(BaseModel):
    color: str = "white"
    level: int = 3
    player_id: str | None = None  # jugador registrado que juega (si no, «Tú»)


class CpuMoveBody(BaseModel):
    uci: str


def _cpu(gid: str, fn):
    try:
        g = cpu.get(gid)
        with g.lock:
            fn(g)
            if cpu.save(g):  # acaba de terminar: se analiza en segundo plano, como las partidas con cámara
                try:
                    session.analyze(gid)
                except SessionError:
                    pass
            return g.state()
    except cpu_mod.CpuError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/cpu/levels")
def cpu_levels():
    return {"levels": cpu_mod.levels()}


@app.post("/api/cpu/new")
def cpu_new(body: CpuNewBody):
    try:
        p = player_store.get(body.player_id) if body.player_id else None
        if body.player_id and not p:
            raise cpu_mod.CpuError("Jugador no encontrado.")
        return cpu.new(body.color, body.level, p["name"] if p else "", p["id"] if p else None).state()
    except cpu_mod.CpuError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/cpu/{gid}")
def cpu_get(gid: str):
    return _cpu(gid, lambda g: None)


@app.post("/api/cpu/{gid}/move")
def cpu_move(gid: str, body: CpuMoveBody):
    return _cpu(gid, lambda g: g.play(body.uci))


@app.post("/api/cpu/{gid}/reply")
def cpu_reply(gid: str):
    return _cpu(gid, lambda g: g.cpu_move())


@app.post("/api/cpu/{gid}/undo")
def cpu_undo(gid: str):
    return _cpu(gid, lambda g: g.undo())


@app.post("/api/cpu/{gid}/resign")
def cpu_resign(gid: str):
    def f(g):
        if g.over():
            raise cpu_mod.CpuError("La partida ya terminó.")
        g.resigned = True
    return _cpu(gid, f)


# --------------------------------------------------------------------------- #
# Cuentas: inicio de sesión con Google (OAuth2 / OpenID Connect) y perfil
# --------------------------------------------------------------------------- #
from authlib.integrations.starlette_client import OAuth, OAuthError  # noqa: E402
from fastapi.responses import JSONResponse, RedirectResponse  # noqa: E402

users = acc_mod.UserStore(player_store.db, player_store, has_games=lambda pid: bool(pl.player_games(pid, player_store.list(), storage.list())))
GOOGLE_ID, GOOGLE_SECRET = os.environ.get("GOOGLE_CLIENT_ID", ""), os.environ.get("GOOGLE_CLIENT_SECRET", "")
PUBLIC_URL = os.environ.get("AJEDRANK_PUBLIC_URL", "").rstrip("/")  # p. ej. https://ajedrank.midominio.com
DEV_LOGIN = os.environ.get("AJEDRANK_DEV_LOGIN", "") in ("1", "true", "yes")  # solo para desarrollo: entrar sin Google
oauth = OAuth()
if GOOGLE_ID and GOOGLE_SECRET:
    oauth.register(
        "google", client_id=GOOGLE_ID, client_secret=GOOGLE_SECRET,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )


def current_user(request: Request) -> dict | None:
    uid = request.session.get("uid") if "session" in request.scope else None
    return users.get(uid) if uid else None


def _safe_next(n: str | None) -> str:
    return n if n and n.startswith("/") and not n.startswith("//") and "\\" not in n else "/"


def _auth_info() -> dict:
    return {"google": bool(GOOGLE_ID and GOOGLE_SECRET), "dev": DEV_LOGIN}


@app.get("/auth/google/login")
async def auth_google_login(request: Request, next: str = "/"):
    if not hasattr(oauth, "google"):
        raise HTTPException(status_code=503, detail="El inicio de sesión con Google no está configurado en este servidor.")
    request.session["next"] = _safe_next(next)
    redirect_uri = f"{PUBLIC_URL}/auth/google/callback" if PUBLIC_URL else str(request.url_for("auth_google_callback"))
    return await oauth.google.authorize_redirect(request, redirect_uri)


@app.get("/auth/google/callback", name="auth_google_callback")
async def auth_google_callback(request: Request):
    if not hasattr(oauth, "google"):
        raise HTTPException(status_code=503, detail="El inicio de sesión con Google no está configurado en este servidor.")
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError as e:
        raise HTTPException(status_code=400, detail=f"No se pudo iniciar sesión con Google ({e.error}).") from e
    info = token.get("userinfo") or {}
    if not info.get("email_verified", False):
        raise HTTPException(status_code=400, detail="Tu cuenta de Google no tiene el correo verificado.")
    try:
        u = await run_in_threadpool(users.login, str(info.get("sub", "")), str(info.get("email", "")), str(info.get("name", "")), info.get("picture"))
    except acc_mod.AccountError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    nxt = _safe_next(request.session.pop("next", "/"))
    request.session.clear()  # sesión nueva al entrar (evita fijación de sesión)
    request.session["uid"] = u["id"]
    return RedirectResponse(nxt, status_code=303)


class DevLoginBody(BaseModel):
    email: str
    name: str = ""


@app.post("/auth/dev")
def auth_dev(body: DevLoginBody, request: Request):
    """Entrar sin Google, solo si AJEDRANK_DEV_LOGIN=1 y desde este mismo equipo (para probar la interfaz)."""
    if not DEV_LOGIN or _remote(request):
        raise HTTPException(status_code=404)
    try:
        u = users.login("dev:" + body.email.strip().lower(), body.email.strip().lower(), body.name.strip())
    except acc_mod.AccountError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    request.session.clear()
    request.session["uid"] = u["id"]
    return {"user": users.public(u, own=True)}


@app.post("/auth/logout")
def auth_logout(request: Request):
    request.session.clear()
    return {"ok": True}


@app.get("/api/me")
def me_get(request: Request):
    u = current_user(request)
    return {"user": users.public(u, own=True) if u else None, "auth": _auth_info()}


class MeBody(BaseModel):
    username: str | None = None
    bio: str | None = None
    country: str | None = None


def _need_user(request: Request) -> dict:
    u = current_user(request)
    if not u:
        raise HTTPException(status_code=401, detail="Inicia sesión.")
    return u


@app.patch("/api/me")
def me_update(body: MeBody, request: Request):
    u = _need_user(request)
    try:
        return {"user": users.public(users.update(u["id"], body.username, body.bio, body.country), own=True)}
    except acc_mod.AccountError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.delete("/api/me")
def me_delete(request: Request):
    u = _need_user(request)
    cur = session.game()
    if cur and session.mode == "playing" and u["player_id"] in (cur.get("white_id"), cur.get("black_id")):
        raise HTTPException(status_code=400, detail="Estás en la partida en curso.")
    users.delete(u["id"])
    request.session.clear()
    return {"ok": True}


@app.get("/api/me/profile")
def me_profile(request: Request):
    """Estadísticas del jugador de la cuenta (lo mismo que ve cualquiera en «Jugadores», pero accesible desde fuera)."""
    u = _need_user(request)
    games, plist = _all_games(), player_store.list()
    return {"user": users.public(u, own=True), **pl.detail(u["player_id"], plist, games, pl.compute(plist, games))}


class ClaimBody(BaseModel):
    player_id: str


@app.post("/api/me/claim")
def me_claim(body: ClaimBody, request: Request):
    """Asocia un jugador que ya existía a tu cuenta. Solo desde el equipo del anfitrión o siendo administrador."""
    u = _need_user(request)
    if _remote(request) and not u.get("is_admin"):
        raise HTTPException(status_code=403, detail="Solo el anfitrión puede reclamar jugadores existentes.")
    try:
        return {"user": users.public(users.claim(u["id"], body.player_id), own=True)}
    except acc_mod.AccountError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


# --------------------------------------------------------------------------- #
# Jugar contra otra persona: en el mismo PC o por internet (enlace, código y lobby)
# --------------------------------------------------------------------------- #
versus = vs_mod.VersusManager(storage)


def _ip(request: Request) -> str:
    h = request.headers
    return (h.get("cf-connecting-ip") or (h.get("x-forwarded-for") or "").split(",")[0].strip()
            or (request.client.host if request.client else "?"))


def _remote(request: Request) -> bool:
    return scope_is_remote(request.scope)


def _vs_persist(m: vs_mod.Match) -> None:
    """Guarda la partida (y la analiza al terminar). Se llama con el candado de la partida tomado."""
    if versus.save(m):
        try:
            session.analyze(m.id)
        except SessionError:
            pass


def _vs_sync(m: vs_mod.Match) -> None:
    with m.lock:
        was = m.status
        m.tick()
        if m.status != was:
            m.touch()
        _vs_persist(m)


async def _vs_ticker() -> None:
    """Cierra por tiempo agotado las partidas en las que nadie está mirando."""
    while True:
        await asyncio.sleep(5)
        for m in list(versus.matches.values()):
            if m.status == "active" and m.clock:
                await run_in_threadpool(_vs_sync, m)


def _vs_err(e: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(e))


def _identity(request: Request, name: str, player_id: str | None, allow_player: str | None = None, prefer_user: bool = True) -> tuple[str, str | None]:
    """Nombre y jugador registrado de quien actúa.
    - Con sesión iniciada, es su cuenta (no puede hacerse pasar por otro jugador; solo el anfitrión local elige libremente).
    - Sin sesión, quien entra desde fuera solo puede ser invitado, salvo invitación directa (`allow_player`)."""
    u = current_user(request) if prefer_user else None
    if u and u.get("player_id") and (not player_id or player_id == u["player_id"] or _remote(request)):
        if player_id and player_id != u["player_id"]:
            raise HTTPException(status_code=403, detail="Con tu sesión iniciada juegas como tu propia cuenta.")
        return u["username"], u["player_id"]
    if player_id:
        p = player_store.get(player_id)
        if not p:
            raise HTTPException(status_code=400, detail="Jugador no encontrado.")
        if _remote(request) and player_id != allow_player:
            raise HTTPException(status_code=403, detail="Los jugadores registrados solo pueden jugar desde el equipo del anfitrión, o por invitación directa.")
        return p["name"], p["id"]
    return name, None


def _acting_player(request: Request, player_id: str | None) -> str | None:
    """Jugador registrado que figura en la presencia/lobby: el de la cuenta, o el elegido si es el equipo del anfitrión."""
    u = current_user(request)
    if u and u.get("player_id"):
        return u["player_id"]
    return None if _remote(request) else (player_id if player_id and player_store.get(player_id) else None)


class VsNewBody(BaseModel):
    mode: str = "online"  # "online" | "local"
    name: str = ""
    player_id: str | None = None
    color: str = "random"
    clock: dict | None = None
    ranked: bool = False
    public: bool = False
    to: str | None = None  # clave de presencia del jugador desafiado («p:<id>» o «g:<nombre>»)
    best_of: int = 1
    opponent_name: str = ""  # modo local: el jugador de negras
    opponent_id: str | None = None


class VsJoinBody(BaseModel):
    name: str = ""
    player_id: str | None = None


class VsMoveBody(BaseModel):
    token: str = ""
    uci: str = ""


class VsActBody(BaseModel):
    token: str = ""
    color: str | None = None  # modo local: de qué bando
    action: str | None = None  # tablas: offer | accept | decline


class PresenceBody(BaseModel):
    name: str = ""
    player_id: str | None = None


def _vs(mid: str, token: str | None, fn=None):
    try:
        m = versus.get(mid)
        with m.lock:
            if fn:
                fn(m)
                m.touch()
            _vs_persist(m)
            return m.state(token)
    except vs_mod.VersusError as e:
        raise _vs_err(e) from e


@app.get("/api/online/whoami")
def online_whoami(request: Request):
    return {"remote": _remote(request)}


@app.get("/api/online/players")
def online_players(request: Request):
    """Jugadores registrados para elegir (solo desde este equipo)."""
    if _remote(request):
        return {"players": []}
    return {"players": [{"id": p["id"], "name": p["name"]} for p in player_store.list()]}


@app.post("/api/online/presence")
def online_presence(body: PresenceBody, request: Request):
    return {"key": versus.beat(body.name, _acting_player(request, body.player_id))}


@app.get("/api/online/lobby")
def online_lobby(request: Request, name: str = "", player_id: str | None = None):
    pid = _acting_player(request, player_id)
    u = current_user(request)
    key = versus.beat(u["username"] if (u and pid == u["player_id"]) else name, pid)
    return {**versus.lobby(key), "me": key}


@app.post("/api/online/new")
def online_new(body: VsNewBody, request: Request):
    remote = _remote(request)
    if body.mode == "local" and remote:
        raise HTTPException(status_code=403, detail="El modo «mismo PC» solo está disponible en el equipo del anfitrión.")
    try:
        versus.rate_limit("new:" + _ip(request), 20)
        invited = body.to[2:] if (body.to or "").startswith("p:") else None
        # quien crea un desafío desde fuera es siempre invitado
        name, pid = _identity(request, body.name, body.player_id, prefer_user=body.mode != "local")
        if body.mode == "local":
            oname, oid = _identity(request, body.opponent_name, body.opponent_id, prefer_user=False)
            m, token = versus.new(mode="local", name=name or "Blancas", player_id=pid, clock=body.clock, ranked=body.ranked,
                                  best_of=body.best_of, opponent_name=oname or "Negras", opponent_id=oid)
        else:
            if invited and not player_store.get(invited):
                raise vs_mod.VersusError("El jugador desafiado no existe.")
            m, token = versus.new(mode="online", name=name or "Invitado", player_id=pid, color=body.color, clock=body.clock,
                                  ranked=body.ranked, public=body.public, to_key=body.to, best_of=body.best_of)
        return {"token": token, "state": m.state(token)}
    except vs_mod.VersusError as e:
        raise _vs_err(e) from e


@app.get("/api/online/code/{code}")
def online_code(code: str, request: Request):
    try:
        versus.rate_limit("code:" + _ip(request), 40)
        return versus.by_code(code).public_info()
    except vs_mod.VersusError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@app.get("/api/online/{mid}")
def online_state(mid: str, token: str = ""):
    return _vs(mid, token or None)


@app.post("/api/online/{mid}/join")
def online_join(mid: str, body: VsJoinBody, request: Request):
    try:
        versus.rate_limit("join:" + _ip(request), 30)
        m = versus.get(mid)
        allow = m.to_key[2:] if (m.to_key or "").startswith("p:") else None
        name, pid = _identity(request, body.name, body.player_id, allow_player=allow)
        m, token = versus.join(mid, name or "Invitado", pid)
        return {"token": token, "state": m.state(token)}
    except vs_mod.VersusError as e:
        raise _vs_err(e) from e


@app.post("/api/online/{mid}/move")
def online_move(mid: str, body: VsMoveBody):
    return _vs(mid, body.token, lambda m: m.play(body.token, body.uci))


@app.post("/api/online/{mid}/resign")
def online_resign(mid: str, body: VsActBody):
    return _vs(mid, body.token, lambda m: m.resign(body.token, body.color))


@app.post("/api/online/{mid}/draw")
def online_draw(mid: str, body: VsActBody):
    def f(m: vs_mod.Match):
        if body.action == "accept":
            m.answer_draw(body.token, True, body.color)
        elif body.action == "decline":
            m.answer_draw(body.token, False, body.color)
        else:
            m.offer_draw(body.token, body.color)
    return _vs(mid, body.token, f)


@app.post("/api/online/{mid}/abort")
def online_abort(mid: str, body: VsActBody):
    return _vs(mid, body.token, lambda m: m.abort(body.token))


@app.post("/api/online/{mid}/cancel")
def online_cancel(mid: str, body: VsActBody):
    return _vs(mid, body.token, lambda m: versus.cancel(mid, body.token))


@app.post("/api/online/{mid}/next")
def online_next(mid: str, body: VsActBody):
    try:
        n = versus.next_game(mid, body.token)
        return n.state(body.token)
    except vs_mod.VersusError as e:
        raise _vs_err(e) from e


@app.websocket("/api/online/ws/{mid}")
async def online_ws(sock: WebSocket, mid: str, token: str = ""):
    """Empuja el estado de la partida cuando cambia (y cada pocos segundos, para resincronizar el reloj)."""
    await sock.accept()
    try:
        m = versus.get(mid)
    except vs_mod.VersusError as e:
        await sock.send_json({"error": str(e)})
        await sock.close()
        return

    async def reader():
        while True:
            await sock.receive_text()

    rtask = asyncio.create_task(reader())
    last, sent_at = -1, 0.0
    try:
        while True:
            await run_in_threadpool(_vs_sync, m)
            if m.version != last or asyncio.get_running_loop().time() - sent_at > 5:
                await sock.send_json(m.state(token or None))
                last, sent_at = m.version, asyncio.get_running_loop().time()
            done, _ = await asyncio.wait({rtask}, timeout=0.4)
            if rtask in done:
                break
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        rtask.cancel()


if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
