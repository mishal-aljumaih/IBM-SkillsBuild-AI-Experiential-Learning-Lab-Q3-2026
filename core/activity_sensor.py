"""
activity_sensor.py — Steps 1 & 2 of the Eye & Body Care Agent
--------------------------------------------------------------
Counts mouse moves, mouse clicks, and key presses.
NEVER records which keys were typed — only the count.

States (based on time since last activity):
  Working  — active recently
  Idle     — no activity for IDLE_THRESHOLD seconds  → timers paused
  Away     — no activity for AWAY_THRESHOLD seconds  → counts as a natural
                                                        break, timers reset

Timers:
  Eye timer    — counts only real Working time; fires at EYE_BREAK_MINS
  Move timer   — counts only real Working time; fires at MOVE_BREAK_MINS

Do-Not-Disturb (DND):
  - Toggle with Ctrl+Shift+D.
  - If a break is due while DND is ON, the reminder is held and printed
    the moment DND is turned OFF.

Stop: Ctrl+C  or  type  q  and press Enter.

── TEST MODE ──────────────────────────────────────────────────────────────────
Set TEST_MODE = True to use short times so you can see everything quickly
without waiting 20 or 60 minutes.
"""

import os
import sys
import json
import time
import threading

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUS_PATH = os.path.join(ROOT_DIR, "sensor_status.json")
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from pynput import mouse, keyboard
from core import database          # local SQLite storage (core/database.py)
from ui import reminder_popup      # tkinter pop-up (ui/reminder_popup.py)
from core import agent_bridge      # AI / local-rule decision engine (core/agent_bridge.py)
from core import care_coach_agent  # AI agent (for warmup)

# Ensure stdout/stderr never raise UnicodeEncodeError on Windows consoles
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

# Lock so print calls from different threads don't interleave mid-line
_print_lock = threading.Lock()


def _print(*args, **kwargs):
    """Thread-safe print that ignores console/stream errors when running headless."""
    with _print_lock:
        try:
            print(*args, **kwargs)
        except Exception:
            pass

# ── TEST MODE vs NORMAL MODE ──────────────────────────────────────────────────
# Can be chosen via:
#   1. Command-line flag:  python activity_sensor.py --normal   or   --test
#   2. Saved setting in care_agent.db ("test_mode": "true" / "false")
def _resolve_test_mode() -> bool:
    """Determine whether to run in test mode from CLI flags or saved DB setting."""
    if "--normal" in sys.argv:
        return False
    if "--test" in sys.argv:
        return True
    database.init_db()
    return database.get_setting("test_mode", "true").strip().lower() == "true"

TEST_MODE = _resolve_test_mode()

def _int_setting(key: str, default: int) -> int:
    """Read a positive integer setting from the database, falling back to default."""
    try:
        val = int(database.get_setting(key, str(default)))
        return val if val > 0 else default
    except ValueError:
        return default


if TEST_MODE:
    SUMMARY_INTERVAL = 10    # summary every 10 seconds
    IDLE_THRESHOLD   = 30    # 30 seconds no activity → Idle
    AWAY_THRESHOLD   = 60    # 1 minute no activity  → Away (natural break)
    EYE_BREAK_SECS   = 60    # eye break every 1 minute of work
    MOVE_BREAK_SECS  = 180   # move break every 3 minutes of work
    SNOOZE_SECS      = 30    # snooze delay in test mode (30 seconds)
    WAIT_RETRY_SECS  = 60    # retry "wait" every 1 minute in test mode
    WAIT_MAX_SECS    = 120   # never delay more than 2 minutes total
