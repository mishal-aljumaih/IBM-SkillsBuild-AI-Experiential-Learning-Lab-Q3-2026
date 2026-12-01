# 👁️ Eye & Body Care Agent

### A privacy-first Windows wellness companion that learns when to remind you.

<p>
  <a href="https://www.python.org/"><img alt="Python" src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white"></a>
  <img alt="Platform" src="https://img.shields.io/badge/Platform-Windows-0078D4?style=for-the-badge&logo=windows&logoColor=white">
  <img alt="Privacy" src="https://img.shields.io/badge/Privacy-Local%20First-2E8540?style=for-the-badge&logo=databricks&logoColor=white">
</p>

> **A timer counts minutes. Our agent decides the right moment—and learns from you.**

**Eye & Body Care Agent** is a desktop wellness assistant created by **Team CSWM** for the **IBM SkillsBuild AI Experiential Learning Lab — Q3 2026 Cohort**. It monitors activity locally, respects natural breaks, and adapts eye and movement reminders using IBM Granite through Ollama—with an instant local-rule fallback.

<p>
  <a href="#-quick-start"><strong>Get started →</strong></a>
  &nbsp;&nbsp;·&nbsp;&nbsp;
  <a href="docs/ROADMAP_DOWNLOAD.md"><strong>Detailed setup</strong></a>
  &nbsp;&nbsp;·&nbsp;&nbsp;
  <a href="docs/ROADMAP_BACKGROUND.md"><strong>Run in the background</strong></a>
</p>

---

## ✨ Why it is different

| Typical reminder tools | Eye & Body Care Agent |
| --- | --- |
| Interrupt every fixed interval | Detects idle and active time before reminding |
| Same reminder for everyone | Adapts after repeated snoozes or skips |
| Sends activity data elsewhere | Keeps activity and history in local SQLite |
| Stops when a notification is dismissed | Learns response patterns and adjusts the next break |
| Desktop-only utility | Combines a sensor, AI coach, insights chat, and dashboard |

---

### The experience

- **Tracks active work, not wall-clock time** — Mouse and keyboard activity advances timers; idle periods do not.
- **Recognizes natural breaks** — Pauses when idle and resets counters after being away.
- **Offers intelligent eye and movement breaks** — Recommends the right break based on break history and recent behavior.
- **Works even offline** — Local rules provide an immediate fallback if Ollama or Granite is unavailable.
- **Keeps personal data local** — It never records typed keys or sends usage information to a remote service.

---

## 🎛️ Dashboard

The hospital-themed dashboard brings health, activity, and insights together in one place.

- **Today's Vitals** — View daily working time and wellness activity.
- **7-Day Chart** — Understand recent trends at a glance.
- **Sensor controls** — Start or stop monitoring from the desktop app.
- **Test tools** — Preview native Windows notifications and break popups.
- **Insights Chat** — Ask about today's sitting time or a weekly usage summary.
- **Always-on-top popups** — Choose **Done**, **Snooze**, or **Skip**.

---

## 🚀 Quick Start

### Requirements

- Windows 10 or 11
- Python 3.10 or newer
- PowerShell

### 1. Clone the repository

```powershell
git clone https://github.com/mishal-aljumaih/IBM-SkillsBuild-AI-Experiential-Learning-Lab-Q3-2026.git
cd IBM-SkillsBuild-AI-Experiential-Learning-Lab-Q3-2026
```

### 2. Create an environment and install dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks virtual-environment activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 3. Launch the dashboard

```powershell
.\run_care_agent.bat
```

Or launch directly:

```powershell
python stats_window.py
```

### 4. Optional: AI Care Coach (Offline-Ready)

Ollama + IBM Granite (`granite4:micro`) is optional. The application automatically falls back to built-in local rules when Ollama is not installed or not running.

For more help, see:

- [Download & Setup Roadmap](docs/ROADMAP_DOWNLOAD.md)
- [Background Process Roadmap](docs/ROADMAP_BACKGROUND.md)

---

## ⚙️ Modes and Controls

| Control | Description |
| --- | --- |
| Dashboard sensor button | Start or stop activity monitoring |
| `Ctrl+Shift+D` | Toggle Do Not Disturb |
| Normal mode | 20-minute eye timer and 60-minute movement timer |
| Test mode | 1-minute eye timer and 3-minute movement timer |
| `--test` | Start the app in test mode |
| `--normal` | Start the app in normal mode |

