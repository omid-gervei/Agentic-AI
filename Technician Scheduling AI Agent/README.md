# Technician Scheduling AI Agent

A prototype AI-assisted tool for planning onboard technician visits. It uses a ship itinerary spreadsheet to suggest boarding and disembarkation dates, asks users whether to include eligible optional ports, and can optionally perform a **read-only** cabin-availability pre-check through an authorised integration.

## Project preview

The following screenshots show the actual prototype workflow, from a new mission to itinerary suggestions and cabin pre-checks.

### 1. Welcome screen — create a technician mission

![Welcome screen and the AI voyage assistant](docs/images/01-welcome.webp)

### 2. Optional embarkation and disembarkation ports

Before preparing itinerary options, the assistant asks which additional ports the user would like to consider.

![Optional port selection in the planning assistant](docs/images/02-optional-ports.webp)

### 3. Suggested itinerary options

The assistant presents alternative boarding and disembarkation dates with their ports and onboard durations.

![Three proposed voyage options in the Mission Overview panel](docs/images/03-itinerary-options.webp)

### 4. Cabin availability pre-check

After an option is selected, the interface can show provisional Double/Single cabin counts or explain that live verification could not be completed.

![Cabin availability pre-check and verification status](docs/images/04-cabin-precheck.webp)

*Screenshots are from the working prototype; they do not imply that the public sample has live API access. All availability counts are provisional.*

> **Portfolio demo:** This repository illustrates the application architecture and scheduling workflow. It does not include production authentication, live cabin data, internal application URLs, or browser sessions. The screenshot shows an example from the working prototype; the included demo files do not guarantee the same live results.

## Features

- **Natural-language planning:** describe the ship, preferred dates, minimum onboard duration, and technician count.
- **Itinerary-based suggestions:** find up to three suitable embarkation/disembarkation options from the supplied spreadsheet.
- **Optional-port selection:** request approval before including available secondary ports in the search.
- **Nearby-date search:** consider a ±21-day window if the requested date range has no suitable options.
- **Conversation follow-ups:** select an itinerary by its number or refer back to earlier options.
- **Optional cabin pre-check:** use a separately configured, authorised read-only API to count candidate Single and Double cabins. Results are provisional, not reservations.
- **Web interface:** local FastAPI app with interactive itinerary and capacity cards.

## How the Python files work

The project separates **conversation and scheduling logic** from **itinerary data**, **optional live-data access**, and **the web interface**. This makes it easier to understand the workflow and modify one component without rewriting the entire application.

| Python file | What it contains | Why it exists |
|---|---|---|
| **`agent.py`** | The main LangGraph agent, Ollama/Qwen model configuration, natural-language instructions and few-shot examples, and the `check_itinerary` and `check_cabin_availability` tools. It also manages follow-up messages, optional-port approval, and selection of previously suggested options. | **Orchestrates the workflow:** interprets a technician mission, asks for permission to consider secondary ports, returns itinerary options, and requests a live cabin check only when appropriate. |
| **`agent_step2.py`** | The itinerary data loader and shared ship/port configuration. `read_itinerary()` reads ship names, dates, and ports from columns **A, C, and E** of `sample_itinerary.xlsx` and exposes the resulting `ITINERARY` records. | **Supplies the scheduling data:** the agent can generate dates and locations from a spreadsheet rather than inventing them. It also keeps ship identifiers in one configuration module. |
| **`agent_step3.py`** | An optional connector with `prepare_carnival_session()` and `request_cabin_inventory()`. It opens an authorised browser session, observes an existing authenticated request, and makes a read-only inventory request using endpoints supplied through environment variables. | **Isolates external integration:** the main agent does not need to contain site-specific URLs or API request details. This module requires separately approved configuration; it is not a working public API. |
| **`capture_inventory.py`** | The cabin availability engine: date parsing, exclusion of **Guest** and **Standby** records, booking overlap/status checks, and classification of **Single** and **Double** cabins. It also retains standalone browser/CLI helpers from the original prototype. | **Converts raw inventory records into capacity estimates:** the main agent reuses `calculate_availability()` instead of implementing booking rules itself. **UNKNOWN** records are treated as provisional candidates, not confirmed vacancies. |
| **`live_cabin_checker.py`** | The `permanent_cabin_valid()` date-coverage check, a standalone live-inventory checker, and presentation of Single/Double counts. | **Checks whether a cabin remains valid for the whole requested stay:** `agent_step3.py` imports the permanent-date check to filter records before calculating capacity. Its standalone command-line mode is optional. |
| **`frontend/app.py`** | The FastAPI web server and endpoints that connect the browser interface with the main agent. | **Bridges the browser and AI workflow:** it accepts chat requests and delivers agent responses to the frontend. |
| **`frontend/__init__.py`** | Python package marker for the `frontend` directory. | **Enables module-style startup** with `python -m uvicorn frontend.app:app`. |

