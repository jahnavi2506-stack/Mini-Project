# IntelliBank — AI-Powered Personal Finance Platform

Full-stack Flask application with ML, Plaid, Gemini AI, PostgreSQL/SQLite, Docker, and secure multi-user APIs.

## Quick Start

```bash
cd Mini-Project
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python ml/training/train_category_model.py
python ml/training/train_anomaly_model.py
python ml/training/train_forecasting_model.py
python app.py
```

Open `http://127.0.0.1:5000`

Demo login after sample load: `user123@gmail.com` / `demo1234`

## Features

- Secure registration/login
- Dashboard with Chart.js analytics
- Budgets, Finance Health Score, smart alerts
- Offline trained ML models
- Plaid sandbox integration
- Gemini financial assistant
- REST APIs + Postman collection
- Docker + PostgreSQL production support

## Documentation

See `docs/` for architecture, API, database, ML, AI, deployment, and workflow docs.

## Tests

```bash
pytest -q
```

## Important

- Configure secrets in local `.env` only
- CSV files remain for sample/demo import
- Production financial data is stored in the database
