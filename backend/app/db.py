"""Base de datos SQLite (SQLAlchemy Core): un archivo `ajedrank.db` junto a los datos.

Tablas: `users` (cuentas de Google), `players`, `games` (resumen en columnas + registro completo en JSON), `study_profiles` y `meta`.
Las capturas de la cámara siguen siendo archivos JPEG (una carpeta por partida). Para pasar a PostgreSQL bastaría
con cambiar la URL de conexión: no se usa nada específico de SQLite salvo los PRAGMA y el upsert.
"""
from __future__ import annotations

import threading
from pathlib import Path

from sqlalchemy import Boolean, Column, Engine, ForeignKey, Index, MetaData, String, Table, Text, create_engine, event

metadata = MetaData()

players = Table(
    "players", metadata,
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("created_at", String),
    Column("aliases", Text, nullable=False, default="[]"),  # nombres anteriores (JSON)
)

games = Table(
    "games", metadata,
    Column("id", String, primary_key=True),
    Column("started_at", String),
    Column("vs", String, nullable=False, default="human"),
    Column("ranked", Boolean, nullable=False, default=False),
    Column("white_id", String),
    Column("black_id", String),
    Column("result", String),
    Column("summary", Text, nullable=False),  # lo que muestra el historial (JSON)
    Column("data", Text, nullable=False),  # la partida completa (JSON)
)
Index("ix_games_started", games.c.started_at)

users = Table(
    "users", metadata,
    Column("id", String, primary_key=True),  # u1, u2…
    Column("google_sub", String, unique=True, nullable=False),  # identificador estable de la cuenta de Google
    Column("email", String, nullable=False),
    Column("picture", String),
    Column("bio", String, nullable=False, default=""),
    Column("country", String, nullable=False, default=""),
    Column("player_id", String, ForeignKey("players.id")),  # el jugador con el que aparece en las partidas y el ranking
    Column("is_admin", Boolean, nullable=False, default=False),
    Column("created_at", String),
    Column("last_login", String),
)

study_profiles = Table(
    "study_profiles", metadata,
    Column("key", String, primary_key=True),  # id del jugador o «guest»
    Column("data", Text, nullable=False),
)

meta = Table("meta", metadata, Column("key", String, primary_key=True), Column("value", Text))

SCHEMA_VERSION = "1"


class Database:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "ajedrank.db"
        self.engine: Engine = create_engine(f"sqlite:///{self.path}", connect_args={"check_same_thread": False, "timeout": 30})

        @event.listens_for(self.engine, "connect")
        def _pragmas(conn, _):  # noqa: ANN001
            cur = conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")  # lecturas simultáneas mientras alguien escribe
            cur.execute("PRAGMA synchronous=NORMAL")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()

        metadata.create_all(self.engine)


_open: dict[str, Database] = {}
_lock = threading.Lock()


def open_db(root: Path | str) -> Database:
    """Devuelve la base de datos de esa carpeta (la misma para todos los almacenes) y, la primera vez,
    importa los archivos antiguos (game.json, players.json, study.json) si los hay."""
    key = str(Path(root).resolve())
    with _lock:
        d = _open.get(key)
        if d is None:
            d = _open[key] = Database(Path(root))
            from . import legacy  # import tardío: legacy usa storage, que usa este módulo

            legacy.migrate(d)
        return d
