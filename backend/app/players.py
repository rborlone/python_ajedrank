"""Jugadores, ELO y estadísticas.

Los jugadores se guardan en la tabla `players` de SQLite (junto a las partidas). El ELO NO se guarda: se recalcula
siempre repasando, en orden cronológico, las partidas «ranked» terminadas. Así borrar una partida o
cambiar la fórmula deja todo consistente.

Una partida pertenece a un jugador si trae su `white_id`/`black_id`; las partidas antiguas (sin ids)
se enlazan por nombre, sin distinguir mayúsculas. Solo puntúan las partidas con `ranked` verdadero.
"""
from __future__ import annotations

import json
import threading
import unicodedata
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert

from . import db as db_mod
from .db import players as players_t

START_RATING = 1200.0
K_NORMAL, K_MASTER, MASTER_FROM = 32.0, 16.0, 2000.0
DECIDED = {"1-0": (1.0, 0.0), "0-1": (0.0, 1.0), "1/2-1/2": (0.5, 0.5)}
MAX_NAME = 30


class PlayerError(Exception):
    pass


def _key(name: str) -> str:
    return unicodedata.normalize("NFKC", name).strip().casefold()


class PlayerStore:
    """Jugadores registrados (tabla `players` de SQLite)."""

    def __init__(self, root: Path):
        self.db = db_mod.open_db(root)
        self._lock = threading.Lock()
        self._players: list[dict] = []
        with self.db.engine.connect() as c:
            for r in c.execute(select(players_t).order_by(players_t.c.id)).mappings():
                p = {"id": r["id"], "name": r["name"], "created_at": r["created_at"]}
                al = json.loads(r["aliases"] or "[]")
                if al:
                    p["aliases"] = al
                self._players.append(p)

    def _save(self) -> None:
        """Escribe la lista completa (son pocos jugadores) en una sola transacción."""
        with self.db.engine.begin() as c:
            c.execute(delete(players_t))
            if self._players:
                c.execute(insert(players_t), [{"id": p["id"], "name": p["name"], "created_at": p.get("created_at"),
                                               "aliases": json.dumps(p.get("aliases", []), ensure_ascii=False)} for p in self._players])

    def list(self) -> list[dict]:
        with self._lock:
            return [dict(p) for p in self._players]

    def get(self, pid: str) -> dict | None:
        with self._lock:
            return next((dict(p) for p in self._players if p["id"] == pid), None)

    def _clean(self, name: str, exclude: str | None = None) -> str:
        name = " ".join((name or "").split())
        if not name:
            raise PlayerError("El jugador necesita un nombre.")
        if len(name) > MAX_NAME:
            raise PlayerError(f"El nombre es demasiado largo (máximo {MAX_NAME} letras).")
        if any(_key(n) == _key(name) and p["id"] != exclude for p in self._players for n in (p["name"], *p.get("aliases", []))):
            raise PlayerError(f"Ya existe un jugador llamado «{name}».")
        return name

    def create(self, name: str) -> dict:
        with self._lock:
            name = self._clean(name)
            n = 1 + max((int(p["id"][1:]) for p in self._players), default=0)
            p = {"id": f"p{n}", "name": name, "created_at": datetime.now().isoformat(timespec="seconds")}
            self._players.append(p)
            self._save()
            return dict(p)

    def rename(self, pid: str, name: str) -> dict:
        with self._lock:
            p = next((p for p in self._players if p["id"] == pid), None)
            if p is None:
                raise PlayerError("Jugador no encontrado.")
            new = self._clean(name, exclude=pid)
            if _key(new) != _key(p["name"]):
                # el nombre viejo sigue enlazando las partidas antiguas que solo traen el nombre
                p["aliases"] = [*p.get("aliases", []), p["name"]]
            p["name"] = new
            self._save()
            return dict(p)

    def anonymize(self, pid: str) -> None:
        """Quita el nombre y los alias de un jugador (al borrar su cuenta); sus partidas se conservan sin identificarlo."""
        with self._lock:
            p = next((p for p in self._players if p["id"] == pid), None)
            if p is None:
                raise PlayerError("Jugador no encontrado.")
            p["name"], p["aliases"] = f"Jugador eliminado {pid}", []
            self._save()

    def delete(self, pid: str) -> None:
        with self._lock:
            if not any(p["id"] == pid for p in self._players):
                raise PlayerError("Jugador no encontrado.")
            self._players = [p for p in self._players if p["id"] != pid]
            self._save()


