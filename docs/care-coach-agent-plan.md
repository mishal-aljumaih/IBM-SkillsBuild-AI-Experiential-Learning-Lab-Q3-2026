# Plan: Local Care Coach Agent

## Top-Level Overview

**Goal:** Provide a fast, offline-first Care Coach (`core/care_coach_agent.py`) that decides when and how to remind the user (`remind_now`, `wait`, or `shorter_break`) using local break history and evidence-based health tips.

**Scope:**
- `docs/health_tips.txt` (trusted local knowledge base)
- `core/care_coach_agent.py` (local decision rules + tip rotation + history summary)
- `core/agent_bridge.py` (bridge between `activity_sensor.py` and the local coach)
- `core/insights_agent.py` (local Insights Agent for dashboard Q&A)

---

## Architecture

```
_fire_break() in core/activity_sensor.py
    |
    v
ask_care_coach(context) in core/agent_bridge.py
    |
    v
care_coach_agent.run(context)
    |-- Checks DND flag -> "wait" if Do-Not-Disturb is ON
    |-- Checks today's break history -> "shorter_break" if 2+ consecutive skips/snoozes
    |-- Otherwise -> "remind_now" with a rotating tip from docs/health_tips.txt
    v
result = {"decision": ..., "message": ..., "source": "local"}
```

---

## Public Functions in `core/care_coach_agent.py`

- `get_break_history(break_type: str) -> str`: Queries `database.get_breaks_today()` and returns a summary (`done`, `snooze`, `skip`).
- `search_health_tips(break_type: str) -> str`: Reads `docs/health_tips.txt`, filters by `[eye]` or `[move]`, and rotates through tips based on today's break count.
- `run(context: dict) -> dict`: Applies the local decision rules (`wait`, `shorter_break`, `remind_now`) and returns `{"decision": str, "message": str, "source": "local"}`.
- `warmup_model()`: No-op kept for startup compatibility.
- `ask_question(question: str) -> dict`: Delegates dashboard Q&A to `core/insights_agent.py`.
