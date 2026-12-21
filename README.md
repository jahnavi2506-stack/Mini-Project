# IntelliBank

IntelliBank is a personal finance web application for a B.Tech CSE project. A signed-in user can record income and expenses, review a dashboard, set budgets and savings goals, and ask a Gemini assistant questions about that user's own records.

The application is a Flask monolith. Pages are rendered with Jinja templates. Charts use Chart.js. Data is stored in SQLite during local development and can use PostgreSQL on Render. Optional integrations are Plaid Sandbox, Gemini, and EmailJS.

This README describes the current source in `Mini-Project`. Production Plaid linking, Gemini replies, and EmailJS delivery are not claimed as verified here.

## Key features

### Implemented

- Registration and login with bcrypt password hashes and Flask-Login sessions.
- Each user sees only their own dashboard, transactions, budgets, and goals.
- A newly registered user starts with no transactions. Sample transactions are added only when that signed-in user chooses **Reload Sample Data**.
- Manual income and expense entry, including the date chosen on the form. Income is stored as a positive amount and expenses as a negative amount.
- Edit and delete for a transaction, limited to the signed-in owner.
- Current balance is the sum of that user's stored transaction amounts. The application has no separate opening-balance field, so the ledger starts at zero.
- Monthly savings are this month's recorded income minus this month's recorded expenses. The monthly income entered at registration is profile information, not treated as money already received.
- Category budgets, savings goals, alerts, and a finance health score from 0 to 100.
- Dashboard charts for monthly spending, expense distribution, income versus expenses, and weekly spending. Empty periods show an empty-state message instead of a zero-only chart.
- Rule-based categorization, with the saved TF-IDF model used only when the rules return `other` and the model confidence is at least 0.75.
- Anomaly detection and a spending forecast from local joblib models. The forecast is shown only when the user has expenses in at least two different months.
- Plaid Sandbox routes for Link token creation, public-token exchange, account listing, balances, and transaction sync.
- Gemini assistant endpoint that sends only the signed-in user's financial context.
- EmailJS hooks on the dashboard for warning and critical alerts, when the EmailJS keys are configured.
- Health endpoints: `GET /health` and `GET /health/ready`.

### Optional or not verified in production

- Plaid Sandbox linking was exercised locally against the Sandbox API. A successful Render Link session is not confirmed by this repository alone.
- Gemini replies depend on `GEMINI_API_KEY` and the Google API. Local live Gemini API calls with `gemini-3.5-flash-lite` succeeded. Automated tests cover the missing-key path, mocked assistant responses, and retry behavior. A successful production Render Gemini reply is not verified here.
- EmailJS can report that a request was accepted or rejected. Inbox delivery is not verified by the automated tests.
- SMTP settings exist in configuration. The registration flow can attempt a confirmation email when SMTP is configured. That delivery path is optional.

## Technology stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.11 or newer |
| Web framework | Flask 3, application factory, blueprints |
| Authentication | Flask-Login, bcrypt |
| Rate limiting | Flask-Limiter, in-memory storage |
| ORM | Flask-SQLAlchemy, Flask-Migrate |
| Database | SQLite locally, PostgreSQL through `psycopg2` |
| Frontend | Jinja2, vanilla JavaScript, Chart.js 4.4.3 |
| Machine learning | scikit-learn, pandas, NumPy, joblib |
| Bank linking | Plaid Link and `plaid-python==42.0.0` |
| Assistant | Google Gemini through `google-genai` |
| Email alerts | EmailJS browser SDK |
| Production server | Gunicorn |
| Containers | Docker and Docker Compose |
| Tests | pytest, pytest-flask |

## Architecture and workflow

```text
Browser
  |  session cookie, HTML forms, JSON
  v
Flask blueprints
  |-- main pages: login, register, dashboard, transactions
  |-- /api/auth, /api/transactions, /api/budgets, /api/goals, /api/alerts
  |-- /api/insights, /api/ml, /api/ai, /api/plaid
  |-- /health, /health/ready
  v
Services
  |-- users and sessions
  |-- transactions, budgets, charts, finance score
  |-- local ML models in ml/models
  |-- Plaid, Gemini, and notification helpers
  v
SQLite or PostgreSQL
```

Typical workflow:

