# ReRoute: Emergency Relief & Supply Chain Coordinator

ReRoute is an orchestrated multi-agent emergency response and supply chain logistics platform for a simulated flood along Hyderabad's Musi River.

## Problem

During urban floods, emergency requests arrive in multiple languages with missing details or duplicates, bridges close suddenly, regional depots run low on stock, and coordinators cannot trust black-box AI recommendations.

**Core principle:** The LLM interprets messy requests and explains trade-offs, deterministic Python calculates safe routes and allocations, a safety gate verifies every rule, and a human coordinator approves before dispatch.

## Requirement to File to Test Mapping

| Requirement | Implementation File(s) | Test File(s) |
| :--- | :--- | :--- |
| Weather & flood hazards | `backend/app/agents/hazard.py` | `backend/tests/test_router_hazard.py` |
| Vehicle tracking & regional suppliers | `backend/app/agents/resource.py`, `backend/app/data/vehicles.json`, `backend/app/data/suppliers.json` | `backend/tests/test_resource_safety.py`, `backend/tests/test_skeleton.py` |
| Safe delivery routing (Dijkstra) | `backend/app/agents/router.py`, `backend/app/data/graph.json` | `backend/tests/test_router_hazard.py` |
| Multilingual order triage & comms | `backend/app/agents/triage.py`, `backend/app/agents/communicator.py`, `backend/app/gemini.py` | `backend/tests/test_gemini_agents.py`, `backend/tests/test_orchestrator_api.py` |
| Collaborative planning & safety gate | `backend/app/agents/planner.py`, `backend/app/agents/safety.py`, `backend/app/orchestrator.py` | `backend/tests/test_resource_safety.py`, `backend/tests/test_orchestrator_api.py` |
| Security, rate limit & validation | `backend/app/main.py`, `backend/app/models.py`, `backend/app/config.py` | `backend/tests/test_security_headers.py`, `backend/tests/test_orchestrator_api.py` |
| Accessible UI & SVG map mirror | `frontend/src/App.jsx`, `frontend/src/pages/HomePage.jsx`, `frontend/src/components/MusiMap.jsx` | `frontend/src/App.test.jsx`, `backend/tests/test_security_headers.py` |

## Architecture

```text
Requests -----> Triage Agent (gemini-3.5-flash-lite / fallback) ---+
Weather ------> Hazard Agent (Open-Meteo cache + simulated floods) +--> Shared State (Memory / Firestore)
Fleet --------> Resource Agent (stock reserve, switch/split) ------+
                                                                   |
                                           Planner (gemini-3.8-flash) <--> Router (Dijkstra)
                                                                   |
                                                              Safety Gate (max 2 retries)
                                                                   |
                                                         Human Approval -> Dispatch
                                                                   |
                                                   Communicator (EN / HI / TE)
```

## What Is Simulated vs Real

- **Simulated:** Relief requests, supplier inventories, vehicle fleet positions, and flood zone triggers (`Z1` through `Z5`).
- **Real / Attributed:** Road graph, hospitals, and shelters simplified by hand from OpenStreetMap Hyderabad geography. Live weather and river discharge data from Open-Meteo (`/v1/forecast` and `/v1/flood`), cached with fallback.

## Local Setup & Testing

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -v
ruff check app tests
uvicorn app.main:app --reload --port 8080
```

### Frontend

```bash
cd frontend
npm install
npm run lint
npm test
npm run build
```

## Deploy to Cloud Run (`asia-southeast1`)

Requires a billing-enabled Google Cloud project with Cloud Run, Cloud Build, Vertex AI, and Firestore enabled, and `roles/aiplatform.user` + `roles/datastore.user` granted to the Cloud Run service account.

```bash
export GOOGLE_CLOUD_PROJECT=your-project-id
bash deploy.sh
```
