import { useEffect, useMemo, useState } from "react";
import { Check, Download, FileText, RefreshCw } from "lucide-react";
import type { jsPDF } from "jspdf";

import { api, clearGetCache, type ComparativeCashFlowCategory, type ComparativeStatementValues, type DecimalValue, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import { takeJumpMonth } from "../lib/businessOptions";
import LoadingState from "../components/LoadingState";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";

interface StatementsPageProps {
  businessId: UUID;
}

type StatementKey = "income" | "balance" | "cash";
type ReportScope = StatementKey | "all";
type PeriodType = "month" | "quarter" | "year";
type StatementRow = [string, string];

function dateString(date: Date): string {
  return date.toISOString().slice(0, 10);
}

function todayDateString(): string {
  const now = new Date();
  return dateString(new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())));
}

function asUtcDate(value: string): Date {
  return new Date(`${value}T00:00:00Z`);
}

function subtractDays(date: Date, days: number): Date {
  const result = new Date(date);
  result.setUTCDate(result.getUTCDate() - days);
  return result;
}

function formatStatementDate(value: string): string {
  return asUtcDate(value).toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).toUpperCase();
}

function statementTitle(statementType: StatementKey): string {
  if (statementType === "income") return "Statement of Comprehensive Income";
  if (statementType === "balance") return "Statement of Financial Position";
  return "Statement of Cash Flows";
}

function statementPeriodHeading(statementType: StatementKey, type: PeriodType, endDate: string): string {
  if (statementType === "balance") return `AS AT ${formatStatementDate(endDate)}`;
  const period = type === "year" ? "THE YEAR" : type === "quarter" ? "THE THREE MONTHS" : "THE MONTH";
  return `FOR ${period} ENDED ${formatStatementDate(endDate)}`;
}

/** "October 2026" for one month, "Jul – Sep 2026" or "Jan – Dec 2026" for longer periods. */
function periodRange(start: string, end: string): string {
  const from = asUtcDate(start);
  const to = asUtcDate(end);
  const month = (date: Date, style: "short" | "long") => date.toLocaleDateString(undefined, { month: style, timeZone: "UTC" });
  if (from.getUTCFullYear() === to.getUTCFullYear() && from.getUTCMonth() === to.getUTCMonth()) {
    return `${month(from, "long")} ${from.getUTCFullYear()}`;
  }
  return from.getUTCFullYear() === to.getUTCFullYear()
    ? `${month(from, "short")} – ${month(to, "short")} ${to.getUTCFullYear()}`
    : `${month(from, "short")} ${from.getUTCFullYear()} – ${month(to, "short")} ${to.getUTCFullYear()}`;
}

function statementPeriods(periodType: PeriodType, selectedDate: string) {
  if (!selectedDate) return null;
  const selected = asUtcDate(selectedDate);
  const year = selected.getUTCFullYear();
  const month = selected.getUTCMonth();
  // The prior period is the previous whole calendar month, quarter or year, as on the statement template.
  const firstMonth = periodType === "month" ? month : periodType === "quarter" ? Math.floor(month / 3) * 3 : 0;
  const months = periodType === "month" ? 1 : periodType === "quarter" ? 3 : 12;
  const start = new Date(Date.UTC(year, firstMonth, 1));
  const end = new Date(Date.UTC(year, firstMonth + months, 0));
  const priorStart = new Date(Date.UTC(year, firstMonth - months, 1));
  const priorEnd = subtractDays(start, 1);
  return {
    start_date: dateString(start),
    end_date: dateString(end),
    prior_start_date: dateString(priorStart),
    prior_end_date: dateString(priorEnd),
  };
}

