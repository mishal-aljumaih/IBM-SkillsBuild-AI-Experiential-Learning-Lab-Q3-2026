EYE & BODY CARE AGENT - SETUP (Team CSWM)
Status: steps 1-6 of 8 done (sensor, timers, database, pop-up, agent bridge, Care Coach AI agent on IBM Granite).
Next: step 7 = Insights agent, step 8 = stats & chat window. See the Implementation Guide (Word file).

ONE-TIME SETUP ON WINDOWS
1. Install Python 3.11 or 3.12 from python.org (tick "Add python.exe to PATH").
2. Install Ollama from ollama.com/download, then in PowerShell:
     ollama pull granite4:micro          (about 2 GB, IBM Granite model)
     ollama run granite4:micro           (ask a test question, then type /bye)
3. Unzip this folder (for example to your Desktop), open PowerShell inside it and type:
     python -m venv .venv
     Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned   (answer Y, only needed once)
     .venv\Scripts\Activate.ps1
     pip install -r requirements.txt

RUN IT (every time)
- Make sure Ollama is running (llama icon near the clock).
     .venv\Scripts\Activate.ps1
     python activity_sensor.py
- Ctrl+Shift+D = Do-Not-Disturb on/off
- type q + Enter (or Ctrl+C) = stop
- The terminal shows where each decision came from: (AI), (AI, corrected) or (local).

CHECK SAVED BREAKS (second PowerShell window, after Activate)
     python show_breaks.py          (show today's breaks)
     python show_breaks.py clear    (delete test data)

NOTES
- TEST_MODE = True at the top of activity_sensor.py uses short times (eye 1 min, move 3 min). Set it to False for real use / the final demo.
- If Ollama is closed, the app still works with simple local rules (our backup).
- care_agent.db (the local database) is created automatically on the first run.
- project_brief.txt describes the full idea; open this folder in IBM Bob and Bob can read it.
- care-coach-agent-plan.md is IBM Bob's plan for step 6 (reference only).