Examples:

```powershell
python stats_window.py --test
python stats_window.py --normal
```

---

## 🗂️ Project structure

```text
.
├── core/
│   ├── activity_sensor.py       # Activity, idle, away, timers, and DND
│   ├── agent_bridge.py          # IBM Granite and local-rule integration
│   ├── care_coach_agent.py      # Care coach recommendations
│   ├── database.py              # Local SQLite storage
│   ├── insights_agent.py        # Daily and 7-day summaries
│   └── show_breaks.py           # Inspect or clear break history
├── ui/
│   ├── reminder_popup.py        # Break reminder with Done/Snooze/Skip
│   ├── stats_chat_ui.py         # Dashboard and insights chat
│   └── windows_notifier.py      # Native Windows notifications
├── docs/
│   ├── ROADMAP_DOWNLOAD.md      # Installation guide
│   ├── ROADMAP_BACKGROUND.md    # Run in the background
│   ├── project_brief.txt        # Project brief
│   ├── care-coach-agent-plan.md # Care coach architecture
│   ├── health_tips.txt          # Evidence-based wellness tips
│   └── README_SETUP.txt         # Original setup notes
├── .github/                     # Actions, CI, and issue templates
├── requirements.txt             # Python dependencies
├── stats_window.py              # Main application entry point
├── run_care_agent.bat           # Windows one-click UI launcher
├── run_care_agent_background.bat  # Start sensor in background
└── stop_care_agent_background.bat # Stop background sensor
```

---

## 🧩 Core features

### Activity Sensor

Uses `pynput` to count mouse and keyboard activity without recording specific keys or typed content. Active time advances the timers; idle and away states pause or reset them naturally.



### Insights Agent

The Insights Agent summarizes usage through `get_usage_summary("today" | "week")`, allowing the dashboard chat to answer questions such as:

- “How long did I sit today?”
- “What was my 7-day activity summary?”

### Windows Experience

Tkinter provides the desktop dashboard and reminders, while native Windows helpers display notifications and tray-style alerts.

---

## 🔒 Privacy and data

- Activity monitoring is performed locally.
- The app does not log which keys are pressed or what is typed.
- Wellness records are stored in a local SQLite database.
- AI requests use the local Ollama runtime when enabled.
- The local-rule fallback avoids requiring a network connection or external AI service.

> **Use responsibly:** reminders are wellness guidance, not medical advice.

---

## 🛠️ Development and troubleshooting

### App does not start

- Confirm the virtual environment is activated.
- Reinstall dependencies with `pip install -r requirements.txt`.
- Confirm `python stats_window.py` is run from the repository root.

### Notifications or popups do not appear

- Confirm **DND** is **OFF** in the dashboard (toggle with `Ctrl+Shift+D`).
- In **Test mode**, timers pause after **30s** of no mouse/keyboard activity (`Idle`) and reset after **60s** (`Away`), so keep occasional activity while testing the 1-minute eye break.
- Check Windows Focus Assist / Do Not Disturb settings.
- Use the dashboard test controls to verify notification behavior.
- Confirm no duplicate sensor process is running in the background (`stop_care_agent_background.bat`).


### View or clear break history

```powershell
python core/show_breaks.py
```

---

## 🤝 Contributing

Contributions are welcome.

1. Fork the repository.
2. Create a descriptive feature branch:

   ```powershell
   git switch -c feature/improve-break-coach
   ```

3. Make and test your changes.
4. Open a pull request with a clear summary and screenshots or output where relevant.

Please keep health claims evidence-based and avoid storing or transmitting sensitive activity data.

---

## 📚 Documentation

- [Project setup and download](docs/ROADMAP_DOWNLOAD.md)
- [Run as a Windows background process](docs/ROADMAP_BACKGROUND.md)
- [Care coach architecture plan](docs/care-coach-agent-plan.md)
- [Project brief](docs/project_brief.txt)
- [Evidence-based health tips](docs/health_tips.txt)

---

## License

A license has not been added to this repository yet. Consider a license before reuse or distribution.

---

<p align="center">
  Built with care by <strong>Team CSWM</strong><br>
  IBM SkillsBuild AI Experiential Learning Lab · Q3 2026
</p>
