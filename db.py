"""
Gestion de la base de données SQLite pour le bot d'alters.

Deux tables :
- alters  : chaque alter enregistré par un utilisateur (nom, avatar, description, couleur)
- fronts  : l'alter actuellement "aux commandes" (front) pour un utilisateur donné
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
import os

DB_PATH = Path(os.getenv("DB_PATH", str(Path(__file__).parent / "alters.db")))


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                avatar_url TEXT,
                description TEXT,
                color TEXT,
                UNIQUE(user_id, name COLLATE NOCASE)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS fronts (
                user_id TEXT PRIMARY KEY,
                alter_name TEXT NOT NULL
            )
            """
        )
        conn.commit()


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


# ---------- Alters ----------

def add_alter(user_id: str, name: str, avatar_url: str | None = None,
              description: str | None = None, color: str | None = None) -> bool:
    """Retourne False si un alter du même nom existe déjà pour cet utilisateur."""
    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO alters (user_id, name, avatar_url, description, color) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, name, avatar_url, description, color),
            )
            conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def get_alters(user_id: str) -> list[sqlite3.Row]:
    with get_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM alters WHERE user_id = ? ORDER BY name COLLATE NOCASE",
            (user_id,),
        )
        return cur.fetchall()


def get_alter_names(user_id: str, prefix: str = "") -> list[str]:
    """Utilisé pour l'autocomplétion des commandes slash."""
    with get_conn() as conn:
        cur = conn.execute(
            "SELECT name FROM alters WHERE user_id = ? AND name LIKE ? COLLATE NOCASE "
            "ORDER BY name COLLATE NOCASE LIMIT 25",
            (user_id, f"%{prefix}%"),
        )
        return [row["name"] for row in cur.fetchall()]


def get_alter(user_id: str, name: str) -> sqlite3.Row | None:
    with get_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM alters WHERE user_id = ? AND name = ? COLLATE NOCASE",
            (user_id, name),
        )
        return cur.fetchone()


def delete_alter(user_id: str, name: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM alters WHERE user_id = ? AND name = ? COLLATE NOCASE",
            (user_id, name),
        )
        conn.commit()
        return cur.rowcount > 0


def update_alter(user_id: str, name: str, field: str, value: str) -> bool:
    assert field in ("avatar_url", "description", "color", "name")
    with get_conn() as conn:
        cur = conn.execute(
            f"UPDATE alters SET {field} = ? WHERE user_id = ? AND name = ? COLLATE NOCASE",
            (value, user_id, name),
        )
        conn.commit()
        return cur.rowcount > 0


# ---------- Front (alter actif) ----------

def set_front(user_id: str, name: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO fronts (user_id, alter_name) VALUES (?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET alter_name = excluded.alter_name",
            (user_id, name),
        )
        conn.commit()


def get_front(user_id: str) -> str | None:
    with get_conn() as conn:
        cur = conn.execute("SELECT alter_name FROM fronts WHERE user_id = ?", (user_id,))
        row = cur.fetchone()
        return row["alter_name"] if row else None


def clear_front(user_id: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM fronts WHERE user_id = ?", (user_id,))
        conn.commit()
