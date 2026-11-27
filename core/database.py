"""
database.py — Local SQLite storage for the Eye & Body Care Agent
-----------------------------------------------------------------
Two tables:
  breaks   — one row per break event (time, type, response)
  settings — simple key/value pairs for user preferences

This module is imported by activity_sensor.py (and later by the pop-up
and the Insights agent tools).

SQLite is built into Python — no extra install needed.
"""

import sqlite3
import os

# The database file sits in the project root folder
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT_DIR, "care_agent.db")


def get_connection() -> sqlite3.Connection:
    """Open (or create) the database and return a connection."""
    conn = sqlite3.connect(DB_PATH)
    # Return rows as dict-like objects so we can use row["column_name"]
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """
    Create the tables if they do not exist yet.
    Safe to call every time the app starts.
    """
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS breaks (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT    NOT NULL,   -- ISO-8601 e.g. "2026-11-13 21:05:00"
                type      TEXT    NOT NULL,   -- "eye" or "move"
                response  TEXT    NOT NULL    -- "pending" / "done" / "snooze" / "skip"
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS daily_work (
                date         TEXT PRIMARY KEY,
                work_seconds REAL NOT NULL DEFAULT 0
            )
        """)
        # Seed default settings the first time only (INSERT OR IGNORE)
        defaults = [
            ("eye_break_mins",  "20"),
            ("move_break_mins", "60"),
            ("idle_mins",       "2"),
            ("away_mins",       "5"),
            ("dnd_enabled",     "false"),
            ("test_mode",       "true"),
            ("ai_mode",         "auto"),
            ("cloud_api_url",   ""),
            ("cloud_api_key",   ""),
            ("cloud_model",     "ibm/granite-3-8b-instruct"),
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", defaults
        )
        conn.commit()


def log_break(break_type: str, response: str = "pending") -> int:
    """
    Insert a new break record and return its id.

    break_type : "eye" or "move"
    response   : "pending" (default), "done", "snooze", or "skip"
    """
    import datetime
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO breaks (timestamp, type, response) VALUES (?, ?, ?)",
            (timestamp, break_type, response),
        )
        conn.commit()
        return cursor.lastrowid


def update_break_response(break_id: int, response: str):
    """
    Update the response for an existing break row.
    Used in step 4 when the user clicks Done / Snooze / Skip.
    """
    with get_connection() as conn:
        conn.execute(
            "UPDATE breaks SET response = ? WHERE id = ?",
            (response, break_id),
        )
        conn.commit()


def get_breaks_today():
    """
    Return all break rows for today as a list of sqlite3.Row objects.
    Each row has: id, timestamp, type, response.
    """
    import datetime
    today = datetime.date.today().strftime("%Y-%m-%d")
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM breaks WHERE timestamp LIKE ? ORDER BY timestamp",
            (f"{today}%",),
        ).fetchall()
    return rows


def get_setting(key: str, default: str = "") -> str:
    """Read one setting value; return default if the key does not exist."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str):
    """Write (insert or update) a setting value."""
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?)"
            "  ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        conn.commit()


def get_breaks_last_n_days(days: int = 7):
    """
    Return all break rows from the last `days` days (including today),
    ordered oldest-first.
    """
    import datetime
    start_date = (datetime.date.today() - datetime.timedelta(days=days - 1)).strftime("%Y-%m-%d")
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM breaks WHERE substr(timestamp, 1, 10) >= ? ORDER BY timestamp",
            (start_date,),
        ).fetchall()
    return rows


def clear_all_breaks():
    """Delete all rows from the breaks and daily_work tables."""
    with get_connection() as conn:
        conn.execute("DELETE FROM breaks")
        conn.execute("DELETE FROM daily_work")
        conn.commit()


def add_work_seconds(seconds: float, date_str: str = None):
    """Add active Working seconds to today's (or date_str's) daily_work row."""
    import datetime
    if seconds <= 0:
        return
    if date_str is None:
        date_str = datetime.date.today().strftime("%Y-%m-%d")
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO daily_work (date, work_seconds) VALUES (?, ?)"
            "  ON CONFLICT(date) DO UPDATE SET work_seconds = work_seconds + excluded.work_seconds",
            (date_str, float(seconds)),
        )
        conn.commit()


