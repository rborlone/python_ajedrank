"""Seguimiento de la partida: convierte fotogramas del tablero en jugadas y alertas.

El Tracker no hace E/S. Recibe el tablero enderezado/orientado (`update`) y devuelve eventos:
  {"type": "move", ...}            jugada legal detectada y aplicada
  {"type": "alert", ...}           jugada ilegal / turno incorrecto / cambios no reconocidos
  {"type": "alert_cleared", ...}   la posición física volvió a coincidir con la lógica
  {"type": "game_over", ...}       jaque mate, tablas, etc.
  {"type": "disturbance", ...}     cambio masivo (¿tablero o cámara movidos?)

Idea central: la posición *lógica* (python-chess) es la referencia. Cuando la escena queda quieta,
un clasificador da la probabilidad de que cada casilla esté vacía / con pieza blanca / negra.
Se elige la jugada legal cuya posición resultante explica mejor lo observado. Lo que no encaja se
explica con las reglas (turno, movimiento de la pieza, jaque) en lugar de simplemente fallar.
Como se mira la *ocupación* y no los píxeles, rozar o torcer una pieza no cuenta como moverla.
"""
from __future__ import annotations

from dataclasses import dataclass

import chess
import numpy as np

from . import occupancy as occ
from . import vision as v

PIECE_ES = {
    chess.PAWN: "peón",
    chess.KNIGHT: "caballo",
    chess.BISHOP: "alfil",
    chess.ROOK: "torre",
    chess.QUEEN: "dama",
    chess.KING: "rey",
}
COLOR_ES = {chess.WHITE: "blancas", chess.BLACK: "negras"}
_LABEL_ES = {occ.EMPTY: "vacía", occ.WHITE: "blanca", occ.BLACK: "negra"}


@dataclass
class TrackerConfig:
    frame_motion_thr: float = 9.0  # cambio entre fotogramas consecutivos para decir "hay movimiento"
    hand_thr: float = 0.012  # fracción de piel sobre el tablero para decir "hay una mano"
    settle_s: float = 1.2  # tiempo quieto antes de evaluar
    eval_period_s: float = 0.4  # cada cuánto se clasifica el tablero mientras está quieto
    min_samples: int = 2  # nº de clasificaciones que se promedian antes de decidir
    diff_conf: float = 0.8  # confianza mínima para decir "esta casilla difiere de la partida"
    residual_conf: float = 0.9  # confianza para exigir que una jugada explique un cambio
    min_gain: float = 4.0  # ganancia mínima (log-verosimilitud) de una jugada frente a "nada cambió"
    margin: float = 2.5  # separación mínima respecto de la segunda mejor jugada
    alert_confirm_s: float = 3.0  # tiempo extra con el mismo resultado anómalo antes de alertar
    pending_alert_s: float = 8.0  # idem para estados "incompletos" (enroque a medias, pieza en la mano)
    disturbance_n: int = 10  # nº de casillas distintas que se considera perturbación masiva


@dataclass
class Anomaly:
    kind: str  # turn | illegal | check | own_capture | multi | lifted | placed | incomplete | disturbance
    severity: str  # error | warning | info
    message: str
    squares: list[str]
    pending: bool = False  # estado transitorio (esperar más antes de alertar)

    @property
    def key(self) -> tuple:
        return (self.kind, tuple(self.squares))


def expected_squares(board: chess.Board, m: chess.Move) -> set[int]:
    """Casillas (índice de visión) cuyo contenido cambia con la jugada."""
    e = {m.from_square, m.to_square}
    if board.is_en_passant(m):
        e.add(chess.square(chess.square_file(m.to_square), chess.square_rank(m.from_square)))
    if board.is_castling(m):
        rank = chess.square_rank(m.from_square)
        if chess.square_file(m.to_square) > chess.square_file(m.from_square):
            e |= {chess.square(7, rank), chess.square(5, rank)}
        else:
            e |= {chess.square(0, rank), chess.square(3, rank)}
    return {v.vision_idx(s) for s in e}


def _label_at(board: chess.Board, idx: int) -> int:
    p = board.piece_at(v.chess_sq(idx))
    return occ.EMPTY if p is None else (occ.WHITE if p.color == chess.WHITE else occ.BLACK)


