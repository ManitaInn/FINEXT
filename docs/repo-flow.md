# FINEXT Repo Flow Map

This is a quick architecture reference for the current repo structure and how data moves through the app.

## High-level project flow

```mermaid
flowchart TD
    A[Frontend React App] --> B[API Routes]
    B --> C[Business / Accounting / Risk Services]
    C --> D[(Supabase PostgreSQL)]
    C --> E[Rule-based financial metrics]
    E --> I[Current threshold + persistence signals]
    F --> I
    C --> F[Monthly transaction history]
    C --> J[Rule-based early-warning triggers]
    I --> K[Financial Health]
    J --> K
    B --> L[Auth / Session / Policy]
    L --> D
```

## Folders and files

Each table lists the files in one folder and what they are for. Paths are from the repository root.

### Repository root

| File | What it is for |
|---|---|
| `README.md` | Project overview and how to run it |
| `run-dev.ps1` | Starts the backend and frontend together on Windows |
| `.gitignore`, `.gitattributes` | What git ignores, and which files are binary |

### `backend/` — the API (FastAPI)

| File | What it is for |
|---|---|
| `requirements.txt` | Python packages to install |
| `.env.example` | Template for `backend/.env` (the Supabase `DATABASE_URL`); copy it, never commit the real `.env` |
| `import_local_to_supabase.py` | One-time copy of older local-only records into Supabase |
| `pytest.ini` | Test settings |
| `README.md` | Backend details: accounting rules, sync, Financial Health |

### `backend/app/` — app setup

| File | What it is for |
|---|---|
| `main.py` | Starts the app: registers routes, prepares the databases, starts sync |
| `database.py` | Supabase (main) and local SQLite (fallback) connections, and table upgrades |
| `config.py` | Reads settings such as `DATABASE_URL` from `.env` |
| `dependencies.py` | Sign-in checks shared by the routes |
| `security.py` | Password and session-token hashing |

### `backend/app/api/` — the URLs the frontend calls

| File | What it is for |
|---|---|
| `auth_routes.py` | Sign up, sign in, sign out |
| `business_routes.py` | Business profile, documents, opening balances |
| `transaction_routes.py` | Record, list, reverse and settle transactions; journal entries |
| `month_end_routes.py` | Month-end preview and close (depreciation, accruals, stock count, loan reclassification) |
| `inventory_routes.py` | Stock items and stock counts |
| `import_routes.py` | Spreadsheet imports |
| `financial_statements_routes.py` | Income statement, balance sheet, cash flow |
| `risk_analysis_routes.py` | Financial Health, loan readiness, loan scenario |
| `sync_routes.py` | Offline sync status, retry and discard |

### `backend/app/tables/` — database tables (one file per table)

| File | Table |
|---|---|
| `auth.py` | Users, sign-in sessions, who belongs to which business |
| `business.py` | Businesses |
| `business_document.py` | Uploaded business documents |
| `opening_position.py` | Opening balances |
| `transaction.py` | Every recorded transaction, and the list of transaction types |
| `journal_entry.py` | Double-entry journal entries and their debit/credit lines |
| `account_balance.py` | Current balance of each account, and the chart of accounts with codes |
| `party_balance.py` | What each customer owes and each supplier is owed |
| `inventory_item.py` | Stock on hand per item, at weighted-average cost |
| `loan.py` | Loan records: lender, term, outstanding and current portion |
| `fixed_asset.py` | Equipment and vehicles for depreciation |
| `month_end_close.py` | Closed months |

### `backend/app/schemas/` — the shape of data sent to and from the API

| File | What it is for |
|---|---|
| `transaction.py` | Transaction input and its validation rules |
| `business.py` | Business and opening-balance input and output |
| `auth.py` | Sign-up and sign-in input and output |
| `inventory.py` | Stock item input and output |
| `month_end.py` | Month-end close input |

### `backend/app/services/` — the business logic

