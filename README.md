# Playto Payout Engine

Learning-first implementation of the Playto founding engineer challenge.

## Backend

```powershell
Copy-Item backend\.env.example backend\.env
.\.venv\Scripts\python.exe backend\manage.py migrate
.\.venv\Scripts\python.exe backend\manage.py seed_demo
.\.venv\Scripts\python.exe backend\manage.py runserver
```

The app reads env from both `.env` and `backend/.env`. For local development, use `backend/.env`.

Health check:

```text
GET http://127.0.0.1:8000/api/v1/health/
```

For PostgreSQL and Redis:

```powershell
docker compose up -d
```

Demo login:

```text
username: merchant1
password: password123
```

JWT endpoints:

```text
POST /api/v1/auth/login/
POST /api/v1/auth/refresh/
```

Main API endpoints:

```text
GET  /api/v1/me/
GET  /api/v1/balance/
GET  /api/v1/bank-accounts/
GET  /api/v1/ledger/
GET  /api/v1/payouts/
POST /api/v1/payouts/
```

`POST /api/v1/payouts/` requires:

```text
Authorization: Bearer <access_token>
Idempotency-Key: <uuid>
```

Request body:

```json
{
  "amount_paise": 100000,
  "bank_account_id": "..."
}
```

Celery worker:

```powershell
cd backend
..\.venv\Scripts\celery.exe -A config worker -l info --pool=solo
```

Celery beat scheduler for stuck payout retries:

```powershell
cd backend
..\.venv\Scripts\celery.exe -A config beat -l info
```

Run the payout processor once from Django shell:

```powershell
.\.venv\Scripts\python.exe backend\manage.py shell -c "from payouts.tasks import process_pending_payouts; print(process_pending_payouts())"
```

## Frontend

```powershell
cd frontend
npm.cmd run dev
```

Open:

```text
http://localhost:5173
```

## Build Order

1. Model merchants, bank accounts, ledger entries, payouts, and idempotency records.
2. Implement database-level balance aggregation.
3. Implement payout creation with row locks and transactions.
4. Add idempotency response replay.
5. Add payout state machine and Celery processor.
6. Add concurrency and idempotency tests.

## Tests

```powershell
.\.venv\Scripts\python.exe backend\manage.py test payouts --keepdb
```

## Deployment

Backend web process:

```text
cd backend && gunicorn config.wsgi:application --bind 0.0.0.0:$PORT
```

Backend worker process:

```text
cd backend && celery -A config worker -l info
```

Backend beat process:

```text
cd backend && celery -A config beat -l info
```

Required backend environment variables:

```text
DEBUG=False
SECRET_KEY=<long-random-secret>
DATABASE_URL=<neon-postgres-url>
CELERY_BROKER_URL=<redis-url>
CELERY_RESULT_BACKEND=<redis-url>
ALLOWED_HOSTS=<backend-hostname>
CORS_ALLOWED_ORIGINS=<frontend-url>
```
