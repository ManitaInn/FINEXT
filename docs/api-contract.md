# API Contract — Backend Foundation

## Account access

### POST /auth/signup
Create an account and its initial business profile. The account email, a password of at least 12 characters, and a `business` object with the business-profile fields are required. Signup creates a server-managed session and returns `access_token`, `token_type`, `user`, `business`, and `has_opening_position`.

### POST /auth/login
Request body: `email`, `password`. Returns the same session and account context as signup.

### GET /auth/me
Returns the signed-in user, their business profile, and whether opening-position setup is complete.

### POST /auth/logout
Revokes the current server-side session. Send the session token as a bearer token.

All `/business` endpoints require `Authorization: Bearer <access_token>` and verify that the signed-in user is a member of the requested business. Workspace endpoints for balances, inventory, transactions, and transaction imports return `409` until an opening position is saved.

## POST /business/
Create an additional business for the signed-in user.
Request body: business_name, owner_name, contact, business_type, location, years_of_operation, main_products_services (optional)
Response: same fields + id (UUID)

## GET /business/{business_id}
Fetch a business profile by id.

## Business registration documents

- `GET /business/{business_id}/documents` — list metadata for the business's uploaded Certificate of Incorporation / Business Registration Certificate and Patent Tax Certificate.
- `PUT /business/{business_id}/documents/{document_type}` — multipart field `file`, where `document_type` is `certificate_of_incorporation` or `patent_tax_certificate`. Uploading the same type replaces its prior file.
- `GET /business/{business_id}/documents/{document_type}/file` — download the private document.
- `DELETE /business/{business_id}/documents/{document_type}` — remove the uploaded document.

All document routes require business membership. Upload accepts PDF, JPEG, and PNG up to 10 MB; the server validates the file signature and does not rely on the supplied MIME type or filename. Content is stored in the configured application database. Documents are user-provided supporting records only; FINEXT does not authenticate them or assert they are required by a particular lender.

## Financial statements and currency

- `PATCH /business/{business_id}/financial-settings` — accepts `{"currency":"USD"}` with an uppercase three-letter currency code and returns the updated business profile.
- `GET /business/{business_id}/financial-statements` — without period parameters, returns the legacy current-ledger summaries. For comparative statements, provide all four inclusive date parameters: `start_date`, `end_date`, `prior_start_date`, and `prior_end_date` (`YYYY-MM-DD`).

Comparative periods must be contiguous, with the prior period ending the day before the current period starts, and must contain the same number of days. The response includes the current and prior Income Statements and Balance Sheets, plus an indirect Cash Flow Statement for the current period. Values are calculated from posted journal entries; expense, drawing, and tax values are presented as positive amounts. The Balance Sheet `balance_check` and Cash Flow Statement `cash_check` are zero when reconciled.

## POST /business/{business_id}/opening-position
Set the opening financial position (once per business).
Request body: entry_method ("start_fresh" | "historical" | "import"), as_of_date, cash, bank_balance, mobile_wallet_balance, inventory, accounts_receivable, fixed_assets, outstanding_loans, accounts_payable, owners_equity.

All opening balances must be non-negative and satisfy Assets = Liabilities + owners_equity. If owners_equity is omitted, it is calculated as assets minus liabilities. When accounts_receivable or accounts_payable is nonzero, provide matching party allocations:

```json
{
	"customer_receivables": [{"party_name": "Customer A", "amount": "100.00"}],
	"supplier_payables": [{"party_name": "Supplier A", "amount": "50.00"}]
}
```

When provided, customer allocations must sum to accounts_receivable and supplier allocations must sum to accounts_payable. These named balances are used to validate later customer and supplier payments; aggregate balances may be entered without named parties.

When tracking named opening inventory, provide `opening_inventory_items` with `item_name`, `quantity`, and `unit_cost`. Their total must equal `inventory`; the items are saved with the opening position and are not entered again later.

Response: opening-position fields + id, business_id, customer_receivables, supplier_payables

## Risk analysis and loan-readiness scenarios

- `GET /business/{business_id}/risk-analysis` returns rule-based current signals, a stage-aware `ratio_framework`, multi-month trend signals, early-warning trigger signals (each with a `trigger` number and `suggested_action`), a severity-weighted heuristic current-risk score, and loan-readiness indicators. Everything is rule-based; there is no predictive model. Ratios are calculated from posted journal lines; credit sales and recorded debt repayments use transaction records.
- `GET /business/{business_id}/loan-readiness` returns the rule-based readiness profile and average operating cash flow over up to the latest six completed months when at least three months are available.
- `POST /business/{business_id}/loan-readiness/scenario` accepts `proposed_amount` and `proposed_monthly_payment`. It compares the proposed payment with recent average operating cash flow and returns remaining cash flow and a coverage ratio. It is an educational scenario only: existing scheduled debt payments, pricing terms, fees, and lender criteria are not fully represented.

