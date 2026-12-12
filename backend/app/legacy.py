"""Importa a SQLite los datos guardados antes en archivos (una sola vez). Los archivos originales no se tocan."""
from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from .db import SCHEMA_VERSION, Database, games, meta, players, study_profiles
from .storage import game_row, valid_id


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def migrate(db: Database) -> dict:
    with db.engine.begin() as c:
        if c.execute(select(meta.c.value).where(meta.c.key == "legacy_imported")).scalar():
            return {}
        done = {"games": 0, "players": 0, "profiles": 0}
        pf = _read(db.root / "players.json")
        for p in (pf or {}).get("players", []):
            r = c.execute(insert(players).prefix_with("OR IGNORE"), {
                "id": p["id"], "name": p["name"], "created_at": p.get("created_at"),
                "aliases": json.dumps(p.get("aliases", []), ensure_ascii=False)})
            done["players"] += r.rowcount or 0
        sf = _read(db.root / "study.json")
        for key, prof in ((sf or {}).get("profiles") or {}).items():
            r = c.execute(insert(study_profiles).prefix_with("OR IGNORE"), {"key": key, "data": json.dumps(prof, ensure_ascii=False)})
            done["profiles"] += r.rowcount or 0
        for d in sorted(db.root.iterdir()):
            f = d / "game.json"
            if not (d.is_dir() and valid_id(d.name) and f.exists()):
                continue
            rec = _read(f)
            if not rec or "id" not in rec:
                continue
            r = c.execute(insert(games).prefix_with("OR IGNORE"), game_row(rec))
            done["games"] += r.rowcount or 0
        c.execute(insert(meta).prefix_with("OR REPLACE"), [
            {"key": "legacy_imported", "value": datetime.now().isoformat(timespec="seconds")},
            {"key": "schema", "value": SCHEMA_VERSION}])
    if any(done.values()):
        print(f"[db] importado a SQLite desde archivos: {done}", flush=True)
    return done
