import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, ChevronDown, Info, RefreshCw } from "lucide-react";

import { api, clearGetCache, type FinancialRatio, type RiskAnalysis, type RiskSignal, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import { usePlainLanguage, usePlainText, useTermText } from "../lib/wording";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";

interface RiskDashboardPageProps {
  businessId: UUID;
}

function money(value: string | number | undefined): string {
  const numeric = Number(value ?? 0);
  return numeric.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}



function ratioStatusLabel(status: FinancialRatio["status"]): string {
  if (status === "red") return "Act";
  if (status === "yellow") return "Watch";
  if (status === "green") return "Within range";
  if (status === "baseline_building") return "Building baseline";
  return "Not yet available";
}

const SIGNAL_UNITS: Record<string, { unit: "days" | "months" | "%" | "count" | "times" | "money"; caption?: string }> = {
  customer_days_overdue: { unit: "days", caption: "oldest unpaid sale" },
  supplier_days_unpaid: { unit: "days", caption: "oldest unpaid bill" },
  cash_runway_months: { unit: "months", caption: "of expenses covered by cash" },
  negative_operating_cash_flow_streak: { unit: "months", caption: "of negative cash flow in a row" },
  revenue_vs_3_month_average: { unit: "%", caption: "above the 3-month average" },
  revenue_change_pct: { unit: "%", caption: "sales change vs. the 3 months before" },
  current_ratio: { unit: "times", caption: "short-term items vs. bills due" },
  debt_to_equity_ratio: { unit: "times", caption: "loans vs. owner money" },
  dscr: { unit: "times", caption: "earnings vs. loan payments" },
  no_sales_last_month: { unit: "money", caption: "lost that month" },
  solvency: { unit: "money", caption: "owner's share" },
  gross_profit_margin: { unit: "%", caption: "of sales left after goods" },
  net_profit_margin: { unit: "%", caption: "of sales kept as profit" },
  operating_expense_ratio: { unit: "%", caption: "of sales spent on running costs" },
  inventory_days: { unit: "days", caption: "for stock to sell" },
};

function signalValue(metric: string, value: string | number): string {
  const numeric = Number(value);
  const unit = SIGNAL_UNITS[metric]?.unit ?? (metric.endsWith("_pct") ? "%" : undefined);
  const plain = numeric.toLocaleString(undefined, { maximumFractionDigits: 2 });
  if (unit === "%") return `${numeric.toFixed(1)}%`;
  if (unit === "days") return `${plain} ${numeric === 1 ? "day" : "days"}`;
  if (unit === "months") return `${plain} ${numeric === 1 ? "month" : "months"}`;
  if (unit === "count") return plain;
  if (unit === "times") return `${numeric.toFixed(2)}x`;
  return money(value);
}

/** "1 customer balance(s)" -> "1 customer balance", "3 bill(s)" -> "3 bills". */
function plural(text: string): string {
  return text.replace(/\b(\d+)\s+([^;,.]*?)\(s\)/g, (_, count: string, noun: string) => `${count} ${noun}${count === "1" ? "" : "s"}`);
}

function actionSteps(action: string): string[] {
  return action
    .replace(/\.$/, "")
    .split(/,\s+/)
    .map((step) => step.trim())
    .filter(Boolean)
    .map((step) => step.charAt(0).toUpperCase() + step.slice(1));
}


function scoreTone(label: string) {
  if (label === "Healthy") return "risk-tone-healthy";
  if (label === "Needs Attention") return "risk-tone-attention";
  return "risk-tone-risk";
}


function healthHeadline(data: RiskAnalysis): string {
  const count = data.signals.length;
  if (count === 0) return "Nothing needs your attention right now. Keep recording transactions to keep this picture current.";
  const high = data.signals.filter((signal) => signal.severity === "high").length;
  const noun = count === 1 ? "thing" : "things";
  return high > 0
    ? `${count} ${noun} to look at, ${high} of them urgent. Start with the list below.`
    : `${count} ${noun} to keep an eye on. None are urgent yet.`;
}

const SEVERITY = {
  high: { label: "Urgent", icon: AlertTriangle },
  medium: { label: "Watch", icon: AlertCircle },
  low: { label: "Minor", icon: Info },
} as const;

/** The number behind a to-do, said as one plain sentence (same wording as the Health checks tab). */
function todoSentence(signal: RiskSignal): string | null {
  const v = Number(signal.value);
  const whole = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 1 });
  const ratio = PLAIN_RATIO[signal.metric];
  if (ratio) return ratio(v);
  switch (signal.metric) {
    case "customer_days_overdue": return `The oldest unpaid sale is ${whole(v)} days old.`;
    case "supplier_days_unpaid": return `The oldest unpaid bill is ${whole(v)} days old.`;
    case "cash_runway_months": return `Your cash would cover about ${whole(v)} ${v === 1 ? "month" : "months"} of usual costs.`;
    case "negative_operating_cash_flow_streak": return `More cash went out than came in for ${whole(v)} months in a row.`;
    case "revenue_change_pct": return `Sales are down ${whole(Math.abs(v))}% on the 3 months before.`;
    case "revenue_vs_3_month_average": return `Sales this month are ${whole(v)}% higher than usual.`;
    case "no_sales_last_month": return `The shop lost ${money(String(v))} that month with no sales.`;
    case "solvency": return "The business owes more than everything it owns.";
    default: return null;
  }
}