class Tracker:
    def __init__(self, model: occ.OccupancyModel, first_small=None, cfg: TrackerConfig | None = None,
                 board: chess.Board | None = None):
        self.cfg = cfg or TrackerConfig()
        self.model = model
        self.board = board or chess.Board()
        self.prev: v.Signature | None = None
        self.last_small = first_small  # última imagen aceptada (para las capturas)
        self.stable_since: float | None = None
        self.state = "idle"  # idle | moving | occluded | stable | alert | over
        self.alert: Anomaly | None = None  # alerta activa publicada
        self._cand: Anomaly | None = None
        self._cand_since: float = 0.0
        self._probs: list[np.ndarray] = []
        self._last_eval = 0.0
        self._last_obs = np.zeros(64, int)
        self._last_diff_idx: list[int] = []
        self._ignore: dict[int, int] = {}  # casilla -> etiqueta observada que se decidió tolerar
        self.last_diff = np.zeros(64, bool)  # casillas que difieren de la partida (para dibujar)
        self.over = False
        self.move_times: list[float] = []

    # ------------------------------------------------------------------ #
    def update(self, warp: np.ndarray, now: float) -> list[dict]:
        """Procesa un fotograma del tablero orientado. Devuelve los eventos nuevos."""
        if self.over:
            return []
        cfg = self.cfg
        sig = v.make_signature(warp)
        hand = v.hand_fraction(warp)
        frame_move = float(v.change_scores(self.prev, sig).max()) if self.prev is not None else 0.0
        self.prev = sig

        if hand > cfg.hand_thr or frame_move > cfg.frame_motion_thr:
            self.stable_since = None
            self._probs.clear()
            self.state = "occluded" if hand > cfg.hand_thr else "moving"
            return []
        if self.stable_since is None:
            self.stable_since = now
            self._probs.clear()
        if now - self.stable_since < cfg.settle_s or now - self._last_eval < cfg.eval_period_s:
            return []
        self._last_eval = now
        self._probs.append(self.model.predict_proba(sig.small))
        self._probs = self._probs[-4:]
        if len(self._probs) < cfg.min_samples:
            return []
        return self._evaluate(np.mean(self._probs, axis=0), sig, now)

    # ------------------------------------------------------------------ #
    def _evaluate(self, P: np.ndarray, sig: v.Signature, now: float) -> list[dict]:
        cfg = self.cfg
        L = [_label_at(self.board, i) for i in range(64)]
        obs = P.argmax(1)
        conf = P[np.arange(64), obs]
        self._last_obs = obs
        all_diff = [i for i in range(64) if obs[i] != L[i] and conf[i] >= cfg.diff_conf]
        self._last_diff_idx = all_diff
        diff = [i for i in all_diff if self._ignore.get(i) != int(obs[i])]
        self.last_diff = np.zeros(64, bool)
        self.last_diff[diff] = True
        events: list[dict] = []

        if not diff:
            self._cand = None
            if self.alert is not None:
                events.append({"type": "alert_cleared", "message": "La posición coincide otra vez con la partida."})
                self.alert = None
            self.state = "alert" if self.alert else "stable"
            return events

        move = self._match_legal(P, L, obs, conf)
        if move is not None:
            self.last_small = sig.small
            ev = self._apply(move, sig, now)
            if self.alert is not None:
                events.append({"type": "alert_cleared", "message": "Jugada corregida."})
                self.alert = None
            self._cand = None
            events.extend(ev)
            self.state = "over" if self.over else "stable"
            return events

        an = self._explain(diff)
        events.extend(self._publish(an, now))
        self.state = "alert" if self.alert else "stable"
        return events

    # ------------------------------------------------------------------ #
    def _match_legal(self, P: np.ndarray, L: list[int], obs: np.ndarray, conf: np.ndarray) -> chess.Move | None:
        """Jugada legal que mejor explica lo observado, o None si ninguna lo hace con claridad."""
        cfg = self.cfg
        logp = np.log(np.clip(P, 1e-3, 1.0))
        strong = {i for i in range(64) if obs[i] != L[i] and conf[i] >= cfg.residual_conf}
        scored: list[tuple[float, chess.Move, set[int]]] = []
        for m in list(self.board.legal_moves):
            if m.promotion and m.promotion != chess.QUEEN:
                continue  # las variantes de promoción son indistinguibles por visión: se asume dama
            e = expected_squares(self.board, m)
            self.board.push(m)
            after = {i: _label_at(self.board, i) for i in e}
            self.board.pop()
            gain = sum(float(logp[i, after[i]] - logp[i, L[i]]) for i in e)
            scored.append((gain, m, e))
        if not scored:
            return None
        scored.sort(key=lambda t: t[0], reverse=True)
        gain, move, e = scored[0]
        if gain < cfg.min_gain:
            return None
        if len(scored) > 1 and gain - scored[1][0] < cfg.margin:
            return None
        # nada fuera de la jugada debe diferir con claridad de la partida (p. ej. otra pieza movida)
        if any(i not in e for i in strong):
            return None
        return move

    # ------------------------------------------------------------------ #
    def _explain(self, changed: list[int]) -> Anomaly:
        """Explica un conjunto de casillas distintas que no coincide con ninguna jugada legal."""
        b = self.board
        sqs = [v.chess_sq(i) for i in changed]
        names = [chess.square_name(s) for s in sqs]
        n = len(sqs)

        if n >= self.cfg.disturbance_n:
            return Anomaly("disturbance", "warning", f"Cambio masivo en el tablero ({n} casillas). ¿Se movió el tablero o la cámara?", names)
        if n == 1:
            s = sqs[0]
            p = b.piece_at(s)
            if p:
                return Anomaly(
                    "lifted", "info",
                    f"Falta una pieza en {names[0]} ({PIECE_ES[p.piece_type]} {COLOR_ES[p.color][:-1]}). ¿Se está moviendo?",
                    names, pending=True,
                )
            return Anomaly("placed", "warning", f"Apareció una pieza en {names[0]}, casilla que estaba vacía.", names, pending=True)
        if n == 2:
            a, c = sqs
            pa, pc = b.piece_at(a), b.piece_at(c)
            src = dst = None
            if pa and not pc:
                src, dst = a, c
            elif pc and not pa:
                src, dst = c, a
            elif pa and pc:
                if pa.color == pc.color:
                    return Anomaly(
                        "own_capture", "error",
                        f"Jugada ilegal: no se puede capturar una pieza propia ({names[0]} y {names[1]} son de las {COLOR_ES[pa.color]}).",
                        names,
                    )
                # captura: preferir la dirección en que mueve el bando con el turno
                src, dst = (a, c) if pa.color == b.turn else (c, a)
            else:
                return Anomaly("placed", "warning", f"Cambios en {names[0]} y {names[1]}, casillas vacías.", names, pending=True)
            piece = b.piece_at(src)
            sname = chess.square_name(src)
            dname = chess.square_name(dst)
            pname = PIECE_ES[piece.piece_type]
            if piece.color != b.turn:
                return Anomaly(
                    "turn", "error",
                    f"Turno incorrecto: les toca a las {COLOR_ES[b.turn]}, pero se movió {_art(piece)} {pname} de las {COLOR_ES[piece.color]} ({sname}→{dname}).",
                    names,
                )
            move = chess.Move(src, dst)
            if piece.piece_type == chess.PAWN and chess.square_rank(dst) in (0, 7):
                move.promotion = chess.QUEEN
            if b.is_legal(move):
                # p. ej. el rey ya se movió dos casillas pero falta la torre del enroque
                return Anomaly("incomplete", "info", f"Jugada incompleta: {sname}→{dname} necesita mover otra pieza (¿enroque?).", names, pending=True)
            if b.is_pseudo_legal(move):
                if b.is_check():
                    why = "no resuelve el jaque al rey"
                else:
                    why = "deja al rey en jaque (la pieza estaba clavada o el rey queda expuesto)"
                return Anomaly("check", "error", f"Jugada ilegal: {pname} {sname}→{dname} {why}.", names)
            return Anomaly("illegal", "error", f"Jugada ilegal: {_art(piece)} {pname} no puede ir de {sname} a {dname}.", names)
        if n <= 4:
            return Anomaly("multi", "warning", f"Cambios no reconocidos en {', '.join(names)}. ¿Se movieron varias piezas a la vez?", names, pending=True)
        return Anomaly("multi", "warning", f"Muchos cambios a la vez ({', '.join(names)}).", names, pending=True)

    def _publish(self, an: Anomaly, now: float) -> list[dict]:
        """Emite una alerta solo si el mismo estado anómalo persiste el tiempo suficiente."""
        cfg = self.cfg
        if self._cand is None or self._cand.key != an.key:
            self._cand = an
            self._cand_since = now
            return []
        wait = cfg.pending_alert_s if an.pending else cfg.alert_confirm_s
        if now - self._cand_since < wait:
            return []
        if self.alert is not None and self.alert.key == an.key:
            return []
        self.alert = an
        etype = "disturbance" if an.kind == "disturbance" else "alert"
        return [{"type": etype, "kind": an.kind, "severity": an.severity, "message": an.message, "squares": an.squares}]

    # ------------------------------------------------------------------ #
    def _apply(self, move: chess.Move, sig: v.Signature | None, now: float) -> list[dict]:
        b = self.board
        san = b.san(move)
        mover = b.turn
        number = b.fullmove_number
        b.push(move)
        self._ignore.clear()
        self.move_times.append(now)
        ev: list[dict] = [{
            "type": "move",
            "ply": len(b.move_stack),
            "number": number,
            "color": "white" if mover == chess.WHITE else "black",
            "san": san,
            "san_es": san_es(san),
            "uci": move.uci(),
            "fen": b.fen(),
            "check": b.is_check(),
            "promotion_assumed": bool(move.promotion),
        }]
        out = b.outcome(claim_draw=True)
        if out is not None:
            self.over = True
            ev.append({
                "type": "game_over",
                "result": b.result(claim_draw=True),
                "reason": out.termination.name.lower(),
                "winner": None if out.winner is None else ("white" if out.winner else "black"),
            })
        return ev

    # ------------------------------------------------------------------ #
    # Correcciones manuales (desde la web)
    # ------------------------------------------------------------------ #
    def force_move(self, uci_or_san: str) -> dict | None:
        """Aplica una jugada manualmente (corrige una detección)."""
        b = self.board
        try:
            move = b.parse_san(uci_or_san)
        except ValueError:
            try:
                move = b.parse_uci(uci_or_san)
            except ValueError:
                return None
        if move not in b.legal_moves:
            return None
        if self.prev is not None:
            self.last_small = self.prev.small
        ev = self._apply(move, self.prev, self.move_times[-1] if self.move_times else 0.0)
        self.alert = None
        self._cand = None
        return {"events": ev}

    def undo(self) -> bool:
        if not self.board.move_stack:
            return False
        self.board.pop()
        self.move_times.pop()
        self._ignore.clear()
        self.alert = None
        self._cand = None
        self.over = False
        return True

    def resync(self) -> None:
        """Tolera las diferencias actuales entre el tablero físico y la partida (hasta la próxima jugada)."""
        self._ignore = {i: int(self._last_obs[i]) for i in self._last_diff_idx}
        self.alert = None
        self._cand = None

    def set_promotion(self, piece: str) -> dict | None:
        """Cambia la pieza de promoción de la última jugada (q, r, b, n)."""
        b = self.board
        if not b.move_stack:
            return None
        last = b.peek()
        if not last.promotion:
            return None
        pt = {"q": chess.QUEEN, "r": chess.ROOK, "b": chess.BISHOP, "n": chess.KNIGHT}.get(piece.lower()[:1])
        if pt is None:
            return None
        b.pop()
        new = chess.Move(last.from_square, last.to_square, promotion=pt)
        san = b.san(new)
        mover = b.turn
        number = b.fullmove_number
        b.push(new)
        return {
            "type": "move_replaced", "ply": len(b.move_stack), "number": number,
            "color": "white" if mover == chess.WHITE else "black",
            "san": san, "san_es": san_es(san), "uci": new.uci(), "fen": b.fen(), "check": b.is_check(),
        }

    def snapshot(self) -> dict:
        b = self.board
        return {
            "state": self.state,
            "turn": "white" if b.turn == chess.WHITE else "black",
            "fen": b.fen(),
            "ply": len(b.move_stack),
            "check": b.is_check(),
            "over": self.over,
            "alert": None if self.alert is None else {
                "kind": self.alert.kind, "severity": self.alert.severity,
                "message": self.alert.message, "squares": self.alert.squares,
            },
        }


_SAN_ES = str.maketrans({"K": "R", "Q": "D", "R": "T", "B": "A", "N": "C"})


def san_es(san: str) -> str:
    """Notación algebraica en español: R rey, D dama, T torre, A alfil, C caballo."""
    return san.translate(_SAN_ES)


def _art(p: chess.Piece) -> str:
    """Artículo según el género de la pieza ('el peón', 'la torre', 'la dama')."""
    return "la" if p.piece_type in (chess.ROOK, chess.QUEEN) else "el"
