# NLC Off-Dock Terminal Operations

A FastAPI and vanilla-JavaScript container inventory and reconciliation app. PostgreSQL is the production database; SQLite is used only when running locally without `DATABASE_URL`.

## Run locally

Requires Python 3.11 or newer.

```powershell
cd container_management_system
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000`. Local settings are read from `.env`; keep this file private and replace its development values before using a shared or production deployment. Configure all three `INITIAL_ADMIN_*` values together to create the first Admin account. Additional users can be created by an Admin using `POST /api/auth/users`.

Set `DATABASE_URL` to a PostgreSQL connection string for shared or persistent data. Plain `postgresql://` and `postgres://` URLs are adapted to Psycopg 3. A SQLite file is convenient for local evaluation, but it is ephemeral on serverless hosts and is not suitable for production.

## Vercel deployment

Set the Vercel project root to this directory and configure these environment variables in the Vercel project settings:

- `DATABASE_URL`: PostgreSQL connection string from Neon or Supabase.
- `SECRET_KEY`: long, random signing key; do not reuse a database password.
- `INITIAL_ADMIN_USERNAME`, `INITIAL_ADMIN_EMAIL`, `INITIAL_ADMIN_PASSWORD`: initial Admin account. Set them together; remove the password variable after the account has been created.

The included `vercel.json` routes the FastAPI ASGI app through the Python serverless runtime and bundles its static frontend. Database schema creation and optional initial-admin setup run during application startup. Database connection strings should use the provider's SSL-enabled endpoint.

## Included workflows

- JWT sign-in, current-user lookup, Admin user provisioning, role-checked workflows, and sign-out in the interface.
- Container registration/editing, gate-out validation and dispatch history, container tracking timeline.
- Shipping-line and warehouse directories.
- Destuffing records with multiple cargo-item support and automatic inventory receipt.
- Inventory search/location lookup, stock-in/out with movement history, physical reconciliation and approved adjustments.
- Database-driven dashboard statistics and five charts, date filters, movement/shipping-line/size/pending reports, CSV export, and Excel container-register export.

The API schema is available at `/docs` during local development.

## Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```
