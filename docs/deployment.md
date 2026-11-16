# Deploying FINEXT online

FINEXT is hosted on [Render](https://render.com) from `render.yaml` in the repository root. It creates two services:

| Service | What it is | Address (example) |
|---|---|---|
| `finext-api` | FastAPI backend, connected to Supabase | `https://finext-api.onrender.com` |
| `finext-web` | The website (built React app) | `https://finext-web.onrender.com` |

Everyone on the team then uses the website address. Nobody needs to run the backend on their own computer.

## First deploy (about 10 minutes, done once)

1. Push the repository to GitHub (the `.env` files and `app.db` are git-ignored and are not uploaded).
2. In Render: **New → Blueprint**, connect the GitHub repository, and select it. Render reads `render.yaml`.
3. Render asks for two secret values:
   - **`DATABASE_URL`** (for `finext-api`): the same Supabase connection string as in `backend/.env`.
   - **`VITE_API_BASE_URL`** (for `finext-web`): leave a placeholder for now, e.g. `https://finext-api.onrender.com`.
4. Click **Apply**. Wait for `finext-api` to finish, then copy its address from the Render dashboard.
5. Open `finext-web` → **Environment**, set `VITE_API_BASE_URL` to that exact address (with `https://`, no trailing `/`), then **Manual Deploy → Deploy latest commit**. The address is built into the website, so it must be rebuilt after changing it.
6. Check `https://<finext-api address>/health`. It should show `{"status":"ok","database":"supabase"}`.
7. Share the `finext-web` address with the team.

## After that

- Every push to the main branch redeploys both services automatically.
- Logs: Render dashboard → service → **Logs**.

## Things to know

- **Free plan sleeps.** After 15 minutes without use, the first request takes up to about a minute while the backend wakes up. Change `plan: free` to `plan: starter` in `render.yaml` to keep it always on.
- **Region.** The backend runs in Singapore. Supabase is currently in Seoul (`ap-northeast-2`); moving Supabase to Singapore would make every page faster.
- **Offline copy.** The backend keeps a local copy of the data for when Supabase is unreachable. On Render this copy is rebuilt from Supabase each time the service restarts, so Supabase remains the single source of truth.
- **Local development still works** as before: `backend/.env` + `uvicorn app.main:app --port 8000`, and `frontend/.env.local` with `VITE_API_BASE_URL=http://localhost:8000`.
