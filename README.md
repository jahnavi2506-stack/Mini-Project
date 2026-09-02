# IntelliBank

**Personal finance intelligence — track spending, forecast cash flow, and ask questions about your own money.**

IntelliBank is a full-stack finance platform that combines a Chart.js dashboard, offline scikit-learn models, optional Plaid sandbox bank linking, and a Gemini assistant that answers from *your* data — not invented numbers.

[Features](#features) · [Architecture](#architecture) · [Quick start](#quick-start) · [API](#api) · [Docs](#documentation)

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3-000000?logo=flask&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![scikit-learn](https://img.shields.io/badge/ML-scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Plaid](https://img.shields.io/badge/Plaid-Sandbox-00D632)
![Gemini](https://img.shields.io/badge/Gemini-AI-4285F4?logo=googlegemini&logoColor=white)

---

## Why IntelliBank

Spreadsheets and basic expense apps stop at CRUD. They don’t auto-categorize well, miss unusual spending, skip cash-flow forecasts, or answer natural-language questions against real account data.

IntelliBank is built as a **product-shaped monolith**: multi-user auth, DB-first analytics, trained ML artifacts at inference time, bank sandbox sync, and a privacy-safe AI layer where keys never leave the server.

| You get | How |
| --- | --- |
| Live dashboard | Income, expenses, savings rate, Chart.js visuals |
| Finance Health Score | 0–100 from savings, budgets, volatility, anomalies |
| Offline ML | Categorization, anomaly detection, next-month forecast |
| Bank connect | Plaid sandbox → unified `transactions` table |
| AI Q&A | Gemini with structured user context only |

---

## Features

**Money in / money out**
- Register and login with bcrypt + Flask-Login sessions
- Manual transactions (web + REST) with rule/ML auto-categorization
- Category budgets, savings goals, and running balance

**Insights**
- Dashboard analytics (monthly spend, distribution, income vs expense)
- Recurring payment predictions
- Smart alerts: low balance, budget breach, anomalies (cooldown-deduped)

**Intelligence**
- TF-IDF + Logistic Regression for categories
- Isolation Forest for unusual transactions
- Linear Regression for next-month cash flow
- Gemini assistant (`POST /api/ai/assistant`) — API key stays on the backend

**Ops**
- SQLite locally, PostgreSQL in Docker
- Gunicorn + health/readiness probes
- Postman collection + pytest

---

## Architecture

```mermaid
flowchart LR
    Browser["Browser · Jinja + Chart.js"]
    Flask["Flask app factory"]
    Services["Services"]
    DB[("SQLite / PostgreSQL")]
    ML["joblib models"]
    Plaid["Plaid sandbox"]
    Gemini["Gemini API"]

    Browser -->|session cookie / JSON| Flask
    Flask --> Services
    Services --> DB
    Services --> ML
    Services --> Plaid
    Services --> Gemini
```

Blueprints: `auth` · `finance` · `ml` · `ai` · `plaid` · `health`

Training never runs on HTTP requests. Models are trained offline, serialized to `ml/models/`, and loaded at inference.

---

## Tech stack

| Layer | Choice |
| --- | --- |
| Backend | Flask 3, app factory, blueprints, Flask-Limiter |
| ORM / auth | SQLAlchemy, Flask-Login, bcrypt |
| Frontend | Jinja2, vanilla JS, Chart.js |
| Data | SQLite (dev) · PostgreSQL 16 (Docker) |
| ML | scikit-learn, pandas, numpy, joblib |
| AI | Google Gemini (`google-generativeai`) |
| Banks | Plaid Link + `plaid-python` (sandbox) |
| Serve | Gunicorn · Docker Compose |

---

## Quick start

**Requires:** Python 3.11+

```bash
cd Mini-Project
python -m venv .venv
.venv\Scripts\activate          # Unix: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # Unix: cp .env.example .env

python ml/training/train_category_model.py
python ml/training/train_anomaly_model.py
python ml/training/train_forecasting_model.py

python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000)

| | |
| --- | --- |
| Demo login | `user123@gmail.com` / `demo1234` |
| Windows one-shot | `setup.bat` |

CSV sample import is for demos only. Live data lives in the database.

---

## Docker

```bash
docker compose up --build
```

App: [http://127.0.0.1:8000](http://127.0.0.1:8000) · Postgres 16 + Gunicorn · `GET /health` and `GET /health/ready`

---

## Configuration

Copy `.env.example` → `.env`. Never commit secrets.

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Flask sessions |
| `DATABASE_URL` | `sqlite:///instance/finance.db` or Postgres DSN |
| `PLAID_CLIENT_ID` / `PLAID_SECRET` / `PLAID_ENV` | Bank sandbox (`sandbox`) |
| `GEMINI_API_KEY` | Financial assistant |
| `SMTP_*` / `EMAILJS_*` | Optional email alerts |

Without Plaid or Gemini keys, those features return a clear JSON error; the rest of the app still runs.

---

## API

Base: `http://127.0.0.1:5000` · Import `postman/IntelliBank.postman_collection.json`

| Area | Endpoints |
| --- | --- |
| Auth | `POST /api/auth/register` · `login` · `logout` · `GET /api/auth/me` |
| Money | `GET/POST /api/transactions` · `GET/PUT /api/budgets` · `/api/goals` · `/api/alerts` |
| Insights | `GET /api/insights/dashboard` · `/api/insights/financial` |
| ML | `POST /api/ml/categorize` · `GET /api/ml/anomalies` · `/forecast` · `/metrics` |
| AI | `POST /api/ai/assistant` `{ "question": "..." }` |
| Plaid | `link-token` · `exchange` · `accounts` · `balances` · `sync` |
| Health | `GET /health` · `GET /health/ready` |

Full tables: [`docs/API.md`](docs/API.md)

---

## Machine learning

| Model | Algorithm | Artifact |
| --- | --- | --- |
| Category | TF-IDF + Logistic Regression | `ml/models/category_model.joblib` |
| Anomaly | Isolation Forest | `ml/models/anomaly_model.joblib` |
| Forecast | Linear Regression on monthly totals | `ml/models/spending_forecast_model.joblib` |

```bash
python ml/training/evaluate_models.py
```

Rule-based categorization is the fallback if artifacts are missing. Details: [`docs/ML.md`](docs/ML.md)

---

## Project layout

```
Mini-Project/
├── app/                 # Factory, config, models, routes, services
├── ml/training/         # Offline trainers
├── ml/models/           # joblib artifacts + metadata
├── templates/ static/   # Dashboard UI
├── tests/               # pytest
├── postman/             # API collection
├── docs/                # Architecture, API, ML, AI, deploy
├── compose.yaml         # Web + PostgreSQL
└── wsgi.py              # Gunicorn entry
```

---

## Tests

```bash
pytest -q
```

Smoke the full API surface against a running server:

```bash
python scripts/demo_all_features.py
# or, no server: python scripts/demo_all_features.py --local
```

---

## Documentation

| Doc | What’s inside |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | Layers and security |
| [API](docs/API.md) | Endpoint reference |
| [Database](docs/DATABASE.md) | Schema and relationships |
| [ML](docs/ML.md) | Training and inference |
| [AI](docs/AI.md) | Gemini context and privacy |
| [Features](docs/FEATURE_GUIDE.md) | Walkthrough with sample output |
| [Deployment](docs/DEPLOYMENT.md) | Local, Docker, Gunicorn |

---

## Security notes

- Passwords hashed with bcrypt; financial queries are user-scoped
- Gemini and Plaid credentials stay server-side
- AI context is aggregated user data only — no hashes, tokens, or other users
- Set a real `SECRET_KEY` before any shared deployment

This is a portfolio / demo platform, not a licensed bank product. Do not use it as financial advice or with live production credentials.

---

## License

Use and modify for learning, demos, and portfolio work. Keep third-party keys (Plaid, Gemini) in your own environment.
