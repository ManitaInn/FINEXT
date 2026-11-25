// Ledger accounts in display order, with their everyday names.

// sign -1: the account reduces its group (equipment wear, returns, owner withdrawals, expenses).
export interface AccountRow {
  key: string;
  label: string;
  sign?: 1 | -1;
}

export const ASSETS: AccountRow[] = [
  { key: "cash", label: "Cash" },
  { key: "bank", label: "Bank" },
  { key: "mobile_wallet", label: "Mobile wallet" },
  { key: "accounts_receivable", label: "Accounts receivable" },
  { key: "inventory", label: "Inventory" },
  { key: "prepaid_expenses", label: "Prepaid expenses" },
  { key: "fixed_assets", label: "Equipment and vehicles" },
  { key: "accumulated_depreciation", label: "Accumulated depreciation", sign: -1 },
  { key: "other_long_term_assets", label: "Other long-term assets" },
];

export const LIABILITIES: AccountRow[] = [
  { key: "accounts_payable", label: "Accounts payable" },
  { key: "customer_deposits", label: "Customer deposits" },
  { key: "accrued_expenses", label: "Accrued expenses" },
  { key: "taxes_payable", label: "Taxes payable" },
  { key: "short_term_bank_loans", label: "Short-term bank loans" },
  { key: "short_term_borrowings", label: "Other short-term borrowings" },
  { key: "long_term_loans", label: "Long-term loans" },
  { key: "loans", label: "Other loans" },
  { key: "lease_obligations", label: "Lease obligations" },
];

export const OWNER: AccountRow[] = [
  { key: "owner_capital", label: "Owner capital" },
  { key: "retained_earnings", label: "Retained earnings" },
  { key: "owner_withdrawal", label: "Owner drawings", sign: -1 },
];

export const INCOME: AccountRow[] = [
  { key: "revenue", label: "Sales revenue" },
  { key: "sales_returns", label: "Sales returns", sign: -1 },
  { key: "other_income", label: "Other income" },
];

export const EXPENSES: AccountRow[] = [
  { key: "cogs", label: "Cost of goods sold" },
  { key: "wages_expense", label: "Wages" },
  { key: "rent_expense", label: "Rent" },
  { key: "utilities_expense", label: "Utilities" },
  { key: "internet_phone_expense", label: "Internet and phone" },
  { key: "transport_expense", label: "Transport" },
  { key: "marketing_expense", label: "Marketing" },
  { key: "repairs_expense", label: "Repairs" },
  { key: "insurance_expense", label: "Insurance" },
  { key: "bank_fees_expense", label: "Bank fees" },
  { key: "licences_expense", label: "Fees and licences" },
  { key: "operating_expense", label: "Operating expenses" },
  { key: "other_expense", label: "Other costs" },
  { key: "depreciation_expense", label: "Depreciation" },
  { key: "interest_expense", label: "Interest expense" },
  { key: "income_tax_expense", label: "Income tax" },
].map((row) => ({ ...row, sign: -1 as const }));

const LABELS = new Map([...ASSETS, ...LIABILITIES, ...OWNER, ...INCOME, ...EXPENSES].map((row) => [row.key, row.label]));

/** Everyday name for a ledger account key, e.g. "rent_expense" -> "Rent". */
export function accountLabel(key: string): string {
  return LABELS.get(key) ?? key.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}
