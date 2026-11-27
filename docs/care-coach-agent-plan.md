# Plan: Step 6 — Care Coach Agent (IBM Granite via Ollama)

## Top-Level Overview

**Goal:** Replace the placeholder `_call_ai_agent()` in `agent_bridge.py` with a real AI agent
(`care_coach_agent.py`) that calls IBM Granite 4 Micro through the local Ollama server.
The agent uses real Ollama tool-calling so Granite decides when to call the tools itself.
Hard safety rules always stay in Python code and cannot be overridden by the model.

**Scope:**
- New file: `health_tips.txt` (knowledge base)
- New file: `care_coach_agent.py` (agent + tools + Ollama call)
- Updated file: `agent_bridge.py` (wire up `_call_ai_agent`, add source label)
- Updated file: `activity_sensor.py` (print source label in `_fire_break`)

**Not in scope:** Insights agent, chat UI, watsonx Orchestrate integration.

**Approach:**
Primary path — real Ollama tool-calling: pass the two tools in `ollama.chat(tools=[...])`
so Granite decides to call them, Python executes them, and the results are sent back
for the final JSON answer.
Fallback path A — if Ollama does not call the tools or tool-calling fails, call both
tools in Python and inject results into the prompt, then ask Ollama again.
Fallback path B — if Ollama is offline, too slow, or returns bad/unsafe output,
`_call_ai_agent` returns None and `_local_rules()` decides.

**Four user-requested changes incorporated:**
1. Real tool-calling via `ollama.chat(tools=[...])`, with Python-injection fallback
2. Hard rules applied AFTER the AI answers (DND check, output validation)
3. Model warm-up call in a background thread when the app starts
4. Source label always printed: `(AI)` or `(local)`

---

## Architecture

```
app start
    └── warmup_model()  [background thread]  <-- sends a tiny call to granite4:micro

_fire_break() in activity_sensor.py
    |
    v
ask_care_coach(context) in agent_bridge.py
    |-- tries _call_ai_agent(context)
    |       |
    |       |-- PRIMARY: ollama.chat(tools=[get_break_history, search_health_tips])
    |       |       |-- Granite calls tools → Python runs them → results sent back
    |       |       |-- Granite returns final JSON answer
    |       |
    |       |-- FALLBACK A (tool-calling failed or tools not called):
    |       |       |-- Python calls both tools directly
    |       |       |-- inject results into prompt, call ollama.chat() again
    |       |
    |       |-- POST-VALIDATION (applied to result from either path):
    |       |       |-- decision must be one of: remind_now / wait / shorter_break
    |       |       |-- message must be non-empty and <= 200 characters
    |       |       |-- if DND is ON, force decision to "wait"
    |       |       |-- any validation failure → raise exception → returns None
    |       |
    |       |-- timeout >10s or any exception → return None
    |
    |-- on None → _local_rules() (unchanged fallback)
    |
    v
result["source"] is "AI" or "local"
_fire_break() prints "[bridge] eye -> remind_now (AI)"  or "(local)"
```

---

## Sub-Tasks

---

### Sub-Task 1 — Create `health_tips.txt`

**Intent:**
Give the agent a trusted, bounded knowledge base.
Tips come only from AAO and WHO sources listed in the project brief.
The `search_health_tips` tool will scan this file by keyword.

**Expected Outcomes:**
- `health_tips.txt` exists in the project folder
- It contains at least 10 tips covering: 20-20-20 rule, eye relaxation,
  blinking, posture, stretching, standing, hydration
- Each tip is on its own line in the format: `[category] tip text`
  so the search tool can filter by category keyword (`[eye]` or `[move]`)

**Todo List:**
1. Create `health_tips.txt` with sections: `[eye]` and `[move]`
2. Write 5-6 eye tips based on AAO Computer Vision Syndrome guidelines
3. Write 5-6 movement tips based on WHO Physical Activity guidelines
4. Add a source comment at the top of the file

**Relevant Context:**
- AAO source: https://eyewiki.aao.org/Computer_Vision_Syndrome_(Digital_Eye_Strain)
- WHO source: https://www.who.int/publications/i/item/9789240015128
- Tips must be short (one sentence each, max ~150 chars) so they fit in the popup window

