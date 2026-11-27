# Background Process Roadmap (Windows)

This roadmap explains how to run the **Eye & Body Care Agent** silently in the background on Windows without keeping a terminal window open, and how to auto-start it when you log in.

---

## Phase 1 — Run Without a Console Window (`pythonw.exe`)

Python on Windows includes `pythonw.exe`, which runs `.py` scripts in the background with **no black console window**.

### Run the Activity Sensor silently in the background
```powershell
.\.venv\Scripts\pythonw.exe core\activity_sensor.py --normal
```

### Create a silent `.vbs` or `.bat` launcher
Create a file `start_sensor_silent.bat`:
```bat
@echo off
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" "core\activity_sensor.py" --normal
```
- The sensor runs silently in the background.
- Pop-up break reminders (`ui/reminder_popup.py`) still appear on top of your screen when a break is due.
- You can toggle Do-Not-Disturb anytime with **`Ctrl+Shift+D`**.
- To stop it later, open **Task Manager → Details → `pythonw.exe` → End task** (or open `run_care_agent.bat`).

---

## Phase 2 — Auto-Start at Windows Login (Startup Folder)

1. Press **`Win + R`**, type `shell:startup`, and press **Enter**.
2. Create a shortcut in that folder pointing to:
   ```text
   "C:\path\to\eye-body-care-agent\.venv\Scripts\pythonw.exe" "C:\path\to\eye-body-care-agent\core\activity_sensor.py" --normal
   ```
3. Set **Start in** to `C:\path\to\eye-body-care-agent\`.
4. Now the Care Agent starts automatically every time you sign into Windows.

---

## Phase 3 — Windows Task Scheduler (Recommended for Work PCs)

1. Open **Task Scheduler** → **Create Basic Task**.
2. Name: `Eye & Body Care Agent`.
3. Trigger: **When I log on**.
4. Action: **Start a program**:
   - **Program/script:** `C:\path\to\eye-body-care-agent\.venv\Scripts\pythonw.exe`
   - **Arguments:** `core\activity_sensor.py --normal`
   - **Start in:** `C:\path\to\eye-body-care-agent`
5. In **Properties → Conditions**, uncheck *"Start the task only if the computer is on AC power"* so it runs on laptops on battery too.

---

## Phase 4 — Future Enhancement: System Tray Icon & Standalone `.exe`

For a polished v2 release:
1. **System Tray Icon (`pystray` + `Pillow`)**
   - Add a small medical-cross icon near the Windows clock with a right-click menu:
     - *Open Stats & Chat Dashboard*
     - *Toggle Do-Not-Disturb*
     - *Switch Test / Normal Mode*
     - *Exit*
2. **Standalone `.exe` Installer (`PyInstaller`)**
   - Bundle the app so users don't even need Python installed:
     ```powershell
     pip install pyinstaller
     pyinstaller --noconsole --onefile --name "EyeBodyCareAgent" stats_window.py
     ```
