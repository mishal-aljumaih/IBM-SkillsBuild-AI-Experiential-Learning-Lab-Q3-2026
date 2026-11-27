"""
care_coach_agent.py — AI Care Coach using IBM Granite 4 Micro via Ollama
------------------------------------------------------------------------
Public API:
  get_break_history(break_type)  -> str   tool function
  search_health_tips(break_type) -> str   tool function
  run(context)                   -> dict  main agent entry point
  warmup_model()                          silent warm-up call at startup

run() raises an exception on any failure (timeout, bad JSON, validation).
The caller (_call_ai_agent in agent_bridge.py) must catch exceptions and
return None so local rules take over.
"""

import os
import re
import json
import concurrent.futures

import ollama
from core import database

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MODEL = "granite4:micro"
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIPS_PATH = os.path.join(ROOT_DIR, "docs", "health_tips.txt")
ALLOWED_DECISIONS = {"remind_now", "wait", "shorter_break"}


# ---------------------------------------------------------------------------
# Tool functions (called by Python, exposed to Granite via tool schema)
# ---------------------------------------------------------------------------

def get_break_history(break_type: str) -> str:
    """Query today's break log and return a one-line summary."""
    rows = database.get_breaks_today()
    filtered = [r for r in rows if r["type"] == break_type]
    done   = sum(1 for r in filtered if r["response"] == "done")
    snooze = sum(1 for r in filtered if r["response"] == "snooze")
    skip   = sum(1 for r in filtered if r["response"] == "skip")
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
                    # Remove the [tag] prefix and leading space
                    tips.append(stripped[len(tag):].strip())
    except OSError:
        return "Take a short break and rest your eyes."

    if not tips:
        return "Take a short break and rest your eyes."

    # Rotate by how many breaks of this type have been done today
    rows = database.get_breaks_today()
    count = sum(1 for r in rows if r["type"] == break_type)
    return tips[count % len(tips)]


# ---------------------------------------------------------------------------
# Tool schema (Ollama / OpenAI format)
# ---------------------------------------------------------------------------

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_break_history",
            "description": (
                "Returns a summary of how many eye or move breaks the user has "
                "completed, snoozed, or skipped today."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "break_type": {
                        "type": "string",
                        "description": "The break type to query: 'eye' or 'move'.",
                    }
                },
                "required": ["break_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_health_tips",
            "description": (
                "Returns one evidence-based health tip relevant to the given break type "
                "('eye' or 'move') from the local knowledge base."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "break_type": {
                        "type": "string",
                        "description": "The break type for which a tip is needed: 'eye' or 'move'.",
                    }
                },
                "required": ["break_type"],
            },
        },
    },
]

