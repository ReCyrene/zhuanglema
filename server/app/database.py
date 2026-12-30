import json
from datetime import datetime, timezone
from typing import Any

import aiosqlite

from app.catalog import PRESET_SOFTWARE
from app.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS software (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '[]',
    category TEXT NOT NULL DEFAULT 'other',
    source_type TEXT NOT NULL DEFAULT 'ai',
    source_id TEXT NOT NULL DEFAULT '',
    official_url TEXT NOT NULL DEFAULT '',
    install_mode TEXT NOT NULL DEFAULT 'script',
    emoji TEXT NOT NULL DEFAULT '📦',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS version_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    software_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    versions_json TEXT NOT NULL,
    source TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    UNIQUE(software_id, platform),
    FOREIGN KEY(software_id) REFERENCES software(id)
);

CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    software_id INTEGER NOT NULL,
    version TEXT NOT NULL,
    platform TEXT NOT NULL,
    markdown TEXT NOT NULL,
    script TEXT NOT NULL DEFAULT '',
    install_mode TEXT NOT NULL DEFAULT 'script',
    official_url TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(software_id, version, platform),
    FOREIGN KEY(software_id) REFERENCES software(id)
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER,
    software_name TEXT NOT NULL DEFAULT '',
    version TEXT NOT NULL DEFAULT '',
    platform TEXT NOT NULL DEFAULT '',
    rating TEXT NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    processed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY(plan_id) REFERENCES plans(id)
);

CREATE TABLE IF NOT EXISTS selection_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    software_id INTEGER NOT NULL,
    software_name TEXT NOT NULL,
    version TEXT NOT NULL,
    platform TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    UNIQUE(software_id, version, platform),
    FOREIGN KEY(software_id) REFERENCES software(id)
);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


async def get_db() -> aiosqlite.Connection:
    db = await aiosqlite.connect(settings.db_file)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys = ON")
    return db


async def init_db() -> None:
    db = await get_db()
    try:
        await db.executescript(SCHEMA)
        await db.commit()
        await seed_software(db)
        await db.execute("DELETE FROM version_cache")
        await db.commit()
    finally:
        await db.close()


async def seed_software(db: aiosqlite.Connection) -> None:
    now = utcnow()
    for item in PRESET_SOFTWARE:
        await db.execute(
            """
            INSERT INTO software (slug, name, aliases, category, source_type, source_id,
                                  official_url, install_mode, emoji, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                name=excluded.name,
                aliases=excluded.aliases,
                category=excluded.category,
                source_type=excluded.source_type,
                source_id=excluded.source_id,
                official_url=excluded.official_url,
                install_mode=excluded.install_mode,
                emoji=excluded.emoji
            """,
            (
                item["slug"],
                item["name"],
                json.dumps(item["aliases"], ensure_ascii=False),
                item["category"],
                item["source_type"],
                item["source_id"],
                item["official_url"],
                item["install_mode"],
                item["emoji"],
                now,
            ),
        )
    await db.commit()


def row_to_dict(row: aiosqlite.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    if "aliases" in data and isinstance(data["aliases"], str):
        try:
            data["aliases"] = json.loads(data["aliases"])
        except json.JSONDecodeError:
            data["aliases"] = []
    if "processed" in data:
        data["processed"] = bool(data["processed"])
    return data
