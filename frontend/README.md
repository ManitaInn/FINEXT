# Frontend Backend Handoff

This folder contains a typed API client for the backend endpoints that currently exist. It does not scaffold the React app; initialize the team's React + TypeScript app here, then keep the shared files under `src/lib/` and `src/`.

Blank page component stubs are in `src/pages/`: `BusinessProfilePage`, `OpeningPositionPage`, `BookkeepingPage`, `InventoryPage`, and `BalancesPage`. They render no UI yet and are ready for the frontend team to implement.

## Local setup

1. Start the backend from `backend/` with `uvicorn app.main:app --reload`.
2. Copy `.env.example` to `.env.local` and set `VITE_API_BASE_URL`. For local development on the same computer, use `http://localhost:8000`.
3. Initialize/run the frontend app and install its dependencies. Vite exposes `VITE_` environment variables to browser code.
4. Check the backend at `http://localhost:8000/health` and use `http://localhost:8000/docs` to inspect or manually try endpoints.

## Integration order

1. Call `createBusiness` and keep the returned UUID.
2. Call `createOpeningPosition` once for that business.
3. Use `createTransaction`, `listTransactions`, `getBalances`, and inventory methods with the same UUID.
4. For spreadsheet uploads, call a preview helper first, let the user correct `suggested_mapping`, then call the matching confirm helper with the file and mapping.

Amounts may be sent as strings to avoid floating-point rounding in the browser. API errors are thrown as `ApiError`; the backend's `detail` is available as `error.detail`.

The backend does not yet expose financial statement, financial metric, or risk-analysis endpoints. Coordinate those response shapes before building those screens.