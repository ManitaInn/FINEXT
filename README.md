# Financial Record & Risk Assessment Platform for Retail SMEs

Team: INN Manita (Backend) · LAI Taiseng (Frontend)

FINEXT is a bookkeeping, inventory and financial-health app for retail SMEs. The frontend is built with React, TypeScript, and Vite; the API uses FastAPI with Supabase (PostgreSQL) as its database, and keeps working on a local copy if Supabase is unreachable.

## Quick Start

You will need Python, Node.js with npm, and a Supabase project. Clone the repository, then use two terminals from the repository folder.

### 1. Configure and run the backend

In the first terminal:

```powershell
cd backend
python -m venv venv
```

Activate the environment. Use the command for your shell:

```powershell
# Windows PowerShell
.\venv\Scripts\Activate.ps1
```

```sh
# macOS/Linux
source venv/bin/activate
```

Then install the dependencies and create your local configuration file:

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

On macOS/Linux, use `cp .env.example .env` instead of `Copy-Item`. Edit `backend/.env` and set `DATABASE_URL` to your Supabase connection string: in the Supabase dashboard click **Connect** and copy the **Session pooler** URI (port 5432), with your database password in place of `[YOUR-PASSWORD]`. Never commit `backend/.env`. Start the API from the `backend/` directory:

```powershell
python -m uvicorn app.main:app --reload
```

### 2. Run the frontend

In a second terminal, from the repository folder:

```powershell
cd frontend
npm install
```

Create the local frontend configuration file:

```powershell
# Windows PowerShell
Copy-Item .env.example .env.local
```

```sh
# macOS/Linux
cp .env.example .env.local
```

Start Vite:

```powershell
npm run dev
```

Open the local URL printed by Vite. The API docs are at <http://localhost:8000/docs>. The frontend's `.env.example` points to the local API at `http://localhost:8000` by default.

See [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md) for more details. Project documentation and the API contract are in `docs/`.
