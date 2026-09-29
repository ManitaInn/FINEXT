# Backend — Financial Record & Risk Assessment Platform

## Setup

1. Create a virtual environment and install dependencies:
   ```
   python -m venv venv
   source venv/bin/activate   # on Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` and fill in your Supabase database URL:
   ```
   cp .env.example .env
   ```

3. Run the server:
   ```
   uvicorn app.main:app --reload
   ```

4. Open the interactive API docs at `http://localhost:8000/docs`.

## Implemented backend foundation

Account endpoints:
- `POST /auth/signup` — create an account and its business profile
- `POST /auth/login` — sign in and start a server-managed session
- `GET /auth/me` — restore the current account and setup status
- `POST /auth/logout` — revoke the current session

Business and financial endpoints require `Authorization: Bearer <access_token>`. The API checks account membership for each business. Balances, inventory, transactions, and transaction imports remain unavailable until an opening position has been saved.

Business endpoints:
- `POST /business/` — create an additional business for the signed-in account
- `GET /business/{business_id}` — fetch an accessible business profile
- `POST /business/{business_id}/opening-position` — set the opening financial position
- `GET /business/{business_id}/opening-position` — fetch the opening financial position
- `POST /business/{business_id}/transactions` — validate, process, and store a transaction
- `GET /business/{business_id}/transactions` — list transaction history
- `GET /business/{business_id}/balances` — fetch account balances and equation status
- `GET /business/{business_id}/inventory-items` — list named inventory items
- `POST /business/{business_id}/inventory-items` — assign opening inventory value to items
- `POST /business/{business_id}/imports/opening-position/preview` and `/confirm` — map and import opening-balance sheets
- `POST /business/{business_id}/imports/transactions/preview` and `/confirm` — validate and import transaction sheets

Transactions use rule-based accounting and weighted-average inventory costing. Opening receivables and payables must be allocated to named customers and suppliers so payments can be checked against party-specific balances. Opening asset/liability values are validated against equity; omitted equity is calculated automatically.

Spreadsheet imports accept `.csv` and `.xlsx` files. Preview suggests mappings for common column names; clients can send a custom field-to-header mapping and a date format before confirming an import.

Run unit tests from this directory with `venv\\Scripts\\python.exe -m pytest` on Windows, or `pytest` on other platforms. Live API tests use the configured database and are excluded from the default test run.