**Status:** [x] done

---

### Sub-Task 2 — Create `care_coach_agent.py`

**Intent:**
Implement the two Python tool functions and the main `run(context)` function.
`run()` tries real Ollama tool-calling first; if Granite does not call the tools,
it falls back to Python-side tool injection. Post-validation enforces hard rules
on whatever the model returns.

**Expected Outcomes:**
- `care_coach_agent.py` has three public functions:
  - `get_break_history(break_type: str) -> str`
  - `search_health_tips(break_type: str) -> str`
  - `run(context: dict) -> dict`  — returns `{"decision": str, "message": str, "source": "AI"}`
- `run()` raises an exception on any failure (timeout, bad JSON, validation failure)
- A `warmup_model()` function exists that sends a tiny no-op call to Ollama
  (called once at app start in a background thread from `activity_sensor.py`)
- A `if __name__ == "__main__":` block allows standalone testing

**Tool function details:**

`get_break_history(break_type: str) -> str`
- Calls `database.get_breaks_today()`, filters by `break_type`
- Returns: `"eye breaks today: 3 done, 1 snooze, 2 skip"`

`search_health_tips(break_type: str) -> str`
- Opens `health_tips.txt`, filters lines starting with `[eye]` or `[move]`
- Rotates tip using `(count_of_today_breaks % len(tips))` for variety
- Returns one tip string (without the `[tag]` prefix)

`run(context: dict) -> dict`

Step 1 — Tool schema: build an Ollama-format tools list for both functions.

Step 2 — Primary call: `ollama.chat(model="granite4:micro", messages=[system+user],
tools=[...], options={"num_predict": 150})` with 10-second timeout via
`concurrent.futures.ThreadPoolExecutor`.

Step 3 — Tool-calling loop: if the response contains `tool_calls`, execute each
named tool with the model's arguments, append results as tool-role messages,
and make a second `ollama.chat()` call (no tools this time) for the final answer.

Step 4 — Fallback A: if no `tool_calls` were requested, call both tools in Python,
build a new prompt with injected results, and call `ollama.chat()` again.

Step 5 — Parse: strip markdown fences ` ```json ... ``` ` from the response text,
then `json.loads()`.

Step 6 — Post-validation (hard rules applied to the AI output):
- `decision` must be one of `{"remind_now", "wait", "shorter_break"}` → else raise
- `message` must be a non-empty string, length 1–200 chars → else raise
- If `context["dnd"]` is True, force `decision = "wait"` regardless of AI output

Step 7 — Return `{"decision": ..., "message": ..., "source": "AI"}`.

`warmup_model()`
- Sends `ollama.chat(model="granite4:micro", messages=[{"role":"user","content":"hi"}],
  options={"num_predict": 1})` with no timeout guard (failure is silent)
- Called once from `activity_sensor.py` at startup in a daemon thread

**Relevant Context:**
- `ollama` Python library: synchronous `ollama.chat(model, messages, tools, options)`
- Timeout pattern: `concurrent.futures.ThreadPoolExecutor(max_workers=1)` +
  `executor.submit(fn).result(timeout=10)` — raises `concurrent.futures.TimeoutError`
- Ollama tool schema format (same as OpenAI):
  ```json
  {
    "type": "function",
    "function": {
      "name": "get_break_history",
      "description": "...",
      "parameters": {
        "type": "object",
        "properties": {
          "break_type": {"type": "string", "description": "eye or move"}
        },
        "required": ["break_type"]
      }
    }
  }
  ```
- Tool response message format:
  `{"role": "tool", "content": "<result string>", "name": "<tool_name>"}`
- Context dict keys passed in: `break_type`, `state`, `dnd`, `history`
- `health_tips.txt` is in the same directory as `care_coach_agent.py`; use
  `os.path.join(os.path.dirname(os.path.abspath(__file__)), "health_tips.txt")`

**Status:** [x] done

---

### Sub-Task 3 — Wire up `agent_bridge.py` and `activity_sensor.py` ✅

**Intent:**
Replace the placeholder in `_call_ai_agent()`, add source tracking to
`ask_care_coach()`, and update the terminal print in `_fire_break()`.