else:
    database.init_db()
    SUMMARY_INTERVAL = 30    # summary every 30 seconds
    IDLE_THRESHOLD   = _int_setting("idle_mins", 2) * 60
    AWAY_THRESHOLD   = _int_setting("away_mins", 5) * 60
    EYE_BREAK_SECS   = _int_setting("eye_break_mins", 20) * 60
    MOVE_BREAK_SECS  = _int_setting("move_break_mins", 60) * 60
    SNOOZE_SECS      = 300   # snooze delay in normal mode (5 minutes)
    WAIT_RETRY_SECS  = 300   # retry "wait" every 5 minutes in normal mode
    WAIT_MAX_SECS    = 600   # never delay more than 10 minutes total

# ── Shared state ──────────────────────────────────────────────────────────────
event_count     = 0            # events counted since the last summary
last_event_time = time.time()  # time of the most recent mouse/key event
do_not_disturb  = False        # DND flag; toggled with Ctrl+Shift+D

# How many seconds of Working time have accumulated on each timer
eye_timer_secs  = 0.0
move_timer_secs = 0.0

# Track when we last ticked the timers (None = not started yet)
last_tick_time  = None

# Pending break reminders held while DND is ON
pending_eye_break  = False
pending_move_break = False

# A lock so threads never step on each other
state_lock = threading.Lock()


# ── Helper: current state ─────────────────────────────────────────────────────
def get_state() -> str:
    """Return 'Working', 'Idle', or 'Away' from time since last activity."""
    silent = time.time() - last_event_time
    if silent >= AWAY_THRESHOLD:
        return "Away"
    elif silent >= IDLE_THRESHOLD:
        return "Idle"
    else:
        return "Working"


# ── Helper: advance timers and fire breaks ────────────────────────────────────
def tick_timers() -> float:
    """
    Called every SUMMARY_INTERVAL seconds (inside the lock).
    Advances eye / move timers only while state is Working.
    Resets them when the user has been Away (natural break).
    Fires a break when a timer reaches its target.
    Returns the Working seconds elapsed in this tick (0.0 if Idle/Away).
    """
    global eye_timer_secs, move_timer_secs, last_tick_time
    global pending_eye_break, pending_move_break

    now   = time.time()
    state = get_state()

    if last_tick_time is None:
        # First call — just record the start time
        last_tick_time = now
        return 0.0

    elapsed = now - last_tick_time
    last_tick_time = now

    if state == "Away":
        # Natural break — reset both timers
        eye_timer_secs  = 0.0
        move_timer_secs = 0.0
        return 0.0

    if state == "Idle":
        # Paused — don't advance timers
        return 0.0

    # state == "Working" — advance both timers
    eye_timer_secs  += elapsed
    move_timer_secs += elapsed

    # Check if eye break is due (0.5s tolerance avoids slipping a full SUMMARY_INTERVAL on jitter)
    if eye_timer_secs >= EYE_BREAK_SECS - 0.5:
        eye_timer_secs = 0.0          # reset immediately
        pending_eye_break = True      # will be announced below (or held for DND)

    # Check if move break is due
    if move_timer_secs >= MOVE_BREAK_SECS - 0.5:
        move_timer_secs = 0.0
        pending_move_break = True

    return elapsed


# ── Mouse callbacks ────────────────────────────────────────────────────────────
def on_move(x, y):
    """Mouse moved — count it, update last-active time."""
    global event_count, last_event_time
    with state_lock:
        event_count     += 1
        last_event_time  = time.time()


def on_click(x, y, button, pressed):
    """Mouse clicked — count presses only."""
    global event_count, last_event_time
    if pressed:
        with state_lock:
            event_count     += 1
            last_event_time  = time.time()


def on_scroll(x, y, dx, dy):
    """Mouse scrolled — count each tick."""
    global event_count, last_event_time
    with state_lock:
        event_count     += 1
        last_event_time  = time.time()


# ── Keyboard callback & Ctrl+Shift+D hotkey ───────────────────────────────────
_CTRL_KEYS = {keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r}
_SHIFT_KEYS = {keyboard.Key.shift, keyboard.Key.shift_l, keyboard.Key.shift_r}
_held_modifiers: set = set()
_dnd_hotkey_latched = False