The ratio framework monitors current ratio monthly; gross margin, net margin, EBITDA margin, expense ratio, inventory days, receivable days, and revenue growth monthly after comparable complete periods exist; and debt ratios, interest coverage, and DSCR quarterly. During the first six complete months it compares available ratios with the supplied FINEXT guide thresholds. From month seven it prioritizes the business's own recent history when enough comparable periods exist, retaining the guide values as secondary references. The guide thresholds are not verified Cambodia-specific or lender-approved industry benchmarks. Interest coverage uses quarterly EBIT divided by recorded interest expense; DSCR uses quarterly EBITDA divided by recorded principal and interest repayments, not a lender's future scheduled repayment obligations.

## GET /business/{business_id}/opening-position
Fetch the opening financial position for a business.

## POST /business/{business_id}/transactions
Record and process a transaction. Finance-team types include `product_sale`, `customer_deposit`, `deposit_application`, `sales_return`, `loan_received`, `owner_capital`, `other_income`, `rent`, `wages`, `utilities`, `transport`, `marketing`, `repairs`, `fees_licences`, `other_cost`, `stock_materials`, `equipment_purchase`, `loan_repayment`, `income_tax`, `owner_drawings`, and `transfer`. Existing transaction types remain accepted for compatibility. Dates cannot be in the future or in a closed period; amounts and applicable account/party balances are validated before processing.

For `product_sale`, provide an optional `cost`; when omitted, the API estimates it using the business's historical COGS-to-sales ratio and rejects the sale if no usable history exists. For `loan_received`, provide `lender`, `lender_type` (`bank_mfi` or `family_informal`), and `term_months`; these classify the loan as short-term bank/MFI, other short-term, or long-term. For `equipment_purchase`, provide `asset_name` and `useful_life_years`. `other_income` and `other_cost` require a description. Pay-later transactions use `amount_paid` (zero for fully on credit) and require `party_name`.

`inventory_purchase`, `stock_materials`, and `inventory_sold` require `item_name` and `quantity`. For `inventory_sold`, omit `amount`; COGS is calculated from weighted-average cost.

`deposit_application` requires the customer name and applies held deposits against that customer's receivable without moving cash. `sales_return` requires `return_of_transaction_id` and the original customer's name. Select a payment method for a cash/bank/wallet refund, or omit it to issue a credit note against the customer's receivable. Optional returned-stock details (`item_name`, `quantity`, and `cost`) must be supplied together and must match the original product sale.

## GET /business/{business_id}/transactions
List transactions, optionally filtered by transaction_type and inclusive start_date/end_date bounds (`YYYY-MM-DD`). Supports skip and limit query parameters.

## POST /business/{business_id}/transactions/{transaction_id}/reverse
Post a linked reversal without editing or deleting the original entry. The reversal is rejected if it has already been reversed or if removing it would leave negative asset/liability balances or an invalid stock history.

## POST /business/{business_id}/transactions/{transaction_id}/settle
Mark as paid: post a payment against an eligible credit sale, expense, stock purchase, or equipment purchase. The optional JSON body `{"amount", "payment_method", "transaction_date"}` records a part payment; without `amount` the whole open balance is settled. The open balance is the unpaid amount less earlier linked payments and credit returns, and a payment above it is rejected (the same guard applies to a `customer_payment`/`supplier_payment` posted with `linked_transaction_id`). The generated payment stores a link to the source transaction; an already settled or reversed source is rejected.

`supplier_return` sends stock back to a supplier: Dr cash/bank (or Dr 2000 accounts payable when `payment_method` is omitted), Cr 1200 inventory. It requires `return_of_transaction_id` (an active `stock_materials`/`inventory_purchase`), the same supplier and item, and `quantity`; returns cannot exceed the original amount or quantity, and a credit cannot exceed the purchase's unpaid amount.

`loan_received` always requires `lender`, `lender_type` and `term_months`, and `loan_repayment` always requires `loan_id`. Principal repaid on a long-term loan comes first from its current portion in 2400, then from 2600.