# --------------------------------------------------------------------------- #
# Cálculo (funciones puras sobre la lista de partidas)
# --------------------------------------------------------------------------- #
def expected(ra: float, rb: float) -> float:
    return 1.0 / (1.0 + 10 ** ((rb - ra) / 400.0))


def k_factor(rating: float) -> float:
    return K_MASTER if rating >= MASTER_FROM else K_NORMAL


def resolver(players: list[dict]):
    """Devuelve f(partida, 'white'|'black') -> id del jugador registrado, o None."""
    by_name = {_key(n): p["id"] for p in players for n in (*p.get("aliases", []), p["name"])}
    ids = {p["id"] for p in players}

    def who(g: dict, color: str) -> str | None:
        pid = g.get(f"{color}_id")
        if pid:
            return pid if pid in ids else None
        return by_name.get(_key(g.get(color) or ""))

    return who


def counts_for_rating(g: dict, who) -> bool:
    w, b = who(g, "white"), who(g, "black")
    return bool(g.get("ranked")) and g.get("result") in DECIDED and w is not None and b is not None and w != b


def compute(players: list[dict], games: list[dict]) -> dict:
    """Repasa las partidas ranked en orden y devuelve ratings actuales y por partida.

    -> {"ratings": {pid: float}, "peak": {pid: float}, "by_game": {gid: {"white": {...}, "black": {...}}},
        "history": {pid: [ {game_id, date, before, after, opponent_id, result(1/0.5/0)} ]}}
    """
    who = resolver(players)
    rating = {p["id"]: START_RATING for p in players}
    peak = dict(rating)
    by_game: dict[str, dict] = {}
    history: dict[str, list] = {p["id"]: [] for p in players}
    for g in sorted(games, key=lambda x: x["id"]):
        if not counts_for_rating(g, who):
            continue
        w, b = who(g, "white"), who(g, "black")
        sw, sb = DECIDED[g["result"]]
        rw, rb = rating[w], rating[b]
        dw = k_factor(rw) * (sw - expected(rw, rb))
        db = k_factor(rb) * (sb - expected(rb, rw))
        rating[w], rating[b] = rw + dw, rb + db
        peak[w], peak[b] = max(peak[w], rating[w]), max(peak[b], rating[b])
        by_game[g["id"]] = {
            "white": {"id": w, "before": round(rw), "after": round(rw + dw), "delta": round(dw)},
            "black": {"id": b, "before": round(rb), "after": round(rb + db), "delta": round(db)},
        }
        date = g.get("started_at")
        history[w].append({"game_id": g["id"], "date": date, "before": rw, "after": rating[w], "opponent_id": b, "score": sw})
        history[b].append({"game_id": g["id"], "date": date, "before": rb, "after": rating[b], "opponent_id": w, "score": sb})
    return {"ratings": rating, "peak": peak, "by_game": by_game, "history": history}


def _streak(scores: list[float]) -> int:
    """+n = n victorias seguidas, -n = n derrotas seguidas, 0 = termina en tablas o no hay partidas."""
    if not scores or scores[-1] == 0.5:
        return 0
    last, n = scores[-1], 0
    for s in reversed(scores):
        if s != last:
            break
        n += 1
    return n if last == 1.0 else -n


def player_games(pid: str, players: list[dict], games: list[dict]) -> list[tuple[dict, str]]:
    """Partidas (más antigua primero) donde juega `pid`, con el color que lleva."""
    who = resolver(players)
    out = []
    for g in sorted(games, key=lambda x: x["id"]):
        if who(g, "white") == who(g, "black"):
            continue  # un jugador contra sí mismo no cuenta en las estadísticas
        for c in ("white", "black"):
            if who(g, c) == pid:
                out.append((g, c))
    return out