def _is_d_key(key) -> bool:
    """Return True if key represents the 'D' key (including Ctrl+D control char)."""
    vk = getattr(key, "vk", None)
    if vk == 68:  # 'D' virtual-key code on Windows
        return True
    ch = getattr(key, "char", None)
    return ch in ("d", "D", "\x04")


def on_key_press(key):
    """Key pressed — count only, never store the key itself; also handle Ctrl+Shift+D."""
    global event_count, last_event_time, _dnd_hotkey_latched
    with state_lock:
        event_count     += 1
        last_event_time  = time.time()

    if key in _CTRL_KEYS or key in _SHIFT_KEYS:
        _held_modifiers.add(key)
        return

    if _is_d_key(key) and not _dnd_hotkey_latched:
        has_ctrl = any(k in _held_modifiers for k in _CTRL_KEYS)
        has_shift = any(k in _held_modifiers for k in _SHIFT_KEYS)
        if has_ctrl and has_shift:
            _dnd_hotkey_latched = True
            threading.Thread(target=toggle_dnd, daemon=True).start()


def on_key_release(key):
    """Track modifier and D key releases so Ctrl+Shift+D toggles cleanly every time."""
    global _dnd_hotkey_latched
    _held_modifiers.discard(key)
    if _is_d_key(key):
        _dnd_hotkey_latched = False


# ── Break-fire helper (with wait / retry / deadline logic) ───────────────────
def _fire_break(break_type: str, state: str, dnd: bool):
    """
    Ask the agent whether to remind now, wait, or offer a shorter break.
    If the answer is "wait", sleep WAIT_RETRY_SECS and try again.
    After WAIT_MAX_SECS total waiting, show the popup regardless.

    Never writes a DB row for a "wait" decision — only logs when we
    actually show the popup.
    """
    try:
        deadline    = time.time() + WAIT_MAX_SECS
        attempt     = 0
        history     = database.get_breaks_today()

        while True:
            attempt += 1
            ctx    = {"break_type": break_type, "state": state,
                      "dnd": dnd, "history": history}
            result = agent_bridge.ask_care_coach(ctx)
            final_decision = result["decision"]   # always the corrected/final value
            final_message  = result["message"]
            source         = result.get("source", "?")

            if attempt == 1:
                _print(f"  [bridge] {break_type} → {final_decision} ({source}) | {final_message!r}")
            else:
                _print(f"  [bridge] {break_type} → {final_decision} ({source}) retry {attempt} | {final_message!r}")

            if final_decision != "wait":
                # Agent says go — log and show popup using the final corrected values
                bid = database.log_break(break_type, "pending")
                reminder_popup.show_popup(break_type, bid, final_message, final_decision)
                return

            # final_decision == "wait" — check the deadline
            remaining = deadline - time.time()
            if remaining <= 0:
                # Deadline reached: override and show anyway
                _print(f"  [bridge] {break_type} → deadline reached, showing popup now | {final_message!r}")
                bid = database.log_break(break_type, "pending")
                reminder_popup.show_popup(break_type, bid, final_message, final_decision)
                return

            # Sleep until the next retry (but not past the deadline)
            sleep_secs = min(WAIT_RETRY_SECS, remaining)
            _print(f"  [bridge] {break_type} → waiting {sleep_secs:.0f}s before retry…")
            time.sleep(sleep_secs)
            history = database.get_breaks_today()   # refresh history before retry
    except Exception as exc:
        _print(f"  [_fire_break] ERROR: {exc!r}")


