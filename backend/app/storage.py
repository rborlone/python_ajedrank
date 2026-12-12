"""Persistencia de partidas: SQLite para el registro de cada partida y archivos JPEG para las capturas de la cámara."""
from __future__ import annotations

import io
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

import chess
import chess.pgn
from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert

from . import db as db_mod, openings
from .db import games

_ID_RE = re.compile(r"^[0-9]{8}-[0-9]{6}(-[0-9]+)?$")
_SNAP_RE = re.compile(r"^(snap|alert)_[0-9]+\.jpg$")


def valid_id(game_id: str) -> bool:
    return bool(_ID_RE.match(game_id))


def valid_snap(name: str) -> bool:
    return bool(_SNAP_RE.match(name))


def summarize(rec: dict) -> dict:
    """Lo que muestra el historial de una partida (sin sus jugadas ni su registro)."""
    r = dict(rec)
    if "opening" not in r:
        openings.annotate_game(r)  # partidas antiguas, guardadas antes de reconocer aperturas
    return {
        "id": r["id"],
        "started_at": r.get("started_at"),
        "ended_at": r.get("ended_at"),
        "result": r.get("result", "*"),
        "termination": r.get("termination"),
        "white": r.get("white", ""),
        "black": r.get("black", ""),
        "white_id": r.get("white_id"),
        "black_id": r.get("black_id"),
        "ranked": bool(r.get("ranked")),
        "vs": r.get("vs", "human"),  # "human" (tablero físico), "cpu", "local" u "online"
        "cpu": r.get("cpu"),
        "opening": r.get("opening"),
        "clock": r.get("clock"),
        "accuracy": (r.get("analysis") or {}).get("accuracy"),
        "moves": len(r.get("moves", [])),
        "alerts": sum(1 for e in r.get("log", []) if e.get("type") == "alert"),
    }


def game_row(rec: dict) -> dict:
    """Fila de la tabla `games` para una partida."""
    sm = summarize(rec)
    return {
        "id": rec["id"], "started_at": rec.get("started_at"), "vs": sm["vs"], "ranked": sm["ranked"],
        "white_id": rec.get("white_id"), "black_id": rec.get("black_id"), "result": sm["result"],
        "summary": json.dumps(sm, ensure_ascii=False), "data": json.dumps(rec, ensure_ascii=False),
    }


class Storage:
    """Partidas en SQLite (tabla `games`); las capturas de la cámara siguen en `<carpeta>/<id>/snap_N.jpg`."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = db_mod.open_db(self.root)

    def _exists(self, gid: str) -> bool:
        if (self.root / gid).exists():
            return True
        with self.db.engine.connect() as c:
            return c.execute(select(games.c.id).where(games.c.id == gid)).first() is not None

    def new_id(self) -> str:
        base = datetime.now().strftime("%Y%m%d-%H%M%S")
        gid, n = base, 1
        while self._exists(gid):
            n += 1
            gid = f"{base}-{n}"
        return gid

    def path(self, game_id: str) -> Path:
        """Carpeta de capturas de la partida."""
        if not valid_id(game_id):
            raise ValueError("id de partida inválido")
        return self.root / game_id

    def save(self, rec: dict) -> None:
        if not valid_id(rec["id"]):
            raise ValueError("id de partida inválido")
        row = game_row(rec)
        stmt = insert(games).values(**row)
        stmt = stmt.on_conflict_do_update(index_elements=[games.c.id], set_={k: v for k, v in row.items() if k != "id"})
        with self.db.engine.begin() as c:
            c.execute(stmt)

    def save_image(self, game_id: str, name: str, jpeg: bytes) -> None:
        if not valid_snap(name):
            raise ValueError("nombre de captura inválido")
        d = self.path(game_id)
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(jpeg)

    def load(self, game_id: str) -> dict | None:
        if not valid_id(game_id):
            raise ValueError("id de partida inválido")
        with self.db.engine.connect() as c:
            data = c.execute(select(games.c.data).where(games.c.id == game_id)).scalar()
        return json.loads(data) if data else None

    def list(self) -> list[dict]:
        with self.db.engine.connect() as c:
            rows = c.execute(select(games.c.summary).order_by(games.c.id.desc())).scalars().all()
        return [json.loads(r) for r in rows]

    def delete(self, game_id: str) -> bool:
        if not valid_id(game_id):
            raise ValueError("id de partida inválido")
        with self.db.engine.begin() as c:
            found = c.execute(delete(games).where(games.c.id == game_id)).rowcount > 0
        d = self.path(game_id)
        if d.exists():
            shutil.rmtree(d)
            found = True
        return found


def to_pgn(rec: dict) -> str:
    game = chess.pgn.Game()
    game.headers["Event"] = "Ajedrank"
    game.headers["Site"] = "Ajedrank (web)" if rec.get("vs") in ("cpu", "local", "online") else "Tablero físico"
    if rec.get("vs") == "cpu":  # cabeceras estándar PGN: quién es el programa
        game.headers["BlackType" if rec["human"] == "white" else "WhiteType"] = "program"
        game.headers["WhiteType" if rec["human"] == "white" else "BlackType"] = "human"
    game.headers["Date"] = (rec.get("started_at") or "????-??-??")[:10].replace("-", ".")
    game.headers["White"] = rec.get("white") or "Blancas"
    game.headers["Black"] = rec.get("black") or "Negras"
    game.headers["Result"] = rec.get("result", "*")
    if rec.get("clock"):
        c = rec["clock"]
        game.headers["TimeControl"] = f"{int(c['base'])}+{int(c['inc'])}" if c.get("base") else "-"
    if rec.get("opening"):
        game.headers["ECO"] = rec["opening"]["eco"]
        game.headers["Opening"] = rec["opening"]["name"]
    node = game
    board = chess.Board()
    for m in rec.get("moves", []):
        mv = chess.Move.from_uci(m["uci"])
        node = node.add_variation(mv)
        board.push(mv)
        clk = (m.get("clock") or {}).get(m.get("color"))
        if clk is not None:
            node.set_clock(float(clk))
    out = io.StringIO()
    print(game, file=out, end="\n\n")
    return out.getvalue()
