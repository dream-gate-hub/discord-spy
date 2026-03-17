"""SQLite storage layer for Discord Spy."""

import json
import logging
from dataclasses import dataclass

import aiosqlite

logger = logging.getLogger(__name__)

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    server_name TEXT NOT NULL,
    channel_name TEXT NOT NULL,
    author TEXT NOT NULL,
    content TEXT NOT NULL,
    jump_url TEXT NOT NULL,
    summary TEXT NOT NULL,
    translation TEXT NOT NULL,
    tags TEXT NOT NULL,
    is_tipsy BOOLEAN NOT NULL,
    reported BOOLEAN NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

# Module-level connection holder
_db_path: str = ""


async def init_db(db_path: str) -> None:
    """Initialize the database and create tables."""
    global _db_path
    _db_path = db_path
    async with aiosqlite.connect(db_path) as db:
        await db.execute(_CREATE_TABLE)
        await db.commit()
    logger.info(f"Database initialized at {db_path}")


async def save_message(
    server_name: str,
    channel_name: str,
    author: str,
    content: str,
    jump_url: str,
    summary: str,
    translation: str,
    tags: list[str],
    is_tipsy: bool,
) -> int:
    """Insert a matched message into the database.

    Returns:
        The inserted row ID.
    """
    async with aiosqlite.connect(_db_path) as db:
        cursor = await db.execute(
            """INSERT INTO messages
            (server_name, channel_name, author, content, jump_url, summary, translation, tags, is_tipsy)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                server_name,
                channel_name,
                author,
                content,
                jump_url,
                summary,
                translation,
                json.dumps(tags, ensure_ascii=False),
                is_tipsy,
            ),
        )
        await db.commit()
        row_id = cursor.lastrowid
        logger.info(f"Saved message id={row_id} from {author} in {server_name}/{channel_name}")
        return row_id


@dataclass
class StoredMessage:
    """A message record from the database."""

    id: int
    server_name: str
    channel_name: str
    author: str
    content: str
    jump_url: str
    summary: str
    translation: str
    tags: list[str]
    is_tipsy: bool
    created_at: str


async def get_unreported_messages(is_tipsy: bool) -> list[StoredMessage]:
    """Get all messages that haven't been included in a daily report yet."""
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM messages WHERE reported = 0 AND is_tipsy = ? ORDER BY created_at ASC",
            (is_tipsy,),
        )
        rows = await cursor.fetchall()
        return [
            StoredMessage(
                id=row["id"],
                server_name=row["server_name"],
                channel_name=row["channel_name"],
                author=row["author"],
                content=row["content"],
                jump_url=row["jump_url"],
                summary=row["summary"],
                translation=row["translation"],
                tags=json.loads(row["tags"]),
                is_tipsy=bool(row["is_tipsy"]),
                created_at=row["created_at"],
            )
            for row in rows
        ]


async def mark_as_reported(message_ids: list[int]) -> None:
    """Mark messages as included in a daily report."""
    if not message_ids:
        return
    placeholders = ",".join("?" for _ in message_ids)
    async with aiosqlite.connect(_db_path) as db:
        await db.execute(
            f"UPDATE messages SET reported = 1 WHERE id IN ({placeholders})",
            message_ids,
        )
        await db.commit()
    logger.info(f"Marked {len(message_ids)} messages as reported")
