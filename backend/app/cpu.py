"""Partidas contra la CPU (Stockfish con fuerza limitada). No usa la cámara: se juega en la web."""
from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

import chess
import chess.engine

from . import analysis, openings
from .storage import Storage
from .tracker import san_es

# nivel -> (nombre, ELO aproximado, ajustes del motor)
#   elo: usa UCI_LimitStrength (Stockfish solo admite 1320-3190); los niveles bajos usan Skill Level 0,
#   poca profundidad y alguna jugada al azar para que un principiante pueda ganar.
LEVELS: dict[int, dict] = {
    1: {"name": "Principiante", "elo": 800, "depth": 1, "skill": 0, "random": 0.35},
    2: {"name": "Fácil", "elo": 1100, "depth": 2, "skill": 0, "random": 0.12},
    3: {"name": "Club", "elo": 1400, "uci_elo": 1400, "time": 0.15},
    4: {"name": "Intermedio", "elo": 1700, "uci_elo": 1700, "time": 0.25},
    5: {"name": "Avanzado", "elo": 2000, "uci_elo": 2000, "time": 0.4},
    6: {"name": "Experto", "elo": 2400, "uci_elo": 2400, "time": 0.6},
    7: {"name": "Máximo", "elo": 3190, "time": 1.0},
}
MAX_GAMES = 20


class CpuError(Exception):
    pass


def levels() -> list[dict]:
    return [{"level": k, "name": v["name"], "elo": v["elo"]} for k, v in LEVELS.items()]


_engine: chess.engine.SimpleEngine | None = None
_engine_lock = threading.Lock()


def _get_engine(path: str) -> chess.engine.SimpleEngine:
    """Motor compartido y siempre abierto: arrancar Stockfish en cada jugada tardaba ~0,7 s."""
    global _engine
    if _engine is None:
        _engine = analysis._open(path)
    return _engine


def close_engine() -> None:
    global _engine
    with _engine_lock:
        if _engine is not None:
            try:
                _engine.quit()
            except Exception:  # noqa: BLE001
                pass
            _engine = None


def pick_move(board: chess.Board, level: int) -> chess.Move:
    global _engine
    cfg = LEVELS[level]
    if cfg.get("random") and random.random() < cfg["random"]:
        return random.choice(list(board.legal_moves))
    path = analysis.engine_path()
    if not path:
        raise CpuError("Stockfish no está instalado.")
    with _engine_lock:
        for attempt in (1, 2):
            try:
                eng = _get_engine(path)
                # siempre se fijan las tres opciones, porque el motor se comparte entre niveles
                eng.configure({"Skill Level": cfg.get("skill", 20), "UCI_LimitStrength": "uci_elo" in cfg,
                               **({"UCI_Elo": cfg["uci_elo"]} if "uci_elo" in cfg else {})})
                limit = chess.engine.Limit(depth=cfg["depth"]) if "depth" in cfg else chess.engine.Limit(time=cfg["time"])
                return eng.play(board, limit).move  # type: ignore[return-value]
            except (chess.engine.EngineError, chess.engine.EngineTerminatedError, OSError):
                _engine = None  # el motor murió: se reabre una vez
                if attempt == 2:
                    raise CpuError("El motor de ajedrez dejó de responder.")
    raise CpuError("El motor de ajedrez dejó de responder.")


