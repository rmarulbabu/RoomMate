# RoomMate – Smart Food & Expense Tracker

A full-stack web app for college students who share a rented room and cook their own food. All room members contribute to a common monthly food fund; RoomMate tracks who paid, what was spent, who bought it, and the remaining balance — with a monthly ledger, cooking rotation, reports and notifications. Access is private to registered room members (invite-code based).

## Stack

| Layer | Tech |
|---|---|
| Frontend | React + Vite, Tailwind CSS, Lucide icons, Recharts, React Router, Axios |
| Backend | Python FastAPI, REST APIs, JWT auth, bcrypt password hashing, Pydantic validation, role-based access (room admin / member) |
| Database | SQLAlchemy ORM, normalized relational schema. **SQLite by default** (zero setup); **MySQL** via `DATABASE_URL` |

> Database note: the schema is designed for MySQL (see `backend/schema.sql`). For zero-setup local running and free-tier deployment, the app defaults to SQLite and switches to MySQL seamlessly when `DATABASE_URL=mysql+pymysql://user:pass@host:3306/roommate` is set.

## Features

- **Auth & rooms** — register/login (JWT), create a room (creator = admin, gets invite code), join by invite code. Users only ever see their own room's data.
- **Dashboard** — members, monthly budget, collected, spent, remaining balance, pending contributions, today's & this month's expenses, carry-forward from previous months, per-member payment status (Paid / Partially Paid / Pending / Exempt). Month selector.
- **Members** — payment status & totals; admin adds members by email, removes (history preserved), sets per-member contribution, edits room settings.
- **Contributions** — amount, date, method (Cash / UPI / Bank Transfer), reference, notes; month filter, edit/delete with authorization.
- **Expenses** — title, amount ₹, category (Vegetables, Rice, Groceries, Chicken / Meat, Milk, Eggs, Cooking Oil, Gas Cylinder, Snacks, Other), date, purchased-by, payment source, description, optional bill image URL; search + category/member filters; daily/weekly/monthly totals.
- **Monthly ledger** — Budget = Σ expected contributions (frozen per-month member snapshots; history never rewrites); Collected = Σ confirmed contributions; **Room Balance = Collected − Room Fund expenses only** (Personal expenses are tracked separately and never reduce the shared balance); Pending = Σ per-member shortfall. Previous months' remaining balance is shown as carry-forward, never mixed into collected. Money math uses Python `Decimal` (2dp). Dates use Asia/Kolkata.
- **Reports** — daily spending, category-wise, member-wise contributions, budget vs spending (room fund vs personal), previous-month comparison, member-wise summary table, shared-fund transaction history with running balance (Recharts); CSV export; print/PDF report.
- **Shopping list** — grocery items with quantity + estimated price, pending/bought status, estimated pending total.
- **AI + voice** — AI assistant answers from room data (room fund vs personal aware); voice expense shows an editable preview and saves only after user confirmation.
- **Cooking schedule** — weekly Mon–Sun × breakfast/lunch/dinner rotation, today's cook highlighted.
- **Notifications** — contribution/expense added, low-balance warning, monthly contribution due; mark read.

## Project structure

```
roommate/
  frontend/   React + Vite app (src/pages, src/components, src/context, src/api)
  backend/    FastAPI app (main.py, models.py, database.py, seed.py, schema.sql)
```

Database tables: `users`, `rooms`, `room_members`, `monthly_budgets`, `monthly_member_snapshots`, `contributions`, `expense_categories`, `expenses`, `cooking_schedules`, `notifications`, `notification_reads`, `shopping_items`, `push_subscriptions`, `app_settings` — primary/foreign keys, unique constraints, indexes, timestamps.

## Run locally

Backend (terminal 1):
```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python seed.py            # optional demo data
uvicorn main:app --reload --port 8000
```

Frontend (terminal 2):
```bash
cd frontend
npm install
npm run dev               # http://localhost:5173
```

### Demo accounts (after `python seed.py`)

Room **Room 204**, invite code `DEMO204`, monthly contribution ₹2,000 × 4 members.

| Email | Password | Role |
|---|---|---|
| arul@roommate.app | demo1234 | Admin |
| priya@roommate.app | demo1234 | Member |
| karthik@roommate.app | demo1234 | Member |
| meera@roommate.app | demo1234 | Member (contribution pending in demo) |

Demo month: budget ₹8,000 · collected ₹6,000 · spent ₹3,500 · balance ₹2,500 · pending ₹2,000.

### Using MySQL instead of SQLite

1. Create the database: `CREATE DATABASE roommate;` (tables auto-create on startup, or apply `backend/schema.sql`).
2. Set `DATABASE_URL=mysql+pymysql://USER:PASSWORD@HOST:3306/roommate` in `backend/.env` (see `backend/.env.example`).

## Environment variables

Backend (`backend/.env`): `DATABASE_URL` (optional, SQLite default), `JWT_SECRET` (required in production), `CORS_ORIGINS` (comma-separated frontend origins), `ENVIRONMENT=production` in prod, `PORT` (host-provided).

Frontend (`frontend/.env`): `VITE_API_URL` (e.g. `https://roommate-api.onrender.com/api`).

## Tests

```bash
cd backend && pip install -r requirements.txt pytest httpx
python -m pytest tests/ -q   # financial rules + API permissions, temp SQLite
```

## Deployment

- **Frontend → Vercel**: root directory `frontend`, framework Vite, build `npm run build`, output `dist`, env `VITE_API_URL=<backend URL>/api`.
- **Backend → Render** (free web service): root directory `backend`, build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`. Env: `JWT_SECRET` (long random), `CORS_ORIGINS=https://<your-frontend>.vercel.app`, `ENVIRONMENT=production`, optionally `DATABASE_URL` for MySQL (without it, SQLite on Render free tier is ephemeral — data resets on redeploy/restart; use MySQL for persistence). Seed demo data once via Render shell/one-off job if desired: `python seed.py`.

## Author

Built by Arul Babu — https://github.com/rmarulbabu
