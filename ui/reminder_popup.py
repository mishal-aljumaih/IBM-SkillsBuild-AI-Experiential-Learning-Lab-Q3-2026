"""
reminder_popup.py — Step 4 of the Eye & Body Care Agent
--------------------------------------------------------
Shows a small always-on-top pop-up when a break is due.

Buttons:
  Done      — logs "done",  dismisses the window
  Snooze    — logs "snooze", dismisses, re-shows after SNOOZE_SECS
  Skip      — logs "skip",  dismisses the window

Rules:
  • Only one window is shown at a time.
  • If a new break arrives while a window is already open, it is queued
    and shown the moment the current window closes.
  • If both eye and move are due together, activity_sensor already
    collapses them into a single move break before calling here.

The pop-up runs in its own thread so the sensor keeps working while
the window is open.

Imported and called by activity_sensor.py — not meant to be run alone.
"""

import tkinter as tk
import threading
import queue
import time
from core import database   # local SQLite (core/database.py)

# Snooze delay in seconds — overwritten by activity_sensor at import time
# via set_snooze_secs() so it respects TEST_MODE.
_SNOOZE_SECS = 300   # default: 5 minutes

def set_snooze_secs(seconds: int):
    """Called by activity_sensor.py to set snooze length from TEST_MODE."""
    global _SNOOZE_SECS
    _SNOOZE_SECS = seconds


# Tips shown in the pop-up
TIPS = {
    "eye":  "Look at something ~6 metres away\nfor 20 seconds to relax your eyes.",
    "move": "Stand up and move around\nfor 5–10 minutes to stretch your body.",
}

# Title shown in the pop-up header
# decision-aware: shorter_break gets a "Quick" prefix
TITLES = {
    ("eye",  "remind_now"):    "👁  Eye Break",
    ("eye",  "shorter_break"): "👁  Quick Eye Break",
    ("move", "remind_now"):    "🚶  Movement Break",
    ("move", "shorter_break"): "🚶  Quick Move Break",
}

def _get_title(break_type: str, decision: str) -> str:
    """Return the right title for a given break type and agent decision."""
    return TITLES.get((break_type, decision), TITLES.get((break_type, "remind_now"), "Break"))

# ── Queue-based serialiser ────────────────────────────────────────────────────
# Every (break_type, break_id) pair is put here.
# A single background worker thread drains the queue one at a time.
_popup_queue: queue.Queue = queue.Queue()
_worker_started = False
_worker_lock    = threading.Lock()


def _ensure_worker():
    """Start the popup worker thread the first time it is needed."""
    global _worker_started
    with _worker_lock:
        if not _worker_started:
            t = threading.Thread(target=_popup_worker, daemon=True)
            t.start()
            _worker_started = True


def _popup_worker():
    """
    Runs forever in a daemon thread.
    Blocks on the queue; shows each popup in turn, fully finishing one
    (including snooze re-show) before starting the next.
    """
    while True:
        break_type, break_id, message, decision = _popup_queue.get()
        _build_and_run(break_type, break_id, message, decision)


def show_popup(break_type: str, break_id: int, message: str = "", decision: str = "remind_now"):
    """
    Queue a popup for display.
    Returns immediately — the window appears when the worker is free.
    Safe to call from any thread.

    message  : optional friendly text from the agent; falls back to default tip if empty.
    decision : agent decision — used to pick the right title ("remind_now" or "shorter_break").
    """
    _ensure_worker()
    _popup_queue.put((break_type, break_id, message, decision))


# ── Window builder ────────────────────────────────────────────────────────────
def _build_and_run(break_type: str, break_id: int, message: str = "", decision: str = "remind_now"):
    """Create the Tk window, wait for a button click, then act on it."""

    result = {"action": None}   # mutable so button callbacks can write it

    # Use the agent's message if provided; otherwise fall back to the default tip
    display_text = message if message else TIPS[break_type]
    title_text   = _get_title(break_type, decision)

    # ── Build the window ──────────────────────────────────────────────────────
    root = tk.Tk()
    root.title("Eye & Body Care Agent")
    root.resizable(False, False)
    root.attributes("-topmost", True)   # always on top of other windows

    # Center on screen
    root.update_idletasks()
    w, h = 360, 220
    x = (root.winfo_screenwidth()  - w) // 2
    y = (root.winfo_screenheight() - h) // 2
    root.geometry(f"{w}x{h}+{x}+{y}")

    # Prevent closing with the X button (must use a button)
    root.protocol("WM_DELETE_WINDOW", lambda: None)

    # ── Content ───────────────────────────────────────────────────────────────
    tk.Label(root, text=title_text, font=("Segoe UI", 15, "bold"),
             pady=12).pack()

    tk.Label(root, text=display_text, font=("Segoe UI", 11),
             justify="center", wraplength=320, pady=4).pack()

    # ── Button callbacks ──────────────────────────────────────────────────────
    def on_done():
        result["action"] = "done"
        root.destroy()

    def on_snooze():
        result["action"] = "snooze"
        root.destroy()

    def on_skip():
        result["action"] = "skip"
        root.destroy()

    # ── Button row ────────────────────────────────────────────────────────────
    btn_frame = tk.Frame(root, pady=16)
    btn_frame.pack()

    snooze_label = (f"Snooze {_SNOOZE_SECS // 60} min"
                    if _SNOOZE_SECS >= 60 else f"Snooze {_SNOOZE_SECS}s")

    tk.Button(btn_frame, text="✔  Done",            width=10, font=("Segoe UI", 10),
              bg="#4CAF50", fg="white", command=on_done).grid(row=0, column=0, padx=6)
    tk.Button(btn_frame, text=f"⏱  {snooze_label}", width=12, font=("Segoe UI", 10),
              command=on_snooze).grid(row=0, column=1, padx=6)
    tk.Button(btn_frame, text="✖  Skip",            width=10, font=("Segoe UI", 10),
              bg="#f44336", fg="white", command=on_skip).grid(row=0, column=2, padx=6)

    root.mainloop()   # blocks this thread until the window is closed

    # ── Act on the result ─────────────────────────────────────────────────────
    action = result["action"] or "skip"   # treat window close as skip
    database.update_break_response(break_id, action)
    print(f"  → Break {break_id} ({break_type}): {action}")

    if action == "snooze":
        # Wait the snooze delay, then re-queue a NEW break row.
        # We call _build_and_run directly (not show_popup) so the snooze
        # re-show runs inside the same worker turn, before the next queued item.
        print(f"  → Snooze: will remind again in {_SNOOZE_SECS}s")
        time.sleep(_SNOOZE_SECS)
        new_id = database.log_break(break_type, "pending")
        _build_and_run(break_type, new_id, message, decision)   # keep same message+title
