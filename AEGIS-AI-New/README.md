# AEGIS AI — Disaster Response & Resource Optimization

A fresh, college-scale disaster-response application built with React + Vite, FastAPI, SQLite, SQLAlchemy and scikit-learn. It includes citizen reporting, manager review, incident grouping, station inventory, deterministic resource recommendations and station assignments.

## Architecture
- `frontend/`: React UI, Leaflet maps, Recharts analytics.
- `backend/app/`: FastAPI routes, SQLAlchemy models, JWT security and integrations.
- `backend/aegis.db`: created automatically when the backend starts.
- `backend/uploads/`: uploaded evidence files.
- `backend/ml/artifacts/`: optional trained classifier artifact.

No legacy backend, database, controllers, routes or business logic are used.

## Requirements
- Python 3.10+
- Node.js 20+
- npm

## Windows setup

### Backend
```powershell
cd AEGIS-AI-New\backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python -m app.seed
uvicorn app.main:app --reload
```
API: http://localhost:8000  
Swagger: http://localhost:8000/docs

### Frontend (new terminal)
```powershell
cd AEGIS-AI-New\frontend
npm install
npm run dev
```
UI: http://localhost:5173

## Demo credentials
| Role | Email | Password |
|---|---|---|
| Citizen | citizen@aegis.demo | Citizen123! |
| Manager | manager@aegis.demo | Manager123! |
| Station | station1@aegis.demo | Station123! |
| Station | station2@aegis.demo | Station123! |

Change demo passwords and `SECRET_KEY` before any non-demo deployment.

## AI integrations
Set `GEMINI_API_KEY` and `GROQ_API_KEY` in `backend/.env`. The backend remains operational without keys. Groq transcription and Gemini image/incident analysis report unavailable status when keys or services are unavailable. Do not put keys in the frontend.

## Manager report review
The manager report table shows Gemini's concise summary when available and lets the manager expand the full voice transcript. Managers can select multiple ungrouped reports and group them into one incident. Grouping is manager-confirmed; the app does not automatically merge reports based only on location.

## Resource planning and synthetic evaluation
Gemini extracts impact counts and only resource quantities stated in a report. It does not choose the final dispatch quantity. The backend converts supported inputs into a saved demand record, allocates no more than that demand from available station stock, and rejects approvals that exceed the saved demand. A manager must review recommendations.

Allocation separates consumables from reusable assets. Water, food, medical kits and shelter supplies are bounded by saved incident demand and available stock. Rescue equipment, helicopters, rafts, lifeboats and life jackets are reusable pools; volunteer teams are renewable capacity bounded per shift. Before approving reusable or renewable assignments, the backend runs the Banker's safety algorithm across active incidents and reports a safe sequence. Unsafe reusable requests are withheld from recommendations and checked again at approval. Completing a consumable assignment deducts its stock; completing a reusable or renewable assignment releases its reservation. Seeded counts for the added assets and volunteer teams are synthetic demo values, not verified operational inventory.

The water planning rule uses 15 litres per person per day for people identified as needing external water, with a one-day planning horizon; see the [Sphere water standard](https://interactive.spherestandards.org/). The one meal ration per recipient and one shelter pack per displaced person are explicit AEGIS demonstration assumptions. Medical kits and rescue equipment are not inferred from injury or missing-person counts; their quantities must be stated or supplied by the planning team. Define the medical kit contents and coverage with a qualified local health authority before any real deployment.

`backend/ml/synthetic_resource_cases.json` contains labeled synthetic examples and expected requirements. The seed script loads these examples into the demo incident dashboard. They are a benchmark, not training data, and do not establish real-world reliability. To send only these synthetic narratives to Gemini and compare its extracted counts and calculated requirements with the labels, run `python -m ml.evaluate_synthetic_gemini` from `backend`. The report includes missing predictions, mean absolute error, and overestimation rate; evaluate on additional held-out synthetic cases before presenting performance claims.

## ML classifier
The report category classifier uses a scikit-learn pipeline with TF-IDF features and logistic regression when `backend/ml/artifacts/classifier.joblib` is present. The repository includes a synthetic labeled category dataset at `backend/ml/synthetic_category_data.csv`; train it from the `backend` directory with `python -m ml.train`. The script de-duplicates exact repeated texts, creates a stratified holdout split, and reports synthetic-only metrics. These scores are not evidence of real-world performance. For an operationally meaningful evaluation, train and validate with independently collected and human-labeled reports under the dataset's applicable license. If the model artifact is absent, the app uses a keyword demonstration fallback.

## Notes and limitations
- Browser uploads are limited to 8 MB and supported image/audio MIME types.
- Map tiles require internet access (OpenStreetMap).
- Resource recommendation is deterministic and distance-aware; manager approval is required.
- The initial implementation is a college-project baseline. Add production-grade refresh-token handling, rate limiting, audit review, stronger file scanning, and migrations before real-world use.
- External AI workflows require valid API keys and have not been verified without those credentials.