1. The user registers or logs in.
2. The dashboard loads that user's transactions, ledger balance, monthly savings, budgets, charts, and alerts.
3. Adding, editing, or deleting a transaction updates the stored ledger balance for that user.
4. Categorization uses keyword rules first. The trained category model is a fallback.
5. If Plaid is configured, Connect Bank creates a Link token for the signed-in user, exchanges the public token on the server, stores the access token on `plaid_items`, and syncs accounts and transactions.
6. The assistant receives a structured summary of the current user's data and is instructed not to invent figures.

Plaid access tokens stay in the database on the server. They are not returned by the exchange API.

## Project folder structure

```text
Mini-Project/
├── app/
│   ├── __init__.py          Application factory, login, database bootstrap
│   ├── config.py            Environment loading and database URL handling
│   ├── models/              User, transaction, budget, goal, alert, Plaid tables
│   ├── routes/              Page routes and JSON APIs
│   ├── services/            Finance, ML, Plaid, Gemini, and import logic
│   └── utils/security.py    Password hashing
├── src/                     Categorization, scoring, anomaly, and pipeline code
├── ml/
│   ├── training/            Offline training scripts
│   └── models/              Saved joblib models and metadata.json
├── templates/               Jinja pages
├── static/                  CSS and JavaScript
├── data/                    Sample CSV files used by local seeding
├── tests/                   pytest suite
├── postman/                 Postman collection
├── docs/                    Additional notes kept in the local project
├── scripts/                 Demo script
├── instance/                Default SQLite location
├── .env.example             Placeholder environment file
├── requirements.txt
├── wsgi.py                  Gunicorn entry point
├── app.py                   Local development server
├── Dockerfile
└── compose.yaml
```

`.gitignore` currently excludes `docs/` and `.env`. Do not commit `.env`.

## Installation and local setup

From the `Mini-Project` directory:

```bash
python -m venv .venv
```

Windows:

```bash
.venv\Scripts\activate
copy .env.example .env
```

macOS or Linux:

```bash
source .venv/bin/activate
cp .env.example .env
```

Then:

```bash
pip install -r requirements.txt
```

Edit `.env` and set at least `SECRET_KEY`. Leave `DATABASE_URL` as the SQLite path for local use.

The repository already contains trained files in `ml/models/`. Retrain only if you want to rebuild them:

```bash
python ml/training/train_category_model.py
python ml/training/train_anomaly_model.py
python ml/training/train_forecasting_model.py
python ml/training/evaluate_models.py
```

`setup.bat` can create the virtual environment, install requirements, and retrain the models on Windows. Its final login hint is out of date relative to the current startup import, which creates CSV users with the password defined in `app/services/import_service.py`. Register a new account for normal use.

## Environment variables

Copy `.env.example` to `.env`. Use placeholders only in committed files.

| Variable | Purpose |
| --- | --- |
| `FLASK_ENV` | `development` locally. Use `production` on Render. |
| `SECRET_KEY` | Flask session secret. Production rejects short or placeholder values and requires at least 32 characters. |
| `DATABASE_URL` | `sqlite:///instance/finance.db` locally, or a PostgreSQL URL on Render. |
| `PLAID_CLIENT_ID` | Plaid client id. |
| `PLAID_SECRET` | Plaid secret. Keep this on the server. |
| `PLAID_ENV` | Use `sandbox` for this project. |
| `GEMINI_API_KEY` | Gemini API key. Keep this on the server. |
| `EMAILJS_PUBLIC_KEY` | EmailJS public key, sent to the dashboard page. |
| `EMAILJS_SERVICE_ID` | EmailJS service id. |
| `EMAILJS_TEMPLATE_ID` | EmailJS template id. The template must accept `user_id` and `message`. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `FROM_EMAIL` | Optional SMTP settings. |
| `SEED_CSV_ON_STARTUP` | Optional. On Render, CSV import is skipped unless this is set to a true value. |
| `SESSION_COOKIE_SECURE` | Optional. Render enables secure cookies by default. |
| `RENDER` | Set by Render. The app uses it to choose production behavior. |

`postgres://` and `postgresql://` URLs are rewritten to `postgresql+psycopg2://`. For Neon hosts, `sslmode=require` is added when it is missing, and `channel_binding` is removed.

