# Eye & Body Care Agent (Team CSWM)

> *"A timer counts minutes. Our agent decides the right moment and learns from you."*

A privacy-first Windows desktop wellness assistant built with Python, Tkinter, SQLite, and IBM Granite (`granite4:micro` via Ollama with instant local-rule fallback). It tracks real active work time (mouse & keyboard counts only — never keystrokes), reminds you to rest your eyes (20-20-20 rule) and move, and includes an Insights Agent for daily & weekly summaries.

---

## Folder Structure

```text
eye-body-care-agent/
├── core/                         # Sensor, SQLite database, & AI agents
│   ├── activity_sensor.py        # Mouse/keyboard activity counter, timers, DND
│   ├── agent_bridge.py           # Hybrid Care Coach bridge (AI + local rules)
│   ├── care_coach_agent.py       # IBM Granite Care Coach + supervisory ask_question()
│   ├── database.py               # Local SQLite (breaks, daily_work, settings)
│   ├── insights_agent.py         # Step 7 Insights Agent (get_usage_summary)
│   └── show_breaks.py            # CLI helper to inspect/clear today's breaks
├── ui/                           # Desktop UI, popups, & notifications
│   ├── reminder_popup.py         # Always-on-top break popup (Done / Snooze / Skip)
│   ├── stats_chat_ui.py          # Step 8 Hospital-themed Stats & Insights Chat UI
│   └── windows_notifier.py       # Native Windows Toast / Tray notification helper
├── docs/                         # Documentation, plans, & roadmaps
│   ├── ROADMAP_DOWNLOAD.md       # Step-by-step download & setup guide
│   ├── ROADMAP_BACKGROUND.md     # Guide to run as a Windows background process
│   ├── project_brief.txt         # Full project brief
│   ├── care-coach-agent-plan.md  # Step 6 architecture plan
│   ├── health_tips.txt           # AAO / WHO evidence-based tips
│   └── README_SETUP.txt          # Original setup notes
├── .github/                      # GitHub Actions CI & issue templates
├── requirements.txt              # Python dependencies (pynput, ollama)
├── stats_window.py               # Main UI entry point
└── run_care_agent.bat            # One-click Windows launcher
```

---

## Features (Steps 1–8 Complete)

1. **Activity Sensor & Smart Timers** (`core/activity_sensor.py`)
   - Counts mouse & keyboard activity (privacy-first: never records which keys are typed).
   - Automatically pauses when **Idle** and resets when **Away** (natural break).
   - **Do-Not-Disturb** hotkey: `Ctrl+Shift+D`.
   - **Test Mode** (`1m` eye / `3m` move) & **Normal Mode** (`20m` eye / `60m` move) toggleable from the UI or `--test` / `--normal`.
2. **Local SQLite Memory** (`core/database.py`)
   - Stores break responses (`done`, `snooze`, `skip`), real daily `Working` seconds (`daily_work`), and preferences (`settings`).
3. **Care Coach Agent** (`core/care_coach_agent.py`, `core/agent_bridge.py`)
   - Adapts reminders (e.g., offers a `shorter_break` after consecutive skips) using IBM Granite via Ollama or local rules.
4. **Insights Agent** (`core/insights_agent.py`)
   - Answers *"How long did I sit today?"* and gives 7-day weekly summaries via `get_usage_summary("today" | "week")`.
5. **Hospital-Themed Stats & Chat Window** (`ui/stats_chat_ui.py`)
   - Today's Vitals cards, 7-day bar chart, **Test Windows Notification**, **Test Break Popup**, **Start/Stop Sensor**, and **Insights Chat**.

---

## Quick Start (Windows)

```powershell
# 1. Create virtual environment & install dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Launch the Dashboard (recommended)
.\run_care_agent.bat
```

Or run directly:
```powershell
python stats_window.py
```

For full installation & background-process instructions, see:
- [Download & Setup Roadmap](docs/ROADMAP_DOWNLOAD.md)
- [Background Process Roadmap](docs/ROADMAP_BACKGROUND.md)
