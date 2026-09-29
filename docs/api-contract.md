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

## GET /business/{business_id}/opening-position
Fetch the opening financial position for a business.

## POST /business/{business_id}/transactions
Record and process a transaction. Supports sale, customer_payment, operating_expense, inventory_purchase, inventory_sold, supplier_payment, fixed_asset_purchase, loan_received, loan_repayment, loan_interest_payment, owner_contribution, owner_withdrawal, and transfer. Dates cannot be in the future; amounts and applicable account/party balances are validated before processing.

Inventory purchase and sale require item_name and quantity. For inventory_sold, omit amount; COGS is calculated from weighted-average cost. For credit transactions, provide amount_paid (zero for fully on credit) and party_name.

## GET /business/{business_id}/transactions
List transactions, optionally filtered by transaction_type. Supports skip and limit query parameters.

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

Opening sheets may repeat summary balance columns on each row while listing one customer, supplier, or inventory item per row. Map `customer_name` with `receivable_amount`, `supplier_name` with `payable_amount`, and/or `item_name` with `item_quantity` and `item_unit_cost`. If `inventory` is omitted, it is calculated from the named inventory items.

### Historical transactions

- `POST /business/{business_id}/imports/transactions/preview` — multipart fields: `file`, optional `column_mapping`, optional `date_format`. With a mapping, rows are validated and simulated in sheet order against evolving account and inventory balances; the preview rolls back its changes.
- `POST /business/{business_id}/imports/transactions/confirm` — multipart fields: `file`, required `column_mapping`, optional `date_format`. Posts all rows only when every row passes validation. If any row fails, the whole batch is rolled back and row-specific errors are returned.

Transaction imports use the same transaction types, payment constraints, weighted-average inventory costing, party-level balance checks, and accounting-equation checks as individual transaction requests. For `inventory_sold`, map item and quantity and leave amount unmapped/blank so the system calculates COGS.

### Inventory reconciliation

- `POST /business/{business_id}/inventory-reconciliation` — JSON fields: `item_name`, `actual_quantity`, and `reason`. Compares a physical count with the stock register, records the difference as an auditable inventory adjustment, and updates the accounting balances.

---
Full interactive docs available at /docs once the backend is running (Swagger UI, auto-generated by FastAPI).
