import { useEffect, useState } from "react";
import { CheckCircle2, RefreshCw } from "lucide-react";

import { api, clearGetCache, type AccountBalances, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import { Term, useTermText } from "../lib/wording";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";
import LoadingState from "../components/LoadingState";

interface BalancesPageProps {
  businessId: UUID;
}

// sign -1: the account reduces its group (equipment wear, returns, owner withdrawals, expenses).
interface AccountRow {
  key: string;
  label: string;
  sign?: 1 | -1;
}

const ASSETS: AccountRow[] = [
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

const LIABILITIES: AccountRow[] = [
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

const OWNER: AccountRow[] = [
  { key: "owner_capital", label: "Owner capital" },
  { key: "retained_earnings", label: "Retained earnings" },
  { key: "owner_withdrawal", label: "Owner drawings", sign: -1 },
];

const INCOME: AccountRow[] = [
  { key: "revenue", label: "Sales revenue" },
  { key: "sales_returns", label: "Sales returns", sign: -1 },
  { key: "other_income", label: "Other income" },
];

const EXPENSES: AccountRow[] = [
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

function amount(value: string | number | undefined) {
  return Number(value ?? 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function signedAmount(value: number) {
  return value < 0 ? `−${amount(Math.abs(value))}` : amount(value);
}

export default function BalancesPage({ businessId }: BalancesPageProps) {
  const [data, setData] = useState<AccountBalances | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const termText = useTermText();

  useEffect(() => {
    let current = true;
    setLoading(true);
    api.getBalances(businessId)
      .then((result) => { if (current) setData(result); })
      .catch((cause: unknown) => { if (current) setError(describeError(cause)); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [businessId, refreshKey]);

  const value = (key: string) => Number(data?.balances[key] ?? 0);
  const signed = (row: AccountRow) => value(row.key) * (row.sign ?? 1);
  const total = (rows: AccountRow[]) => rows.reduce((sum, row) => sum + signed(row), 0);

  const profit = total(INCOME) + total(EXPENSES);
  const profitLabel = profit < 0 ? "Loss so far" : "Profit so far";
  const ownerShare = total(OWNER) + profit;

  const groups = [
    { title: "Assets", rows: ASSETS, totalLabel: "Total", totalValue: total(ASSETS) },
    { title: "Liabilities", rows: LIABILITIES, totalLabel: "Total", totalValue: total(LIABILITIES) },
    // Profit belongs to the owner, so it is part of the owner's share until it is taken out.
    { title: "Equity", rows: OWNER, profitLine: true, totalLabel: "Total", totalValue: ownerShare },
    { title: "Income & expenses", rows: [...INCOME, ...EXPENSES], totalLabel: profitLabel, totalValue: profit },
  ];

  return (
    <div className="page-stack">
      <PageHeading eyebrow="WORKSPACE / FINANCIAL POSITION" title="Overview" description="Every account with a balance, from your starting balances and all entries since." action={<button className="button button-secondary" type="button" onClick={() => { clearGetCache(); setRefreshKey((key) => key + 1); }}><RefreshCw size={16} /> Refresh balances</button>} />
      {error ? <Notice kind="error">{error}</Notice> : null}
      {loading ? <LoadingState label="Loading balances" shape="cards" /> : data ? (
        <>
          {data.equation_balanced ? (
            <p className="balance-equation">
              <CheckCircle2 size={16} />
              <span>{termText("Assets")} = {termText("Liabilities")} + {termText("Equity")}</span>
              <strong>{signedAmount(total(ASSETS))} = {signedAmount(total(LIABILITIES))} + {signedAmount(ownerShare)}</strong>
            </p>
          ) : null}
          <div className="balance-groups">
            {groups.map((group) => {
              const visible = group.rows.filter((row) => value(row.key) !== 0);
              const showProfit = group.profitLine && profit !== 0;
              return (
                <section className="surface balance-group" key={group.title}>
                  <div className="balance-group-heading">
                    <h2><Term>{group.title}</Term></h2>
                    <span>{visible.length} {visible.length === 1 ? "account" : "accounts"}</span>
                  </div>
                  {visible.map((row) => (
                    <div className="account-line" key={row.key}>
                      <span><Term>{row.label}</Term></span>
                      <strong>{signedAmount(signed(row))}</strong>
                    </div>
                  ))}
                  {showProfit ? (
                    <div className="account-line account-line-derived">
                      <span>{profitLabel} <small>from Income &amp; expenses</small></span>
                      <strong>{signedAmount(profit)}</strong>
                    </div>
                  ) : null}
                  {!visible.length && !showProfit ? <p className="balance-group-empty">Nothing recorded yet.</p> : null}
                  <div className="account-line account-total">
                    <span>{group.totalLabel}</span>
                    <strong className={group.totalValue < 0 ? "risk-value-negative" : undefined}>{signedAmount(group.totalValue)}</strong>
                  </div>
                </section>
              );
            })}
          </div>
          <p className="balance-footnote">
            Income and expenses are totals since you started using FINEXT. Amounts with a minus sign reduce their group.
          </p>
        </>
      ) : null}
    </div>
  );
}