### High-level workflow

```text
User enters a technician scheduling request
                  |
                  v
         frontend/app.py
                  |
                  v
    agent.py (Ollama + LangGraph)
          /                 \
         v                   v
 agent_step2.py        Cabin availability tool
 (Excel itinerary)             |
         |                     v
  Suggested dates         agent_step3.py
  and ports                   |
                       live_cabin_checker.py
                       + capture_inventory.py
                              |
                     Provisional cabin counts
```

**How to interpret the files:** `agent.py` is the entry point for the AI decision-making logic; `agent_step2.py` is the schedule source; `agent_step3.py` is the optional integration layer; and the two *cabin checker* modules contain the filtering and availability rules. The frontend provides the visual experience. The public sample can explain the flow without providing live organisational access.

## Tech stack

Python · LangGraph · LangChain · Ollama (`qwen3:1.7b`) · FastAPI · Playwright · HTML/CSS/JavaScript · Excel itinerary data

## Repository structure

```text
Technician Scheduling AI Agent/
├── agent.py
├── agent_step2.py
├── agent_step3.py
├── capture_inventory.py
├── live_cabin_checker.py
├── sample_itinerary.xlsx
├── frontend/
│   ├── __init__.py
│   ├── app.py
│   └── static/
├── docs/
│   └── images/
│       ├── 01-welcome.webp
│       ├── 02-optional-ports.webp
│       ├── 03-itinerary-options.webp
│       └── 04-cabin-precheck.webp
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## Run locally (optional)

The project is presented primarily as a portfolio example. If you want to explore it locally, you will need Python 3.11+, Ollama, Microsoft Edge for the optional browser integration, and a compatible itinerary workbook.

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
ollama pull qwen3:1.7b
python -m uvicorn frontend.app:app --host 127.0.0.1 --port 8501
```

Open `http://127.0.0.1:8501` in your browser. Ollama must be running to answer chat requests. Dependency versions are example constraints and have not been validated as an installation lockfile.

The itinerary loader expects a file named **`sample_itinerary.xlsx`** alongside `agent_step2.py`, with the same relevant sheet/columns used by the loader (ship in A, Excel date in C, port in E).

## Optional live integration

See `.env.example` for the configuration variable names:

```dotenv
APP_PAGE_URL=
APP_API_URL=
```

Set these only for an integration you are authorised to access. The current Python code calls `os.getenv()`; having a `.env` file alone does **not** make those values available unless you load the file or export the variables in your shell. Without a configured live integration, cabin availability cannot be verified. The project must not report a failed check as zero available cabins.

## Screenshot files

All four screenshots in the project preview are stored in `docs/images/`. The README uses **relative paths**, so they display on GitHub regardless of where the repository is cloned.

| File | Screenshot |
|---|---|
| `01-welcome.webp` | Welcome screen and mission input |
| `02-optional-ports.webp` | Optional-port confirmation |
| `03-itinerary-options.webp` | Three itinerary recommendations |
| `04-cabin-precheck.webp` | Cabin availability pre-check |

To use your existing screenshots, copy the four image files into `docs/images/` and commit them alongside `README.md`. The original Windows folder path is not used in Markdown because GitHub cannot access files on your computer.

## Notes

- This prototype is not a booking system; cabin information is a provisional pre-check only.
- Browser profiles, access tokens, private endpoints, `.env`, and internal workbooks must not be committed.
- The original prototype may include organisation-specific code or identifiers. Ensure you have permission to publish the selected material and screenshot.
- The repository is intended as a technical portfolio/demo and has not been end-to-end validated as a standalone deployment.
