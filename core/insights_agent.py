"""
insights_agent.py — Step 7 of the Eye & Body Care Agent
--------------------------------------------------------
AI Insights Agent powered by IBM Granite 4 Micro via Ollama, with a reliable
plain-numbers fallback when Ollama is offline.

Public API:
  get_usage_summary(period="today") -> dict   totals only for "today" or "week"
  ask_insights(question: str)       -> dict   {"answer": str, "source": "AI" | "local"}
"""

import json
import concurrent.futures

import ollama
from core import database

MODEL = "granite4:micro"
AI_TIMEOUT_SECS = 15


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


# ---------------------------------------------------------------------------
# Tool function (totals only — never raw rows)
# ---------------------------------------------------------------------------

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
    }


def _get_usage_summary_tool(period: str = "today") -> str:
    """JSON wrapper for Ollama tool calling."""
    return json.dumps(get_usage_summary(period))


# ---------------------------------------------------------------------------
# Tool schema for Ollama / Granite
# ---------------------------------------------------------------------------

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_usage_summary",
            "description": (
                "Returns aggregated usage totals for 'today' or 'week': "
                "work_minutes, work_seconds, eye/move breaks done, snoozed, and skipped."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "period": {
                        "type": "string",
                        "description": "Summary period: 'today' or 'week'.",
                    }
                },
                "required": ["period"],
            },
        },
    },
]

_TOOL_MAP = {
    "get_usage_summary": _get_usage_summary_tool,
}


# ---------------------------------------------------------------------------
# AI Call + Plain-Numbers Fallback
# ---------------------------------------------------------------------------

def _call_ai_insights(question: str) -> str:
    """Ask IBM Granite via Ollama using get_usage_summary(period)."""
    system_prompt = (
        "You are the Insights Agent for the Eye & Body Care desktop app. "
        "Keep answers short and friendly (2-3 sentences), use simple numbers from "
        "get_usage_summary, and never give medical diagnoses. "
        "Use 'today' or 'week' when calling get_usage_summary."
    )

    today_totals = get_usage_summary("today")
    week_totals = get_usage_summary("week")

    messages = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": (
                f"Question: {question}\n\n"
                f"Today totals: {json.dumps(today_totals)}\n"
                f"Week totals: {json.dumps(week_totals)}"
            ),
        },
    ]

    response = ollama.chat(model=MODEL, messages=messages, tools=TOOLS)

    if getattr(response.message, "tool_calls", None):
        messages.append(response.message)
        for tc in response.message.tool_calls:
            fn_name = tc.function.name
            fn_args = tc.function.arguments or {}
            if isinstance(fn_args, str):
                try:
                    fn_args = json.loads(fn_args)
                except json.JSONDecodeError:
                    fn_args = {}
            fn = _TOOL_MAP.get(fn_name)
            tool_out = fn(**fn_args) if fn else json.dumps({"error": f"Unknown tool: {fn_name}"})
            messages.append({"role": "tool", "content": str(tool_out)})

        response = ollama.chat(model=MODEL, messages=messages)

    content = (response.message.content or "").strip()
    if not content:
        raise ValueError("Empty response from Ollama")
    return content


def _local_insights(question: str) -> str:
    """Plain-numbers backup answer from get_usage_summary when Ollama is closed."""
    q = question.lower()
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
    """
    Answer a user question about work/sitting time or weekly/daily break totals.

    Uses local Ollama (granite4:micro) if available, and falls back to the
    instant plain-numbers local answer from get_usage_summary().
    """
    question = (question or "").strip() or "How long did I sit today?"

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(_call_ai_insights, question)
            answer = future.result(timeout=AI_TIMEOUT_SECS)
        return {"answer": answer, "source": "AI"}
    except Exception:
        return {"answer": _local_insights(question), "source": "local"}