def summary(pid: str, players: list[dict], games: list[dict], calc: dict) -> dict:
    mine = player_games(pid, players, games)
    scores, wins, draws, losses, accs = [], 0, 0, 0, []
    for g, c in mine:
        if g.get("result") in DECIDED:
            s = DECIDED[g["result"]][0 if c == "white" else 1]
            scores.append(s)
            wins += s == 1.0
            draws += s == 0.5
            losses += s == 0.0
        a = (g.get("accuracy") or {}).get(c)
        if a is not None:
            accs.append(a)
    decided = wins + draws + losses
    ranked = len(calc["history"].get(pid, []))
    return {
        "rating": round(calc["ratings"].get(pid, START_RATING)),
        "peak": round(calc["peak"].get(pid, START_RATING)),
        "games": len(mine),
        "decided": decided,
        "ranked": ranked,
        "wins": int(wins), "draws": int(draws), "losses": int(losses),
        "win_rate": round(100 * wins / decided) if decided else None,
        "score_rate": round(100 * (wins + draws / 2) / decided) if decided else None,
        "streak": _streak(scores),
        "accuracy": round(sum(accs) / len(accs), 1) if accs else None,
        "last_played": (mine[-1][0].get("started_at") if mine else None),
    }


def detail(pid: str, players: list[dict], games: list[dict], calc: dict) -> dict:
    names = {p["id"]: p["name"] for p in players}
    who = resolver(players)
    mine = player_games(pid, players, games)

    openings: dict[str, dict] = {}
    versus: dict[str, dict] = {}
    for g, c in mine:
        sc = DECIDED.get(g.get("result"), (None, None))[0 if c == "white" else 1]
        op = (g.get("opening") or {}).get("name")
        if op:
            o = openings.setdefault(op, {"name": op, "eco": g["opening"].get("eco"), "games": 0, "score": 0.0, "decided": 0})
            o["games"] += 1
            if sc is not None:
                o["decided"] += 1
                o["score"] += sc
        opp = who(g, "black" if c == "white" else "white")
        if opp:
            v = versus.setdefault(opp, {"id": opp, "name": names[opp], "games": 0, "wins": 0, "draws": 0, "losses": 0})
            v["games"] += 1
            if sc is not None:
                v["wins"] += sc == 1.0
                v["draws"] += sc == 0.5
                v["losses"] += sc == 0.0

    hist = [
        {"game_id": h["game_id"], "date": h["date"], "before": round(h["before"]), "after": round(h["after"]),
         "opponent_id": h["opponent_id"], "opponent": names.get(h["opponent_id"], "?"), "score": h["score"]}
        for h in calc["history"].get(pid, [])
    ]
    recent = []
    for g, c in reversed(mine[-15:]):
        opp_c = "black" if c == "white" else "white"
        r = calc["by_game"].get(g["id"])
        recent.append({
            "id": g["id"], "started_at": g.get("started_at"), "color": c, "opponent": g.get(opp_c, ""),
            "result": g.get("result", "*"), "moves": g.get("moves"), "ranked": bool(g.get("ranked")),
            "opening": g.get("opening"), "delta": r[c]["delta"] if r else None,
        })
    return {
        "player": {**next(p for p in players if p["id"] == pid), **summary(pid, players, games, calc)},
        "history": hist,
        "openings": sorted(openings.values(), key=lambda o: -o["games"])[:8],
        "versus": sorted(versus.values(), key=lambda v: -v["games"]),
        "recent": recent,
        "by_color": {
            c: {"games": sum(1 for _, cc in mine if cc == c),
                "wins": sum(1 for g, cc in mine if cc == c and DECIDED.get(g.get("result"), (None, None))[0 if c == "white" else 1] == 1.0)}
            for c in ("white", "black")
        },
    }


def leaderboard(players: list[dict], games: list[dict], calc: dict) -> list[dict]:
    rows = [{"id": p["id"], "name": p["name"], "created_at": p.get("created_at"), **summary(p["id"], players, games, calc)} for p in players]
    rows.sort(key=lambda r: (-r["rating"], -r["games"], r["name"].casefold()))
    return rows