# Map tool name → Python callable
_TOOL_MAP = {
    "get_break_history": get_break_history,
    "search_health_tips": search_health_tips,
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_prompt(context: dict, history_result: str = None, tip_result: str = None) -> list:
    """
    Build the messages list for ollama.chat().
    If history_result / tip_result are provided they are injected into the user
    message (fallback A path). Otherwise the tool schema drives data retrieval.
    """
    break_type = context.get("break_type", "eye")
    state      = context.get("state", "unknown")
    history    = context.get("history", [])

    system_msg = (
        "You are a health-care coach agent embedded in a desktop wellness app. "
        "Your job is to decide what to do when a break reminder fires. "
        "You have access to two tools: get_break_history and search_health_tips. "
        "Use get_break_history to check today's break history before deciding. "
        "Reply ONLY with a JSON object — no extra text, no markdown fences — "
        'in this exact format: {"decision": "<value>", "message": "<value>"}. '
        'decision must be one of: remind_now, wait, shorter_break. '
        "message must be a friendly sentence under 200 characters that describes the break. "
        "Decision rules: "
        "- Use 'shorter_break' ONLY when the user has skipped or snoozed at least 2 times today for this break type; "
        "  for shorter_break the message must offer a very short, easy option "
        "(e.g. 'Just 10 seconds: look out the window' for eye, 'Just 1 minute: stand and stretch' for move). "
        "- Use 'wait' only if something prevents reminding now (e.g. user is Idle or Away). "
        "- Otherwise use 'remind_now'."
    )

    # Build a readable summary from the sqlite3.Row history list
    if history:
        parts = [f"{r['type']}:{r['response']}" for r in history]
        history_summary = ", ".join(parts)
    else:
        history_summary = "none"
    user_content = (
        f"Break type: {break_type}\n"
        f"Current user state: {state}\n"
        f"Recent break history (type:response): {history_summary}\n"
    )

    if history_result is not None and tip_result is not None:
        user_content += (
            f"\nBreak history (from tool): {history_result}\n"
            f"Health tip (from tool): {tip_result}\n"
        )

    user_content += (
        "\nDecide whether to remind_now, wait, or suggest a shorter_break. "
        "Return only the JSON object."
    )

    return [
        {"role": "system", "content": system_msg},
        {"role": "user",   "content": user_content},
    ]


def _extract_json(text: str) -> dict:
    """
    Find and parse the first JSON object that contains a "decision" key.
    Handles markdown fences and extra text/objects around the JSON.
    """
    if not text or not text.strip():
        raise ValueError("Empty response from model")
    text = text.strip()
    # Strip markdown fences first
    text = re.sub(r"^```[a-z]*\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```\s*$", "", text)
    text = text.strip()
    # Try direct parse first (clean response)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Find the first {...} block that contains "decision"
    for match in re.finditer(r'\{[^{}]+\}', text, re.DOTALL):
        try:
            parsed = json.loads(match.group(0))
            if "decision" in parsed:
                return parsed
        except json.JSONDecodeError:
            continue
    raise ValueError(f"No valid decision JSON found in: {text[:200]!r}")


def _parse_response(response) -> dict:
    """Extract and parse the JSON payload from an ollama response object."""
    content = response.message.content or ""
    return _extract_json(content)


def _count_consecutive_skip_snooze(history: list, break_type: str) -> int:
    """
    Count how many consecutive skip-or-snooze responses appear at the END of
    today's history for the given break_type.

    Example: [done, skip, skip] → 2
             [skip, done, skip] → 1  (chain broken by 'done')
             []                 → 0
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
            break   # chain broken
    return count


# ---------------------------------------------------------------------------
# Main agent entry point
# ---------------------------------------------------------------------------

def run(context: dict) -> dict:
    """
    Run the care coach agent.

    Parameters
    ----------
    context : dict
        Keys: break_type (str), state (str), dnd (bool), history (list[str])

    Returns
    -------
    dict  {"decision": str, "message": str, "source": "AI"}

    Raises
    ------
    Exception on timeout, bad JSON, or validation failure.
    """
    break_type = context.get("break_type", "eye")

    # ------------------------------------------------------------------
    # Step 2 — PRIMARY call with tool schema (10-second timeout)
    # ------------------------------------------------------------------
    messages = _build_prompt(context)

    def _primary_call():
        return ollama.chat(
            model=MODEL,
            messages=messages,
            tools=TOOLS,
            options={"num_predict": 150},
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_primary_call)
        response = future.result(timeout=10)

    # ------------------------------------------------------------------
    # Step 3 — Tool-calling loop (up to 4 rounds to handle multi-step calls)
    # ------------------------------------------------------------------
    tool_calls = getattr(response.message, "tool_calls", None) or []
    used_tools = False

    for _round in range(4):
        if not tool_calls:
            break
        used_tools = True

        # Append the assistant message with its tool_calls
        messages.append({
            "role": "assistant",
            "content": response.message.content or "",
            "tool_calls": [
                {"function": {"name": tc.function.name,
                              "arguments": tc.function.arguments}}
                for tc in tool_calls
            ]
        })

        # Execute each requested tool and append the result
        for tc in tool_calls:
            tool_name = tc.function.name
            tool_args = tc.function.arguments or {}
            if isinstance(tool_args, str):
                tool_args = json.loads(tool_args)
            if tool_name in _TOOL_MAP:
                result_str = _TOOL_MAP[tool_name](**tool_args)
            else:
                result_str = f"Unknown tool: {tool_name}"
            messages.append({"role": "tool", "content": result_str, "name": tool_name})

        # Follow-up call — pass tools again so model can call more if needed
        def _followup_call(msgs=messages):
            return ollama.chat(
                model=MODEL,
                messages=msgs,
                tools=TOOLS,
                options={"num_predict": 150},
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(_followup_call)
            response = future.result(timeout=10)

        tool_calls = getattr(response.message, "tool_calls", None) or []

    if used_tools:
        # Model has finished tool calls; get the final JSON answer without tools
        def _final_call(msgs=messages):
            return ollama.chat(
                model=MODEL,
                messages=msgs,
                options={"num_predict": 150},
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(_final_call)
            response = future.result(timeout=10)

        parsed = _parse_response(response)

    else:
        # ------------------------------------------------------------------
        # Step 4 — Fallback A: no tools were called; inject results into prompt
        # ------------------------------------------------------------------
        history_result = get_break_history(break_type)
        tip_result     = search_health_tips(break_type)

        fallback_messages = _build_prompt(context,
                                          history_result=history_result,
                                          tip_result=tip_result)

        def _fallback_call():
            return ollama.chat(
                model=MODEL,
                messages=fallback_messages,
                options={"num_predict": 150},
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(_fallback_call)
            response = future.result(timeout=10)

        parsed = _parse_response(response)

    # ------------------------------------------------------------------
    # Step 6 — Post-validation (hard rules)
    # ------------------------------------------------------------------
    decision = parsed.get("decision", "")
    message  = parsed.get("message", "")

    if decision not in ALLOWED_DECISIONS:
        raise ValueError(f"AI returned invalid decision: {decision!r}")

    if not isinstance(message, str) or not (1 <= len(message) <= 200):
        raise ValueError(f"AI message failed validation (length={len(str(message))})")

    btype   = context.get("break_type", "eye")
    history = context.get("history", [])
    corrected = False

    # Hard rule: shorter_break requires at least 2 consecutive skip/snooze in a row.
    # Count from the end of today's history for this break type.
    if decision == "shorter_break":
        consecutive = _count_consecutive_skip_snooze(history, btype)
        if consecutive < 2:
            # AI fired too early — upgrade to remind_now
            decision  = "remind_now"
            corrected = True
            # If the message was a "just X seconds/minutes" short blurb, replace it
            # with a proper reminder tip from the knowledge base.
            is_short_blurb = any(
                w in message.lower()
                for w in ("just 10", "just 1 minute", "just a quick", "just 2")
            )
            if is_short_blurb:
                message = search_health_tips(btype)

    # For shorter_break that passed the check, enforce a clearly easy message.
    if decision == "shorter_break":
        short_ok = (
            len(message) <= 80
            and any(w in message.lower() for w in ("second", "minute", "quick", "just", "short"))
        )
        if not short_ok:
            message = (
                "Just 10 seconds: look out the window to relax your eyes."
                if btype == "eye"
                else "Just 1 minute: stand up and have a quick stretch."
            )

    if context.get("dnd"):
        decision = "wait"

    # ------------------------------------------------------------------
    # Step 7 — Return
    # ------------------------------------------------------------------
    source = "AI, corrected" if corrected else "AI"
    return {"decision": decision, "message": message, "source": source}


# ---------------------------------------------------------------------------
# Warm-up helper (called once at startup in a daemon thread)
# ---------------------------------------------------------------------------

def warmup_model():
    """
    Send a tiny no-op call to Ollama so the model is loaded into memory
    before the first real break fires.  Failure is silently ignored.
    """
    try:
        ollama.chat(
            model=MODEL,
            messages=[{"role": "user", "content": "hi"}],
            options={"num_predict": 1},
        )
    except Exception:
        pass


def ask_question(question: str) -> dict:
    """
    Supervisory multi-agent entry point: pass user questions about screen time,
    break history, or weekly summaries to the Insights Agent.
    """
    from core import insights_agent
    return insights_agent.ask_insights(question)


# ---------------------------------------------------------------------------
# Standalone test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import database as _db
    _db.init_db()

    test_context = {
        "break_type": "eye",
        "state":      "active",
        "dnd":        False,
        "history":    ["done", "skip"],
    }

    print("Running care coach agent (eye break, DND off)…")
    try:
        result = run(test_context)
        print(f"  decision : {result['decision']}")
        print(f"  message  : {result['message']}")
        print(f"  source   : {result['source']}")
    except Exception as exc:
        print(f"  Agent failed: {exc}")

    test_context_dnd = {
        "break_type": "move",
        "state":      "active",
        "dnd":        True,
        "history":    [],
    }

    print("\nRunning care coach agent (move break, DND ON)…")
    try:
        result = run(test_context_dnd)
        print(f"  decision : {result['decision']}  (should be 'wait' — DND forced)")
        print(f"  message  : {result['message']}")
        print(f"  source   : {result['source']}")
    except Exception as exc:
        print(f"  Agent failed: {exc}")
