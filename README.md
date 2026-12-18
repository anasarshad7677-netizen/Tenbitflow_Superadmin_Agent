# TenBitFlow Super Admin AI Assistant

A secure, multi-turn AI assistant built for TenBitFlow Super Admins and leadership to query company operations—including HR, attendance, payroll, pending leaves, departments, and project status—through a FastAPI backend and a Streamlit chat interface.

---

## Architecture Overview

```text
Streamlit UI (ui_app.py · Port 8501)
   │  Auto-loads config/.env & injects X-API-Key header
   ▼
FastAPI Backend (api/main.py · Port 8001)
   │  Validates X-API-Key (fail-closed 401 Unauthorized)
   ▼
Super Admin Agent (agents/super_admin_agent.py)
   │  Multi-turn chat_history + HR/PM tool calling
   ▼
Ollama (qwen2.5:3b) + MongoDB (db/mongo_client.py)
```

---

## Key Features

- **Secured FastAPI Backend (`api/main.py`)**
  - Fail-closed `X-API-Key` header verification via `SUPER_ADMIN_API_KEY`.
  - Requests with missing or invalid keys are rejected with `401 Unauthorized`.
  - Automatically loads environment variables from `config/.env` on startup.
  - Exposes `/health` and `/api/super-admin/query` with Pydantic validation.
- **Interactive Streamlit Frontend (`ui_app.py`)**
  - Clean light ice-blue and white TenBitFlow theme (configured via `.streamlit/config.toml`).
  - Sidebar with grouped chat history (`Today`, `Yesterday`, `Older`), search filter, `New chat`, and `Settings`.
  - Suggested prompt cards for departments, attendance, payroll, expired project deadlines, pending leaves, and employee profiles.
  - Multi-turn conversation memory (`chat_history` sent on each request).
  - Unclipped action strip under each AI response: `Copy`, `Regenerate`, `Helpful`, and `Poor`.
  - File attachment input (`pdf`, `csv`, `txt`, `xlsx`).
- **Modular Agent & Tools Architecture**
  - `agents/super_admin_agent.py` handles reasoning, context retention, and tool orchestration.
  - `tools/hr_pm_tools.py` contains the HR, attendance, payroll, leave, and project query tools.
  - `db/mongo_client.py` manages the MongoDB connection.
- **Environment & Secret Isolation**
  - Credentials and API keys live exclusively in `config/.env`.
  - `.gitignore` excludes `.venv/`, `__pycache__/`, `*.pyc`, `.env`, `config/.env`, `*.sqlite3`, and `.DS_Store`.

---

## Project Structure

```text
ui_app/
├── .streamlit/
│   └── config.toml            # Streamlit theme & UI configuration
├── agents/
│   ├── __init__.py
│   └── super_admin_agent.py   # Core agent logic & query execution
├── api/
│   ├── __init__.py
│   └── main.py                # FastAPI server (port 8001) with X-API-Key auth
├── config/
│   └── .env                   # Local secrets (ignored by Git)
├── db/
│   ├── __init__.py
│   └── mongo_client.py        # MongoDB client connection
├── tests/
│   └── test_tools.py          # Unit tests for HR/PM tools
├── tools/
│   ├── __init__.py
│   └── hr_pm_tools.py         # HR, payroll, attendance, leave & project tools
├── conftest.py                # Pytest configuration
├── requirements.txt           # Python dependencies
├── ui_app.py                  # Streamlit frontend (port 8501)
├── .gitignore                 # Excludes venv, cache, and .env secrets
└── README.md
```

---

## Prerequisites

- **OS:** Windows (PowerShell)
- **Python:** 3.10+ with a virtual environment (`.venv`)
- **Ollama:** Installed and running locally with the `qwen2.5:3b` model pulled:
  ```powershell
  ollama pull qwen2.5:3b
  ```
- **MongoDB:** Running and accessible with the company HR, payroll, attendance, leave, and project collections.

---

## Environment Setup (`config/.env`)

Create `config/.env` inside the project root (`ui_app/config/.env`):

```env
SUPER_ADMIN_API_KEY=your_strong_secret_key_here
SUPER_ADMIN_API_URL=[http://127.0.0.1:8001/api/super-admin/query](http://127.0.0.1:8001/api/super-admin/query)
```

> Both `api/main.py` and `ui_app.py` automatically load `config/.env` on startup. Never commit `config/.env` to GitHub.

---

## Installation & Running the Project (PowerShell)

### 1. Create & Activate Virtual Environment
```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
& ".\.venv\Scripts\Activate.ps1"
pip install -r requirements.txt
```

### 2. Start the FastAPI Backend (Terminal 1 · Port `8001`)
```powershell
uvicorn api.main:app --reload --port 8001
```

Health check:
```powershell
Invoke-RestMethod -Uri "[http://127.0.0.1:8001/health](http://127.0.0.1:8001/health)"
```

### 3. Start the Streamlit UI (Terminal 2 · Port `8501`)
Open a second PowerShell terminal, activate `.venv`, and run:
```powershell
streamlit run ui_app.py --server.port 8501
```

Open `http://localhost:8501` in your browser.

### 4. Run Unit Tests
```powershell
pytest
```

---

## Verifying API Security (`X-API-Key`)

Run these three PowerShell tests while `uvicorn` is running on port `8001`:

**1. Missing Key (Expected: `401 Unauthorized`)**
```powershell
Invoke-RestMethod -Uri "[http://127.0.0.1:8001/api/super-admin/query](http://127.0.0.1:8001/api/super-admin/query)" `
  -Method Post `
  -ContentType "application/json" `
  -Body '{"query": "Show company payroll register summary."}'
```

**2. Invalid Key (Expected: `401 Unauthorized`)**
```powershell
Invoke-RestMethod -Uri "[http://127.0.0.1:8001/api/super-admin/query](http://127.0.0.1:8001/api/super-admin/query)" `
  -Method Post `
  -Headers @{ "X-API-Key" = "wrong_key_123" } `
  -ContentType "application/json" `
  -Body '{"query": "Show company payroll register summary."}'
```

**3. Valid Key (Expected: `200 OK` with response)**
```powershell
Get-Content ".\config\.env" | ForEach-Object {
    if ($_ -match '^\s*([^#][^=]+?)\s*=\s*(.+?)\s*$') {
        [Environment]::SetEnvironmentVariable($matches[1], $matches[2], "Process")
    }
}

Invoke-RestMethod -Uri "[http://127.0.0.1:8001/api/super-admin/query](http://127.0.0.1:8001/api/super-admin/query)" `
  -Method Post `
  -Headers @{ "X-API-Key" = $env:SUPER_ADMIN_API_KEY } `
  -ContentType "application/json" `
  -Body '{"query": "Show company payroll register summary."}'
```

---

## Example Queries

- *Show all departments, their managers, and employee headcount.*
- *Get the latest company-wide attendance summary.*
- *Show company payroll register summary.*
- *Which active projects have expired deadlines?*
- *Show all pending leave requests and who the current approver is.*
- *Give me the profile, joining history, payroll category, and OT rules for Mazhar Uddin Ansari.*

---

## Security Roadmap

- [x] Fail-closed `X-API-Key` authentication on `/api/super-admin/query`
- [x] Automatic `config/.env` loading in both backend and UI
- [x] `.gitignore` excluding `.venv/`, `__pycache__/`, `.env`, and `config/.env`
- [ ] Prompt injection and unsafe input guardrails inside `agents/super_admin_agent.py`

---

## Repository

`https://github.com/anasarshad7677-netizen/Tenbitflow_Superadmin_Agent`

---

## License

Internal project for TenBitFlow.