## GET /business/{business_id}/journal-entries
List posted double-entry journal rows, including opening balances, transaction postings, and linked reversals. Supports skip and limit query parameters.

The ledger uses the finance team's chart of accounts. Account balances and journal lines retain the detailed expense, loan, equity, revenue, and contra-asset categories while existing aggregate balance fields remain compatible.

`DELETE /business/{business_id}/transactions/{transaction_id}` is no longer supported; posted transactions are retained and must be reversed.

## Month-end close
- `POST /business/{business_id}/month-end/preview` — validate and preview a period's depreciation, accrued expenses, prepaid releases, physical stock counts, and the system-generated long-term loan reclassification. Preview makes no postings.
- `POST /business/{business_id}/month-end/close` — confirm the same request and post one balanced month-end journal entry; each period can be closed only once and periods must be closed in chronological order.
- `GET /business/{business_id}/month-end` — list close periods and their saved adjustment details.

The request period is the first day of a month. Depreciation is straight-line over the useful life and includes the purchase month; skipped months are caught up in the next close. Stock differences are valued at weighted-average cost. Loan reclassification is generated at every close: for each long-term loan with a recorded term, the principal due in the next 12 months (straight-line instalments starting the month after the loan) moves from 2600 to 2400, and the amount is trued up at each later close. Opening long-term loans take their term from the opening position's `long_term_loans_term_months` (months left to repay from the opening date, required whenever `long_term_loans` is entered). Any loan still without a term is listed under `loan_reclassifications_skipped`; `PATCH /business/{business_id}/loans/{loan_id}` with `{"term_months": n}` records one (counted from the loan's start date, and only for a loan that has no term yet). Transactions cannot be backdated into a closed period.

## GET /business/{business_id}/balances
Fetch current account balances and whether the accounting equation is balanced.

## GET /business/{business_id}/inventory-items
List named stock items with quantity and weighted-average cost.

## POST /business/{business_id}/inventory-items
Assign existing opening inventory value to a named item. Use inventory_purchase transactions for new purchases during trading.

## Spreadsheet imports

Uploads accept `.csv` and `.xlsx` files up to 10 MB, with a maximum of 5,000 data rows. The first row must contain unique column headers. Header names are matched against common aliases; the client should show the suggested mapping and let the user adjust it. The selected mapping is sent as a JSON object from canonical field names to exact uploaded column names. Dates in CSV files default to `YYYY-MM-DD`; send a `date_format` form value such as `%d/%m/%Y` when needed. Excel date cells are read as dates.

Preview does not save data. The user confirms the mapping and re-uploads the same file to the confirmation endpoint.

### Opening position

- `POST /business/{business_id}/imports/opening-position/preview` — multipart fields: `file`, optional `column_mapping`, optional `date_format`. Returns headers, suggested mapping, sample rows, and (when a mapping was supplied) the normalized opening position or validation errors.
- `POST /business/{business_id}/imports/opening-position/confirm` — multipart fields: `file`, required `column_mapping`, optional `date_format`. Creates the opening position once, after validating the accounting equation and customer/supplier balance allocations.

Opening sheets may repeat summary balance columns on each row while listing one customer, supplier, deposit, or inventory item per row. Map `customer_name` with `receivable_amount`, `deposit_customer_name` with `deposit_amount`, `supplier_name` with `payable_amount`, and/or `item_name` with `item_quantity` and `item_unit_cost`. If `inventory` is omitted, it is calculated from the named inventory items.

### Historical transactions

- `POST /business/{business_id}/imports/transactions/preview` — multipart fields: `file`, optional `column_mapping`, optional `date_format`. With a mapping, rows are validated and simulated in sheet order against evolving account and inventory balances; the preview rolls back its changes.
- `POST /business/{business_id}/imports/transactions/confirm` — multipart fields: `file`, required `column_mapping`, optional `date_format`. Posts all rows only when every row passes validation. If any row fails, the whole batch is rolled back and row-specific errors are returned.

Transaction imports use the same transaction types, payment constraints, weighted-average inventory costing, party-level balance checks, and accounting-equation checks as individual transaction requests. For `inventory_sold`, map item and quantity and leave amount unmapped/blank so the system calculates COGS.

### Inventory reconciliation

- `POST /business/{business_id}/inventory-reconciliation` — JSON fields: `item_name`, `actual_quantity`, and `reason`. Compares a physical count with the stock register, records the difference as an auditable inventory adjustment, and updates the accounting balances.

---
Full interactive docs available at /docs once the backend is running (Swagger UI, auto-generated by FastAPI).
