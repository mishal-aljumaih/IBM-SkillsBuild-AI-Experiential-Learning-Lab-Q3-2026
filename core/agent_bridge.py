"""
agent_bridge.py — Bridge between the desktop app and the AI Care Coach
-----------------------------------------------------------------------
The single public function is ask_care_coach(context).

It returns a dict:
    {
        "decision": "remind_now" | "wait" | "shorter_break",
        "message":  "<short friendly text shown in the pop-up>"
    }

Flow (ready for watsonx Orchestrate):
  1. Try to call the real AI agent (placeholder — will be filled in later).
  2. If the AI is unavailable, or if we are in offline / test mode,
     fall back to the local rule engine below.

Local rules (fallback):
  • DND is ON              → wait
  • 2+ skips in a row      → shorter_break
  • otherwise              → remind_now
"""

from core import database          # for get_breaks_today()
from core import care_coach_agent  # real AI agent (IBM Granite via Ollama)

# ── Friendly messages for each decision ──────────────────────────────────────
# Each entry is a dict keyed by break type ("eye" / "move").
MESSAGES = {
    "remind_now": {
        "eye":  "Time to rest your eyes! Look at something far away for 20 seconds.",
        "move": "Time to move! Stand up and stretch for a few minutes.",
    },
    "wait": {
        "eye":  "I'll remind you again in a moment — carry on for now.",
        "move": "I'll remind you to move soon — finish what you're doing first.",
    },
    "shorter_break": {
        "eye":  "You've skipped a few breaks. How about just 10 seconds looking away?",
        "move": "You've been sitting a while. Even a quick 2-minute stretch helps!",
    },
}


# ── Context dataclass (plain dict is fine for now) ────────────────────────────
# Callers pass a dict with these keys:
#   break_type   : "eye" or "move"
#   state        : "Working" | "Idle" | "Away"
#   dnd          : True | False
#   history      : list of sqlite3.Row from get_breaks_today()


def ask_care_coach(context: dict) -> dict:
    """
    Decide whether to remind now, wait, or offer a shorter break.

    Returns:
        {"decision": str, "message": str}

    Tries the AI agent first; falls back to local rules if unavailable.
    """
    # ── 1. Try the real AI agent ──────────────────────────────────────────────
    try:
        result = _call_ai_agent(context)
        if result:
            return result
    except Exception as exc:
        print(f"  [bridge] AI agent unavailable ({exc}); using local rules.")

    # ── 2. Local rule engine ──────────────────────────────────────────────────
    return _local_rules(context)


# ── Local rule engine ─────────────────────────────────────────────────────────
def _local_rules(context: dict) -> dict:
    """
    Simple rule-based fallback.  Rules applied in priority order:

    1. DND is ON        → wait  (sensor already holds popups during DND, but
                                  the bridge also signals this clearly)
    2. 2+ skips in a row (for this break type today)  → shorter_break
    3. Default          → remind_now
    """
    break_type = context["break_type"]
    dnd        = context.get("dnd", False)
    history    = context.get("history", [])

    # Rule 1: Do-Not-Disturb
    if dnd:
        return {"decision": "wait", "message": MESSAGES["wait"][break_type],
                "source": "local"}

    # Rule 2: count the last N responses for this break type
    # Walk the history backwards and count consecutive skips at the end
    type_responses = [
        row["response"]
        for row in history
        if row["type"] == break_type and row["response"] != "pending"
    ]
    consecutive_skips = 0
    for resp in reversed(type_responses):
        if resp == "skip":
            consecutive_skips += 1
        else:
            break   # chain broken — stop counting

    if consecutive_skips >= 2:
        return {"decision": "shorter_break",
                "message":  MESSAGES["shorter_break"][break_type],
                "source":   "local"}

    # Rule 3: default
    return {"decision": "remind_now",
            "message":  MESSAGES["remind_now"][break_type],
            "source":   "local"}


# ── AI agent call ─────────────────────────────────────────────────────────────
def _call_ai_agent(context: dict):
    """
    Call the local AI care coach (IBM Granite via Ollama).
    Returns the result dict on success, or None so local rules take over.
    """
    try:
        return care_coach_agent.run(context)
    except Exception as exc:
        print(f"  [bridge] AI failed: {exc}")
        return None
