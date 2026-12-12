"""Partidas entre dos personas, sin cámara: en el mismo PC («local») o por internet («online»).

Una partida («match») la crea alguien y la juegan dos participantes. En modo local, quien la crea controla
las dos piezas; en modo online, cada participante tiene un *token* secreto que solo conoce su navegador, y la
partida se une con un enlace o un código. Varias partidas seguidas forman un *match* (mejor de 1, 3 o 5) en el
que se alternan los colores. Las partidas se guardan en el historial como las demás (ELO incluido si son ranked).
"""
from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

import chess

from . import openings
from .clock import ChessClock, other
from .storage import Storage
from .tracker import san_es

CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sin 0/O, 1/I/L
MAX_MATCHES = 300
OPEN_TTL = 30 * 60  # un desafío sin aceptar caduca a los 30 minutos
OVER_TTL = 6 * 3600  # las partidas terminadas salen de la memoria (siguen en el historial)
IDLE_TTL = 3 * 3600  # una partida activa sin jugadas durante tanto tiempo se da por abandonada
PRESENCE_TTL = 45  # «en línea» = vio actividad en los últimos 45 s
MAX_CLOCK_MIN, MAX_INC_S = 180, 180
NAME_LEN = 24


class VersusError(Exception):
    pass


def _name(s: str | None, default: str) -> str:
    s = " ".join((s or "").split())[:NAME_LEN]
    return s or default


@dataclass
class Participant:
    name: str
    player_id: str | None = None  # jugador registrado (si no, invitado)
    token: str = field(default_factory=lambda: secrets.token_urlsafe(16))

    @property
    def key(self) -> str:
        return f"p:{self.player_id}" if self.player_id else f"g:{self.name.lower()}"


