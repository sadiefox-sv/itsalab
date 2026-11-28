"""
Purchase-goal tracking. This intentionally lives outside Actual's own
database — goals ("save $2000 for a GPU by Nov") aren't a concept Actual
has, and bolting extra tables onto its schema is asking for trouble on the
next Actual upgrade. Plain SQLite file instead, backed up the same way you
already back up Linkwarden (systemd timer + rsync to nas-host).
"""
import datetime
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict, dataclass

from app.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    target_amount REAL NOT NULL,
    saved_amount REAL NOT NULL DEFAULT 0,
    target_date TEXT,            -- ISO date, nullable
    priority INTEGER NOT NULL DEFAULT 3,  -- 1 = highest
    notes TEXT,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'  -- active | done | abandoned
);
"""


@contextmanager
def _db():
    os.makedirs(os.path.dirname(settings.goals_db_path), exist_ok=True)
    conn = sqlite3.connect(settings.goals_db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


@dataclass
class Goal:
    id: int
    name: str
    target_amount: float
    saved_amount: float
    target_date: str | None
    priority: int
    notes: str | None
    created_at: str
    status: str

    @property
    def remaining(self) -> float:
        return round(max(self.target_amount - self.saved_amount, 0), 2)


def create_goal(name: str, target_amount: float, target_date: str | None = None,
                 priority: int = 3, notes: str | None = None) -> Goal:
    with _db() as conn:
        cur = conn.execute(
            "INSERT INTO goals (name, target_amount, target_date, priority, notes, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (name, target_amount, target_date, priority, notes, datetime.datetime.utcnow().isoformat()),
        )
        # Fetch on the SAME connection/transaction, not via get_goal() (which
        # opens a separate connection) — the insert hasn't committed yet at
        # this point, so a second connection wouldn't be able to see it.
        row = conn.execute("SELECT * FROM goals WHERE id = ?", (cur.lastrowid,)).fetchone()
        return Goal(**dict(row))


def get_goal(goal_id: int) -> Goal | None:
    with _db() as conn:
        row = conn.execute("SELECT * FROM goals WHERE id = ?", (goal_id,)).fetchone()
        return Goal(**dict(row)) if row else None


def list_goals(status: str = "active") -> list[Goal]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT * FROM goals WHERE status = ? ORDER BY priority ASC, target_date ASC",
            (status,),
        ).fetchall()
        return [Goal(**dict(r)) for r in rows]


def update_saved_amount(goal_id: int, saved_amount: float) -> Goal | None:
    with _db() as conn:
        conn.execute("UPDATE goals SET saved_amount = ? WHERE id = ?", (saved_amount, goal_id))
    return get_goal(goal_id)


def set_status(goal_id: int, status: str) -> Goal | None:
    with _db() as conn:
        conn.execute("UPDATE goals SET status = ? WHERE id = ?", (status, goal_id))
    return get_goal(goal_id)


def delete_goal(goal_id: int) -> bool:
    with _db() as conn:
        cur = conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
        return cur.rowcount > 0


def goals_as_dicts(status: str = "active") -> list[dict]:
    return [
        {**asdict(g), "remaining": g.remaining}
        for g in list_goals(status)
    ]