# ── Do-Not-Disturb hotkey ─────────────────────────────────────────────────────
def toggle_dnd():
    """
    Ctrl+Shift+D — toggle DND.
    If any break reminders were waiting, print them now that DND is OFF.
    """
    global do_not_disturb, pending_eye_break, pending_move_break

    with state_lock:
        do_not_disturb = not do_not_disturb
        status = "ON  🔕" if do_not_disturb else "OFF 🔔"
        # Grab and clear pending breaks so we can announce them outside the lock
        fire_eye  = pending_eye_break  and not do_not_disturb
        fire_move = pending_move_break and not do_not_disturb
        if fire_eye:
            pending_eye_break  = False
        if fire_move:
            pending_move_break = False

    # Same collapse rule: if both due together, one move popup covers both
    if fire_eye and fire_move:
        fire_eye = False

    _print(f"\n  ── Do-Not-Disturb toggled: {status} ──\n")
    cur_state = get_state()
    if fire_eye:
        threading.Thread(target=_fire_break,
                         args=("eye", cur_state, False), daemon=True).start()
    if fire_move:
        threading.Thread(target=_fire_break,
                         args=("move", cur_state, False), daemon=True).start()


# ── Summary loop ──────────────────────────────────────────────────────────────
def summary_loop(stop_event: threading.Event):
    """
    Runs every SUMMARY_INTERVAL seconds.
    Ticks the timers, fires any due breaks, and prints the status line.
    """
    global event_count, pending_eye_break, pending_move_break, eye_timer_secs, last_tick_time

    with state_lock:
        if last_tick_time is None:
            last_tick_time = time.time()

    while not stop_event.is_set():
        stop_event.wait(timeout=SUMMARY_INTERVAL)
        if stop_event.is_set():
            break

        # ── Gather everything inside the lock ────────────────────────────────
        with state_lock:
            count           = event_count
            event_count     = 0

            worked_secs = tick_timers()   # advance timers, set pending_* flags if needed

            state           = get_state()
            dnd_flag        = do_not_disturb
            eye_left_secs   = max(0.0, EYE_BREAK_SECS  - eye_timer_secs)
            move_left_secs  = max(0.0, MOVE_BREAK_SECS - move_timer_secs)

            # Fire pending breaks only when DND is OFF
            fire_eye  = pending_eye_break  and not dnd_flag
            fire_move = pending_move_break and not dnd_flag
            if fire_eye:
                pending_eye_break  = False
            if fire_move:
                pending_move_break = False

            # If both are due at the same time, collapse to one move break.
            # Moving also rests the eyes, so we reset the eye timer too and
            # only show (and log) the move popup.
            if fire_eye and fire_move:
                fire_eye = False        # suppressed — move covers it
                eye_timer_secs = 0.0   # already reset in tick_timers, but be explicit

        # Save real Working seconds to the local database outside the lock
        if worked_secs > 0:
            database.add_work_seconds(worked_secs)

        # ── Ask the agent (each break in its own thread so sensor keeps running)
        if fire_eye:
            threading.Thread(target=_fire_break,
                             args=("eye", state, dnd_flag), daemon=True).start()
        if fire_move:
            threading.Thread(target=_fire_break,
                             args=("move", state, dnd_flag), daemon=True).start()

        # ── Print the summary line ────────────────────────────────────────────
        timestamp  = time.strftime("%H:%M:%S")
        dnd_label  = "ON " if dnd_flag else "OFF"
        eye_left_m = eye_left_secs  / 60
        mov_left_m = move_left_secs / 60

        # In test mode show seconds so changes are obvious
        if TEST_MODE:
            timer_part = (f"Eye: {eye_left_secs:5.0f}s  |  "
                          f"Move: {move_left_secs:5.0f}s")
        else:
            timer_part = (f"Eye: {eye_left_m:4.1f}m  |  "
                          f"Move: {mov_left_m:4.1f}m")

        _print(f"[{timestamp}]  Events: {count:4d}  |  State: {state:<8}  |  "
               f"DND: {dnd_label}  |  {timer_part}")