@dataclass
class Match:
    id: str
    code: str
    mode: str  # "local" | "online"
    host: Participant
    host_color: str  # color del anfitrión en esta partida
    guest: Participant | None = None
    status: str = "open"  # open (esperando rival) | active | over | cancelled
    public: bool = False  # aparece en el lobby
    to_key: str | None = None  # desafío directo a un jugador (clave de presencia)
    ranked: bool = False
    clock_cfg: tuple[float, float] | None = None  # (base_s, inc_s)
    series: dict = field(default_factory=lambda: {"id": "", "best_of": 1, "game": 1, "score": {"host": 0.0, "guest": 0.0}})
    next_id: str | None = None
    board: chess.Board = field(default_factory=chess.Board)
    moves: list[dict] = field(default_factory=list)
    clock: ChessClock | None = None
    resigned: str | None = None  # color que se rindió
    agreed_draw: bool = False
    aborted: bool = False
    draw_offer: str | None = None  # color que ofreció tablas
    flagged: str | None = None
    created: float = field(default_factory=time.time)
    started: float = field(default_factory=time.time)
    last_move_at: float = field(default_factory=time.time)
    ended_at: str | None = None
    saved: bool = False
    saved_version: int = -1
    version: int = 0
    lock: threading.RLock = field(default_factory=threading.RLock)

    # ----------------------------------------------------------------- roles
    @property
    def guest_color(self) -> str:
        return other(self.host_color)

    def participant(self, color: str) -> Participant | None:
        return self.host if color == self.host_color else self.guest

    def role(self, token: str | None) -> str | None:
        """'host' | 'guest' | 'both' (mismo PC) | None."""
        if not token:
            return None
        if self.mode == "local":
            return "both" if secrets.compare_digest(token, self.host.token) else None
        if secrets.compare_digest(token, self.host.token):
            return "host"
        if self.guest and secrets.compare_digest(token, self.guest.token):
            return "guest"
        return None

    def color_of(self, token: str | None) -> str | None:
        r = self.role(token)
        return None if r in (None, "both") else (self.host_color if r == "host" else self.guest_color)

    def controls(self, token: str | None, color: str) -> bool:
        r = self.role(token)
        return r == "both" or self.color_of(token) == color

    # ------------------------------------------------------------------ juego
    def turn_color(self) -> str:
        return "white" if self.board.turn else "black"

    def activate(self) -> None:
        self.status = "active"
        self.started = self.last_move_at = time.time()
        if self.clock_cfg and self.clock_cfg[0] > 0:
            self.clock = ChessClock(self.clock_cfg[0], self.clock_cfg[1])
            self.clock.running = False  # corre desde la primera jugada de las blancas

    def touch(self) -> None:
        self.version += 1

    def tick(self) -> None:
        """Cierra la partida si se acabó el tiempo de quien tiene el turno."""
        if self.status != "active" or not self.clock:
            return
        if self.clock.tick(time.monotonic()):
            self.flagged = self.clock.flagged
            self.finish()

    def play(self, token: str | None, uci: str) -> None:
        self.tick()
        if self.status != "active" or self.over():
            raise VersusError("La partida no está en juego.")
        color = self.turn_color()
        if not self.controls(token, color):
            raise VersusError("No es tu turno.")
        try:
            move = chess.Move.from_uci(uci)
        except ValueError as e:
            raise VersusError("Jugada inválida.") from e
        if move not in self.board.legal_moves:
            raise VersusError("Jugada ilegal.")
        san = self.board.san(move)
        now_m, now_w = time.monotonic(), time.time()
        self.board.push(move)
        ply = len(self.moves) + 1
        rec = {"ply": ply, "number": (ply + 1) // 2, "color": color, "by": "human", "uci": move.uci(), "san": san,
               "san_es": san_es(san), "fen": self.board.fen(), "check": self.board.is_check(),
               "t": round(now_w - self.started, 1)}
        if self.clock:
            if ply == 1:  # las blancas no gastan reloj antes de su primera jugada: empieza a correr el de las negras
                self.clock.turn, self.clock._t, self.clock.running = "black", now_m, True
            else:
                self.clock.moved(color, now_m, now_m)
            rec["clock"] = self.clock.times(now_m)
        self.moves.append(rec)
        self.draw_offer = None
        self.last_move_at = now_w
        if self.board.outcome(claim_draw=True) is not None:
            self.finish()

    def resign(self, token: str | None, color: str | None = None) -> None:
        self.tick()
        if self.status != "active" or self.over():
            raise VersusError("La partida no está en juego.")
        c = self.color_of(token) or color or self.turn_color()
        if c not in ("white", "black") or not self.controls(token, c):
            raise VersusError("No puedes rendir por ese bando.")
        self.resigned = c
        self.finish()

    def offer_draw(self, token: str | None, color: str | None = None) -> None:
        self.tick()
        if self.status != "active" or self.over():
            raise VersusError("La partida no está en juego.")
        c = self.color_of(token) or color or self.turn_color()
        if c not in ("white", "black") or not self.controls(token, c):
            raise VersusError("No puedes ofrecer tablas por ese bando.")
        if self.draw_offer == c:
            return
        if self.draw_offer == other(c):  # el rival ya había ofrecido: se acepta
            self.agreed_draw = True
            self.finish()
        else:
            self.draw_offer = c

    def answer_draw(self, token: str | None, accept: bool, color: str | None = None) -> None:
        self.tick()
        if self.status != "active" or self.draw_offer is None:
            raise VersusError("No hay ninguna oferta de tablas.")
        c = other(self.draw_offer)  # responde el bando contrario al que ofreció
        if not self.controls(token, c):
            raise VersusError("Esa oferta no es para ti.")
        if accept:
            self.agreed_draw = True
            self.finish()
        else:
            self.draw_offer = None

    def abort(self, token: str | None) -> None:
        if self.status != "active" or len(self.moves) >= 2:
            raise VersusError("Solo se puede cancelar antes de la segunda jugada.")
        if not self.role(token):
            raise VersusError("No eres parte de esta partida.")
        self.aborted = True
        self.status = "cancelled"

    def over(self) -> bool:
        return self.status in ("over", "cancelled") or self.result()[0] != "*"

    def finish(self) -> None:
        if self.status != "over":
            self.status = "over"
            self.ended_at = datetime.now().isoformat(timespec="seconds")
            res = self.result()[0]
            hs = self.series["score"]
            if res == "1/2-1/2":
                hs["host"] += 0.5
                hs["guest"] += 0.5
            elif res in ("1-0", "0-1"):
                winner_white = res == "1-0"
                hs["host" if winner_white == (self.host_color == "white") else "guest"] += 1

    def result(self) -> tuple[str, str | None]:
        if self.aborted:
            return "*", "cancelada"
        if self.resigned:
            return ("0-1" if self.resigned == "white" else "1-0"), "abandono"
        if self.agreed_draw:
            return "1/2-1/2", "tablas pactadas"
        if self.flagged:
            win = other(self.flagged)
            # si el rival no puede dar mate con el material que le queda, es tablas
            if self.board.has_insufficient_material(chess.WHITE if win == "white" else chess.BLACK):
                return "1/2-1/2", "tiempo agotado (sin material para mate)"
            return ("1-0" if win == "white" else "0-1"), "tiempo agotado"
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

    def series_over(self) -> bool:
        s = self.series
        need = s["best_of"] // 2 + 1
        return max(s["score"].values()) >= need or s["game"] >= s["best_of"]

    # --------------------------------------------------------------- salida
    def record(self) -> dict:
        res, term = self.result()
        w, b = self.participant("white"), self.participant("black")
        rec = {
            "id": self.id,
            "started_at": datetime.fromtimestamp(self.started).isoformat(timespec="seconds"),
            "ended_at": self.ended_at,
            "white": w.name if w else "Blancas", "black": b.name if b else "Negras",
            "white_id": w.player_id if w else None, "black_id": b.player_id if b else None,
            "ranked": self.ranked,
            "vs": self.mode,
            "online": {"code": self.code, "series": {"id": self.series["id"], "best_of": self.series["best_of"], "game": self.series["game"]}},
            "result": res, "termination": term,
            "moves": self.moves, "log": [],
        }
        if self.clock_cfg and self.clock_cfg[0] > 0:
            rec["clock"] = {"base": self.clock_cfg[0], "inc": self.clock_cfg[1]}
        openings.annotate_game(rec)
        return rec

    def public_info(self) -> dict:
        """Lo que ve cualquiera que conozca el código (la página de unirse)."""
        return {
            "id": self.id, "code": self.code, "mode": self.mode, "status": self.status,
            "host": self.host.name, "host_id": self.host.player_id, "host_color": self.host_color,
            "guest": self.guest.name if self.guest else None,
            "ranked": self.ranked, "clock": list(self.clock_cfg) if self.clock_cfg else None,
            "best_of": self.series["best_of"], "to": self.to_key,
        }

    def state(self, token: str | None = None) -> dict:
        self.tick()
        role = self.role(token)
        you = "both" if role == "both" else self.color_of(token)
        res, term = self.result()
        over = self.over()
        legal: dict[str, list[str]] = {}
        turn = self.turn_color()
        if self.status == "active" and not over and you and (you == "both" or you == turn):
            for m in self.board.legal_moves:
                legal.setdefault(chess.square_name(m.from_square), []).append(m.uci()[2:])
        clock = None
        if self.clock:
            snap = self.clock.snapshot(time.monotonic())
            clock = {**snap, "running": snap["running"] and not over}
        w, b = self.participant("white"), self.participant("black")
        return {
            "id": self.id, "code": self.code, "mode": self.mode, "status": self.status,
            "you": you, "role": role,
            "players": {"white": {"name": w.name, "player_id": w.player_id} if w else None,
                        "black": {"name": b.name, "player_id": b.player_id} if b else None},
            "host_color": self.host_color,
            "ranked": self.ranked, "public": self.public, "to": self.to_key,
            "clock": clock, "clock_cfg": list(self.clock_cfg) if self.clock_cfg else None,
            "fen": self.board.fen(), "moves": self.moves, "turn": turn, "legal": legal,
            "check": self.board.is_check(), "last_uci": self.moves[-1]["uci"] if self.moves else None,
            "over": over, "result": res, "termination": term,
            "draw_offer": self.draw_offer if self.status == "active" else None,
            "can_abort": self.status == "active" and len(self.moves) < 2 and bool(role),
            "series": {"best_of": self.series["best_of"], "game": self.series["game"], "score": self.series["score"],
                       "over": self.series_over() if self.status == "over" else False,
                       "host": self.host.name, "guest": self.guest.name if self.guest else None},
            "next_id": self.next_id, "version": self.version,
        }


