"""SQLite persistence for notes, todos and chat messages."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS todos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    due_date TEXT,
    done INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def now_iso() -> str:
    """Return a timezone-aware creation timestamp."""

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection and make sure its parent directory exists."""

    path_text = str(path)
    if path_text != ":memory:":
        Path(path_text).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path_text)
    conn.row_factory = sqlite3.Row
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Create all tables if they do not exist."""

    conn.executescript(SCHEMA)
    conn.commit()


def _one(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------


def create_note(conn: sqlite3.Connection, title: str, body: str = "") -> dict[str, Any]:
    cur = conn.execute(
        "INSERT INTO notes (title, body, created_at) VALUES (?, ?, ?)",
        (title, body, now_iso()),
    )
    conn.commit()
    return get_note(conn, int(cur.lastrowid))


def get_note(conn: sqlite3.Connection, note_id: int) -> dict[str, Any] | None:
    return _one(conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone())


def list_notes(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM notes ORDER BY id DESC").fetchall()
    return [dict(row) for row in rows]


def delete_note(conn: sqlite3.Connection, note_id: int) -> bool:
    cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    conn.commit()
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Todos
# ---------------------------------------------------------------------------


def create_todo(
    conn: sqlite3.Connection, title: str, due_date: str | None = None
) -> dict[str, Any]:
    cur = conn.execute(
        "INSERT INTO todos (title, due_date, done, created_at) VALUES (?, ?, 0, ?)",
        (title, due_date, now_iso()),
    )
    conn.commit()
    return get_todo(conn, int(cur.lastrowid))


def get_todo(conn: sqlite3.Connection, todo_id: int) -> dict[str, Any] | None:
    return _one(conn.execute("SELECT * FROM todos WHERE id = ?", (todo_id,)).fetchone())


def list_todos(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM todos
        ORDER BY done ASC,
                 CASE WHEN due_date IS NULL THEN 1 ELSE 0 END ASC,
                 due_date ASC,
                 id DESC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def pending_todos(conn: sqlite3.Connection, limit: int = 5) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM todos
        WHERE done = 0
        ORDER BY CASE WHEN due_date IS NULL THEN 1 ELSE 0 END ASC,
                 due_date ASC,
                 id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def set_todo_done(
    conn: sqlite3.Connection, todo_id: int, done: bool
) -> dict[str, Any] | None:
    cur = conn.execute(
        "UPDATE todos SET done = ? WHERE id = ?", (1 if done else 0, todo_id)
    )
    conn.commit()
    if cur.rowcount == 0:
        return None
    return get_todo(conn, todo_id)


def delete_todo(conn: sqlite3.Connection, todo_id: int) -> bool:
    cur = conn.execute("DELETE FROM todos WHERE id = ?", (todo_id,))
    conn.commit()
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------


def add_message(conn: sqlite3.Connection, role: str, content: str) -> dict[str, Any]:
    cur = conn.execute(
        "INSERT INTO messages (role, content, created_at) VALUES (?, ?, ?)",
        (role, content, now_iso()),
    )
    conn.commit()
    return _one(conn.execute("SELECT * FROM messages WHERE id = ?", (cur.lastrowid,)).fetchone())


def list_messages(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM (
            SELECT * FROM messages ORDER BY id DESC LIMIT ?
        ) ORDER BY id ASC
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def clear_messages(conn: sqlite3.Connection) -> int:
    cur = conn.execute("DELETE FROM messages")
    conn.commit()
    return cur.rowcount


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    row = conn.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM notes) AS notes,
            (SELECT COUNT(*) FROM todos) AS todos,
            (SELECT COUNT(*) FROM messages) AS messages
        """
    ).fetchone()
    return {"notes": int(row["notes"]), "todos": int(row["todos"]), "messages": int(row["messages"])}