# ── 'q + Enter' quit & '? question' watcher ──────────────────────────────────
def quit_watcher(stop_event: threading.Event):
    """
    Type 'q' + Enter to stop the sensor.
    Type '? your question' + Enter to ask the Insights agent without stopping.
    """
    while True:
        try:
            line = input()
        except (EOFError, RuntimeError):
            break
        cmd = line.strip()
        if cmd.lower() == "q":
            _print("Stopping sensor…")
            stop_event.set()
            break
        if cmd.startswith("?"):
            question = cmd[1:].strip() or "How long did I sit today?"
            _print(f"  [insights] Asking: {question!r}…")
            res = care_coach_agent.ask_question(question)
            _print(f"  [insights ({res['source']})] {res['answer']}")


# ── Main ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    mode_label = "TEST MODE (short times)" if TEST_MODE else "NORMAL MODE"
    print(f"Eye & Body Care Agent — Activity Sensor  [{mode_label}]")
    print(f"Summary every {SUMMARY_INTERVAL}s.")
    if TEST_MODE:
        print(f"  Eye break every {EYE_BREAK_SECS}s of work  |  "
              f"Move break every {MOVE_BREAK_SECS}s of work")
        print(f"  Idle after {IDLE_THRESHOLD}s  |  Away after {AWAY_THRESHOLD}s")
    print("Toggle Do-Not-Disturb : Ctrl+Shift+D")
    print("Ask Insights Agent    : type  ? your question  and press Enter")
    print("Stop                  : Ctrl+C   or type  q  and press Enter\n")

    database.init_db()            # create tables (safe to call every run)
    reminder_popup.set_snooze_secs(SNOOZE_SECS)  # pass snooze delay to popup

    # Warm up the AI model in the background so the first real call is faster
    threading.Thread(target=care_coach_agent.warmup_model, daemon=True).start()

    stop_event = threading.Event()

    # Summary + timer thread
    threading.Thread(target=summary_loop, args=(stop_event,), daemon=True).start()

    # 'q' quit watcher
    threading.Thread(target=quit_watcher, args=(stop_event,), daemon=True).start()

    # Mouse listener
    ml = mouse.Listener(on_move=on_move, on_click=on_click, on_scroll=on_scroll)
    ml.daemon = True
    ml.start()

    # Keyboard listener (counts only + Ctrl+Shift+D DND toggle)
    kl = keyboard.Listener(on_press=on_key_press, on_release=on_key_release)
    kl.daemon = True
    kl.start()

    # Main thread — alive until Ctrl+C or 'q'
    def _write_status_file(running: bool = True):
        """Write live timer/state snapshot to sensor_status.json for the UI."""
        with state_lock:
            st = get_state()
            dnd_val = do_not_disturb
            extra = 0.0
            if running and st == "Working" and last_tick_time is not None:
                extra = min(float(SUMMARY_INTERVAL), max(0.0, time.time() - last_tick_time))
            eye_left = max(0, round(EYE_BREAK_SECS - (eye_timer_secs + extra)))
            move_left = max(0, round(MOVE_BREAK_SECS - (move_timer_secs + extra)))
        payload = {
            "running": running,
            "mode": "test" if TEST_MODE else "normal",
            "state": st if running else "Stopped",
            "dnd": dnd_val,
            "eye_left_secs": eye_left,
            "eye_target_secs": EYE_BREAK_SECS,
            "move_left_secs": move_left,
            "move_target_secs": MOVE_BREAK_SECS,
            "updated_at": time.time(),
        }
        try:
            with open(STATUS_PATH, "w", encoding="utf-8") as fh:
                json.dump(payload, fh)
        except OSError:
            pass

    try:
        _write_status_file(True)
        last_status_write = time.time()
        while not stop_event.is_set():
            time.sleep(0.5)
            if time.time() - last_status_write >= 1.0:
                _write_status_file(True)
                last_status_write = time.time()
    except KeyboardInterrupt:
        pass
    finally:
        _write_status_file(False)

    print("\nSensor stopped.")