**Expected Outcomes:**
- `agent_bridge.py` imports `care_coach_agent`
- `_call_ai_agent(context)` calls `care_coach_agent.run(context)` inside a
  try/except; returns the result dict on success, `None` on any exception
- `ask_care_coach()` adds `"source": "AI"` when AI path succeeds,
  `"source": "local"` when local rules are used
- `_fire_break()` in `activity_sensor.py` prints the source on every decision:
  `[bridge] eye → remind_now (AI)` or `[bridge] eye → wait (local)`

**Exact changes:**

In `agent_bridge.py`:
- Add `import care_coach_agent` near the top
- Replace the body of `_call_ai_agent()` (currently just `return None`) with:
  ```
  try:
      return care_coach_agent.run(context)
  except Exception as exc:
      print(f"  [bridge] AI failed: {exc}")
      return None
  ```
- In `ask_care_coach()`: after the AI path succeeds, the returned dict already
  contains `"source": "AI"` (set by `care_coach_agent.run()`); after the local
  fallback, add `"source": "local"` to the returned dict

In `activity_sensor.py`:
- In `_fire_break()`, the two print lines currently read:
  `print(f"  [bridge] {break_type} → {decision}")`
  and
  `print(f"  [bridge] {break_type} → {decision} (retry {attempt})")`
- Change them to include the source:
  `print(f"  [bridge] {break_type} → {decision} ({result.get('source','?')})")`
  and
  `print(f"  [bridge] {break_type} → {decision} ({result.get('source','?')}) retry {attempt}")`
- Add a call to `care_coach_agent.warmup_model()` in a daemon thread at startup
  (in the `if __name__ == "__main__":` block, after `database.init_db()`)

**Relevant Context:**
- `_call_ai_agent` is the last function in `agent_bridge.py`, currently 3 lines
- `_local_rules()` returns `{"decision": ..., "message": ...}` — adding `"source"`
  key there keeps everything consistent
- `_fire_break()` is in `activity_sensor.py`; `result` is the dict from `ask_care_coach()`

**Status:** [x] done

---

### Sub-Task 4 — Install `ollama` library and validate end-to-end

**Intent:**
Confirm the `ollama` Python package is installed, run a standalone test,
and verify both the AI path and the local-fallback path work correctly.

**Expected Outcomes:**
- `pip install ollama` succeeds (or confirms already installed)
- `python care_coach_agent.py` prints a valid result with `"source": "AI"`
- Running `activity_sensor.py` with `TEST_MODE = True` shows
  `[bridge] eye → remind_now (AI)` in the terminal after ~1 minute of activity
- With Ollama stopped, the terminal shows `[bridge] eye → remind_now (local)`

**Todo List:**
1. `.venv\Scripts\pip install ollama`
2. Run `python care_coach_agent.py` and verify output
3. Run `activity_sensor.py`, trigger a break, check terminal label
4. Stop Ollama, re-run, confirm `(local)` label appears

**Relevant Context:**
- Ollama must be running (`ollama serve`) for the AI path
- Model `granite4:micro` is already pulled and working (confirmed by user)
- Venv path: `.venv\Scripts\`

**Status:** [x] done

---

## Hard Rules Summary

| Rule | Where enforced |
|------|----------------|
| DND ON → decision forced to "wait" | Post-validation in `care_coach_agent.run()` AND `_local_rules()` |
| Eye break max delay 10 min | `WAIT_MAX_SECS` deadline in `_fire_break()` — cannot be overridden |
| Tips only from `health_tips.txt` | `search_health_tips()` reads only that file |
| Decision not in allowed set → failure | Post-validation raises exception → local rules take over |
| Message empty or >200 chars → failure | Post-validation raises exception → local rules take over |
| Any AI error → local rules | try/except in `_call_ai_agent()` returns None |

---

## Files Changed / Created

| File | Action |
|------|--------|
| `health_tips.txt` | Create new |
| `care_coach_agent.py` | Create new |
| `agent_bridge.py` | Update `_call_ai_agent()` and `ask_care_coach()` |
| `activity_sensor.py` | Update print lines in `_fire_break()`; add warmup call at startup |
