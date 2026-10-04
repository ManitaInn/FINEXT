import { useEffect, useMemo, useState } from "react";
import { FileText, Printer, RefreshCw } from "lucide-react";

import { api, type FinancialStatements, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import LoadingState from "../components/LoadingState";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";

interface StatementsPageProps {
  businessId: UUID;
}

type StatementKey = "income" | "balance" | "cash";
type ReportScope = StatementKey | "all";

function money(value: string | number | undefined): string {
  const numeric = Number(value ?? 0);
  return numeric.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function isZeroNumber(value: string | number | undefined): boolean {
  return Number(value ?? 0) === 0;
}

export default function StatementsPage({ businessId }: StatementsPageProps) {
  const [data, setData] = useState<FinancialStatements | null>(null);
  const [hasTransactions, setHasTransactions] = useState(true);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<StatementKey>("income");
  const [reportScope, setReportScope] = useState<ReportScope>("income");
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(null);

    Promise.all([
      api.getFinancialStatements(businessId),
      api.listTransactions(businessId, { limit: 1 }),
    ])
      .then(([statementData, transactions]) => {
        if (!current) return;
        setData(statementData);
        setHasTransactions(transactions.length > 0);
      })
      .catch((cause: unknown) => {
        if (!current) return;
        setError(describeError(cause));
      })
      .finally(() => {
        if (current) setLoading(false);
      });

    return () => {
      current = false;
    };
  }, [businessId, refreshKey]);

  const emptyState = useMemo(() => !hasTransactions || (data && (
    isZeroNumber(data.income_statement.revenue) &&
    isZeroNumber(data.income_statement.cost_of_goods_sold) &&
    isZeroNumber(data.income_statement.operating_expenses) &&
    isZeroNumber(data.income_statement.net_income) &&
    isZeroNumber(data.balance_sheet.assets_total) &&
    isZeroNumber(data.balance_sheet.liabilities_total) &&
    isZeroNumber(data.balance_sheet.equity_total) &&
    isZeroNumber(data.cash_flow_statement.net_cash_change)
  )), [data, hasTransactions]);

  const renderStatement = (statementType: StatementKey) => {
    if (!data) return null;

    if (statementType === "income") {
      return (
        <div className="statement-paper">
          <div className="statement-header">
            <div>
              <span className="eyebrow">FINANCIAL REPORT</span>
              <h2>Income Statement</h2>
            </div>
            <div className="statement-meta">Period: Current ledger</div>
          </div>

          <div className="statement-section">
            <div className="statement-row"><span>Revenue</span><strong>{money(data.income_statement.revenue)}</strong></div>
            <div className="statement-row"><span>Cost of goods sold (COGS)</span><strong>{money(data.income_statement.cost_of_goods_sold)}</strong></div>
            <div className="statement-row statement-total"><span>Gross profit</span><strong>{money(data.income_statement.gross_profit)}</strong></div>
            <div className="statement-row"><span>Operating expenses</span><strong>{money(data.income_statement.operating_expenses)}</strong></div>
            <div className="statement-row"><span>Interest expense</span><strong>{money(data.income_statement.interest_expense)}</strong></div>
            <div className="statement-row statement-total"><span>Net profit / loss</span><strong>{money(data.income_statement.net_income)}</strong></div>
          </div>
        </div>
      );
    }

    if (statementType === "balance") {
      return (
        <div className="statement-paper">
          <div className="statement-header">
            <div>
              <span className="eyebrow">FINANCIAL REPORT</span>
              <h2>Balance Sheet</h2>
            </div>
            <div className="statement-meta">As of: Current balances</div>
          </div>

          <div className="statement-grid">
            <div className="statement-section">
              <h3>Assets</h3>
              <div className="statement-row statement-total"><span>Total assets</span><strong>{money(data.balance_sheet.assets_total)}</strong></div>
            </div>
            <div className="statement-section">
              <h3>Liabilities</h3>
              <div className="statement-row statement-total"><span>Total liabilities</span><strong>{money(data.balance_sheet.liabilities_total)}</strong></div>
            </div>
            <div className="statement-section stat-wide">
              <h3>Equity</h3>
              <div className="statement-row"><span>Owner's equity</span><strong>{money(data.balance_sheet.equity_total)}</strong></div>
              <div className="statement-row statement-total"><span>Total equity</span><strong>{money(data.balance_sheet.equity_total)}</strong></div>
            </div>
          </div>

          <div className="statement-footnote">
            Accounting equation check: {data.balance_sheet.balance_check ? "Balanced" : "Needs review"}
          </div>
        </div>
      );
    }

    return (
      <div className="statement-paper">
        <div className="statement-header">
          <div>
            <span className="eyebrow">FINANCIAL REPORT</span>
            <h2>Cash Flow Statement</h2>
          </div>
          <div className="statement-meta">Cash movement summary</div>
        </div>

        <div className="statement-section">
          <h3>Cash from operating activities</h3>
          <div className="statement-row"><span>Inflows</span><strong>{money(data.cash_flow_statement.operating_activities.inflows)}</strong></div>
          <div className="statement-row"><span>Outflows</span><strong>{money(data.cash_flow_statement.operating_activities.outflows)}</strong></div>
          <div className="statement-row statement-total"><span>Net cash from operating activities</span><strong>{money(data.cash_flow_statement.operating_activities.net)}</strong></div>
        </div>

        <div className="statement-section">
          <h3>Cash from investing activities</h3>
          <div className="statement-row"><span>Inflows</span><strong>{money(data.cash_flow_statement.investing_activities.inflows)}</strong></div>
          <div className="statement-row"><span>Outflows</span><strong>{money(data.cash_flow_statement.investing_activities.outflows)}</strong></div>
          <div className="statement-row statement-total"><span>Net cash from investing activities</span><strong>{money(data.cash_flow_statement.investing_activities.net)}</strong></div>
        </div>

        <div className="statement-section">
          <h3>Cash from financing activities</h3>
          <div className="statement-row"><span>Inflows</span><strong>{money(data.cash_flow_statement.financing_activities.inflows)}</strong></div>
          <div className="statement-row"><span>Outflows</span><strong>{money(data.cash_flow_statement.financing_activities.outflows)}</strong></div>
          <div className="statement-row statement-total"><span>Net cash from financing activities</span><strong>{money(data.cash_flow_statement.financing_activities.net)}</strong></div>
        </div>

        <div className="statement-section">
          <div className="statement-row statement-total"><span>Net change in cash</span><strong>{money(data.cash_flow_statement.net_cash_change)}</strong></div>
        </div>
      </div>
    );
  };

  const handleScopeChange = (value: ReportScope) => {
    setReportScope(value);
    if (value !== "all") {
      setActiveTab(value);
    }
  };

  return (
    <div className="page-stack">
      <PageHeading
        eyebrow="WORKSPACE / REPORTS"
        title="Financial statements"
        description="Paper-style accounting statements for the current business. Choose a single report or print the full set as a package."
        action={
          <div className="button-row">
            <button className="button button-secondary" type="button" onClick={() => setRefreshKey((value) => value + 1)}>
              <RefreshCw size={16} /> Refresh
            </button>
            <button className="button button-primary" type="button" onClick={() => window.print()} disabled={emptyState || loading || !data}>
              <Printer size={16} /> Print / PDF
            </button>
          </div>
        }
      />

      {error ? <Notice kind="error">{error}</Notice> : null}

      {loading ? <LoadingState label="Loading statements" /> : null}

      {!loading && !data ? null : null}

      {!loading && !emptyState && data ? (
        <>
          <div className="report-controls">
            <div className="segmented-control statement-tabs" aria-label="Statement selector">
              <button type="button" className={activeTab === "income" ? "segment-active" : ""} onClick={() => { setActiveTab("income"); setReportScope("income"); }}>Income statement</button>
              <button type="button" className={activeTab === "balance" ? "segment-active" : ""} onClick={() => { setActiveTab("balance"); setReportScope("balance"); }}>Balance sheet</button>
              <button type="button" className={activeTab === "cash" ? "segment-active" : ""} onClick={() => { setActiveTab("cash"); setReportScope("cash"); }}>Cash flow</button>
            </div>

            <label className="field select-field">
              <span>Export scope</span>
              <select value={reportScope} onChange={(event) => handleScopeChange(event.target.value as ReportScope)}>
                <option value="income">Income statement</option>
                <option value="balance">Balance sheet</option>
                <option value="cash">Cash flow statement</option>
                <option value="all">All 3 statements</option>
              </select>
            </label>
          </div>

          {reportScope === "all" ? (
            <div className="statement-stack">
              {renderStatement("income")}
              {renderStatement("balance")}
              {renderStatement("cash")}
            </div>
          ) : (
            renderStatement(activeTab)
          )}
        </>
      ) : null}

      {!loading && emptyState ? (
        <div className="surface empty-state large-empty">
          <div className="empty-icon"><FileText size={20} /></div>
          <h2>No statement available yet</h2>
          <p>Complete your opening position and add at least one transaction to generate a printable financial statement.</p>
        </div>
      ) : null}
    </div>
  );
}
