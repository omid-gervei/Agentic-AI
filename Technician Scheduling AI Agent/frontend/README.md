# Technician Scheduling AI Agent — Frontend

A generic local demonstration frontend using FastAPI and vanilla HTML/CSS/JavaScript, adapted from the user's V3 prototype. It keeps the animated ship illustration, optional-port buttons, itinerary cards and cabin pre-check cards. The company-branded image files were excluded.

## Project structure

Place `frontend/` beside `agent.py` in the project root:

```text
Technician Scheduling AI Agent/
  agent.py
  agent_step2.py
  agent_step3.py
  capture_inventory.py
  live_cabin_checker.py
  sample_itinerary.xlsx
  frontend/
    __init__.py
    app.py
    requirements.txt
    static/
```

## Local launch (Windows CMD)

```cmd
.venv\Scripts\activate
python -m pip install -r frontend\requirements.txt
ollama pull qwen3:1.7b
python -m uvicorn frontend.app:app --host 127.0.0.1 --port 8501
```

Browse to http://127.0.0.1:8501 . Start Ollama first. The itinerary feature needs the sample Excel to be compatible with `agent_step2.py`.

**Live cabin checks do not work until an authorised API is configured**. `.env` settings must be exported to the process or loaded by your application; `os.getenv` does not load `.env` automatically. No live data is faked by this frontend.

The current project still uses ship-specific terminology and fields; obtain any required permission before publishing company-owned source code or branding. No production authentication or access control is included. Keep this application on localhost, not exposed to the public internet.

The backend remains single-process and stores conversations in memory; access to a persistent browser profile is serialised with a lock. The HTML ship is a generic inline SVG illustration.
