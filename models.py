"""
Domain models for the Task Queue Manager.

Uses stdlib sqlite3 directly (no ORM).
The state machine lives here — not in routes — so it's always enforced.
"""
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from enum import Enum


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


# The state machine: maps current status -> allowed next statuses
VALID_TRANSITIONS: dict = {
    TaskStatus.PENDING: {TaskStatus.RUNNING, TaskStatus.FAILED},
    TaskStatus.RUNNING: {TaskStatus.DONE, TaskStatus.FAILED},
    TaskStatus.DONE: set(),    # terminal
    TaskStatus.FAILED: set(),  # terminal
}


def validate_transition(current: TaskStatus, new: TaskStatus) -> None:
    """Raise ValueError if the transition is not allowed."""
    allowed = VALID_TRANSITIONS.get(current, set())
    if new not in allowed:
        raise ValueError(
            f"Cannot transition from '{current.value}' to '{new.value}'. "
            f"Allowed: {sorted(s.value for s in allowed) or 'none (terminal state)'}."
        )


class Database:
    """
    Thin wrapper around sqlite3 for task persistence.

    Supports both file-based and in-memory databases. For in-memory databases,
    a single shared connection is kept open (required because :memory: databases
    are connection-scoped).
    """

    def __init__(self, db_path: str = "taskqueue.db"):
        self.db_path = db_path
        self._in_memory = db_path == ":memory:"
        self._shared_conn = None
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        if self._in_memory:
            return self._shared_conn
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    @contextmanager
    def _transaction(self):
        if self._in_memory:
            conn = self._shared_conn
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        else:
            conn = self._connect()
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        if self._in_memory:
            self._shared_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._shared_conn.row_factory = sqlite3.Row

        with self._transaction() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    name          TEXT    NOT NULL CHECK(length(name) BETWEEN 1 AND 200),
                    payload       TEXT,
                    status        TEXT    NOT NULL DEFAULT 'pending'
                                          CHECK(status IN ('pending','running','done','failed')),
                    error_message TEXT,
                    created_at    TEXT    NOT NULL,
                    updated_at    TEXT    NOT NULL
                )
            """)
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)"
            )

    def create_task(self, name: str, payload) -> dict:
        now = _utcnow()
        with self._transaction() as conn:
            cur = conn.execute(
                "INSERT INTO tasks (name, payload, status, created_at, updated_at) "
                "VALUES (?, ?, 'pending', ?, ?)",
                (name, payload, now, now),
            )
            task_id = cur.lastrowid
        return self.get_task(task_id)

    def get_task(self, task_id: int):
        conn = self._connect() if not self._in_memory else self._shared_conn
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if not self._in_memory:
            conn.close()
        return dict(row) if row else None

    def list_tasks(self, status=None, limit: int = 50, offset: int = 0):
        conn = self._connect() if not self._in_memory else self._shared_conn
        where = "WHERE status = ?" if status else ""
        params_filter = (status,) if status else ()

        total = conn.execute(
            f"SELECT COUNT(*) FROM tasks {where}", params_filter
        ).fetchone()[0]

        rows = conn.execute(
            f"SELECT * FROM tasks {where} "
            f"ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (*params_filter, limit, offset),
        ).fetchall()

        if not self._in_memory:
            conn.close()
        return [dict(r) for r in rows], total

    def transition_task(self, task_id: int, new_status: TaskStatus, error_message=None):
        task = self.get_task(task_id)
        if task is None:
            return None

        current = TaskStatus(task["status"])
        validate_transition(current, new_status)  # raises ValueError if invalid

        now = _utcnow()
        with self._transaction() as conn:
            conn.execute(
                "UPDATE tasks SET status = ?, error_message = ?, updated_at = ? "
                "WHERE id = ?",
                (new_status.value, error_message, now, task_id),
            )
        return self.get_task(task_id)

    def delete_task(self, task_id: int) -> bool:
        with self._transaction() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            return cur.rowcount > 0


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()
