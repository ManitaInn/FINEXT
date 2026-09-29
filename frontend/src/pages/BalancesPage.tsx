import { useEffect, useState } from "react";
import { CircleCheck, CircleX, LoaderCircle, RefreshCw, Scale } from "lucide-react";

import { api, type AccountBalances, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";

interface BalancesPageProps {
  businessId: UUID;
}

const ACCOUNT_GROUPS = [
  { title: "Assets", keys: ["cash", "bank", "mobile_wallet", "accounts_receivable", "inventory", "fixed_assets"] },
  { title: "Liabilities", keys: ["accounts_payable", "loans"] },
  { title: "Equity", keys: ["owner_capital", "owner_withdrawal"] },
  { title: "Income & expenses", keys: ["revenue", "cogs", "operating_expense", "interest_expense"] },
];

function labelAccount(account: string) {
  return account.split("_").map((word) => word.charAt(0).toUpperCase() + word.slice(1)).join(" ");
}

function amount(value: string | number | undefined) {
  return Number(value ?? 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export default function BalancesPage({ businessId }: BalancesPageProps) {
  const [data, setData] = useState<AccountBalances | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let current = true;
    setLoading(true);
    api.getBalances(businessId)
      .then((result) => { if (current) setData(result); })
      .catch((cause: unknown) => { if (current) setError(describeError(cause)); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [businessId, refreshKey]);

  return (
    <div className="page-stack">
      <PageHeading eyebrow="WORKSPACE / FINANCIAL POSITION" title="Overview" description="Current account balances from processed transactions and the opening position." action={<button className="button button-secondary" type="button" onClick={() => setRefreshKey((key) => key + 1)}><RefreshCw size={16} /> Refresh balances</button>} />
      {error ? <Notice kind="error">{error}</Notice> : null}
      {loading ? <div className="loading-state"><LoaderCircle className="spin" /> Loading balances…</div> : data ? (
        <>
          <section className={`equation-banner ${data.equation_balanced ? "equation-balanced" : "equation-warning"}`}>
            <div className="equation-symbol"><Scale size={21} /></div>
            <div><span className="eyebrow">ACCOUNTING EQUATION</span><strong>Assets = Liabilities + Equity</strong><p>{data.equation_balanced ? "Account balances are currently in balance." : "The ledger reports an imbalance. Review recent entries."}</p></div>
            <div className="equation-status">{data.equation_balanced ? <CircleCheck size={19} /> : <CircleX size={19} />}{data.equation_balanced ? "Balanced" : "Needs review"}</div>
          </section>
          <div className="balance-groups">
            {ACCOUNT_GROUPS.map((group) => (
              <section className="surface balance-group" key={group.title}>
                <div className="balance-group-heading"><h2>{group.title}</h2><span>{group.keys.length} accounts</span></div>
                {group.keys.map((key) => <div className="account-line" key={key}><span>{labelAccount(key)}</span><strong>{amount(data.balances[key])}</strong></div>)}
                <div className="account-line account-total"><span>Group total</span><strong>{amount(group.keys.reduce((sum, key) => sum + Number(data.balances[key] ?? 0), 0))}</strong></div>
              </section>
            ))}
          </div>
        </>
      ) : null}
    </div>
  );
}