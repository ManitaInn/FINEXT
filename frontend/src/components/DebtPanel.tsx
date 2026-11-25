import type { DebtAssessment, DebtCheck, DebtZone } from "../lib/api";
import { Term, usePlainLanguage, usePlainText } from "../lib/wording";

const ZONE_LABEL: Record<DebtZone, string> = {
  green: "Within range",
  yellow: "Watch",
  red: "Act",
  unavailable: "Not available",
};
const PLAIN_ZONE_LABEL: Record<DebtZone, string> = {
  green: "Good",
  yellow: "Keep an eye on it",
  red: "Needs action",
  unavailable: "Not enough data yet",
};
const ZONE_TONE: Record<DebtZone, string> = {
  green: "status-good",
  yellow: "status-warning",
  red: "status-danger",
  unavailable: "status-muted",
};

export function money(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "N/A";
  return Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function checkValue(check: DebtCheck): string {
  if (check.value === null) return "—";
  if (check.unit === "money") return money(check.value);
  return `${Number(check.value).toFixed(2)}${check.unit === "%" ? "%" : "×"}`;
}

export function debtStatusTone(status: DebtAssessment["over_indebtedness"]["status"]): string {
  if (status === "over_indebted") return "danger";
  if (status === "approaching") return "warning";
  return "good";
}

export function borrowingTone(recommendation: DebtAssessment["borrowing"]["recommendation"]): string {
  if (recommendation === "do_not_borrow") return "danger";
  if (recommendation === "caution") return "warning";
  if (recommendation === "can_borrow") return "good";
  return "muted";
}

/** The debt tests behind the borrowing verdicts, and how they were worked out. */
export default function DebtDetails({ debt }: { debt: DebtAssessment }) {
  const { over_indebtedness: status, borrowing, basis } = debt;
  const say = usePlainText();
  const plain = usePlainLanguage();
  // When every test passes, the borrowing reason already says so; don't repeat it.
  const reasons = status.status === "healthy" ? borrowing.reasons : [...new Set([...status.reasons, ...borrowing.reasons])];

  return (
    <div className="debt-details">
      <div className="debt-checks" role="table" aria-label="Debt checks">
        {status.checks.map((check) => (
          <div className="debt-check" role="row" key={check.key}>
            <span role="cell" className="debt-check-name"><Term>{check.label}</Term><small>{say(check.rule)}</small></span>
            <strong role="cell">{checkValue(check)}</strong>
            <span role="cell"><span className={`status-pill ${ZONE_TONE[check.status]}`}>{plain ? PLAIN_ZONE_LABEL[check.status] : ZONE_LABEL[check.status]}</span></span>
          </div>
        ))}
      </div>
      {reasons.length ? (
        <ul className="loan-factor-list">
          {reasons.map((reason) => <li key={reason}>{say(reason)}</li>)}
        </ul>
      ) : null}
      <p className="loan-note">
        {basis.monthly_ebitda !== null
          ? say(`Based on your last ${basis.months_used} complete months: about ${money(basis.monthly_ebitda)} a month earned from day-to-day running, and ${money(basis.monthly_debt_service)} a month paid on loans. A planning guide, not a lending decision.`)
          : "A planning guide, not a lending decision."}
      </p>
    </div>
  );
}
