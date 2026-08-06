"""SQLite persistence for outfits + wardrobe sync (offline-first mobile)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite

from app.config import settings
from app.models.schemas import Outfit, OutfitCreate, OutfitSlots, WardrobeSyncRequest

_SCHEMA = """
CREATE TABLE IF NOT EXISTS outfits (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    avatar_id TEXT NOT NULL,
    name TEXT NOT NULL,
    slots_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_meta (
    user_id TEXT PRIMARY KEY,
    favorites_json TEXT NOT NULL,
    recents_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def init_db() -> None:
    Path(settings.database_path).parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(settings.database_path) as db:
        await db.executescript(_SCHEMA)
        await db.commit()


async def list_outfits(user_id: str) -> list[Outfit]:
    async with aiosqlite.connect(settings.database_path) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            "SELECT * FROM outfits WHERE user_id = ? ORDER BY updated_at DESC",
            (user_id,),
        )
    return [
        Outfit(
            id=row["id"],
            user_id=row["user_id"],
            avatar_id=row["avatar_id"],
            name=row["name"],
            slots=OutfitSlots.model_validate(json.loads(row["slots_json"])),
            updated_at=row["updated_at"],
        )
        for row in rows
    ]


async def create_outfit(user_id: str, body: OutfitCreate) -> Outfit:
    outfit_id = f"outfit_{uuid.uuid4().hex[:12]}"
    updated = _now()
    async with aiosqlite.connect(settings.database_path) as db:
        await db.execute(
            """
            INSERT INTO outfits (id, user_id, avatar_id, name, slots_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                outfit_id,
                user_id,
                body.avatar_id,
                body.name,
                body.slots.model_dump_json(),
                updated,
            ),
        )
        await db.commit()
    return Outfit(
        id=outfit_id,
        user_id=user_id,
        avatar_id=body.avatar_id,
        name=body.name,
        slots=body.slots,
        updated_at=updated,
    )


async def sync_wardrobe(req: WardrobeSyncRequest) -> tuple[list[Outfit], list[str], list[str], str]:
    updated = _now()
    async with aiosqlite.connect(settings.database_path) as db:
        await db.execute("DELETE FROM outfits WHERE user_id = ?", (req.user_id,))
        for outfit in req.outfits:
            await db.execute(
                """
                INSERT OR REPLACE INTO outfits
                (id, user_id, avatar_id, name, slots_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    outfit.id,
                    req.user_id,
                    outfit.avatar_id,
                    outfit.name,
                    outfit.slots.model_dump_json(),
                    outfit.updated_at or updated,
                ),
            )
        await db.execute(
            """
            INSERT INTO user_meta (user_id, favorites_json, recents_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                favorites_json=excluded.favorites_json,
                recents_json=excluded.recents_json,
                updated_at=excluded.updated_at
            """,
            (
                req.user_id,
                json.dumps(req.favorites),
                json.dumps(req.recents),
                updated,
            ),
        )
        await db.commit()

    outfits = await list_outfits(req.user_id)
    favorites, recents = await get_user_meta(req.user_id)
    return outfits, favorites, recents, updated


async def get_user_meta(user_id: str) -> tuple[list[str], list[str]]:
    async with aiosqlite.connect(settings.database_path) as db:
        db.row_factory = aiosqlite.Row
        row = await db.execute_fetchall(
            "SELECT favorites_json, recents_json FROM user_meta WHERE user_id = ?",
            (user_id,),
        )
    if not row:
        return [], []
    return json.loads(row[0]["favorites_json"]), json.loads(row[0]["recents_json"])
