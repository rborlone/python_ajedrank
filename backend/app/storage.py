"""Persistencia de partidas: una carpeta por partida con game.json y capturas JPEG."""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import threading
from datetime import datetime
from pathlib import Path

import chess
import chess.pgn

from . import openings

_ID_RE = re.compile(r"^[0-9]{8}-[0-9]{6}(-[0-9]+)?$")
_SNAP_RE = re.compile(r"^(snap|alert)_[0-9]+\.jpg$")


def valid_id(game_id: str) -> bool:
    return bool(_ID_RE.match(game_id))


def valid_snap(name: str) -> bool:
    return bool(_SNAP_RE.match(name))


class Storage:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def new_id(self) -> str:
        base = datetime.now().strftime("%Y%m%d-%H%M%S")
        gid, n = base, 1
        while (self.root / gid).exists():
            n += 1
            gid = f"{base}-{n}"
        return gid

    def path(self, game_id: str) -> Path:
        if not valid_id(game_id):
            raise ValueError("id de partida inválido")
        return self.root / game_id

    def save(self, rec: dict) -> None:
        d = self.path(rec["id"])
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / "game.json.tmp"
        with self._lock:
            tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, d / "game.json")

    def save_image(self, game_id: str, name: str, jpeg: bytes) -> None:
        if not valid_snap(name):
            raise ValueError("nombre de captura inválido")
        d = self.path(game_id)
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(jpeg)

    def load(self, game_id: str) -> dict | None:
        f = self.path(game_id) / "game.json"
        if not f.exists():
            return None
        return json.loads(f.read_text(encoding="utf-8"))

    def list(self) -> list[dict]:
        out = []
        for d in sorted(self.root.iterdir(), reverse=True):
            f = d / "game.json"
            if not (d.is_dir() and valid_id(d.name) and f.exists()):
                continue
            try:
                r = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if "opening" not in r:
                openings.annotate_game(r)  # partidas antiguas, guardadas antes de reconocer aperturas
            out.append({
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
                "vs": r.get("vs", "human"),  # "human" (tablero físico) o "cpu"
                "cpu": r.get("cpu"),
                "opening": r.get("opening"),
                "clock": r.get("clock"),
                "accuracy": (r.get("analysis") or {}).get("accuracy"),
                "moves": len(r.get("moves", [])),
                "alerts": sum(1 for e in r.get("log", []) if e.get("type") == "alert"),
            })
        return out

    def delete(self, game_id: str) -> bool:
        d = self.path(game_id)
        if not d.exists():
            return False
        shutil.rmtree(d)
        return True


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