| File | What it is for |
|---|---|
| `accounting.py` | The posting rules: which accounts each transaction changes |
| `journal.py` | Writes balanced journal entries; reversals |
| `validation.py` | Checks a transaction before it is posted (enough cash, stock, balances) |
| `inventory.py` | Weighted-average stock costing |
| `party_ledger.py` | Customer and supplier balances |
| `loan_schedule.py` | Loan repayment schedule and the part due within 12 months |
| `financial_statements.py` | Builds the three financial statements |
| `financial_ratios.py` | The 12 ratios and their green/yellow/red status |
| `ai_triggers.py` | Early-warning alerts (overdue bills, cash runway, sales spike…); rule-based |
| `debt_capacity.py` | Over-indebtedness tests and how much more the business can borrow |
| `monthly_history.py` | Month-by-month figures used by the trend checks |
| `risk_analysis.py` | Combines every check into the Financial Health score and loan readiness |
| `health_areas.py` | The five Financial Health areas every check belongs to |
| `spreadsheet_import.py` | Reads imported spreadsheets |
| `sync.py` | Offline queue, replay to Supabase, and the local mirror |

### `backend/tests/` — automated tests

One file per area, named after what it tests (for example `test_accounting.py`, `test_sync.py`, `test_debt_capacity.py`). `test_live_api.py` uses the real database and only runs with `pytest -m live`.

### `frontend/src/` — the web app (React)

| File | What it is for |
|---|---|
| `App.tsx` | Page layout, sidebar and navigation |
| `main.tsx` | Starts the app |
| `styles.css` | All styling |
| `lib/api.ts` | Every call to the backend, and the data types |
| `lib/errors.ts` | Turns errors into readable messages |

### `frontend/src/pages/` — one file per screen

| File | Screen |
|---|---|
| `WelcomePage.tsx` | Landing page |
| `AuthPage.tsx` | Sign up and sign in |
| `OpeningPositionPage.tsx` | Opening balances setup |
| `BalancesPage.tsx` | Overview |
| `BookkeepingPage.tsx` | Add entries and see the month's transactions |
| `StatementsPage.tsx` | Financial statements |
| `MonthEndPage.tsx` | Month-end close |
| `RiskDashboardPage.tsx` | Financial Health page |
| `BusinessProfilePage.tsx` | Business profile and documents |
| `PlatformPolicyPage.tsx` | Terms & disclaimer shown to users |
| `index.ts` | Exports the pages |

### `frontend/src/components/` — pieces shared between screens

| File | What it is for |
|---|---|
| `DebtPanel.tsx` | Borrowing and debt panel on the Financial Health page |
| `SyncBanner.tsx` | Offline / syncing banner |
| `ImportWizard.tsx`, `ImportSuccess.tsx` | Spreadsheet import steps |
| `Notice.tsx`, `LoadingState.tsx`, `PageHeading.tsx` | Messages, loading spinner, page titles |

### `docs/`

| File | What it is for |
|---|---|
| `api-contract.md` | What each API endpoint accepts and returns |
| `production-readiness.md` | Internal checklist of what must be done before a real launch |
| `repo-flow.md` | This file |

## Current architecture notes

- Backend is FastAPI-based and runs from `backend/app/main.py`
- Database is configured through `backend/app/config.py` and `backend/app/database.py`
- Supabase is the primary remote DB path, with SQLite used as a fallback for offline/local safety
- Risk analysis is fully rule-based: the ratio framework, threshold and persistence signals, and the early-warning triggers. There is no predictive model.
- Current-risk signals combine configured balance/ratio checks with recent revenue, cash, accounts-payable, debt, and negative-cash-flow persistence patterns when enough monthly history exists. A severity-weighted distinct-category score is a transparent heuristic, not a probability or a lending score.
- Loan-readiness scenarios compare a proposed monthly payment with recent average operating cash flow; they do not model pricing terms, fees, or lender criteria.

## Suggested future upgrades

- Add an OCR service module for Khmer + English invoice extraction
- Add a document ingestion endpoint for uploaded invoices
- Add a structured invoice schema for output normalization
```