function money(value: string | number | null | undefined, currency: string): string {
  const numeric = Number(value ?? 0);
  return `${currency} ${numeric.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

// Lines that sum the rows above them, and the bottom lines a reader is looking for.
const SUBTOTAL_KEYS = new Set([
  "revenue", "gross_profit", "operating_expenses", "operating_profit", "profit_before_tax",
  "total_current_assets", "total_non_current_assets", "total_current_liabilities", "total_non_current_liabilities",
  "net",
]);
const TOTAL_KEYS = new Set(["net_income", "assets_total", "liabilities_total", "equity_total", "liabilities_and_equity_total"]);
// Section headings shown before the row with this key.
const SECTION_BEFORE: Record<string, string> = {
  sales_revenue: "Sales",
  wages_expense: "Operating expenses",
  other_income: "Other items",
  cash_and_bank_balances: "Assets",
  accounts_payable: "Liabilities",
  owners_capital: "Equity",
};
// Shown in the summary checks instead (the footnote), not as a statement line.
const HIDDEN_KEYS = new Set(["balance_check"]);

// Statements always use the official accounting terms, whatever the plain-language setting.
function statementRow(label: string, key: string, value: DecimalValue | null | undefined, currency: string) {
  const numeric = Number(value ?? 0);
  const kind = TOTAL_KEYS.has(key) ? " statement-row-total" : SUBTOTAL_KEYS.has(key) ? " statement-row-subtotal" : "";
  const tone = numeric === 0 ? " statement-row-zero" : numeric < 0 ? " statement-row-negative" : "";
  return (
    <div className={`statement-row${kind}${tone}`} key={key}>
      <span>{label}</span>
      <strong>{money(value, currency)}</strong>
    </div>
  );
}

function rows(values: ComparativeStatementValues, definitions: StatementRow[], currency: string) {
  return definitions.filter(([, key]) => !HIDDEN_KEYS.has(key)).flatMap(([label, key]) => [
    ...(SECTION_BEFORE[key] ? [<h4 className="statement-group" key={`group-${key}`}>{SECTION_BEFORE[key]}</h4>] : []),
    statementRow(label, key, values[key], currency),
  ]);
}

const incomeRows: StatementRow[] = [
  ["Sales revenue", "sales_revenue"],
  ["Sales returns", "sales_returns"],
  ["Net revenue", "revenue"],
  ["Cost of goods sold", "cost_of_goods_sold"],
  ["Gross profit", "gross_profit"],
  ["Wages", "wages_expense"],
  ["Rent", "rent_expense"],
  ["Utilities and communications", "utilities_expense"],
  ["Marketing", "marketing_expense"],
  ["Transport", "transport_expense"],
  ["Depreciation", "depreciation_expense"],
  ["Other operating expenses", "other_operating_expenses"],
  ["Total operating expenses", "operating_expenses"],
  ["Operating profit", "operating_profit"],
  ["Other income", "other_income"],
  ["Interest expense", "interest_expense"],
  ["Profit before tax", "profit_before_tax"],
  ["Income tax expense", "income_tax_expense"],
  ["Net profit / loss", "net_income"],
];

const balanceRows: StatementRow[] = [
  ["Cash and bank balances", "cash_and_bank_balances"],
  ["Accounts receivable", "accounts_receivable"],
  ["Inventory", "inventory"],
  ["Prepaid and other current assets", "prepaid_and_other_current_assets"],
  ["Total current assets", "total_current_assets"],
  ["Property, equipment and vehicles (net)", "property_equipment_vehicles_net"],
  ["Other long-term assets", "other_long_term_assets"],
  ["Total non-current assets", "total_non_current_assets"],
  ["Total assets", "assets_total"],
  ["Accounts payable", "accounts_payable"],
  ["Customer deposits", "customer_deposits"],
  ["Accrued expenses and taxes payable", "accrued_expenses_and_taxes_payable"],
  ["Short-term loans (bank / MFI)", "short_term_loans"],
  ["Other short-term borrowings", "other_short_term_borrowings"],
  ["Total current liabilities", "total_current_liabilities"],
  ["Long-term loans", "long_term_loans"],
  ["Lease obligations", "lease_obligations"],
  ["Total non-current liabilities", "total_non_current_liabilities"],
  ["Total liabilities", "liabilities_total"],
  ["Owner's capital", "owners_capital"],
  ["Retained earnings brought forward", "retained_earnings_brought_forward"],
  ["Net profit for period", "net_profit_for_period"],
  ["Less: owner's drawings", "owners_drawings"],
  ["Total equity", "equity_total"],
  ["Total liabilities and equity", "liabilities_and_equity_total"],
  ["Balance check", "balance_check"],
];

function checkStatus(value: string | number | null | undefined): string {
  return Number(value ?? 0) === 0 ? "Balanced" : "Needs review";
}

function lastTableEndY(pdf: jsPDF): number {
  return (pdf as jsPDF & { lastAutoTable: { finalY: number } }).lastAutoTable.finalY;
}

export default function StatementsPage({ businessId }: StatementsPageProps) {
  // A month handed over from another page (e.g. a closed month) opens as a monthly statement.
  const [jumpMonth] = useState(takeJumpMonth);
  const [periodType, setPeriodType] = useState<PeriodType>(jumpMonth ? "month" : "year");
  const [selectedDate, setSelectedDate] = useState(() => (jumpMonth ? `${jumpMonth}-01` : todayDateString()));
  // The fields are a draft; the statements only change when the period is applied.
  const [draftType, setDraftType] = useState<PeriodType>(periodType);
  const [draftDate, setDraftDate] = useState(selectedDate);
  const draftPeriods = useMemo(() => statementPeriods(draftType, draftDate), [draftType, draftDate]);
  const draftPending = draftType !== periodType || draftDate !== selectedDate;
  const periods = useMemo(
    () => statementPeriods(periodType, selectedDate),
    [periodType, selectedDate],
  );
  const [data, setData] = useState<Awaited<ReturnType<typeof api.getFinancialStatements>> | null>(null);
  const [currency, setCurrency] = useState("USD");
  const [loading, setLoading] = useState(true);
  const [exportingPdf, setExportingPdf] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reportScope, setReportScope] = useState<ReportScope>("income");
  const [refreshKey, setRefreshKey] = useState(0);
  // First day the books cover (from the starting balances). Nothing exists before it.
  const [booksStart, setBooksStart] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    api.getOpeningPosition(businessId)
      .then((opening) => {
        if (!current || !opening.as_of_date) return;
        const start = new Date(`${opening.as_of_date}T00:00:00`);
        // Existing balances are "through" that date, so the books start the next day.
        if (opening.entry_method !== "start_fresh") start.setDate(start.getDate() + 1);
        setBooksStart(`${start.getFullYear()}-${String(start.getMonth() + 1).padStart(2, "0")}-${String(start.getDate()).padStart(2, "0")}`);
      })
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [businessId]);
  // Earliest date the owner can pick: the first day of the month the books start.
  const minPickDate = booksStart ? `${booksStart.slice(0, 7)}-01` : undefined;
  const draftTooEarly = Boolean(minPickDate && draftDate < minPickDate);
  // No future dates: there are no entries there yet. Today still selects the current period.
  const maxPickDate = todayDateString();
  const draftTooLate = draftDate > maxPickDate;
  const booksStartLabel = booksStart
    ? new Date(`${booksStart}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })
    : "";

  useEffect(() => {
    let current = true;
    if (!periods) return;
    setLoading(true);
    setError(null);

    api.getFinancialStatements(businessId, periods)
      .then((statementData) => {
        if (!current) return;
        setData(statementData);
        setCurrency(statementData.business.currency);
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
  }, [businessId, periods, refreshKey]);

  const downloadPdf = async () => {
    if (!data) return;
    setExportingPdf(true);
    setError(null);
    try {
      const [{ jsPDF: PDFDocument }, { default: autoTable }] = await Promise.all([
        import("jspdf"),
        import("jspdf-autotable"),
      ]);
      const pdf = new PDFDocument({ orientation: "portrait", unit: "mm", format: "a4" });
      const statementTypes: StatementKey[] = reportScope === "all" ? ["income", "balance", "cash"] : [reportScope];
      const pageWidth = pdf.internal.pageSize.getWidth();
      const margin = 14;

      statementTypes.forEach((statementType, index) => {
        if (index > 0) pdf.addPage();
        const title = statementTitle(statementType).toUpperCase();
        const headingPeriod = statementPeriodHeading(statementType, periodType, data.periods.current_end);
        const currentLabel = `${data.periods.current_start} to ${data.periods.current_end}`;
        const priorLabel = `${data.periods.prior_start} to ${data.periods.prior_end}`;

        pdf.setTextColor(17, 17, 17);
        pdf.setFont("helvetica", "bold");
        pdf.setFontSize(14);
        pdf.text(data.business.business_name.toUpperCase(), margin, 17, { maxWidth: pageWidth - margin * 2 });
        pdf.setFontSize(12);
        pdf.text(title, margin, 24, { maxWidth: pageWidth - margin * 2 });
        pdf.setFontSize(11);
        pdf.text(headingPeriod, margin, 31, { maxWidth: pageWidth - margin * 2 });

        const tableOptions = {
          theme: "grid" as const,
          margin: { left: margin, right: margin },
          styles: { font: "helvetica", fontSize: 8, cellPadding: 2, textColor: [34, 34, 34] as [number, number, number] },
          headStyles: { fillColor: [232, 232, 232] as [number, number, number], textColor: [17, 17, 17] as [number, number, number], fontStyle: "bold" as const },
          alternateRowStyles: { fillColor: [248, 248, 248] as [number, number, number] },
          columnStyles: { 0: { cellWidth: 91 }, 1: { halign: "right" as const }, 2: { halign: "right" as const } },
          startY: 38,
        };

        if (statementType === "income" || statementType === "balance") {
          const isIncome = statementType === "income";
          const definitions = isIncome ? incomeRows : balanceRows;
          const current = isIncome ? data.income_statement.current : data.balance_sheet.current;
          const prior = isIncome ? data.income_statement.prior : data.balance_sheet.prior;
          autoTable(pdf, {
            ...tableOptions,
            head: [["", `Current (${isIncome ? currentLabel : data.periods.current_end})`, `Prior (${isIncome ? priorLabel : data.periods.prior_end})`]],
            body: definitions.map(([label, key]) => [
              label,
              money(current[key], currency),
              money(prior[key], currency),
            ]),
          });
          if (!isIncome) {
            const finalY = lastTableEndY(pdf) + 6;
            pdf.setFontSize(8);
            pdf.setTextColor(95, 95, 95);
            pdf.text(
              `Accounting equation check: ${checkStatus(data.balance_sheet.current.balance_check)}  |  Prior: ${checkStatus(data.balance_sheet.prior.balance_check)}`,
              margin,
              Math.min(finalY, pdf.internal.pageSize.getHeight() - margin),
              { maxWidth: pageWidth - margin * 2 },
            );
          }
          return;
        }

        const flow = data.cash_flow_statement;
        const flowSections: Array<[string, ComparativeCashFlowCategory, StatementRow[]]> = [
          ["Operating activities", flow.operating_activities, [
            ["Net profit", "net_profit"],
            ["Depreciation", "depreciation"],
            ["Change in accounts receivable", "accounts_receivable_change"],
            ["Change in inventory", "inventory_change"],
            ["Change in prepaid and other current assets", "prepaid_and_other_current_assets_change"],
            ["Change in accounts payable", "accounts_payable_change"],
            ["Change in customer deposits", "customer_deposits_change"],
            ["Change in accrued expenses and taxes", "accrued_expenses_and_taxes_change"],
            ["Net cash from operating activities", "net"],
          ]],
          ["Investing activities", flow.investing_activities, [
            ["Property, equipment and vehicles", "property_equipment_vehicles"],
            ["Other long-term assets", "other_long_term_assets_change"],
            ["Net cash from investing activities", "net"],
          ]],
          ["Financing activities", flow.financing_activities, [
            ["Short-term loans", "short_term_loans_change"],
            ["Other short-term borrowings", "other_short_term_borrowings_change"],
            ["Long-term loans", "long_term_loans_change"],
            ["Lease obligations", "lease_obligations_change"],
            ["Owner capital contributed", "owners_capital_contributed"],
            ["Owner drawings", "owners_drawings"],
            ["Net cash from financing activities", "net"],
          ]],
        ];

        let startY = 38;
        flowSections.forEach(([heading, values, definitions]) => {
          pdf.setFont("helvetica", "bold");
          pdf.setFontSize(9);
          pdf.setTextColor(17, 17, 17);
          pdf.text(heading, margin, startY + 4);
          autoTable(pdf, {
            ...tableOptions,
            startY: startY + 6,
            head: [["Activity", `Amount (${currency})`]],
            body: definitions.map(([label, key]) => [label, money(values[key], currency)]),
            columnStyles: { 0: { cellWidth: 135 }, 1: { halign: "right" as const } },
          });
          startY = lastTableEndY(pdf) + 4;
        });
        autoTable(pdf, {
          ...tableOptions,
          startY,
          head: [["Cash summary", `Amount (${currency})`]],
          body: [
            ["Net change in cash", money(flow.net_cash_change, currency)],
            ["Cash at start", money(flow.cash_at_start, currency)],
            ["Cash at end", money(flow.cash_at_end, currency)],
          ],
          columnStyles: { 0: { cellWidth: 135 }, 1: { halign: "right" as const } },
        });
        const checkY = lastTableEndY(pdf) + 6;
        if (checkY < pdf.internal.pageSize.getHeight() - margin) {
          pdf.setFontSize(8);
          pdf.setTextColor(95, 95, 95);
          pdf.text(`Cash reconciliation check: ${checkStatus(flow.cash_check)}`, margin, checkY);
        }
      });

      const totalPages = pdf.getNumberOfPages();
      for (let page = 1; page <= totalPages; page += 1) {
        pdf.setPage(page);
        pdf.setFont("helvetica", "normal");
        pdf.setFontSize(8);
        pdf.setTextColor(130, 130, 130);
        pdf.text(`Page ${page} of ${totalPages}`, pageWidth - margin, pdf.internal.pageSize.getHeight() - 7, { align: "right" });
      }
      const businessName = data.business.business_name.trim().replace(/[^a-z0-9]+/gi, "-").replace(/^-|-$/g, "").toLowerCase() || "business";
      pdf.save(`financial-statements-${businessName}-${data.periods.current_end}.pdf`);
    } catch (cause: unknown) {
      setError(`Could not generate the PDF. ${describeError(cause)}`);
    } finally {
      setExportingPdf(false);
    }
  };

  const renderStatement = (statementType: StatementKey) => {
    if (!data) return null;
    const currentLabel = `${data.periods.current_start} to ${data.periods.current_end}`;
    const priorLabel = `${data.periods.prior_start} to ${data.periods.prior_end}`;

    if (statementType === "income" || statementType === "balance") {
      const income = statementType === "income";
      const title = statementTitle(statementType);
      const currentValues = income ? data.income_statement.current : data.balance_sheet.current;
      const priorValues = income ? data.income_statement.prior : data.balance_sheet.prior;
      const definitions = income ? incomeRows : balanceRows;
      const headingPeriod = statementPeriodHeading(statementType, periodType, data.periods.current_end);
      const currentPeriodLabel = income ? currentLabel : `As of ${data.periods.current_end}`;
      const priorPeriodLabel = income ? priorLabel : `As of ${data.periods.prior_end}`;
      return (
        <div className="statement-paper">
          <div className="statement-header">
            <div className="statement-heading-copy">
              <strong className="statement-business-name">{data.business.business_name}</strong>
              <h2>{title}</h2>
              <p>{headingPeriod}</p>
            </div>
          </div>
          <div className="statement-grid">
            <div className="statement-section">
              <h3>Current · {currentPeriodLabel}</h3>
              {booksStart && data.periods.current_start < booksStart ? <p className="statement-partial-note">Records start on {booksStartLabel}, so this column covers part of the period only.</p> : null}
              {rows(currentValues, definitions, currency)}
            </div>
            <div className="statement-section">
              <h3>Prior · {priorPeriodLabel}</h3>
              {booksStart && data.periods.prior_end < booksStart ? (
                <p className="statement-unavailable">Not available. This business's records in FINEXT start on {booksStartLabel}, so there is nothing to compare with yet.</p>
              ) : (
                <>
                  {booksStart && data.periods.prior_start < booksStart ? <p className="statement-partial-note">Records start on {booksStartLabel}, so this column covers part of the period only.</p> : null}
                  {rows(priorValues, definitions, currency)}
                </>
              )}
            </div>
          </div>
          {statementType === "balance" ? (
            <div className="statement-footnote">
              Accounting equation check: {checkStatus(data.balance_sheet.current.balance_check)}
              {" · "}
              Prior: {checkStatus(data.balance_sheet.prior.balance_check)}
            </div>
          ) : null}
        </div>
      );
    }

    const flow = data.cash_flow_statement;
    const flowSections: Array<[string, Record<string, string | number>, StatementRow[]]> = [
      ["Operating activities", flow.operating_activities, [
        ["Net profit", "net_profit"],
        ["Depreciation", "depreciation"],
        ["Change in accounts receivable", "accounts_receivable_change"],
        ["Change in inventory", "inventory_change"],
        ["Change in prepaid and other current assets", "prepaid_and_other_current_assets_change"],
        ["Change in accounts payable", "accounts_payable_change"],
        ["Change in customer deposits", "customer_deposits_change"],
        ["Change in accrued expenses and taxes", "accrued_expenses_and_taxes_change"],
        ["Net cash from operating activities", "net"],
      ]],
      ["Investing activities", flow.investing_activities, [
        ["Property, equipment and vehicles", "property_equipment_vehicles"],
        ["Other long-term assets", "other_long_term_assets_change"],
        ["Net cash from investing activities", "net"],
      ]],
      ["Financing activities", flow.financing_activities, [
        ["Short-term loans", "short_term_loans_change"],
        ["Other short-term borrowings", "other_short_term_borrowings_change"],
        ["Long-term loans", "long_term_loans_change"],
        ["Lease obligations", "lease_obligations_change"],
        ["Owner capital contributed", "owners_capital_contributed"],
        ["Owner drawings", "owners_drawings"],
        ["Net cash from financing activities", "net"],
      ]],
    ];

    return (
      <div className="statement-paper">
        <div className="statement-header">
          <div className="statement-heading-copy">
            <strong className="statement-business-name">{data.business.business_name}</strong>
            <h2>{statementTitle("cash")}</h2>
            <p>{statementPeriodHeading("cash", periodType, data.periods.current_end)}</p>
          </div>
        </div>
        {flowSections.map(([heading, values, definitions]) => (
          <div className="statement-section" key={heading}>
            <h3>{heading}</h3>
            {definitions.map(([label, key]) => statementRow(label, key, values[key] as DecimalValue, currency))}
          </div>
        ))}
        <div className="statement-section statement-cash-summary">
          {statementRow("Net change in cash", "net_change_in_cash", flow.net_cash_change, currency)}
          {statementRow("Cash at start", "cash_at_start", flow.cash_at_start, currency)}
          <div className="statement-row statement-row-total">
            <span>Cash at end</span>
            <strong>{money(flow.cash_at_end, currency)}</strong>
          </div>
        </div>
        <div className="statement-footnote">
          Cash reconciliation check: {checkStatus(flow.cash_check)}
        </div>
      </div>
    );
  };

  return (
    <div className="page-stack">
      <PageHeading
        eyebrow="WORKSPACE / REPORTS"
        title="Financial statements"
        description="Comparative statements are calculated from posted journal entries. Income and balance sheet checks reconcile automatically."
        action={
          <div className="button-row">
            <button className="button button-secondary" type="button" onClick={() => { clearGetCache(); setRefreshKey((value) => value + 1); }}>
              <RefreshCw size={16} /> Refresh
            </button>
            <button className="button button-primary" type="button" onClick={downloadPdf} disabled={loading || exportingPdf || !data}>
              <Download size={16} /> {exportingPdf ? "Preparing PDF..." : "Download PDF"}
            </button>
          </div>
        }
      />

      {error ? <Notice kind="error">{error}</Notice> : null}

      <section className="surface report-setup" aria-label="Statement setup">
        <div className="report-setup-heading">
          <div>
            <span className="eyebrow">REPORT SETUP</span>
            <h2>Choose your reporting period</h2>
          </div>
          <p>Pick a period, then apply it. The comparison period is picked for you.</p>
        </div>
        <form
          className="report-setup-grid"
          onSubmit={(event) => {
            event.preventDefault();
            if (!draftPeriods) return;
            setPeriodType(draftType);
            setSelectedDate(draftDate);
          }}
        >
          <label className="field report-setup-period">
            <span>Period type</span>
            <select value={draftType} onChange={(event) => setDraftType(event.target.value as PeriodType)}>
              <option value="month">Month</option>
              <option value="quarter">Quarter</option>
              <option value="year">Year</option>
            </select>
          </label>
          <label className="field report-setup-date">
            <span>Any date in the period</span>
            <input type="date" required min={minPickDate} max={maxPickDate} value={draftDate} onChange={(event) => setDraftDate(event.target.value)} />
          </label>
          <button className="button button-primary report-apply" type="submit" disabled={!draftPending || !draftPeriods || loading || draftTooEarly || draftTooLate}>
            <Check size={16} /> Apply
          </button>
          {draftPeriods ? (
            <p className={`report-period-line${draftPending ? " report-period-pending" : ""}`} aria-live="polite">
              {draftPending ? <span className="report-period-badge">Not applied yet</span> : null}
              {draftPending ? "New period" : "Showing"} <strong>{periodRange(draftPeriods.start_date, draftPeriods.end_date)}</strong>
              {" · compared with "}<strong>{periodRange(draftPeriods.prior_start_date, draftPeriods.prior_end_date)}</strong>
            </p>
          ) : null}
          {draftTooEarly ? <p className="statement-partial-note">This business's records start on {booksStartLabel}. Choose a date from then onwards.</p> : null}
          {draftTooLate ? <p className="statement-partial-note">That date is in the future, so there are no entries yet. Choose today or an earlier date.</p> : null}
        </form>
      </section>

      {loading ? <LoadingState label="Loading statements" shape="statement" /> : null}

      {!loading && data ? (
        <>
          <div className="report-controls">
            <div className="segmented-control statement-tabs" aria-label="Statement selector">
              <button type="button" className={reportScope === "income" ? "segment-active" : ""} onClick={() => setReportScope("income")}>Income statement</button>
              <button type="button" className={reportScope === "balance" ? "segment-active" : ""} onClick={() => setReportScope("balance")}>Balance sheet</button>
              <button type="button" className={reportScope === "cash" ? "segment-active" : ""} onClick={() => setReportScope("cash")}>Cash flow</button>
              <button type="button" className={reportScope === "all" ? "segment-active" : ""} onClick={() => setReportScope("all")}>All statements</button>
            </div>
          </div>

          {reportScope === "all" ? (
            <div className="statement-stack">
              {renderStatement("income")}
              {renderStatement("balance")}
              {renderStatement("cash")}
            </div>
          ) : renderStatement(reportScope)}
        </>
      ) : null}

      {!loading && !data && !error ? (
        <div className="surface empty-state large-empty">
          <div className="empty-icon"><FileText size={20} /></div>
          <h2>No statement available</h2>
          <p>Complete setup and add journal entries to generate financial statements.</p>
        </div>
      ) : null}
    </div>
  );
}
