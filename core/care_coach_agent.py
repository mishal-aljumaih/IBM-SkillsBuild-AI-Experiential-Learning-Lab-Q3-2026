"""
care_coach_agent.py — Local Care Coach Agent
---------------------------------------------
Public API:
  get_break_history(break_type)  -> str   summary of today's break log
  search_health_tips(break_type) -> str   rotating tip from docs/health_tips.txt
  run(context)                   -> dict  local decision engine
  warmup_model()                          no-op kept for startup compatibility
  ask_question(question)         -> dict  delegates to insights_agent
"""

import os

from core import database

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIPS_PATH = os.path.join(ROOT_DIR, "docs", "health_tips.txt")


def get_break_history(break_type: str) -> str:
    """Query today's break log and return a one-line summary."""
    rows = database.get_breaks_today()
    filtered = [r for r in rows if r["type"] == break_type]
    done = sum(1 for r in filtered if r["response"] == "done")
    snooze = sum(1 for r in filtered if r["response"] == "snooze")
    skip = sum(1 for r in filtered if r["response"] == "skip")
    return f"{break_type} breaks today: {done} done, {snooze} snooze, {skip} skip"


def search_health_tips(break_type: str) -> str:
    """Return one tip from health_tips.txt matching the break_type tag, rotating by count."""
    tag = "[eye]" if break_type == "eye" else "[move]"
    tips = []
    try:
        with open(TIPS_PATH, "r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if stripped.startswith(tag):
                    tips.append(stripped[len(tag):].strip())
    except OSError:
        return "Take a short break and rest your eyes."

    if not tips:
        return "Take a short break and rest your eyes."

    rows = database.get_breaks_today()
    count = sum(1 for r in rows if r["type"] == break_type)
    return tips[count % len(tips)]


def _count_consecutive_skip_snooze(history: list, break_type: str) -> int:
    """
    Count how many consecutive skip-or-snooze responses appear at the END of
    today's history for the given break_type.
    """
    type_responses = [
        row["response"]
        for row in history
        if row["type"] == break_type and row["response"] not in ("pending",)
    ]
    count = 0
    for resp in reversed(type_responses):
        if resp in ("skip", "snooze"):
            count += 1
        else:
            break
    return count


def run(context: dict) -> dict:
    """
    Decide whether to remind_now, wait, or offer a shorter_break using local rules.

    Returns:
        {"decision": str, "message": str, "source": "local"}
    """
    break_type = context.get("break_type", "eye")
    history = context.get("history", [])

    if context.get("dnd"):
        msg = (
            "I'll remind you again in a moment — carry on for now."
            if break_type == "eye"
            else "I'll remind you to move soon — finish what you're doing first."
        )
        return {"decision": "wait", "message": msg, "source": "local"}

    consecutive = _count_consecutive_skip_snooze(history, break_type)
    if consecutive >= 2:
        msg = (
            "Just 10 seconds: look out the window to relax your eyes."
            if break_type == "eye"
            else "Just 1 minute: stand up and have a quick stretch."
        )
        return {"decision": "shorter_break", "message": msg, "source": "local"}

    return {
        "decision": "remind_now",
        "message": search_health_tips(break_type),
        "source": "local",
    }


def warmup_model():
    """No-op kept for startup compatibility; local rules need no warm-up."""
    return None


def ask_question(question: str) -> dict:
    """Pass user questions about screen time or break history to the Insights Agent."""
    from core import insights_agent
    return insights_agent.ask_insights(question)


if __name__ == "__main__":
    database.init_db()

    test_context = {
        "break_type": "eye",
        "state": "Working",
        "dnd": False,
        "history": [],
    }
    print("Running local care coach agent (eye break, DND off)…")
    result = run(test_context)
    print(f"  decision : {result['decision']}")
    print(f"  message  : {result['message']}")
    print(f"  source   : {result['source']}")

    test_context_dnd = {
        "break_type": "move",
        "state": "Working",
        "dnd": True,
        "history": [],
    }
    print("\nRunning local care coach agent (move break, DND ON)…")
    result_dnd = run(test_context_dnd)
    print(f"  decision : {result_dnd['decision']}")
    print(f"  message  : {result_dnd['message']}")
    print(f"  source   : {result_dnd['source']}")
