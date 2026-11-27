"""
show_breaks.py — Inspect and manage the break log in the local database.

Usage:
    python show_breaks.py           → print today's breaks
    python show_breaks.py clear     → delete ALL rows in the breaks table
                                      (useful when testing step 4)
"""

import os
import sys
import sqlite3

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from core import database

database.init_db()   # make sure the DB file exists before we query it

# ── Clear command ─────────────────────────────────────────────────────────────
if len(sys.argv) > 1 and sys.argv[1].lower() == "clear":
    with database.get_connection() as conn:
        conn.execute("DELETE FROM breaks")
        conn.commit()
    print("All break records deleted.")
    sys.exit(0)

# ── Show today's breaks ───────────────────────────────────────────────────────
rows = database.get_breaks_today()

if not rows:
    print("No breaks saved today.")
else:
    print(f"{'ID':<4}  {'Time':<19}  {'Type':<5}  Response")
    print("-" * 44)
    for row in rows:
        print(f"{row['id']:<4}  {row['timestamp']:<19}  {row['type']:<5}  {row['response']}")
    print(f"\nTotal: {len(rows)} break(s) today.")
