import { useEffect, useState } from "react";
import { FileText, Lock, ReceiptText, X } from "lucide-react";

import { api, type ComparativeStatementValues, type MonthEndClose, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import { useTermText } from "../lib/wording";

interface ClosedMonthViewProps {
  businessId: UUID;
  close: MonthEndClose;
  accountLabel: (account: string) => string;
  onClose: () => void;
  onOpenStatements?: () => void;
  onOpenEntries?: () => void;
}

function amount(value: string | number | null | undefined) {
  return Number(value ?? 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function monthName(period: string) {
  const date = new Date(`${period.slice(0, 7)}-01T00:00:00`);
  return Number.isNaN(date.getTime()) ? period : date.toLocaleDateString(undefined, { month: "long", year: "numeric" });
}

function monthPeriods(period: string) {
  const [year, month] = period.slice(0, 7).split("-").map(Number);
  const iso = (date: Date) => date.toISOString().slice(0, 10);
  return {
    start_date: iso(new Date(Date.UTC(year, month - 1, 1))),
    end_date: iso(new Date(Date.UTC(year, month, 0))),
    prior_start_date: iso(new Date(Date.UTC(year, month - 2, 1))),
    prior_end_date: iso(new Date(Date.UTC(year, month - 1, 0))),
  };
}

/** Read-only look at a locked month: what its close posted and how the month went. */
export default function ClosedMonthView({ businessId, close, accountLabel, onClose, onOpenStatements, onOpenEntries }: ClosedMonthViewProps) {
  const termText = useTermText();
  const [income, setIncome] = useState<ComparativeStatementValues | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    api.getFinancialStatements(businessId, monthPeriods(close.period))
      .then((result) => { if (current) setIncome(result.income_statement.current); })
      .catch((cause: unknown) => { if (current) setError(describeError(cause)); });
    return () => { current = false; };
  }, [businessId, close.period]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const details = close.details ?? {};
  const lines = close.journal_lines ?? [];
  const wearTotal = lines
    .filter((line) => line.account_name === "depreciation_expense")
    .reduce((sum, line) => sum + Number(line.debit) - Number(line.credit), 0);
  const wearItems = details.depreciation ?? [];
  const groups = [
    {
      title: termText("Depreciation"),
      rows: wearItems.length
        ? wearItems.map((item) => ({ label: `${item.asset_name}${item.months > 1 ? ` · ${item.months} months` : ""}`, value: item.amount }))
        : wearTotal ? [{ label: "All equipment", value: wearTotal }] : [],
    },
    {
      title: termText("Accrued expenses"),
      note: "Reversed on the 1st of the next month",
      rows: (details.request?.accruals ?? []).map((item) => ({ label: `${accountLabel(item.account)} · ${item.description}`, value: item.amount })),
    },
    {
      title: termText("Prepaid releases"),
      rows: (details.request?.prepaid_releases ?? []).map((item) => ({ label: `${accountLabel(item.account)} · ${item.description}`, value: item.amount })),
    },
    {
      title: "Loans due within 12 months",
      rows: (details.loan_reclassifications ?? []).map((item) => ({ label: item.lender, value: item.current_portion_change ?? 0 })),
    },
  ].filter((group) => group.rows.length);

  const revenue = Number(income?.revenue ?? 0) + Number(income?.other_income ?? 0);
  const profit = Number(income?.net_income ?? 0);
  const closedAt = close.closed_at ? new Date(close.closed_at).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" }) : null;

  return (
    <div className="doc-viewer-backdrop" role="presentation" onClick={onClose}>
      <div className="closed-month" role="dialog" aria-modal="true" aria-labelledby="closed-month-title" onClick={(event) => event.stopPropagation()}>
        <div className="closed-month-head">
          <span className="closed-month-lock" aria-hidden="true"><Lock size={18} /></span>
          <div>
            <h2 id="closed-month-title">{monthName(close.period)}</h2>
            <span>Locked{closedAt ? ` · closed on ${closedAt}` : ""}</span>
          </div>
          <button className="icon-button bordered-icon" type="button" aria-label="Close" autoFocus onClick={onClose}><X size={17} /></button>
        </div>

        <div className="closed-month-body">
          <section>
            <h3>The month at a glance</h3>
            {error ? <p className="closed-month-muted">{error}</p> : (
              <div className="closed-month-stats">
                <div><span>Money in</span><strong>{income ? amount(revenue) : "…"}</strong></div>
                <div><span>Costs</span><strong>{income ? amount(revenue - profit) : "…"}</strong></div>
                <div className={profit < 0 ? "closed-month-loss" : "closed-month-profit"}><span>{profit < 0 ? "Loss" : "Profit"}</span><strong>{income ? amount(Math.abs(profit)) : "…"}</strong></div>
              </div>
            )}
          </section>

          <section>
            <h3>Posted when the month was closed</h3>
            {groups.length ? groups.map((group) => (
              <div className="me-review-group" key={group.title}>
                <div className="me-review-group-head">
                  <strong>{group.title}</strong>
                  {group.note ? <span>{group.note}</span> : null}
                </div>
                {group.rows.map((row, index) => (
                  <div className="me-review-line" key={`${group.title}-${index}`}>
                    <span>{row.label}</span>
                    <strong>{amount(row.value)}</strong>
                  </div>
                ))}
              </div>
            )) : <p className="closed-month-muted">No adjustments were needed. Closing just locked the month.</p>}
          </section>

          <p className="closed-month-note">This month is locked, so its entries can't be changed. To fix a mistake, record a correcting entry in the current month.</p>
        </div>

        {onOpenStatements || onOpenEntries ? (
          <div className="closed-month-actions">
            {onOpenEntries ? <button className="button button-secondary" type="button" onClick={onOpenEntries}><ReceiptText size={16} /> View entries</button> : null}
            {onOpenStatements ? <button className="button button-primary" type="button" onClick={onOpenStatements}><FileText size={16} /> View statements</button> : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}
