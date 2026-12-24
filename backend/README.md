# RoomMate Backend

FastAPI + SQLAlchemy + JWT API for **RoomMate – Smart Food & Expense Tracker**.
SQLite by default; MySQL in production via `DATABASE_URL`.

## Run locally

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # edit JWT_SECRET etc.
python seed.py                   # optional demo data (Room 204 / DEMO204)
uvicorn main:app --reload --port 8000
```

API docs: http://localhost:8000/docs · Health: http://localhost:8000/health

Demo login after seeding: `arul@roommate.app` / `demo1234` (admin),
also `priya@`, `karthik@`, `meera@roommate.app` with the same password.

## Environment variables

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./roommate.db` | MySQL: `mysql+pymysql://user:pass@host:3306/roommate` |
| `JWT_SECRET` | dev default (warns) | **Required in production** — app refuses to start with the dev default when `ENVIRONMENT=production` |
| `JWT_EXPIRY_DAYS` | `7` | Token lifetime |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated frontend origins |
| `PORT` | `8000` | Used by the run command / host |
| `ENVIRONMENT` | `development` | Set to `production` when deploying |

## Deploy (e.g. Render / Railway)

- Build: `pip install -r requirements.txt`
- Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Set `DATABASE_URL` (MySQL), `JWT_SECRET`, `CORS_ORIGINS` (your frontend URL),
  `ENVIRONMENT=production`.
- Tables + the 10 expense categories are created automatically on startup.
  `schema.sql` contains the equivalent MySQL DDL if you prefer manual setup.

## API summary (base `/api`, errors `{"detail": "..."}`)

Auth: `POST /auth/register`, `POST /auth/login`, `GET /auth/me` (Bearer JWT).
Rooms: `POST /rooms`, `POST /rooms/join`, `GET|PATCH /rooms/me`,
`POST /rooms/me/members`, `PATCH|DELETE /rooms/me/members/{user_id}`.
Money: `GET /dashboard?month=YYYY-MM`, `GET|POST /contributions`,
`PATCH|DELETE /contributions/{id}`, `GET|POST /expenses`,
`PATCH|DELETE /expenses/{id}`, `GET /categories`, `GET /reports?month=YYYY-MM`.
Cooking: `GET|PUT /cooking`, `DELETE /cooking/{id}`.
Notifications: `GET /notifications`, `POST /notifications/read-all`,
`PATCH /notifications/{id}/read`.

Rules: a user belongs to one active room; expected contribution per member is
their override or the room default; budget = sum of expected; removing a
member soft-deactivates them (history preserved).
