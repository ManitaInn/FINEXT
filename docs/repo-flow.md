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
    I --> K[Risk Dashboard]
    J --> K
    B --> L[Auth / Session / Policy]
    L --> D
```

## Current repo structure

```text
FINEXT/
├── README.md
├── run-dev.ps1
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── auth_routes.py
│   │   │   ├── business_routes.py
│   │   │   ├── financial_statements_routes.py
│   │   │   ├── import_routes.py
│   │   │   ├── inventory_routes.py
│   │   │   ├── policy_routes.py
│   │   │   ├── risk_analysis_routes.py
│   │   │   └── transaction_routes.py
│   │   ├── models/
│   │   │   ├── account_balance.py
│   │   │   ├── auth.py
│   │   │   ├── business.py
│   │   │   ├── inventory_item.py
│   │   │   ├── opening_position.py
│   │   │   ├── party_balance.py
│   │   │   └── transaction.py
│   │   ├── schemas/
│   │   │   ├── auth.py
│   │   │   ├── business.py
│   │   │   ├── inventory.py
│   │   │   └── transaction.py
│   │   ├── services/
│   │   │   ├── accounting.py
│   │   │   ├── ai_triggers.py
│   │   │   ├── financial_ratios.py
│   │   │   ├── financial_statements.py
│   │   │   ├── inventory.py
│   │   │   ├── loan_schedule.py
│   │   │   ├── monthly_history.py
│   │   │   ├── party_ledger.py
│   │   │   ├── risk_analysis.py
│   │   │   ├── spreadsheet_import.py
│   │   │   └── validation.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── dependencies.py
│   │   ├── main.py
│   │   └── security.py
│   ├── tests/
│   │   ├── test_accounting.py
│   │   ├── test_auth.py
│   │   ├── test_live_api.py
│   │   ├── test_risk_analysis.py
│   │   └── test_spreadsheet_import.py
│   ├── .env
│   ├── .env.example
│   ├── README.md
│   ├── requirements.txt
│   └── pytest.ini
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── lib/
│   │   ├── pages/
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   └── styles.css
│   ├── package.json
│   ├── vite.config.ts
│   └── index.html
├── docs/
│   ├── api-contract.md
│   ├── platform-policy.md
│   └── repo-flow.md
└── .gitignore
```

## Where the main logic sits

```text
Frontend UI
  └── frontend/src/pages/*.tsx

API layer
  └── backend/app/api/*.py

Core app logic
  └── backend/app/services/*.py

Schema + database models
  └── backend/app/models/*.py
  └── backend/app/schemas/*.py

Risk flow (rule-based)
  └── backend/app/services/risk_analysis.py
  └── backend/app/services/financial_ratios.py
  └── backend/app/services/ai_triggers.py
```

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