@dataclass
class CpuGame:
    id: str
    human: bool  # True = el humano juega con blancas
    level: int
    board: chess.Board = field(default_factory=chess.Board)
    moves: list[dict] = field(default_factory=list)
    resigned: bool = False
    human_name: str = "Tú"
    human_id: str | None = None
    started: float = field(default_factory=time.time)  # época, para el tiempo de cada jugada
    ended_at: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def _push(self, move: chess.Move, by: str) -> None:
        san = self.board.san(move)
        color = "white" if self.board.turn else "black"
        self.board.push(move)
        ply = len(self.moves) + 1
        self.moves.append({"ply": ply, "number": (ply + 1) // 2, "color": color, "by": by, "uci": move.uci(), "san": san,
                           "san_es": san_es(san), "fen": self.board.fen(), "check": self.board.is_check(),
                           "t": round(time.time() - self.started, 1)})

    def human_turn(self) -> bool:
        return self.board.turn == self.human

    def cpu_move(self) -> None:
        if self.board.outcome(claim_draw=True) is None and not self.human_turn():
            self._push(pick_move(self.board, self.level), "cpu")

    def play(self, uci: str) -> None:
        if self.over() or not self.human_turn():
            raise CpuError("No es tu turno.")
        try:
            move = chess.Move.from_uci(uci)
        except ValueError as e:
            raise CpuError("Jugada inválida.") from e
        if move not in self.board.legal_moves:
            raise CpuError("Jugada ilegal.")
        self._push(move, "human")  # la respuesta de la CPU se pide aparte (cpu_move), para ver tu jugada al instante

    def undo(self) -> None:
        """Deshace tu última jugada y la respuesta de la CPU (o solo la CPU si te tocaba a ti)."""
        if self.over():
            raise CpuError("La partida ya terminó.")
        if not any(m["by"] == "human" for m in self.moves):
            raise CpuError("Todavía no has jugado.")
        while True:
            self.board.pop()
            if self.moves.pop()["by"] == "human":
                break
        self.resigned = False

    def over(self) -> bool:
        return self.resigned or self.board.outcome(claim_draw=True) is not None

    def result(self) -> tuple[str, str | None]:
        if self.resigned:
            return ("0-1" if self.human else "1-0"), "abandono"
        out = self.board.outcome(claim_draw=True)
        if out is None:
            return "*", None
        names = {
            chess.Termination.CHECKMATE: "jaque mate", chess.Termination.STALEMATE: "ahogado",
            chess.Termination.INSUFFICIENT_MATERIAL: "material insuficiente",
            chess.Termination.FIVEFOLD_REPETITION: "repetición", chess.Termination.THREEFOLD_REPETITION: "repetición",
            chess.Termination.SEVENTYFIVE_MOVES: "regla de los 75 movimientos", chess.Termination.FIFTY_MOVES: "regla de los 50 movimientos",
        }
        return out.result(), names.get(out.termination, "tablas")

    def cpu_name(self) -> str:
        cfg = LEVELS[self.level]
        return f"CPU {cfg['name']} (~{cfg['elo']})"

    def record(self) -> dict:
        """La partida en el mismo formato que las de la cámara (game.json), marcada como «vs CPU»."""
        res, term = self.result()
        me, cpu = (self.human_name, self.cpu_name()) if self.human else (self.cpu_name(), self.human_name)
        rec = {
            "id": self.id,
            "started_at": datetime.fromtimestamp(self.started).isoformat(timespec="seconds"),
            "ended_at": self.ended_at,
            "white": me, "black": cpu,
            "white_id": self.human_id if self.human else None,
            "black_id": None if self.human else self.human_id,
            "ranked": False,  # el ELO es solo para partidas entre personas
            "vs": "cpu", "cpu": {"level": self.level, "name": LEVELS[self.level]["name"], "elo": LEVELS[self.level]["elo"]},
            "human": "white" if self.human else "black",
            "result": res, "termination": term,
            "moves": self.moves, "log": [],
        }
        openings.annotate_game(rec)
        return rec

    def state(self) -> dict:
        legal: dict[str, list[str]] = {}
        if not self.over() and self.human_turn():
            for m in self.board.legal_moves:
                legal.setdefault(chess.square_name(m.from_square), []).append(m.uci()[2:])
        res, term = self.result()
        cfg = LEVELS[self.level]
        return {
            "id": self.id,
            "fen": self.board.fen(),
            "human": "white" if self.human else "black",
            "level": self.level, "level_name": cfg["name"], "elo": cfg["elo"],
            "moves": self.moves,
            "turn": "white" if self.board.turn else "black",
            "your_turn": self.human_turn() and not self.over(),
            "cpu_pending": not self.human_turn() and not self.over(),
            "legal": legal,
            "check": self.board.is_check(),
            "last_uci": self.moves[-1]["uci"] if self.moves else None,
            "over": self.over(), "result": res, "termination": term,
            "winner": ("you" if (res == "1-0") == self.human else "cpu") if res in ("1-0", "0-1") else ("draw" if res != "*" else None),
        }


class CpuManager:
    def __init__(self, storage: Storage) -> None:
        self.storage = storage
        self.games: dict[str, CpuGame] = {}
        self._lock = threading.Lock()

    def new(self, color: str, level: int, human_name: str = "", human_id: str | None = None) -> CpuGame:
        if analysis.engine_path() is None:
            raise CpuError("Stockfish no está instalado.")
        if level not in LEVELS:
            raise CpuError("Nivel inválido.")
        if color not in ("white", "black", "random"):
            raise CpuError("Color inválido.")
        human = random.choice([True, False]) if color == "random" else color == "white"
        with self._lock:
            gid = self.storage.new_id()
            n = 1
            while gid in self.games:  # dos partidas en el mismo segundo, aún sin guardar
                n += 1
                gid = f"{self.storage.new_id()}-{n}"
            g = CpuGame(gid, human, level, human_name=human_name.strip()[:30] or "Tú", human_id=human_id)
            while len(self.games) >= MAX_GAMES:
                self.games.pop(next(iter(self.games)))
            self.games[gid] = g
        return g

    def get(self, gid: str) -> CpuGame:
        g = self.games.get(gid)
        if g:
            return g
        g = self._load(gid)  # el servidor se reinició: se recupera de disco
        if not g:
            raise CpuError("Partida no encontrada.")
        with self._lock:
            return self.games.setdefault(gid, g)

    def _load(self, gid: str) -> CpuGame | None:
        try:
            rec = self.storage.load(gid)
        except ValueError:
            return None
        if not rec or rec.get("vs") != "cpu":
            return None
        human = rec["human"] == "white"
        g = CpuGame(gid, human, int(rec["cpu"]["level"]), human_name=rec["white" if human else "black"],
                    human_id=rec.get("white_id" if human else "black_id"),
                    started=datetime.fromisoformat(rec["started_at"]).timestamp())
        for m in rec["moves"]:
            g.board.push_uci(m["uci"])
        g.moves = rec["moves"]
        g.resigned = rec.get("termination") == "abandono"
        g.ended_at = rec.get("ended_at")
        return g

    def save(self, g: CpuGame) -> dict | None:
        """Guarda la partida (si ya hay jugadas). Devuelve el registro cuando acaba de terminar."""
        if not g.moves:
            return None
        just_ended = g.over() and g.ended_at is None
        if just_ended:
            g.ended_at = datetime.now().isoformat(timespec="seconds")
        rec = g.record()
        self.storage.save(rec)
        return rec if just_ended else None

    def forget(self, gid: str) -> None:
        self.games.pop(gid, None)
