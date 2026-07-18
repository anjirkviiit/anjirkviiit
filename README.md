# SalonPro AI Enterprise

SalonPro AI Enterprise is a multi-tenant salon operations platform with a native Windows
desktop client, a secured FastAPI service, and PostgreSQL persistence. It is designed as a
commercial foundation: the desktop never connects directly to the database, every business
record is tenant-scoped, and privileged operations are protected by role-based access.

## Included capabilities

- Argon2 password hashing, signed access tokens, tenant isolation, and owner/manager/
  receptionist/stylist roles
- Customer profiles, marketing consent, notes, visit history foundation, and automatic
  loyalty earning/redemption
- Conflict-aware staff scheduling with service durations and appointment lifecycle states
- Transactional invoicing, tax, discounts, split payments, inventory decrement, and checkout
- Product catalog, stock levels, reorder thresholds, and a low-stock dashboard
- Consent-filtered SMS and WhatsApp campaigns through Twilio and Meta Cloud API adapters
- Monthly sales forecasting and stock-aware product recommendations
- Native PySide6 desktop workflows for dashboard, customers, scheduling, checkout, inventory,
  and AI insights
- Alembic migrations, Docker deployment, health check, OpenAPI docs, audit events, and
  PyInstaller packaging

## Architecture

```text
Windows desktop (PySide6)
        │ HTTPS + bearer token
        ▼
FastAPI application ─── Twilio SMS / Meta WhatsApp
        │ SQLAlchemy
        ▼
PostgreSQL
```

This separation is intentional. Distributing database credentials inside a Windows executable
would allow customers to bypass authorization and would make white-label deployments unsafe.

## Quick start

Requirements: Docker Desktop (or Docker Engine with Compose) and Python 3.11+ for the desktop.

```bash
cp .env.example .env
# Set POSTGRES_PASSWORD and a random SALONPRO_JWT_SECRET in .env
docker compose up --build -d
```

Initialize the first salon owner once:

```bash
curl -X POST http://localhost:8000/api/v1/auth/bootstrap \
  -H "Content-Type: application/json" \
  -d '{
    "salon_name": "My Salon",
    "owner_name": "Salon Owner",
    "email": "owner@example.com",
    "password": "replace-with-a-strong-password",
    "currency": "USD"
  }'
```

Run the desktop client:

```bash
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install ".[desktop]"
python -m desktop.main
```

The API defaults to `http://localhost:8000/api/v1`. Set `SALONPRO_API_URL` on desktop machines
when hosting the service elsewhere. Development API documentation is at
`http://localhost:8000/docs`.

## Windows distribution

Run the packaging script in PowerShell on a Windows build machine:

```powershell
.\scripts\build-windows.ps1
```

The distributable is written to `dist\SalonPro AI\`. Sign the executable and installer with
your organization’s code-signing certificate before commercial distribution.

## Configuration

All server settings use the `SALONPRO_` prefix. See `.env.example` for database, token, SMS,
and WhatsApp settings. In production:

1. Terminate TLS at a trusted reverse proxy or load balancer.
2. Use generated database and JWT secrets from a secret manager.
3. Set `SALONPRO_ENVIRONMENT=production` to disable interactive API docs.
4. Restrict PostgreSQL networking to the API service.
5. Schedule encrypted database backups and test restoration.
6. Run multiple API workers and move large campaigns to a durable background queue.

Campaigns only target customers with explicit `marketing_consent`. Local messaging laws and
provider template requirements still apply.

## Development

```bash
pip install -e ".[dev,desktop]"
ruff check .
pytest
```

Create a schema revision after model changes:

```bash
alembic revision --autogenerate -m "describe change"
alembic upgrade head
```

## AI behavior and evolution

The included forecast uses a transparent least-squares monthly trend, which works with limited
history and has no model-serving dependency. Recommendations rank in-stock products by observed
sales. These endpoints form stable contracts that can later be backed by seasonal forecasting,
client visit-risk models, and collaborative recommendations once enough clean transaction
history exists. Predictions should be monitored for accuracy before automating business actions.
