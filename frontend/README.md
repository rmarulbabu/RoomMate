# RoomMate — Frontend

React + Vite + Tailwind CSS + lucide-react + Recharts + React Router + Axios.

## Run

```bash
npm install
cp .env.example .env   # VITE_API_URL=http://localhost:8000/api
npm run dev            # http://localhost:5173
npm run build          # production build -> dist/
```

The API base URL comes from `VITE_API_URL` (default `http://localhost:8000/api`).
Auth token is stored in `localStorage` (`roommate_token`) and sent as a Bearer header;
a 401 response logs the user out to `/login`.

## Pages

`/login`, `/register`, `/setup` (create/join room), `/` dashboard, `/members`,
`/contributions`, `/expenses`, `/cooking`, `/reports` (charts, CSV export, print/PDF),
`/settings`. All data comes from the API — no hardcoded stats.
