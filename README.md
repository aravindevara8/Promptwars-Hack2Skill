# Flood Disaster Management (ReRoute)

An orchestrated multi-agent emergency response and supply chain coordination platform built for the PromptWars x NIAT_KKH Hackathon.

## Chosen Vertical

**Autonomous Emergency Response & Supply Chain Logistics Swarm** (Emergency Management, Supply Chain Logistics, Resource Optimisation, Multi-Agent Collaboration).

## Problem

During urban floods, emergency requests arrive in multiple languages with missing details or duplicates, bridges close unexpectedly, regional depots run low on stock, and human coordinators cannot trust unverified black-box AI recommendations.

**Core principle:** The LLM interprets messy requests and explains trade-offs, deterministic Python calculates safe routes and stock allocations, a safety gate verifies every rule, and a human coordinator approves before dispatch.

## Approach and Logic

1. **Multilingual Triage (`triage.py`):** Extracts destination node, item quantities, headcount, vulnerability (children/elderly/medical), urgency, and duplicate orders from English, Hindi, and Telugu requests using `gemini-3.5-flash-lite` (or deterministic rule-based fallback).
2. **Priority Scoring (`planner.py`):** Ranks active orders deterministically: `urgency (high=30, medium=20, low=10) + vulnerable (5) + wait_minutes // 10`.
3. **Flood & Weather Monitoring (`hazard.py`):** Fetches and caches Open-Meteo `/v1/forecast` and `/v1/flood` data (with TTL and fallback) and tracks simulated flood zone edge closures (`Z1` through `Z5`) with observation timestamps.
4. **Safe Routing (`router.py`):** Computes shortest travel-time paths with Dijkstra over a 50-node, 70-edge road network after removing all flooded edges.
5. **Resource Allocation & Splitting (`resource.py`):** Picks the fastest reachable active supplier (`prep_minutes + travel_time`) and an idle vehicle within capacity; automatically splits orders across multiple suppliers if one depot lacks stock; computes live vehicle position from `departed_at` on read.
6. **Deterministic Safety Gate (`safety.py`):** Verifies 5 preconditions before dispatch: no blocked edge, stock reserved from active suppliers, idle vehicle within capacity, hazard data under 30 minutes old, and explicit human approval. On rejection, the planner retries up to twice before escalating to the human coordinator.
7. **Selective Re-Planning (`orchestrator.py`):** When a new flood hits or a supplier is cut off, only impacted orders are rejected and re-planned with before/after route comparison.

## How the Solution Works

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

## Requirement to File to Test Mapping

| Requirement | Implementation File(s) | Test File(s) |
| :--- | :--- | :--- |
| Weather & flood hazards | `backend/app/agents/hazard.py` | `backend/tests/test_router_hazard.py` |
| Vehicle tracking & regional suppliers | `backend/app/agents/resource.py`, `backend/app/data/vehicles.json`, `backend/app/data/suppliers.json` | `backend/tests/test_resource_safety.py`, `backend/tests/test_skeleton.py` |
| Safe delivery routing (Dijkstra) | `backend/app/agents/router.py`, `backend/app/data/graph.json` | `backend/tests/test_router_hazard.py` |
| Multilingual order triage & comms | `backend/app/agents/triage.py`, `backend/app/agents/communicator.py`, `backend/app/gemini.py` | `backend/tests/test_gemini_agents.py`, `backend/tests/test_orchestrator_api.py` |
| Collaborative planning & safety gate | `backend/app/agents/planner.py`, `backend/app/agents/safety.py`, `backend/app/orchestrator.py` | `backend/tests/test_resource_safety.py`, `backend/tests/test_edge_cases.py` |
| Security, rate limit & validation | `backend/app/main.py`, `backend/app/models.py`, `backend/app/config.py` | `backend/tests/test_security_headers.py`, `backend/tests/test_edge_cases.py` |
| Accessible UI, zoom map & error boundary | `frontend/src/App.jsx`, `frontend/src/components/MusiMap.jsx`, `frontend/src/components/ErrorBoundary.jsx` | `frontend/src/App.test.jsx`, `backend/tests/test_security_headers.py` |

## Assumptions Made

- **Example Corridor:** The 50-node, 70-edge road graph, hospitals, and shelters are simplified by hand from OpenStreetMap Hyderabad Musi River geography as an example scenario.
- **Simulated Assets:** Flood zones (`Z1` to `Z5`), relief requests, supplier stock counts, and vehicle fleet positions are simulated and labeled as simulated in the UI.
- **Stateless Fallback:** When deployed without Firestore credentials (e.g., local demo or serverless preview), state resets to the seeded scenario on cold starts and via `POST /api/reset`.
- **AI Resilience:** When Gemini quota/keys are unavailable or `Disable AI` is toggled on, rule-based triage, deterministic trade-off explanations, and EN/HI/TE templates keep dispatch operational.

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

## Deploy

- **Google Cloud Run (`asia-southeast1`):** Set `GOOGLE_CLOUD_PROJECT` in a billing-enabled project with Cloud Run, Cloud Build, Vertex AI, and Firestore enabled, then run `bash deploy.sh`.
- **Vercel Preview:** Uses `vercel.json` + `api/index.py` + `requirements.txt` (supports `USE_VERTEX_AI=false` + `GEMINI_API_KEY` or rule-based fallback).