/** One line per problem: what to do, with the reason and remaining steps one click away. */
function TodoItem({ signal }: { signal: RiskSignal }) {
  const say = usePlainText();
  const [headline, ...rest] = say(plural(signal.detected_pattern)).split(/;\s*/);
  const detail = rest.join("; ");
  const steps = signal.suggested_action ? actionSteps(say(signal.suggested_action)) : [];
  const caption = SIGNAL_UNITS[signal.metric]?.caption;
  const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

  // Customer/supplier checks carry their own detail ("oldest is Dara at 45 days"); others get a plain sentence.
  const summaryLine = detail ? sentence(detail) : todoSentence(signal) ?? `${signalValue(signal.metric, signal.value)}${caption ? ` ${caption}` : ""}`;

  return (
    <li className={`risk-todo risk-todo-${signal.severity}`}>
      <details>
        <summary>
          <span className="risk-todo-text">
            <strong>{sentence(headline)}</strong>
            <small>{summaryLine}</small>
          </span>
          <span className="risk-todo-tag">{SEVERITY[signal.severity].label}</span>
          <ChevronDown size={16} className="risk-todo-chevron" />
        </summary>
        <div className="risk-todo-body">
          {steps.length ? (
            <div className="risk-todo-block">
              <span className="risk-todo-label">What to do</span>
              <ol className="risk-todo-steps">
                {steps.map((step) => <li key={step}>{step}</li>)}
              </ol>
            </div>
          ) : null}
          <div className="risk-todo-block">
            <span className="risk-todo-label">Why it might be happening</span>
            <p className="risk-todo-why">{say(signal.explanation)}</p>
          </div>
        </div>
      </details>
    </li>
  );
}

type ExploreTab = "trends" | "ratios" | "method";

/**
 * The five Financial Health areas (backend: app/services/health_areas.py). Each answers one
 * everyday question; the score counts only the worst check in each area.
 */
const HEALTH_AREAS = [
  {
    area: "Profit",
    question: "Is the shop making a profit?",
    fine: "Making more than it spends",
    checks: [
      { name: "Gross profit margin", green: "Above 28%", yellow: "23% to 28%", red: "23% or less" },
      { name: "Net profit margin", green: "Above 3%", yellow: "0% to 3%", red: "0% or less" },
      { name: "Operating expense ratio", green: "Under 30%", yellow: "30% to 35%", red: "35% or more" },
      { name: "Any sales in the month", green: "Yes", yellow: "No yellow, yes or no check", red: "Costs but no sales" },
    ],
  },
  {
    area: "Paying bills",
    question: "Can the shop pay its bills?",
    fine: "Enough money for upcoming bills",
    checks: [
      { name: "Current ratio", green: "Above 1.20", yellow: "1.00 to 1.20", red: "1.00 or less" },
      { name: "Months of cash left", green: "1 or more", yellow: "½ to 1", red: "Under ½" },
      { name: "Day-to-day cash going out", green: "0 or 1", yellow: "2", red: "3 or more" },
    ],
  },
  {
    area: "Money tied up",
    question: "Are payments and stock on time?",
    fine: "Customers pay, bills get paid and stock sells on time",
    checks: [
      { name: "Days customers take to pay", green: "Under 30", yellow: "30 to 59", red: "60 or more" },
      { name: "Days to pay supplier bills", green: "Under 45", yellow: "45 to 59", red: "60 or more" },
      { name: "Inventory days", green: "Under 60", yellow: "60 to 69", red: "70 or more" },
    ],
  },
  {
    area: "Borrowing",
    question: "Is the shop's borrowing safe?",
    fine: "Not borrowing too much",
    checks: [
      { name: "Debt-to-equity", green: "Under 2", yellow: "2 to 3", red: "3 or more" },
      { name: "Debt service coverage (DSCR)", green: "Over 1.25×", yellow: "1.00× to 1.25×", red: "1.00× or less" },
      { name: "Debts compared with everything owned", green: "Less", yellow: "No yellow, yes or no check", red: "More" },
    ],
  },
  {
    area: "Sales trend",
    question: "Are sales steady?",
    fine: "Sales are steady or growing",
    checks: [
      { name: "Sales, last 3 months vs the 3 before", green: "Up, or down under 5%", yellow: "5% to 15% down", red: "15% or more down" },
    ],
  },
] as const;

/** Which of the five questions each ratio answers (backend: RATIO_AREAS in financial_ratios.py). */
const RATIO_AREA: Record<string, string> = {
  current_ratio: "Paying bills",
  gross_profit_margin: "Profit",
  net_profit_margin: "Profit",
  operating_expense_ratio: "Profit",
  inventory_days: "Money tied up",
  debt_to_equity_ratio: "Borrowing",
  dscr: "Borrowing",
};

/**
 * Scored checks that are not ratios. The API only sends a value for these when they are flagged
 * (as a signal), so an unflagged one is shown as good with a plain sentence.
 */
const EXTRA_CHECKS: { area: string; metric: string; name: string; ok: string; unit?: string }[] = [
  { area: "Profit", metric: "no_sales_last_month", name: "Any sales in the month", ok: "The month had sales." },
  { area: "Paying bills", metric: "cash_runway_months", name: "Months of cash left", ok: "Cash covers at least a month of usual costs.", unit: " months" },
  { area: "Paying bills", metric: "negative_operating_cash_flow_streak", name: "Day-to-day cash going out", ok: "Day-to-day cash did not go out 2 months in a row.", unit: " months" },
  { area: "Money tied up", metric: "customer_days_overdue", name: "Days customers take to pay", ok: "No customer has owed for 30+ days.", unit: " days" },
  { area: "Money tied up", metric: "supplier_days_unpaid", name: "Days to pay supplier bills", ok: "No supplier bill is unpaid for 45+ days.", unit: " days" },
  { area: "Borrowing", metric: "solvency", name: "Debts compared with everything owned", ok: "The business owns more than it owes." },
];

const capitalize = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

const fixed = (value: number, digits = 2) => value.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** One everyday sentence saying what a ratio's value means for the business. */
const PLAIN_RATIO: Record<string, (value: number) => string> = {
  current_ratio: (v) => `You have $${fixed(v)} for every $1 of bills due within a year.`,
  gross_profit_margin: (v) => `You keep $${fixed(v)} of every $100 of sales after paying for the goods.`,
  net_profit_margin: (v) => (v < 0 ? `You lost $${fixed(Math.abs(v))} for every $100 of sales.` : `$${fixed(v)} of every $100 of sales is left as profit.`),
  inventory_days: (v) => `Stock takes about ${fixed(v, 0)} days to sell.`,
  operating_expense_ratio: (v) => `$${fixed(v)} of every $100 of sales goes on running costs.`,
  debt_to_equity_ratio: (v) => `You have $${fixed(v)} of loans for every $1 of the owner's money in the business.`,
  dscr: (v) => `You earn $${fixed(v)} for every $1 of loan payments due.`,
};

