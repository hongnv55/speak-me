from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY, started REAL, ended REAL, topic TEXT, level TEXT, mode TEXT, model TEXT,
  review_status TEXT DEFAULT 'none', review_note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS turns(
  id INTEGER PRIMARY KEY, session_id INTEGER REFERENCES sessions(id) ON DELETE CASCADE, created REAL,
  user_text TEXT DEFAULT '', assistant_text TEXT DEFAULT '', kind TEXT, better TEXT, reply TEXT DEFAULT '',
  explain TEXT, explain_status TEXT DEFAULT 'none', audio TEXT, mastered INTEGER DEFAULT 0, review TEXT);
CREATE INDEX IF NOT EXISTS turns_session ON turns(session_id);
"""


class DB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._con = sqlite3.connect(path, check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA foreign_keys=ON")
        self._con.executescript(_SCHEMA)
        # Lần chạy trước bị tắt giữa chừng thì không để trạng thái treo mãi.
        self._con.execute("UPDATE sessions SET review_status='error', review_note='Bị dừng giữa chừng' WHERE review_status='running'")
        self._con.execute("UPDATE sessions SET ended=COALESCE((SELECT MAX(created) FROM turns WHERE session_id=sessions.id), started) WHERE ended IS NULL")
        self._con.commit()

    def run(self, sql: str, *args) -> int:
        with self._lock:
            cur = self._con.execute(sql, args)
            self._con.commit()
            return cur.lastrowid if sql.lstrip().upper().startswith("INSERT") else cur.rowcount

    def all(self, sql: str, *args) -> list[dict]:
        with self._lock:
            return [self._row(r) for r in self._con.execute(sql, args).fetchall()]

    def one(self, sql: str, *args) -> dict | None:
        rows = self.all(sql, *args)
        return rows[0] if rows else None

    @staticmethod
    def _row(row: sqlite3.Row) -> dict:
        out = dict(row)
        for key in ("explain", "review"):
            if out.get(key):
                out[key] = json.loads(out[key])
        return out

    def update_turn(self, turn_id: int, **fields) -> dict | None:
        for key in ("explain", "review"):
            if fields.get(key) is not None:
                fields[key] = json.dumps(fields[key], ensure_ascii=False)
        cols = ", ".join(f"{k}=?" for k in fields)
        self.run(f"UPDATE turns SET {cols} WHERE id=?", *fields.values(), turn_id)
        return self.one("SELECT * FROM turns WHERE id=?", turn_id)

    def add_turn(self, session_id: int, user_text: str) -> int:
        return self.run("INSERT INTO turns(session_id, created, user_text) VALUES(?,?,?)", session_id, time.time(), user_text)
