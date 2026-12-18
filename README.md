# TenBitFlow Super Admin AI Assistant
A multi-turn AI assistant for TenBitFlow Super Admins using FastAPI (port 8001), Streamlit (port 8501), Ollama (qwen2.5:3b), and MongoDB.
## Architecture
Streamlit UI (ui_app.py :8501) -> FastAPI (api/main.py :8001, X-API-Key auth) -> Super Admin Agent (agents/super_admin_agent.py) -> Ollama + MongoDB.
## Setup
1. Create venv: python -m venv .venv
2. Activate: .\.venv\Scripts\Activate.ps1
3. Install: pip install -r requirements.txt
4. Add config/.env with SUPER_ADMIN_API_KEY and SUPER_ADMIN_API_URL (never commit).
## Run
- Backend: uvicorn api.main:app --reload --port 8001
- Frontend: streamlit run ui_app.py --server.port 8501
- Tests: pytest
## Security Check
Requests to /api/super-admin/query without a valid X-API-Key header must return 401 Unauthorized.