## Database setup and migrations

Flask-Migrate is installed and initialized, but this project has no `migrations/` directory and no checked-in Alembic revisions.

On startup, `db.create_all()` creates missing tables. It does not rewrite existing tables and it does not delete users or transactions.

Local development uses SQLite at `instance/finance.db` unless `DATABASE_URL` says otherwise. Automated tests use an in-memory SQLite database and do not write to `instance/finance.db`.

Local and Docker startup can import `data/users.csv`, `data/transactions.csv`, and `data/budgets.csv`. That import is skipped when `RENDER=true`, unless `SEED_CSV_ON_STARTUP` is enabled. Do not enable that seed on a live database that already has real users.

Main tables:

- `users`
- `transactions`
- `budgets`
- `financial_goals`
- `alerts`
- `plaid_items`
- `bank_accounts`
- `model_versions`

The local SQLite file also contains older `db_user`, `db_transaction`, and `db_budget` tables. The current Flask models use the table names listed above.

## How to run the application

Local development server:

```bash
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000).

Gunicorn, from `Mini-Project`:

```bash
gunicorn --bind 0.0.0.0:8000 wsgi:app
```

Docker Compose starts PostgreSQL 16 and the web app:

```bash
docker compose up --build
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Compose sets `FLASK_ENV=production`, so `SECRET_KEY` in `.env` must be a unique value of at least 32 characters.

## Plaid Sandbox

1. Create a Plaid account and copy the Sandbox client id and secret.
2. Set these values in `.env` or in the Render environment:

```text
PLAID_CLIENT_ID=your-sandbox-client-id
PLAID_SECRET=your-sandbox-secret
PLAID_ENV=sandbox
```

3. Restart the app after changing environment variables.
4. Log in, open the dashboard, and click **Connect Bank**.
5. In Sandbox Link, use Plaid's published test login `user_good` and `pass_good`. Do not use a real bank login.

The Link token is created for the signed-in user id. The backend requests the `transactions` and `auth` products, country code `US`, and language `en`.

After Link succeeds, the browser posts the public token to `/api/plaid/exchange`. The server stores the access token on a `PlaidItem` row owned by the current user, then loads account balances. The dashboard then calls `/api/plaid/sync`.

Plaid amount signs are converted to the application's convention: a positive Plaid amount is money out and is stored as a negative amount. A negative Plaid amount is money in and is stored as a positive amount. Sync skips a transaction when `plaid_transaction_id` is already stored. Bank account balances are stored on `bank_accounts` and are not copied onto the manual ledger balance.

Local Sandbox API checks against a temporary database succeeded for several institutions, including First Platypus Bank. Some Sandbox institutions failed because the Link token requires `auth` and that institution does not support Auth. Those failures returned Plaid's `PRODUCTS_NOT_SUPPORTED` error. That result does not by itself identify the error seen on a particular Render session.

The dashboard formats bank balances with a rupee symbol, while Sandbox accounts are typically returned in the institution's currency, often USD.

## Gemini AI

1. Create a Gemini API key.
2. Set `GEMINI_API_KEY` in `.env` or in the Render environment.
3. Restart the app.
4. On the dashboard, use **IntelliBank AI**.

The backend calls model `gemini-3.5-flash-lite` through the `google-genai` SDK. Each request has a 25-second HTTP timeout. If Gemini returns a transient 500, 502, 503, or 504 error, the service waits 1 second and retries once. The prompt includes only the current user's structured context and tells the model to say when the required data is unavailable.

`POST /api/ai/assistant` returns JSON:

```json
{"ok": true, "answer": "..."}
```

or

```json
{"ok": false, "error": "..."}
```

If the key is missing, the API returns an error that names `GEMINI_API_KEY`. If Gemini still fails after the retry, the API returns `The AI assistant is temporarily unavailable. Please try again.`

Local live Gemini API tests with the configured key succeeded for `gemini-3.5-flash-lite`. Those local results are separate from production. This README does not claim that the deployed Render assistant has succeeded. A deployed Gemini failure should be diagnosed from the Render log line for `POST /api/ai/assistant`.

## EmailJS

