# Download & Setup Roadmap

Follow these steps to download, install, and run the **Eye & Body Care Agent** on any Windows 10/11 PC.

---

## Step 1 — Prerequisites
1. **Python 3.11 or 3.12+**
   - Download from [python.org](https://www.python.org/downloads/).
   - **Important:** Check **"Add python.exe to PATH"** during installation.
2. **Git** *(optional, if cloning from GitHub)*
   - Download from [git-scm.com](https://git-scm.com/downloads).
3. **Ollama + IBM Granite** *(optional — app works offline with local rules without it)*
   - Download Ollama from [ollama.com/download](https://ollama.com/download).
   - Pull the model in PowerShell:
     ```powershell
     ollama pull granite4:micro
     ```

---

## Step 2 — Download the Project

### Option A: Using Git
```powershell
git clone https://github.com/<your-username>/eye-body-care-agent.git
cd eye-body-care-agent
```

### Option B: Download ZIP from GitHub
1. Click **Code → Download ZIP** on the GitHub repository page.
2. Extract the ZIP folder (for example to `Desktop\eye-body-care-agent`).
3. Open **PowerShell** inside the extracted folder.

---

## Step 3 — Create Virtual Environment & Install Packages
Run these commands in PowerShell inside the project folder:

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## Step 4 — Run the App
- **Option 1 (Easiest):** Double-click **`run_care_agent.bat`**.
- **Option 2 (Command line):**
  ```powershell
  .\.venv\Scripts\python.exe stats_window.py
  ```
- **Option 3 (Sensor terminal only):**
  ```powershell
  .\.venv\Scripts\python.exe core\activity_sensor.py --test
  ```
  *(Use `--normal` for real 20-min / 60-min breaks.)*

---

## Step 5 — Verify Everything Works
1. In the Dashboard window, click **`🔔 Test Windows Notification`** to verify Windows notifications.
2. Click **`🪟 Test Break Popup`** to test the **Done / Snooze / Skip** popup.
3. Click **`▶ Start Sensor`** and switch **`⏱ Mode: Test (1m/3m)`** ↔ **`⏱ Mode: Normal (20m/60m)`** as needed.
4. Ask **`"How long did I sit today?"`** in the **Insights Agent Chat**.