def get_work_seconds(date_str: str = None) -> float:
    """Return total recorded Working seconds for date_str (defaults to today)."""
    import datetime
    if date_str is None:
        date_str = datetime.date.today().strftime("%Y-%m-%d")
    with get_connection() as conn:
        row = conn.execute(
            "SELECT work_seconds FROM daily_work WHERE date = ?",
            (date_str,),
        ).fetchone()
    return float(row["work_seconds"]) if row else 0.0


def estimate_sitting_minutes(rows) -> int:
    """
    Estimate active sitting/screen minutes from a list of break rows for a day.

    Logic:
      - If there are no breaks, return 0.
      - Each break interval represents ~eye_break_mins (default 20 min) of active
        work before the reminder fired, or the actual gap between consecutive
        timestamps when capped at 60 min (to avoid counting long offline gaps).
      - Also adds 10 min if the user snoozed/skipped without a following break.
    """
    import datetime
    if not rows:
        return 0

    try:
        eye_mins = int(get_setting("eye_break_mins", "20"))
    except ValueError:
        eye_mins = 20

    timestamps = []
    for r in rows:
        try:
            timestamps.append(datetime.datetime.strptime(r["timestamp"][:19], "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue

    if not timestamps:
        return len(rows) * eye_mins

    # Start with the work block leading up to the first break
    total_mins = eye_mins
    for prev, curr in zip(timestamps, timestamps[1:]):
        gap_mins = (curr - prev).total_seconds() / 60.0
        # If gap is short (e.g. test mode 1 min) or normal work (<= 65 min), count actual gap
        # If gap > 65 min, user was likely away; count one normal work block instead
        if 0 < gap_mins <= 65:
            total_mins += gap_mins
        elif gap_mins > 65:
            total_mins += eye_mins

    return max(1, round(total_mins))


def get_daily_stats(date_str: str = None) -> dict:
    """Return aggregated stats for a single day (defaults to today)."""
    import datetime
    if date_str is None:
        date_str = datetime.date.today().strftime("%Y-%m-%d")

    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM breaks WHERE timestamp LIKE ? ORDER BY timestamp",
            (f"{date_str}%",),
        ).fetchall()

    eye_rows = [r for r in rows if r["type"] == "eye"]
    move_rows = [r for r in rows if r["type"] == "move"]

    done = sum(1 for r in rows if r["response"] == "done")
    snooze = sum(1 for r in rows if r["response"] == "snooze")
    skip = sum(1 for r in rows if r["response"] == "skip")
    pending = sum(1 for r in rows if r["response"] == "pending")
    answered = done + snooze + skip
    compliance_pct = round((done / answered) * 100) if answered > 0 else 100

    work_secs = get_work_seconds(date_str)
    sitting_mins = round(work_secs / 60) if work_secs > 0 else estimate_sitting_minutes(rows)

    return {
        "date": date_str,
        "total": len(rows),
        "eye_total": len(eye_rows),
        "eye_done": sum(1 for r in eye_rows if r["response"] == "done"),
        "eye_snooze": sum(1 for r in eye_rows if r["response"] == "snooze"),
        "eye_skip": sum(1 for r in eye_rows if r["response"] == "skip"),
        "move_total": len(move_rows),
        "move_done": sum(1 for r in move_rows if r["response"] == "done"),
        "move_snooze": sum(1 for r in move_rows if r["response"] == "snooze"),
        "move_skip": sum(1 for r in move_rows if r["response"] == "skip"),
        "done": done,
        "snooze": snooze,
        "skip": skip,
        "pending": pending,
        "compliance_pct": compliance_pct,
        "work_seconds": round(work_secs, 1),
        "sitting_mins": sitting_mins,
    }


def get_weekly_stats(days: int = 7) -> list:
    """Return a list of daily stats dicts for the last `days` days (oldest first)."""
    import datetime
    today = datetime.date.today()
    result = []
    for offset in range(days - 1, -1, -1):
        d = (today - datetime.timedelta(days=offset)).strftime("%Y-%m-%d")
        result.append(get_daily_stats(d))
    return result
