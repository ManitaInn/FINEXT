# Finext Frontend

React + TypeScript + Vite client for the Finext FastAPI backend.

## Run locally

```powershell
npm install
Copy-Item .env.example .env.local
npm run dev
```

Set `VITE_API_BASE_URL` in `.env.local` to the backend origin. For both apps on the same computer, use `http://localhost:8000`. Start the backend from `backend/` with `uvicorn app.main:app --reload`.

Open the Vite URL printed by the dev server. Backend health is at `http://localhost:8000/health`; interactive API docs are at `http://localhost:8000/docs`.

## Current screens

- Account access: create an account with business details, or sign in.
- Opening Position: required one-time setup after account creation; enter balances or import a spreadsheet.
- Business Profile: view the business details entered during signup and log out.
- Bookkeeping: record transactions, filter history, or import a transaction sheet.
- Inventory: view tracked stock and assign opening inventory.
- Overview: view current ledger balances and accounting-equation status.

The API client lives in `src/lib/api.ts`. Session tokens are kept in session storage and revoked on logout. Keep browser code pointed at the API; never put Supabase database credentials in frontend environment variables.