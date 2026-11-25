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

Business and financial endpoints require `Authorization: Bearer <access_token>`. The API checks account membership for each business. Balances, transactions, and transaction imports remain unavailable until an opening position has been saved.

Business endpoints:
- `POST /business/` — create an additional business for the signed-in account
- `GET /business/{business_id}` — fetch an accessible business profile
- `POST /business/{business_id}/opening-position` — set the opening financial position
- `GET /business/{business_id}/opening-position` — fetch the opening financial position
- `POST /business/{business_id}/transactions` — validate, process, and store a transaction
- `GET /business/{business_id}/transactions` — list transaction history
- `POST /business/{business_id}/transactions/{transaction_id}/settle` — settle a credit balance linked to its source transaction
- `POST /business/{business_id}/transactions/{transaction_id}/reverse` — post an immutable linked reversal
- `GET /business/{business_id}/balances` — fetch account balances and equation status
- `POST /business/{business_id}/month-end/preview` and `/close` — preview and confirm the period close
- `GET /business/{business_id}/month-end` — list confirmed close periods
- `POST /business/{business_id}/imports/opening-position/preview` and `/confirm` — map and import opening-balance sheets
- `POST /business/{business_id}/imports/transactions/preview` and `/confirm` — validate and import transaction sheets

Transactions use rule-based accounting. Opening receivables and payables must be allocated to named customers and suppliers so payments can be checked against party-specific balances. Opening asset/liability values are validated against equity; omitted equity is calculated automatically.

Bookkeeping also accepts the finance team's transaction categories and posts balanced journal lines to the corresponding chart-of-accounts codes. A product-sale cost omitted by the user is estimated from the business's historical COGS-to-sales ratio; if there is not enough history, the sale is rejected so profit is not silently overstated. Equipment and loan classification details are captured on new entries. Posted transactions are retained: use the linked reverse action instead of deleting or editing them. Older transaction categories and records remain supported.

Customer deposits are tracked by customer and can be applied to an outstanding receivable without a cash movement. Sales returns link to the original sale; refunds reduce cash, while credit notes reduce receivables. Credit invoices and supplier balances can be settled from the linked transaction action.

Month-end is an explicit preview/confirm workflow. The preview includes straight-line depreciation from an equipment purchase month, accrued expenses (reversed automatically on the 1st of the next month), prepaid releases, and automatic reclassification of the part of each long-term loan due within 12 months. Confirmed periods are immutable; new transactions cannot be backdated into a closed month. Later reversals replay the confirmed journal adjustments so close balances remain intact.

Spreadsheet imports accept `.csv` and `.xlsx` files. Preview suggests mappings for common column names; clients can send a custom field-to-header mapping and a date format before confirming an import.

Run unit tests from this directory with `venv\\Scripts\\python.exe -m pytest` on Windows, or `pytest` on other platforms. Live API tests use the configured database and are excluded from the default test run.

## Supabase and offline fallback

All bookkeeping and account data is stored in Supabase (`DATABASE_URL`). The local `app.db` is a mirror that is refreshed from Supabase after changes. If Supabase is unreachable the app keeps working on the mirror and queues every change; when Supabase is back the queued changes are replayed through the same API validation, then the mirror is rebuilt. A change Supabase rejects stops the queue and is shown in the app to retry or discard. Creating an account or a business needs the connection. `python import_local_to_supabase.py` was the one-time copy of the older local-only records.

## Financial Health

Financial Health is fully rule-based: a checklist, not a prediction. Every check belongs to one of five areas (`app/services/health_areas.py`), and each area answers one everyday question.

| Area | Question | Checks (yellow / red) |
|---|---|---|
| Profit | Is money left over? | Gross margin ≤ 28% / ≤ 23%; net margin ≤ 3% / ≤ 0%; running costs ≥ 30% / ≥ 35% of sales; a finished month with costs but no sales (red) |
| Paying bills | Can the shop pay its bills? | Current ratio ≤ 1.20 / ≤ 1.00; cash covers < 1 / < 0.5 months of usual costs; operating cash flow negative 2 / 3+ months in a row |
| Money tied up | Is money moving, not stuck? | Customer owing 30+ / 60+ days; supplier bill unpaid 45+ / 60+ days; inventory days ≥ 60 / ≥ 70 |
| Borrowing | Are loans at a safe level? | Debt-to-equity ≥ 2.0 / ≥ 3.0; DSCR ≤ 1.25 / ≤ 1.00; debts larger than total assets (red) |
| Sales trend | Are sales holding up? | Last 3 months vs the 3 before: −5% / −15% |

Ratios use the latest finished month (debt ratios and DSCR quarterly). For the first six finished months they are compared with the FINEXT guide levels above; from month seven with the business's own average of the previous three periods (10% worse is yellow, 20% worse is red, but a ratio that is still green by the guide is at most yellow). The guide levels are FINEXT's own, not validated Cambodian benchmarks.

**Score.** Only the worst check in each area counts: yellow 20, red 30 (capped at 100), so one problem never counts twice. Under 20 is Healthy, 20 or more is Needs Attention, and At Risk needs 60 or more and at least one red. A sudden jump in sales is shown as a "Record check" to review data entry and is never scored.

**Borrowing tab.** "Owe too much?" uses the three Borrowing checks. Borrowing capacity also keeps loans under 40% (comfortable) / 50% (maximum) of total assets. The financing-readiness score starts at 100 and subtracts 12 for each red ratio, 6 for each yellow ratio and 25 when operating cash flow has been negative two or more months in a row. The loan scenario compares a proposed payment with recent operating cash flow; it does not include pricing terms, fees, or lender criteria, and none of this is a lending decision.