const PLAIN_STATUS: Record<FinancialRatio["status"], string> = {
  green: "Good",
  yellow: "Keep an eye on it",
  red: "Needs action",
  baseline_building: "Learning your usual level",
  unavailable: "Not enough data yet",
};

/** "Healthy above 1.20" style guide line without zone jargon. */
function plainGuide(ratio: FinancialRatio, format: (value: number) => string): string {
  return ratio.direction === "higher" ? `Healthy above ${format(Number(ratio.yellow))}` : `Healthy below ${format(Number(ratio.yellow))}`;
}

function formatRatioNumber(value: number, unit: FinancialRatio["unit"]): string {
  const formatted = value.toLocaleString(undefined, { minimumFractionDigits: unit === "days" ? 0 : 2, maximumFractionDigits: unit === "days" ? 0 : 2 });
  return unit === "%" ? `${formatted}%` : unit === "days" ? `${formatted} days` : `${formatted}x`;
}

function RatioGauge({ ratio, compact = false }: { ratio: FinancialRatio; compact?: boolean }) {
  const termText = useTermText();
  const plain = usePlainLanguage();
  const current = Number(ratio.value);
  const guide = Number(ratio.benchmark);
  const own = ratio.comparison_type === "own_baseline" && ratio.comparison_value !== null ? Number(ratio.comparison_value) : null;
  const higherIsBetter = ratio.direction === "higher";
  // After six months the status is judged against the business's own usual level (backend
  // _baseline_status: 10% worse is yellow, 20% worse is red), so draw the zones from that level.
  const ownStep = (share: number) => (own === 0 && ratio.unit === "%" ? share * 100 : Math.abs(own ?? 0) * share);
  const watch = own !== null ? (higherIsBetter ? own - ownStep(0.1) : own + ownStep(0.1)) : Number(ratio.yellow);
  const act = own !== null ? (higherIsBetter ? own - ownStep(0.2) : own + ownStep(0.2)) : Number(ratio.red);

  const values = [current, watch, act, guide, ...(own === null ? [] : [own])];
  const dataMin = Math.min(...values);
  const dataMax = Math.max(...values);
  const span = dataMax - dataMin || Math.abs(dataMax) || 1;
  const minimum = dataMin >= 0 ? 0 : dataMin - span * 0.1;
  const maximum = dataMax + span * 0.15;
  const position = (value: number) => Math.min(100, Math.max(0, ((value - minimum) / (maximum - minimum)) * 100));

  const zones = higherIsBetter
    ? [
        { key: "act", from: minimum, to: act },
        { key: "watch", from: act, to: watch },
        { key: "good", from: watch, to: maximum },
      ]
    : [
        { key: "good", from: minimum, to: watch },
        { key: "watch", from: watch, to: act },
        { key: "act", from: act, to: maximum },
      ];

  const fullFormat = (value: number) => (plain && ratio.unit === "x" ? fixed(value) : formatRatioNumber(value, ratio.unit));
  // In the compact (expanded row) view, drop trailing ".00" so the levels read as 28%, not 28.00%.
  const format = (value: number) => (compact ? fullFormat(value).replace(/\.00(?=\D|$)/, "").replace(/(\.\d)0(?=\D|$)/, "$1") : fullFormat(value));
  const [goodWord, watchWord, actWord] = compact ? ["Good", "Watch", "Needs action"] : plain ? ["Good", "Keep an eye on it", "Needs action"] : ["Good", "Watch", "Act"];
  const zoneText = higherIsBetter
    ? { good: `${goodWord}: above ${format(watch)}`, watch: `${watchWord}: ${format(act)} – ${format(watch)}`, act: `${actWord}: below ${format(act)}` }
    : { good: `${goodWord}: below ${format(watch)}`, watch: `${watchWord}: ${format(watch)} – ${format(act)}`, act: `${actWord}: above ${format(act)}` };
  const statusText = ratio.status === "green"
    ? "is in the healthy range"
    : ratio.status === "yellow"
      ? "is in the watch zone, so keep an eye on it"
      : ratio.status === "red"
        ? "is in the act zone and needs attention"
        : "is still building a baseline";

  if (compact) {
    // Owner view: two plain sentences instead of a gauge. When judged against the business's own
    // level, red also needs the value to be outside the guide's good range (backend _status).
    const redLine = own === null ? act : higherIsBetter ? Math.min(act, Number(ratio.yellow)) : Math.max(act, Number(ratio.yellow));
    const money = (value: number) => `${value < 0 ? "−" : ""}$${fixed(Math.abs(value), Number.isInteger(value) ? 0 : 2)}`;
    const lines = ratio.breakdown ?? [];
    const hasTotal = lines.some((line) => line.total);
    const here = ratio.status === "red" ? "red" : ratio.status === "yellow" ? "yellow" : "green";
    const bands = [
      { key: "red", zone: "act", label: PLAIN_STATUS.red, range: `${higherIsBetter ? "Below" : "Above"} ${format(redLine)}` },
      { key: "yellow", zone: "watch", label: PLAIN_STATUS.yellow, range: higherIsBetter ? `${format(redLine)} – ${format(watch)}` : `${format(watch)} – ${format(redLine)}` },
      { key: "green", zone: "good", label: PLAIN_STATUS.green, range: `${higherIsBetter ? "Above" : "Below"} ${format(watch)}` },
    ];
    return (
      <div className="ratio-simple">
        {lines.length ? (
          <div className="ratio-panel">
            <span className="ratio-panel-head">
              {ratio.period ? new Date(`${ratio.period}T00:00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" }) : "Latest month"}
              {ratio.frequency === "Quarterly" ? " · last 3 months" : ""}
            </span>
            {lines.map((line) => (
              <div className={`ratio-line${line.total ? " ratio-line-total" : ""}`} key={line.label}>
                <span>{line.label}</span>
                <span>{money(Number(line.amount))}{line.total ? <em className={`ratio-pill-${here}`}>{fullFormat(current)}</em> : null}</span>
              </div>
            ))}
            {!hasTotal ? (
              <div className="ratio-line ratio-line-total">
                <span>Result</span>
                <span>{fullFormat(current)}</span>
              </div>
            ) : null}
          </div>
        ) : null}
        <div className="ratio-panel">
          <span className="ratio-panel-head">
            {own !== null ? <>What's normal · your usual {format(own)}</> : "What's normal"}
          </span>
          <ul className="ratio-bands">
            {bands.map((band) => (
              <li className={band.key === here ? "ratio-band-here" : undefined} key={band.key}>
                <i className={`ratio-zone-${band.zone}`} />
                <span>{band.label}</span>
                <b>{band.range}</b>
              </li>
            ))}
          </ul>
        </div>
      </div>
    );
  }

  const guidePosition = position(guide);
  const ownPosition = own === null ? null : position(own);
  const ownOnSecondRow = !compact && ownPosition !== null && Math.abs(ownPosition - guidePosition) < 16;

  return (
    <div className="ratio-gauge">
      {!compact ? (
        <div className="ratio-gauge-head">
          <strong>{format(current)}</strong>
          <span className={`ratio-status ratio-status-${ratio.status}`}>{plain ? PLAIN_STATUS[ratio.status] : ratioStatusLabel(ratio.status)}</span>
        </div>
      ) : null}
      {compact ? null : plain && PLAIN_RATIO[ratio.key] ? (
        <p className="ratio-gauge-sentence">
          {PLAIN_RATIO[ratio.key](current)} {plainGuide(ratio, format)}{own === null ? "." : `; your usual level is ${format(own)}.`}
        </p>
      ) : (
        <p className="ratio-gauge-sentence">
          {termText(ratio.label)} {statusText}. {higherIsBetter ? "Higher" : "Lower"} is better, and the guide is {format(guide)}
          {own === null ? "." : `; your own average is ${format(own)}.`}
        </p>
      )}

      <div
        className={`ratio-gauge-chart${ownOnSecondRow ? " ratio-gauge-chart-tall" : ""}`}
        role="img"
        aria-label={`${termText(ratio.label)} ${format(current)}. ${zoneText.good}. ${zoneText.watch}. ${zoneText.act}. Guide ${format(guide)}${own === null ? "" : `, your average ${format(own)}`}.`}
      >
        <div className={`ratio-gauge-pin ratio-gauge-pin-${ratio.status}${position(current) > 85 ? " ratio-gauge-pin-end" : position(current) < 15 ? " ratio-gauge-pin-start" : ""}`} style={{ left: `${position(current)}%` }}>
          <span>You · {fullFormat(current)}</span>
        </div>
        <div className="ratio-gauge-track">
          {zones.map((zone) => (
            <span
              key={zone.key}
              className={`ratio-zone ratio-zone-${zone.key}`}
              style={{ left: `${position(zone.from)}%`, width: `${Math.max(0, position(zone.to) - position(zone.from))}%` }}
            />
          ))}
        </div>
        {compact ? null : <div className="ratio-gauge-tick" style={{ left: `${guidePosition}%` }}><span>Guide {format(guide)}</span></div>}
        {own !== null && ownPosition !== null ? (
          <div className={`ratio-gauge-tick ratio-gauge-tick-own${ownOnSecondRow ? " ratio-gauge-tick-low" : ""}`} style={{ left: `${ownPosition}%` }}>
            <span>{compact ? "Your usual" : "Your avg"} {format(own)}</span>
          </div>
        ) : null}
      </div>

      {compact && own !== null ? (
        <p className="ratio-gauge-own-note">Compared with your usual level: 10% worse is yellow, 20% worse is red.</p>
      ) : null}
      <div className="ratio-gauge-legend">
        <span><i className="ratio-zone-act" />{zoneText.act}</span>
        <span><i className="ratio-zone-watch" />{zoneText.watch}</span>
        <span><i className="ratio-zone-good" />{zoneText.good}</span>
      </div>
    </div>
  );
}

function niceStep(range: number, targetTicks: number): number {
  const rough = range / targetTicks;
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const normalized = rough / magnitude;
  const nice = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 2.5 ? 2.5 : normalized <= 5 ? 5 : 10;
  return nice * magnitude;
}

function monthName(month: string): string {
  const date = new Date(`${month}-01T00:00:00`);
  return Number.isNaN(date.getTime()) ? month : date.toLocaleDateString(undefined, { month: "long", year: "numeric" });
}

function RecentTrendsChart({ points }: { points: NonNullable<RiskAnalysis["monthly_history"]> }) {
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);
  const termText = useTermText();

  if (!points.length) {
    return <div className="chart-empty-state">Trend charts will appear after transactions are recorded in completed months.</div>;
  }

  const width = 720;
  const height = 250;
  const left = 54;
  const right = 18;
  const top = 18;
  const bottom = 38;
  const chartWidth = width - left - right;
  const chartHeight = height - top - bottom;
  const values = points.flatMap((point) => [Number(point.revenue), Number(point.net_income), Number(point.operating_cash_flow)]);
  const dataMin = Math.min(0, ...values);
  const dataMax = Math.max(0, ...values);
  const step = niceStep(dataMax - dataMin || 1, 4);
  const min = Math.floor(dataMin / step) * step;
  const max = Math.ceil(dataMax / step) * step || step;
  const ticks = Array.from({ length: Math.round((max - min) / step) + 1 }, (_, index) => max - index * step);
  const x = (index: number) => left + (points.length === 1 ? chartWidth / 2 : (index / (points.length - 1)) * chartWidth);
  const y = (value: number) => top + ((max - value) / (max - min)) * chartHeight;
  const lines = [
    { key: "revenue" as const, label: "Revenue", color: "#2784df" },
    { key: "net_income" as const, label: termText("Net income"), color: "#18a67a" },
    { key: "operating_cash_flow" as const, label: termText("Operating cash flow"), color: "#e6a018" },
  ];
  const labelIndexes = Array.from(new Set(Array.from({ length: Math.min(points.length, 6) }, (_, index) => Math.round(index * (points.length - 1) / (Math.min(points.length, 6) - 1 || 1)))));

  function indexFromPointer(event: PointerEvent<SVGSVGElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const svgX = ((event.clientX - rect.left) / rect.width) * width;
    if (points.length === 1) return 0;
    const index = Math.round(((svgX - left) / chartWidth) * (points.length - 1));
    return Math.min(points.length - 1, Math.max(0, index));
  }

  function handleKey(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const delta = event.key === "ArrowRight" ? 1 : -1;
    setHoverIndex((current) => Math.min(points.length - 1, Math.max(0, (current ?? (delta > 0 ? -1 : points.length)) + delta)));
  }

  const hovered = hoverIndex === null ? null : points[hoverIndex];
  const tooltipLeft = hoverIndex === null ? 0 : (x(hoverIndex) / width) * 100;
  const tooltipAlign = tooltipLeft < 20 ? "start" : tooltipLeft > 80 ? "end" : "center";

  return (
    <div className="risk-trend-visual">
      <div className="risk-trend-canvas">
        <svg
          className="risk-trend-svg"
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          tabIndex={0}
          aria-label={`Monthly revenue, net income, and operating cash flow across ${points.length} completed months. Use the arrow keys to read each month.`}
          onPointerMove={(event) => setHoverIndex(indexFromPointer(event))}
          onPointerDown={(event) => setHoverIndex(indexFromPointer(event))}
          onPointerLeave={() => setHoverIndex(null)}
          onKeyDown={handleKey}
          onBlur={() => setHoverIndex(null)}
        >
          {ticks.map((value) => (
            <g key={`grid-${value}`}>
              <line x1={left} x2={width - right} y1={y(value)} y2={y(value)} className={value === 0 ? "risk-trend-zero" : "risk-trend-gridline"} />
              <text x={left - 8} y={y(value) + 4} textAnchor="end" className="risk-trend-axis-label">{value.toLocaleString()}</text>
            </g>
          ))}
          {hoverIndex !== null ? (
            <line x1={x(hoverIndex)} x2={x(hoverIndex)} y1={top} y2={top + chartHeight} className="risk-trend-crosshair" />
          ) : null}
          {lines.map((line) => {
            const path = points.map((point, index) => `${index === 0 ? "M" : "L"}${x(index).toFixed(2)},${y(Number(point[line.key])).toFixed(2)}`).join(" ");
            return (
              <g key={line.key}>
                <path d={path} fill="none" stroke={line.color} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
                {points.map((point, index) => (
                  <circle
                    key={`${line.key}-${point.month}`}
                    cx={x(index)}
                    cy={y(Number(point[line.key]))}
                    r={hoverIndex === index ? 6 : 4}
                    fill={line.color}
                    stroke="#fff"
                    strokeWidth="2"
                  />
                ))}
              </g>
            );
          })}
          {labelIndexes.map((index) => (
            <text key={`month-${points[index].month}`} x={x(index)} y={height - 10} textAnchor="middle" className="risk-trend-axis-label">{points[index].month}</text>
          ))}
        </svg>
        {hovered ? (
          <div className={`risk-trend-tooltip risk-trend-tooltip-${tooltipAlign}`} style={{ left: `${tooltipLeft}%` }} aria-live="polite">
            <strong>{monthName(hovered.month)}</strong>
            {lines.map((line) => (
              <span key={line.key}>
                <i style={{ background: line.color }} />
                {line.label}
                <b className={Number(hovered[line.key]) < 0 ? "risk-value-negative" : undefined}>{money(hovered[line.key])}</b>
              </span>
            ))}
          </div>
        ) : null}
      </div>
      <div className="risk-trend-legend">
        {lines.map((line) => <span key={line.key}><i style={{ background: line.color }} />{line.label}</span>)}
      </div>
    </div>
  );
}

function RiskDashboardLoading() {
  return (
    <div className="risk-loading-layout" aria-busy="true" aria-live="polite">
      <div className="risk-loading-status"><span className="risk-loading-pulse" /> Analyzing your financial health</div>
      <section className="surface risk-loading-summary">
        <span className="loading-skeleton risk-loading-icon" />
        <div className="risk-loading-summary-copy">
          <span className="loading-skeleton risk-loading-kicker" />
          <span className="loading-skeleton risk-loading-heading" />
          <span className="loading-skeleton risk-loading-description" />
        </div>
        <span className="loading-skeleton risk-loading-pill" />
      </section>
      <div className="surface risk-loading-metrics">
        {Array.from({ length: 4 }, (_, index) => <div className="risk-loading-metric" key={index}><span className="loading-skeleton" /><b className="loading-skeleton" /><span className="loading-skeleton" /></div>)}
      </div>
      <section className="surface risk-loading-signals">
        <div className="risk-loading-title"><span className="loading-skeleton risk-loading-heading" /><span className="loading-skeleton risk-loading-description" /></div>
        {[0, 1].map((index) => <div className="risk-loading-signal-row" key={index}><span className="loading-skeleton" /><b className="loading-skeleton" /></div>)}
      </section>
      <section className="surface risk-loading-panel risk-loading-trend">
        <div className="risk-loading-title"><span className="loading-skeleton risk-loading-heading" /><span className="loading-skeleton risk-loading-description" /></div>
        <svg viewBox="0 0 720 210" role="presentation" aria-hidden="true">
          {[35, 75, 115, 155].map((y) => <line key={y} x1="46" x2="706" y1={y} y2={y} className="risk-loading-gridline" />)}
          <path d="M50 150 C110 145 120 85 185 98 S280 130 335 92 S430 52 485 76 S590 120 650 45 S690 42 705 35" className="risk-loading-graph-line" />
        </svg>
        <div className="risk-loading-legend"><i /><i /><i /></div>
      </section>
      <div className="surface risk-loading-detail"><span className="loading-skeleton" /><span className="loading-skeleton" /></div>
    </div>
  );
}

export default function RiskDashboardPage({ businessId }: RiskDashboardPageProps) {
  const termText = useTermText();
  const plain = usePlainLanguage();
  const say = usePlainText();
  const [data, setData] = useState<RiskAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const loadedBusinessId = useRef<UUID | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [selectedRatioKey, setSelectedRatioKey] = useState("");
  const [showAllTodos, setShowAllTodos] = useState(false);
  const [exploreTab, setExploreTab] = useState<ExploreTab>("trends");
  const [analysisOpen, setAnalysisOpen] = useState(() => {
    try {
      return localStorage.getItem("finext.fullAnalysis") === "open";
    } catch {
      return false;
    }
  });
  function toggleAnalysis() {
    setAnalysisOpen((open) => {
      try {
        localStorage.setItem("finext.fullAnalysis", open ? "closed" : "open");
      } catch {
        // The choice just isn't remembered next time.
      }
      return !open;
    });
  }

  useEffect(() => {
    let current = true;
    const refreshingExistingData = loadedBusinessId.current === businessId && data !== null;
    if (refreshingExistingData) {
      setRefreshing(true);
    } else {
      setLoading(true);
      setData(null);
    }
    setError(null);

    api.getRiskAnalysis(businessId)
      .then((result) => {
        if (!current) return;
        setData(result);
        loadedBusinessId.current = businessId;
      })
      .catch((cause: unknown) => {
        if (!current) return;
        setError(describeError(cause));
      })
      .finally(() => {
        if (current) {
          setLoading(false);
          setRefreshing(false);
        }
      });

    return () => {
      current = false;
    };
  }, [businessId, refreshKey]);


  // The summary answers the five questions, each from the same checks as the to-do list.
  const questions = useMemo(() => {
    if (!data) return [];
    const rank = { high: 2, medium: 1, low: 0 };
    return HEALTH_AREAS.map((item) => {
      const worst = data.signals
        .filter((signal) => signal.category === item.area)
        .sort((a, b) => rank[b.severity] - rank[a.severity])[0];
      if (!worst) {
        const noLoans = item.area === "Borrowing" && data.debt_assessment?.over_indebtedness.status === "no_debt";
        return { tone: "good", question: item.question, answer: "Yes", detail: noLoans ? "No loans recorded" : item.fine };
      }
      const detail = capitalize(say(plural(worst.detected_pattern)).split(/;\s*/)[0]);
      return worst.severity === "high"
        ? { tone: "danger", question: item.question, answer: "No", detail }
        : { tone: "warning", question: item.question, answer: "Watch", detail };
    });
  }, [data, say]);

  const riskCategories = useMemo(
    () => Object.entries(data?.risk_aggregation.category_points ?? {}).sort((a, b) => b[1] - a[1]),
    [data],
  );
  const severityRank = { high: 0, medium: 1, low: 2 };
  const sortedSignals = [...(data?.signals ?? [])].sort((a, b) => severityRank[a.severity] - severityRank[b.severity]);
  // Same flagged checks as "What to do now", minus the unscored record check.
  const flaggedRatios = data?.signals.filter((signal) => signal.category !== "Record check").length ?? 0;

  const tabs: { key: ExploreTab; label: string; badge?: string; tone?: string }[] = data ? [
    { key: "trends", label: "Monthly trends" },
    { key: "ratios", label: termText("Ratios"), badge: flaggedRatios ? `${flaggedRatios} flagged` : undefined, tone: flaggedRatios ? "warning" : undefined },
    { key: "method", label: "How scoring works" },
  ] : [];
  const activeTab = tabs.some((tab) => tab.key === exploreTab) ? exploreTab : "trends";

  return (
    <div className="page-stack risk-dashboard-page">
      <PageHeading
        eyebrow="WORKSPACE / FINANCIAL HEALTH"
        title="Financial Health"
        description="How the business is doing, what to watch, and where to dig deeper."
        action={
          <button className="button button-secondary" type="button" disabled={loading || refreshing} onClick={() => { clearGetCache(); setRefreshKey((value) => value + 1); }}>
            <RefreshCw size={16} className={refreshing ? "spin" : undefined} /> {loading ? "Analyzing…" : refreshing ? "Updating…" : "Refresh"}
          </button>
        }
      />

      {error ? <Notice kind="error">{error}</Notice> : null}
      {loading || loadedBusinessId.current !== businessId ? <RiskDashboardLoading /> : null}

      {!loading && loadedBusinessId.current === businessId && data ? (
        <>
          <section className={`surface health-card health-${scoreTone(data.overall_health)}`}>
            <div className="health-verdict">
              <span className="eyebrow">OVERALL HEALTH</span>
              <h2>{data.overall_health}</h2>
              <p>{healthHeadline(data)}</p>
              <div className="health-score" title="0 is best, 100 is worst. See How scoring works in the full analysis.">
                <div className="health-score-row">
                  <span>Risk score</span>
                  <strong>{data.overall_risk_score}<small>/100</small></strong>
                </div>
                <span className="risk-score-meter" role="img" aria-label={`Risk score ${data.overall_risk_score} out of 100, lower is better`}>
                  <span className="risk-score-marker" style={{ left: `${Math.min(100, Math.max(0, data.overall_risk_score))}%` }} />
                </span>
                <span className="risk-score-scale" aria-hidden="true"><span>Healthy</span><span>Attention</span><span>At risk</span></span>
              </div>
            </div>
            <ul className="health-checks">
              {questions.map((item) => (
                <li className={`health-check health-check-${item.tone}`} key={item.question}>
                  <div>
                    <strong>{item.question}</strong>
                    <small>{item.detail.charAt(0).toUpperCase() + item.detail.slice(1)}</small>
                  </div>
                  <span className="health-pill">{item.answer}</span>
                </li>
              ))}
            </ul>
          </section>

          <section className="surface risk-attention">
            <div className="risk-section-head">
              <h2>What to do now</h2>
              {sortedSignals.length ? <span className="risk-signal-count">{sortedSignals.length}</span> : null}
            </div>
            {sortedSignals.length > 0 ? (
              <>
                <ul className="risk-todos">
                  {(showAllTodos ? sortedSignals : sortedSignals.slice(0, 3)).map((signal) => <TodoItem key={`${signal.category}-${signal.metric}`} signal={signal} />)}
                </ul>
                {sortedSignals.length > 3 ? (
                  <button className="entry-link" type="button" onClick={() => setShowAllTodos((all) => !all)}>
                    {showAllTodos ? "Show fewer" : `Show all ${sortedSignals.length}`}
                  </button>
                ) : null}
              </>
            ) : (
              <p className="risk-signals-clear"><CheckCircle2 size={18} /> Nothing to do right now. Keep recording your entries.</p>
            )}
          </section>

          <button className="risk-analysis-toggle" type="button" aria-expanded={analysisOpen} onClick={toggleAnalysis}>
            <span>
              <strong>{analysisOpen ? "Hide full analysis" : "See full analysis"}</strong>
              <small>Monthly trends, health checks, borrowing and how the score works</small>
            </span>
            <ChevronDown size={18} />
          </button>

          {analysisOpen ? (
          <section className="surface risk-explore">
            <div className="risk-tabs" role="tablist" aria-label="Detailed analysis">
              {tabs.map((tab) => (
                <button
                  key={tab.key}
                  id={`risk-tab-${tab.key}`}
                  className={`risk-tab${activeTab === tab.key ? " risk-tab-active" : ""}`}
                  type="button"
                  role="tab"
                  aria-selected={activeTab === tab.key}
                  aria-controls="risk-tab-panel"
                  onClick={() => setExploreTab(tab.key)}
                >
                  {tab.label}
                  {tab.badge ? <span className={`risk-tab-badge${tab.tone ? ` risk-tab-badge-${tab.tone}` : ""}`}>{tab.badge}</span> : null}
                </button>
              ))}
            </div>

            <div className="risk-tab-panel" id="risk-tab-panel" role="tabpanel" aria-labelledby={`risk-tab-${activeTab}`}>
              {activeTab === "trends" ? (
                <>
                  <p className="hc-waiting">Money in, profit and day-to-day cash for each finished month.</p>
                  <RecentTrendsChart points={data.monthly_history ?? []} />
                </>
              ) : null}

              {activeTab === "ratios" ? (() => {
                const ratios = data.ratio_framework.ratios;
                const ready = ratios.filter((ratio) => ratio.value !== null && ratio.status !== "unavailable");
                const waiting = ratios.filter((ratio) => !ready.includes(ratio));
                const rank: Record<string, number> = { red: 0, yellow: 1, baseline_building: 2, green: 3 };
                const ordered = [...ready].sort((a, b) => (rank[a.status] ?? 4) - (rank[b.status] ?? 4));
                // Sales trend is not a ratio, but it answers the fifth question, so it gets a row too.
                const salesChange = data.trends.revenue_change_pct === null ? null : Number(data.trends.revenue_change_pct);
                const salesStatus = salesChange === null ? null : salesChange <= -15 ? "red" : salesChange <= -5 ? "yellow" : "green";
                const extras = EXTRA_CHECKS.map((check) => {
                  const signal = data.signals.find((item) => item.metric === check.metric);
                  const status = signal ? (signal.severity === "high" ? "red" : "yellow") : "green";
                  const value = signal && check.unit ? `${fixed(Number(signal.value), check.unit === " days" ? 0 : 1)}${check.unit}` : "";
                  return { ...check, status, value, detail: signal ? capitalize(say(plural(signal.detected_pattern))) + "." : check.ok };
                });
                const count = (status: string) => ready.filter((ratio) => ratio.status === status).length + (salesStatus === status ? 1 : 0) + extras.filter((check) => check.status === status).length;
                const tally = [
                  { key: "red", label: plain ? "need action" : "act", value: count("red") },
                  { key: "yellow", label: plain ? "to keep an eye on" : "watch", value: count("yellow") },
                  { key: "green", label: plain ? "good" : "within range", value: count("green") + count("baseline_building") },
                  { key: "muted", label: plain ? "waiting for data" : "not yet available", value: waiting.length + (salesStatus === null ? 1 : 0) },
                ].filter((item) => item.value > 0);
                return (
                  <>
                    <div className="hc-tally">
                      {tally.map((item) => (
                        <span className={`hc-tally-item hc-tally-${item.key}`} key={item.key}><strong>{item.value}</strong> {item.label}</span>
                      ))}
                    </div>
                    {ordered.length ? HEALTH_AREAS.map((group) => {
                      const inGroup = ordered.filter((ratio) => RATIO_AREA[ratio.key] === group.area);
                      if (group.area === "Sales trend") {
                        if (salesChange === null || salesStatus === null) return null;
                        return (
                          <section className="hc-group" key={group.area}>
                            <h4 className="hc-group-title">{group.question}</h4>
                            <div className="hc-list">
                              <div className={`hc-row hc-${salesStatus}`}>
                                <div className="hc-toggle hc-static">
                                  <span className="hc-name">
                                    <strong>Sales, last 3 months vs the 3 before</strong>
                                    <small>{salesChange >= 0 ? `Sales are up ${fixed(salesChange, 1)}%.` : `Sales are down ${fixed(Math.abs(salesChange), 1)}%.`} Healthy unless down 5% or more.</small>
                                  </span>
                                  <span className="hc-value">{salesChange > 0 ? "+" : ""}{fixed(salesChange, 1)}%</span>
                                  <span className={`ratio-status ratio-status-${salesStatus}`}>{plain ? PLAIN_STATUS[salesStatus] : ratioStatusLabel(salesStatus)}</span>
                                  <span className="hc-chevron" aria-hidden="true" />
                                </div>
                              </div>
                            </div>
                          </section>
                        );
                      }
                      const groupExtras = extras.filter((check) => check.area === group.area);
                      if (!inGroup.length && !groupExtras.length) return null;
                      return (
                      <section className="hc-group" key={group.area}>
                      <h4 className="hc-group-title">{group.question}</h4>
                      <div className="hc-list">
                        {inGroup.map((ratio) => {
                          const open = selectedRatioKey === ratio.key;
                          const format = (value: number) => (plain && ratio.unit === "x" ? fixed(value) : formatRatioNumber(value, ratio.unit));
                          const own = ratio.comparison_type === "own_baseline" && ratio.comparison_value !== null ? Number(ratio.comparison_value) : null;
                          const explain = PLAIN_RATIO[ratio.key];
                          return (
                            <div className={`hc-row hc-${ratio.status}${open ? " hc-row-open" : ""}`} key={ratio.key}>
                              <button className="hc-toggle" type="button" aria-expanded={open} onClick={() => setSelectedRatioKey(open ? "" : ratio.key)}>
                                <span className="hc-name">
                                  <strong>{termText(ratio.label)}</strong>
                                  <small>
                                    {plain && explain
                                      ? explain(Number(ratio.value))
                                      : `${plainGuide(ratio, format)}${own !== null ? ` · your average ${format(own)}` : ""}`}
                                  </small>
                                </span>
                                <span className="hc-value">{format(Number(ratio.value))}</span>
                                <span className={`ratio-status ratio-status-${ratio.status}`}>{plain ? PLAIN_STATUS[ratio.status] : ratioStatusLabel(ratio.status)}</span>
                                <ChevronDown size={16} className="hc-chevron" />
                              </button>
                              {open ? <div className="hc-detail"><RatioGauge ratio={ratio} compact /></div> : null}
                            </div>
                          );
                        })}
                        {groupExtras.map((check) => (
                          <div className={`hc-row hc-${check.status}`} key={check.metric}>
                            <div className="hc-toggle hc-static">
                              <span className="hc-name">
                                <strong>{check.name}</strong>
                                <small>{check.detail}</small>
                              </span>
                              <span className="hc-value">{check.value}</span>
                              <span className={`ratio-status ratio-status-${check.status}`}>{plain ? PLAIN_STATUS[check.status as FinancialRatio["status"]] : ratioStatusLabel(check.status as FinancialRatio["status"])}</span>
                              <span className="hc-chevron" aria-hidden="true" />
                            </div>
                          </div>
                        ))}
                      </div>
                      </section>
                      );
                    }) : (
                      <div className="chart-empty-state">Health checks appear after your first complete month.</div>
                    )}
                    {waiting.length || salesStatus === null ? (
                      <p className="hc-waiting">
                        <strong>{plain ? "Waiting for more history:" : "Not yet available:"}</strong> {[...waiting.map((ratio) => termText(ratio.label)), ...(salesStatus === null ? ["Sales trend (needs 6 complete months)"] : [])].join(" · ")}
                      </p>
                    ) : null}
                    <details className="hc-about">
                      <summary>About these checks</summary>
                      <small>
                        {plain
                          ? `Based on ${data.ratio_framework.completed_months} complete ${data.ratio_framework.completed_months === 1 ? "month" : "months"} since you started. Healthy levels come from the FINEXT guide, not official Cambodian figures. After six months, each check is also compared with your own usual level.`
                          : say(`${data.ratio_framework.completed_months} complete month(s) since setup. Thresholds come from the FINEXT guide, not validated Cambodia-specific benchmarks.${!data.ratio_framework.quarterly_review_available ? " Quarterly ratios appear after three complete months." : ""} DSCR uses quarterly EBITDA ÷ scheduled principal plus interest.`)}
                      </small>
                    </details>
                  </>
                );
              })() : null}


              {activeTab === "method" ? (
                <>
                {riskCategories.length > 0 ? (
                  <div className="risk-score-build risk-score-build-compact">
                    <div className="risk-score-build-head">
                      <span>What makes up the score</span>
                      <small>{riskCategories.map(([category, points]) => `${say(category)} +${points * 10}`).join(" · ")}</small>
                    </div>
                    <div className="risk-score-build-track" role="img" aria-label={`Risk score ${data.overall_risk_score}: ${riskCategories.map(([category, points]) => `${say(category)} ${points * 10}`).join(", ")}`}>
                      {riskCategories.map(([category, points]) => (
                        <span
                          key={category}
                          className={`risk-score-segment risk-points-${points}`}
                          style={{ width: `${Math.min(points * 10, 100)}%` }}
                          title={`${say(category)}: +${points * 10}`}
                        />
                      ))}
                    </div>
                    <div className="risk-score-build-scale" aria-hidden="true">
                      <span style={{ left: "0%" }}>0</span>
                      <span style={{ left: "20%" }}>20 · Needs attention</span>
                      <span style={{ left: "60%" }}>60 + a red · At risk</span>
                      <span style={{ left: "100%" }}>100</span>
                    </div>
                  </div>
                ) : null}
                <div className="risk-rule-list">
                  <div className="risk-rule-item">
                    <strong>How the score adds up</strong>
                    <p className="rule-note rule-note-top">Each question adds points from its worst check: <b>green 0</b>, <b>yellow 20</b>, <b>red 30</b>.</p>
                    <div className="rule-table rule-table-score" role="table">
                      <div className="rule-row rule-head" role="row">
                        <span role="columnheader">Total score</span>
                        <span role="columnheader">Result</span>
                      </div>
                      <div className="rule-row" role="row"><span role="cell">Under 20</span><span role="cell" className="rule-green">Healthy</span></div>
                      <div className="rule-row" role="row"><span role="cell">20 or more</span><span role="cell" className="rule-yellow">Needs Attention</span></div>
                      <div className="rule-row" role="row"><span role="cell">60 or more, with at least one red</span><span role="cell" className="rule-red">At Risk</span></div>
                    </div>
                    <p className="rule-note">It is a checklist, not a prediction.</p>
                  </div>
                  <div className="risk-rule-item">
                    <strong>What counts as normal</strong>
                    <ul className="rule-steps">
                      <li><b>First 6 complete months:</b> FINEXT's guide levels (open any check on the Health checks tab to see them).</li>
                      <li><b>From month 7:</b> the 7 ratios on the Health checks tab are compared with the business's own average of the last 3 periods. 10% worse is yellow, 20% worse is red.</li>
                      <li>A ratio that is still good by the guide can only go to yellow, never red.</li>
                      <li>The other checks always use the guide: cash left (under 1 month), customers owing (30+ days), supplier bills (45+ days), debts larger than everything owned, and sales down 5%+ over 3 months.</li>
                    </ul>
                    <p className="rule-note">Example: a café that always spends about half its sales on running costs is above the guide, but that is normal for it, so it shows as good.</p>
                  </div>
                </div>
                </>
              ) : null}
            </div>
          </section>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
