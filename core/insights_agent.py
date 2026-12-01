"""
insights_agent.py — Local Insights Agent
-----------------------------------------
Answers questions about today's sitting/work time, weekly summaries,
break completion rate, and eye/move health tips using local SQLite data.

Public API:
  get_usage_summary(period="today") -> dict   totals only for "today" or "week"
  ask_insights(question: str)       -> dict   {"answer": str, "source": "local"}
"""

from core import database
from core import care_coach_agent


def _format_duration(minutes: int, seconds: float = 0.0) -> str:
    """Format duration into a friendly string like '1h 20m', '12m', or '40s'."""
    if minutes <= 0 and seconds > 0:
        return f"{round(seconds)} seconds"
    if minutes <= 0:
        return "0 minutes"
    hours, mins = divmod(minutes, 60)
    if hours > 0 and mins > 0:
        return f"{hours}h {mins}m"
    if hours > 0:
        return f"{hours}h"
    return f"{mins}m"


def get_usage_summary(period: str = "today") -> dict:
    """
    Return aggregated totals ONLY for 'today' or 'week'.
    Includes work time, eye/move breaks done, snoozed, and skipped.
    """
    database.init_db()
    p = (period or "today").strip().lower()
    if p in ("week", "weekly", "7days", "7_days"):
        days = database.get_weekly_stats(7)
        work_seconds = round(sum(d["work_seconds"] for d in days), 1)
        work_minutes = sum(d["sitting_mins"] for d in days)
        return {
            "period": "week",
            "active_days": sum(1 for d in days if d["total"] > 0 or d["work_seconds"] > 0),
            "work_minutes": work_minutes,
            "work_seconds": work_seconds,
            "eye_done": sum(d["eye_done"] for d in days),
            "eye_snooze": sum(d["eye_snooze"] for d in days),
            "eye_skip": sum(d["eye_skip"] for d in days),
            "move_done": sum(d["move_done"] for d in days),
            "move_snooze": sum(d["move_snooze"] for d in days),
            "move_skip": sum(d["move_skip"] for d in days),
            "total_done": sum(d["done"] for d in days),
            "total_snooze": sum(d["snooze"] for d in days),
            "total_skip": sum(d["skip"] for d in days),
            "total_breaks": sum(d["total"] for d in days),
        }

    d = database.get_daily_stats()
    return {
        "period": "today",
        "work_minutes": d["sitting_mins"],
        "work_seconds": d["work_seconds"],
        "eye_done": d["eye_done"],
        "eye_snooze": d["eye_snooze"],
        "eye_skip": d["eye_skip"],
        "move_done": d["move_done"],
        "move_snooze": d["move_snooze"],
        "move_skip": d["move_skip"],
        "total_done": d["done"],
        "total_snooze": d["snooze"],
        "total_skip": d["skip"],
        "total_breaks": d["total"],
        "compliance_pct": d["compliance_pct"],
    }


def _local_insights(question: str) -> str:
    """Generate a concise local answer from SQLite stats and health tips."""
    q = question.lower()

    if "eye" in q and "tip" in q:
        return f"Eye tip: {care_coach_agent.search_health_tips('eye')}"

    if ("move" in q or "stretch" in q) and "tip" in q:
        return f"Move tip: {care_coach_agent.search_health_tips('move')}"

    if any(w in q for w in ("completion", "rate", "percent", "%", "score")):
        summary = get_usage_summary("today")
        pct = summary.get("compliance_pct", 100)
        return (
            f"Today's break completion rate is {pct}% "
            f"({summary['total_done']} done, {summary['total_snooze']} snoozed, "
            f"{summary['total_skip']} skipped)."
        )

    is_week = any(w in q for w in ("week", "weekly", "7 day", "7-day", "summary"))
    summary = get_usage_summary("week" if is_week else "today")
    dur = _format_duration(summary["work_minutes"], summary["work_seconds"])

    if is_week:
        return (
            f"This week you worked/sat for {dur} across {summary['active_days']} active day(s). "
            f"You completed {summary['total_done']} breaks ({summary['eye_done']} eye, "
            f"{summary['move_done']} move), snoozed {summary['total_snooze']}, and "
            f"skipped {summary['total_skip']}."
        )

    if any(w in q for w in ("sit", "sitting", "long", "work", "time", "screen")):
        return (
            f"Today you sat/worked for {dur}. "
            f"You completed {summary['eye_done']} eye break(s) and {summary['move_done']} move break(s) "
            f"(snoozed {summary['total_snooze']}, skipped {summary['total_skip']})."
        )

    return (
        f"Today: {dur} of work time, {summary['total_done']} breaks done "
        f"({summary['eye_done']} eye, {summary['move_done']} move), "
        f"{summary['total_snooze']} snoozed, {summary['total_skip']} skipped."
    )


def ask_insights(question: str) -> dict:
    """Answer a user question locally using get_usage_summary() and health tips."""
    question = (question or "").strip() or "How long did I sit today?"
    return {"answer": _local_insights(question), "source": "local"}
