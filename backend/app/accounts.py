"""Cuentas de usuario (inicio de sesión con Google) y su perfil.

Cada cuenta tiene un *jugador* asociado (tabla `players`): con él aparece en las partidas, el ranking y las
estadísticas, así que todo lo que ya existía (ELO, historial…) funciona igual para una cuenta que para un jugador
creado a mano. El nombre de usuario es el nombre de ese jugador (único, sin distinguir mayúsculas).
"""
from __future__ import annotations

import os
import re
import secrets
import threading
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete, insert, select, update

from .db import Database, users
from .players import MAX_NAME, PlayerError, PlayerStore

USERNAME_RE = re.compile(r"^[\w\- ]{3,24}$")  # letras (con tildes), números, guion, guion bajo y espacio
BIO_MAX = 200
COUNTRY_RE = re.compile(r"^[A-Za-z]{2}$")


class AccountError(Exception):
    pass


def load_secret(root: Path) -> str:
    """Clave para firmar la cookie de sesión: la de AJEDRANK_SECRET o una aleatoria guardada junto a los datos."""
    env = os.environ.get("AJEDRANK_SECRET")
    if env:
        return env
    f = Path(root) / "secret.key"
    if f.exists():
        return f.read_text().strip()
    key = secrets.token_urlsafe(48)
    f.write_text(key)
    try:
        f.chmod(0o600)
    except OSError:
        pass
    return key


def _clean_username(raw: str) -> str:
    name = " ".join((raw or "").split())
    if not USERNAME_RE.match(name):
        raise AccountError("El nombre de usuario debe tener entre 3 y 24 letras, números, espacios, guiones o guiones bajos.")
    return name


class UserStore:
    def __init__(self, db: Database, players: PlayerStore, has_games=lambda pid: True) -> None:
        self.db, self.players, self.has_games = db, players, has_games  # has_games(pid): ¿el jugador tiene partidas?
        self._lock = threading.Lock()

    # ----------------------------------------------------------------- lectura
    def _row(self, where) -> dict | None:
        with self.db.engine.connect() as c:
            r = c.execute(select(users).where(where)).mappings().first()
        return self._with_name(dict(r)) if r else None

    def _with_name(self, u: dict) -> dict:
        p = self.players.get(u["player_id"]) if u.get("player_id") else None
        u["username"] = p["name"] if p else ""
        return u

    def get(self, uid: str | None) -> dict | None:
        return self._row(users.c.id == uid) if uid else None

    def by_player(self, pid: str | None) -> dict | None:
        return self._row(users.c.player_id == pid) if pid else None

    @staticmethod
    def public(u: dict, own: bool = False) -> dict:
        out = {"id": u["id"], "username": u["username"], "picture": u.get("picture"), "bio": u.get("bio", ""),
               "country": u.get("country", ""), "player_id": u.get("player_id"), "created_at": u.get("created_at")}
        if own:
            out.update({"email": u["email"], "is_admin": bool(u.get("is_admin"))})
        return out

    # ------------------------------------------------------------------ acceso
    def _free_name(self, base: str) -> str:
        base = re.sub(r"[^\w\- ]", "", " ".join((base or "").split()))[:20].strip() or "Jugador"
        if len(base) < 3:
            base = (base + "___")[:3]
        taken = {p["name"].casefold() for p in self.players.list()} | {a.casefold() for p in self.players.list() for a in p.get("aliases", [])}
        name, n = base, 1
        while name.casefold() in taken:
            n += 1
            name = f"{base[:20]} {n}"
        return name

    def login(self, sub: str, email: str, name: str = "", picture: str | None = None) -> dict:
        """Entra con una identidad ya verificada por Google; crea la cuenta (y su jugador) la primera vez."""
        if not sub or not email:
            raise AccountError("Google no entregó los datos de la cuenta.")
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            u = self._row(users.c.google_sub == sub)
            if u:
                with self.db.engine.begin() as c:
                    c.execute(update(users).where(users.c.id == u["id"]).values(email=email, picture=picture or u.get("picture"), last_login=now))
                return self.get(u["id"])  # type: ignore[return-value]
            player = self.players.create(self._free_name(name or email.split("@")[0]))
            admins = {e.strip().lower() for e in os.environ.get("AJEDRANK_ADMINS", "").split(",") if e.strip()}
            with self.db.engine.begin() as c:
                n = 1 + max((int(r[1:]) for r in c.execute(select(users.c.id)).scalars() if r[1:].isdigit()), default=0)
                first = c.execute(select(users.c.id)).first() is None
                uid = f"u{n}"
                c.execute(insert(users).values(id=uid, google_sub=sub, email=email, picture=picture, bio="", country="",
                                               player_id=player["id"], is_admin=first or email.lower() in admins, created_at=now, last_login=now))
            return self.get(uid)  # type: ignore[return-value]

    # ------------------------------------------------------------------ perfil
    def update(self, uid: str, username: str | None = None, bio: str | None = None, country: str | None = None) -> dict:
        u = self.get(uid)
        if not u:
            raise AccountError("Cuenta no encontrada.")
        vals: dict = {}
        if bio is not None:
            if len(bio) > BIO_MAX:
                raise AccountError(f"La descripción admite hasta {BIO_MAX} caracteres.")
            vals["bio"] = bio.strip()
        if country is not None:
            if country and not COUNTRY_RE.match(country):
                raise AccountError("El país va como código de dos letras (por ejemplo CL).")
            vals["country"] = country.upper()
        if username is not None and " ".join(username.split()) != u["username"]:
            try:
                self.players.rename(u["player_id"], _clean_username(username))
            except PlayerError as e:
                raise AccountError(str(e)) from e
        if vals:
            with self.db.engine.begin() as c:
                c.execute(update(users).where(users.c.id == uid).values(**vals))
        return self.get(uid)  # type: ignore[return-value]

    def claim(self, uid: str, player_id: str) -> dict:
        """Asocia un jugador que ya existía (creado a mano) a una cuenta. Solo si ese jugador no tiene dueño."""
        u = self.get(uid)
        if not u or not self.players.get(player_id):
            raise AccountError("Cuenta o jugador no encontrado.")
        if self.by_player(player_id):
            raise AccountError("Ese jugador ya pertenece a otra cuenta.")
        old = u["player_id"]
        with self.db.engine.begin() as c:
            c.execute(update(users).where(users.c.id == uid).values(player_id=player_id))
        if old and old != player_id and not self.has_games(old):
            self.players.delete(old)  # el jugador automático que se creó al registrarse y no tiene partidas
        return self.get(uid)  # type: ignore[return-value]

    def delete(self, uid: str) -> None:
        """Borra la cuenta y sus datos personales. Sus partidas quedan en el historial sin identificarla."""
        u = self.get(uid)
        if not u:
            raise AccountError("Cuenta no encontrada.")
        with self.db.engine.begin() as c:
            c.execute(delete(users).where(users.c.id == uid))
        if u.get("player_id"):
            try:
                self.players.anonymize(u["player_id"])
            except PlayerError:
                pass