1. Create an EmailJS service and template.
2. Add template variables `user_id` and `message`.
3. Set `EMAILJS_PUBLIC_KEY`, `EMAILJS_SERVICE_ID`, and `EMAILJS_TEMPLATE_ID`.
4. Restart the app and open the dashboard.

The public key is intentionally available to the browser, because EmailJS sends from the page. The dashboard attempts an email only for warning or critical alerts. The page reports whether EmailJS accepted the request. That message is not proof that the email reached an inbox.

If the three values are missing, the dashboard shows that email alerts are not configured.

## Machine learning pipeline and models

Training is offline. HTTP requests load saved models. They do not retrain the shared joblib files.

| Model | Method | File |
| --- | --- | --- |
| Category | TF-IDF and logistic regression | `ml/models/category_model.joblib` |
| Anomaly | Isolation Forest, with amount statistics | `ml/models/anomaly_model.joblib` |
| Forecast | Linear regression | `ml/models/spending_forecast_model.joblib` |

Runtime behavior:

- Keyword rules categorize common descriptions such as Swiggy, Uber, Amazon, electricity, college fees, salary, stipend, and freelance.
- Matching uses normalized whole words. An unknown description stays `other` unless the category model is confident enough.
- A category or transaction type chosen by the user is kept.
- The dashboard forecast uses the user's own monthly expense totals, and only after two distinct expense months.
- `/health/ready` reports whether the three joblib files are present. The HTTP status of that endpoint follows the database check.

`ml/models/metadata.json` records training details from the sample dataset. Those sample metrics are not a measure of accuracy on a new user's transactions.

## API endpoints

