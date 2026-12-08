"""Reading state and session statistics, kept in one small SQLite file."""

import os
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone


@dataclass
class BookState:
    book: str = ""
    title: str = ""
    author: str = ""
    percent: int | None = None


@dataclass
class Stats:
    today_secs: int
    week_secs: int
    streak_days: int
    week: list[tuple[date, int]]  # 7 days ending today, seconds each


class Store:
    def __init__(self, data_dir: str):
        os.makedirs(data_dir, exist_ok=True)
        self._db = sqlite3.connect(os.path.join(data_dir, "sleepdash.db"), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, device TEXT NOT NULL, start INTEGER NOT NULL,
                    secs INTEGER NOT NULL, book TEXT, received INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS sessions_device_start ON sessions(device, start);
                CREATE TABLE IF NOT EXISTS state (
                    device TEXT PRIMARY KEY, book TEXT, title TEXT, author TEXT,
                    percent INTEGER, updated INTEGER);
                """
            )

    def add_session(self, device: str, sid: str, start: int, secs: int, book: str) -> bool:
        """Store one reader.session event; duplicates (same id) are ignored."""
        if not sid or start <= 0 or secs <= 0 or secs > 24 * 3600:
            return False
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT OR IGNORE INTO sessions(id, device, start, secs, book, received) VALUES (?,?,?,?,?,?)",
                (sid, device, start, secs, book, int(time.time())),
            )
            return cur.rowcount == 1

    def get_state(self, device: str) -> BookState:
        with self._lock:
            row = self._db.execute(
                "SELECT book, title, author, percent FROM state WHERE device=?", (device,)
            ).fetchone()
        return BookState(*row) if row else BookState()

    def save_state(self, device: str, st: BookState) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO state(device, book, title, author, percent, updated) VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(device) DO UPDATE SET book=excluded.book, title=excluded.title, "
                "author=excluded.author, percent=excluded.percent, updated=excluded.updated",
                (device, st.book, st.title, st.author, st.percent, int(time.time())),
            )

    def stats(self, device: str, today: date, utc_offset: int) -> Stats:
        """Reading time per local day for the 7 days ending today, plus the streak."""
        tz = timezone(timedelta(seconds=utc_offset))
        first = today - timedelta(days=59)
        since = int(datetime(first.year, first.month, first.day, tzinfo=tz).timestamp())
        with self._lock:
            rows = self._db.execute(
                "SELECT start, secs FROM sessions WHERE device=? AND start>=?", (device, since)
            ).fetchall()
        per_day: dict[date, int] = {}
        for start, secs in rows:
            d = datetime.fromtimestamp(start, tz).date()
            per_day[d] = per_day.get(d, 0) + secs
        week = [(today - timedelta(days=i), per_day.get(today - timedelta(days=i), 0)) for i in range(6, -1, -1)]
        streak = 0
        d = today if per_day.get(today) else today - timedelta(days=1)
        while per_day.get(d):
            streak += 1
            d -= timedelta(days=1)
        return Stats(
            today_secs=per_day.get(today, 0),
            week_secs=sum(s for _, s in week),
            streak_days=streak,
            week=week,
        )