class VersusManager:
    def __init__(self, storage: Storage) -> None:
        self.storage = storage
        self.matches: dict[str, Match] = {}
        self.presence: dict[str, tuple[float, str, str | None]] = {}  # clave -> (visto, nombre, player_id)
        self._lock = threading.Lock()
        self._rate: dict[str, list[float]] = {}

    # ------------------------------------------------------------- utilidades
    def _new_ids(self) -> tuple[str, str]:
        gid = self.storage.new_id()
        n = 1
        while gid in self.matches:
            n += 1
            gid = f"{self.storage.new_id()}-{n}"
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        while any(m.code == code for m in self.matches.values()):
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        return gid, code

    def _prune(self) -> None:
        now = time.time()
        for gid, m in list(self.matches.items()):
            if m.status == "open" and now - m.created > OPEN_TTL:
                m.status = "cancelled"
                m.touch()
            if m.status == "active" and now - m.last_move_at > IDLE_TTL:
                m.resigned = m.turn_color() if m.moves else None
                if m.moves:
                    m.finish()
                else:
                    m.status = "cancelled"
                m.touch()
            if m.status in ("over", "cancelled") and now - m.last_move_at > OVER_TTL and now - m.created > OVER_TTL:
                self.matches.pop(gid, None)
        for k, (seen, _, _) in list(self.presence.items()):
            if time.time() - seen > PRESENCE_TTL * 4:
                self.presence.pop(k, None)

    def rate_limit(self, who: str, limit: int = 12, per: float = 60.0) -> None:
        now = time.time()
        hits = [t for t in self._rate.get(who, []) if now - t < per]
        if len(hits) >= limit:
            raise VersusError("Demasiados intentos seguidos. Espera un momento.")
        hits.append(now)
        self._rate[who] = hits
        if len(self._rate) > 2000:
            self._rate = {k: v for k, v in self._rate.items() if v and now - v[-1] < per}

    @staticmethod
    def _clock(clock: dict | None) -> tuple[float, float] | None:
        if not clock:
            return None
        try:
            base, inc = float(clock.get("minutes", 0)) * 60, float(clock.get("increment", 0))
        except (TypeError, ValueError) as e:
            raise VersusError("Reloj inválido.") from e
        if base <= 0 or base > MAX_CLOCK_MIN * 60 or inc < 0 or inc > MAX_INC_S:
            raise VersusError("Reloj inválido.")
        return base, inc

    def get(self, mid: str) -> Match:
        m = self.matches.get(mid)
        if not m:
            raise VersusError("Partida no encontrada (puede haber caducado o el servidor se reinició).")
        return m

    def by_code(self, code: str) -> Match:
        code = (code or "").strip().upper()
        for m in self.matches.values():
            if m.code == code:
                return m
        raise VersusError("No existe ninguna partida con ese código.")

    # --------------------------------------------------------------- crear
    def new(self, *, mode: str, name: str, player_id: str | None, color: str = "random", clock: dict | None = None,
            ranked: bool = False, public: bool = False, to_key: str | None = None, best_of: int = 1,
            opponent_name: str = "", opponent_id: str | None = None) -> tuple[Match, str]:
        if mode not in ("local", "online"):
            raise VersusError("Modo inválido.")
        if color not in ("white", "black", "random"):
            raise VersusError("Color inválido.")
        if best_of not in (1, 3, 5):
            raise VersusError("Un match es a 1, 3 o 5 partidas.")
        cfg = self._clock(clock)
        host = Participant(_name(name, "Invitado"), player_id)
        with self._lock:
            self._prune()
            if len(self.matches) >= MAX_MATCHES:
                raise VersusError("Hay demasiadas partidas abiertas. Inténtalo más tarde.")
            gid, code = self._new_ids()
            hcolor = secrets.choice(["white", "black"]) if color == "random" else color
            m = Match(gid, code, mode, host, hcolor, public=public and mode == "online", to_key=to_key if mode == "online" else None,
                      ranked=ranked, clock_cfg=cfg)
            m.series = {"id": gid, "best_of": best_of, "game": 1, "score": {"host": 0.0, "guest": 0.0}}
            if mode == "local":
                m.guest = Participant(_name(opponent_name, "Jugador 2"), opponent_id, host.token)
                m.host_color = "white"  # el anfitrión local es las blancas del primer juego
            if ranked:
                self._check_ranked(m)
            self.matches[gid] = m
        if mode == "local":
            m.activate()
        m.touch()
        return m, host.token

    @staticmethod
    def _check_ranked(m: Match) -> None:
        if m.mode == "online" and not m.host.player_id:
            raise VersusError("Para jugar ranked tienes que elegir un jugador registrado.")
        if m.mode == "local" and (not m.host.player_id or not m.guest or not m.guest.player_id):
            raise VersusError("Para jugar ranked, los dos tienen que ser jugadores registrados.")
        if m.mode == "local" and m.host.player_id == m.guest.player_id:
            raise VersusError("Los dos jugadores no pueden ser el mismo.")

    def join(self, mid: str, name: str, player_id: str | None) -> tuple[Match, str]:
        m = self.get(mid)
        with m.lock:
            if m.mode != "online" or m.status != "open" or m.guest:
                raise VersusError("Este desafío ya no está disponible.")
            guest = Participant(_name(name, "Invitado"), player_id)
            if m.to_key and guest.key != m.to_key:
                raise VersusError("Este desafío es para otro jugador.")
            if m.ranked:
                if not guest.player_id:
                    raise VersusError("Es una partida ranked: elige un jugador registrado para aceptar.")
                if guest.player_id == m.host.player_id:
                    raise VersusError("No puedes jugar ranked contra ti mismo.")
            m.guest = guest
            m.activate()
            m.touch()
            return m, guest.token

    def cancel(self, mid: str, token: str) -> Match:
        m = self.get(mid)
        with m.lock:
            if m.role(token) not in ("host", "both"):
                raise VersusError("Solo quien creó el desafío puede cancelarlo.")
            if m.status != "open":
                raise VersusError("El desafío ya empezó.")
            m.status = "cancelled"
            m.touch()
            return m

    def next_game(self, mid: str, token: str) -> Match:
        """Siguiente partida del match (colores invertidos) o revancha si el match ya terminó."""
        m = self.get(mid)
        with m.lock:
            if not m.role(token):
                raise VersusError("No eres parte de esta partida.")
            if m.status != "over":
                raise VersusError("La partida todavía no terminó.")
            if m.next_id and m.next_id in self.matches:
                return self.matches[m.next_id]
            with self._lock:
                gid, code = self._new_ids()
                n = Match(gid, code, m.mode, m.host, other(m.host_color), guest=m.guest, status="open", public=False,
                          ranked=m.ranked, clock_cfg=m.clock_cfg)
                if m.series_over():  # revancha: serie nueva
                    n.series = {"id": gid, "best_of": m.series["best_of"], "game": 1, "score": {"host": 0.0, "guest": 0.0}}
                else:
                    n.series = {"id": m.series["id"], "best_of": m.series["best_of"], "game": m.series["game"] + 1,
                                "score": dict(m.series["score"])}
                self.matches[gid] = n
            n.activate()
            n.touch()
            m.next_id = gid
            m.touch()
            return n

    # -------------------------------------------------------------- guardado
    def save(self, m: Match) -> dict | None:
        """Guarda la partida (si ya hay jugadas). Devuelve el registro cuando acaba de terminar."""
        if not m.moves or m.aborted:
            return None
        just_ended = m.status == "over" and not m.saved
        if m.saved_version == m.version and not just_ended:
            return None
        rec = m.record()
        self.storage.save(rec)
        m.saved_version = m.version
        if just_ended:
            m.saved = True
            return rec
        return None

    # ----------------------------------------------------------- presencia / lobby
    def beat(self, name: str, player_id: str | None) -> str | None:
        name = _name(name, "")
        if not player_id and not name:
            return None
        p = Participant(name or "?", player_id)
        self.presence[p.key] = (time.time(), name, player_id)
        return p.key

    def online_players(self, exclude: str | None = None) -> list[dict]:
        now = time.time()
        return [{"key": k, "name": n, "player_id": pid, "registered": bool(pid)}
                for k, (seen, n, pid) in self.presence.items() if now - seen <= PRESENCE_TTL and k != exclude]

    def lobby(self, me_key: str | None) -> dict:
        with self._lock:
            self._prune()
        opens, mine, incoming, live = [], [], [], []
        for m in sorted(self.matches.values(), key=lambda x: -x.created):
            if m.mode != "online":
                continue
            if m.status == "open":
                info = m.public_info()
                if me_key and m.host.key == me_key:
                    mine.append(info)
                elif m.to_key and m.to_key == me_key:
                    incoming.append(info)
                elif m.public and not m.to_key:
                    opens.append(info)
            elif m.status == "active" and me_key and me_key in (m.host.key, m.guest.key if m.guest else ""):
                live.append(m.public_info())
        return {"open": opens[:30], "mine": mine, "incoming": incoming, "active": live, "players": self.online_players(me_key)}