JSON APIs under `/api/` require a logged-in session unless noted. Unauthenticated API calls return `401`.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/auth/register` | Create a user and start a session |
| POST | `/api/auth/login` | Log in |
| POST | `/api/auth/logout` | Log out |
| GET | `/api/auth/me` | Current user and ledger balance |
| GET | `/api/transactions` | List the current user's transactions |
| POST | `/api/transactions` | Add a transaction |
| GET | `/api/budgets` | List budgets |
| PUT | `/api/budgets` | Create or update a budget |
| GET | `/api/goals` | List savings goals |
| POST | `/api/goals` | Create a savings goal |
| GET | `/api/alerts` | List alerts |
| GET | `/api/insights/dashboard` | Dashboard insight payload |
| GET | `/api/insights/financial` | Financial insight payload |
| POST | `/api/ml/categorize` | Categorize a description |
| GET | `/api/ml/anomalies` | Anomaly results for the current user |
| GET | `/api/ml/forecast` | Forecast payload |
| GET | `/api/ml/metrics` | Saved model metadata |
| POST | `/api/ai/assistant` | Ask the Gemini assistant |
| POST | `/api/plaid/link-token` | Create a Plaid Link token |
| POST | `/api/plaid/exchange` | Exchange a public token |
| GET | `/api/plaid/accounts` | Linked accounts |
| GET | `/api/plaid/balances` | Linked account balances |
| POST | `/api/plaid/sync` | Sync Plaid transactions |
| GET | `/health` | Liveness |
| GET | `/health/ready` | Database readiness and model-file check |

Page routes include `/register`, `/login`, `/dashboard/<username>`, `/add_transaction/<username>`, `/edit_transaction/<username>/<id>`, and `/insights/<username>`.

## Testing

From `Mini-Project`:

```bash
python -m pytest -q
```

The latest full run of this suite reported:

- 86 passed
- 0 failed
- 1 skipped

The skipped test is `tests/test_pipeline.py::TestAnomalyDetection::test_isolation_forest_detects_anomalies`. It is skipped because it calls an older anomaly-detector method name.

Tests use `create_app("testing")` and in-memory SQLite. They clear Gemini and Plaid keys, so they do not call those live APIs.

The suite covers registration, login, user isolation, transactions, budgets, goals, categorization, dashboard payloads, missing Plaid and Gemini configuration, and the Gemini service's model and timeout settings.

## Render deployment

If the Git repository root is `IntelliBank`, set the Render root directory to `Mini-Project`.

| Setting | Value |
| --- | --- |
| Runtime | Python |
| Build command | `pip install -r requirements.txt` |
| Start command | `gunicorn --bind 0.0.0.0:$PORT --workers 1 --timeout 60 wsgi:app` |
| Health check | `/health` |

Set these environment variables on the Render service:

- `FLASK_ENV=production`
- `SECRET_KEY` with a new random value of at least 32 characters
- `DATABASE_URL` with the Neon or Render PostgreSQL URL
- `GEMINI_API_KEY` if the assistant should be enabled
- `PLAID_CLIENT_ID`, `PLAID_SECRET`, and `PLAID_ENV=sandbox` if bank linking should be enabled
- `EMAILJS_PUBLIC_KEY`, `EMAILJS_SERVICE_ID`, and `EMAILJS_TEMPLATE_ID` if dashboard email alerts should be enabled

Leave `SEED_CSV_ON_STARTUP` unset on Render so a restart does not import the sample CSV files.

The three joblib files in `ml/models/` must be present in the deployed source. `.gitignore` does not ignore `*.joblib`.

After deploy:

1. Open `/health` and confirm `{"status":"ok"}`.
2. Open `/health/ready` and confirm the database check is true. The models flag is true only when the joblib files are present.
3. Register a new user and confirm the dashboard starts with no transactions.
4. For Plaid, set the Sandbox variables, redeploy if the service was built before `plaid-python==42.0.0` was pinned, then complete Connect Bank with Sandbox credentials.
5. For Gemini, ask the assistant a question. If it fails, inspect the Render log for `POST /api/ai/assistant`.

A successful `pip install` does not prove that Plaid Link, Gemini, or EmailJS works on the deployed site.

## Known limitations and troubleshooting

- The reported Render message "User account does not exist." does not appear in the IntelliBank source. The Plaid routes return the exception text to the dashboard. The exact failing Render call has to be read from the Render log for `/api/plaid/link-token`, `/api/plaid/exchange`, or `/api/plaid/sync`.
- Local Sandbox API linking works for institutions that support the requested products. Institutions that do not support `auth` fail because the Link token requires both `transactions` and `auth`.
- `/api/plaid/sync` does not catch Plaid exceptions. A sync failure can return a non-JSON error page.
- Transaction sync does not save a Plaid cursor, and it does not retry `TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION`.
- There is no opening-balance field. Balance is the sum of stored transactions.
- Declared monthly income is profile data. The separate savings suggestion can still use that profile figure.
- The finance health score uses this month's recorded income for its savings component. If that income is zero, the savings component stays at a neutral value.
- Charts and the dashboard use the signed-in user's transactions. They do not use another user's records.
- Plaid is configured for country code `US`. This project does not implement Indian bank linking.
- Bank balances are displayed with a rupee symbol even when Plaid returns another currency.
- Flask-Limiter uses in-memory storage. That is sufficient for a single-process student deployment and is not a shared rate-limit store.
- There are no Alembic migration scripts. Schema changes are not applied automatically to existing columns.
- `setup.bat` prints an outdated demo login hint.
- Local CSV seeding can create sample users. Render skips that import by default.
- google-generativeai is not the SDK used by the current assistant. The service uses `google-genai`.
- Joblib model loading can emit NumPy deprecation warnings. Those warnings did not fail the test suite.
- This is a student project, not a bank, and it is not financial advice.

## Future improvements

- Record the Plaid `error_code` and `request_id` in server logs, and show a short message in the dashboard.
- Request only the Plaid products the selected Sandbox institution supports, or make `auth` optional.
- Save the Transactions sync cursor and retry a pagination mutation.
- Return JSON errors from `/api/plaid/sync`.
- Add Alembic migrations if the schema needs to change later.
- Show the currency returned by Plaid instead of always using a rupee symbol.
- Verify Plaid Link, Gemini, and EmailJS on the deployed Render service and record the results.

## Security notes

- Passwords are stored as bcrypt hashes.
- Dashboard and API queries are scoped to the signed-in user.
- Plaid secrets, Plaid access tokens, and the Gemini API key stay on the server.
- The EmailJS public key is sent to the browser because that is how EmailJS is designed.
- `.env` is gitignored. Do not commit real keys, database URLs, or tokens.

## License

This project is for learning, demonstration, and portfolio use. Keep Plaid, Gemini, EmailJS, and database credentials in your own environment.
