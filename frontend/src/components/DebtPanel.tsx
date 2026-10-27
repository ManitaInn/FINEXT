import { Landmark } from "lucide-react";

import type { DebtAssessment, DebtCheck, DebtZone } from "../lib/api";

const ZONE_LABEL: Record<DebtZone, string> = {
  green: "Within range",
  yellow: "Watch",
  red: "Act",
  unavailable: "Not available",
};
const ZONE_TONE: Record<DebtZone, string> = {
  green: "status-good",
  yellow: "status-warning",
  red: "status-danger",
  unavailable: "status-muted",
};

function money(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "N/A";
  return Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function checkValue(check: DebtCheck): string {
  if (check.value === null) return "—";
  if (check.unit === "money") return money(check.value);
  return `${Number(check.value).toFixed(2)}${check.unit === "%" ? "%" : "×"}`;
}

function statusTone(status: DebtAssessment["over_indebtedness"]["status"]): string {
  if (status === "over_indebted") return "status-danger";
  if (status === "approaching") return "status-warning";
  return "status-good";
}

function recommendationTone(recommendation: DebtAssessment["borrowing"]["recommendation"]): string {
  if (recommendation === "do_not_borrow") return "status-danger";
  if (recommendation === "caution") return "status-warning";
  if (recommendation === "can_borrow") return "status-good";
  return "status-muted";
}

/** Over-indebtedness tests and how much more the business could borrow. */
export default function DebtPanel({ debt }: { debt: DebtAssessment }) {
  const { over_indebtedness: status, borrowing, basis } = debt;
  const showCapacity = borrowing.recommendation === "can_borrow" || borrowing.recommendation === "caution";
  const levels = [
    { key: "comfortable", title: "Comfortable", hint: "Keeps every debt test at its benchmark", level: borrowing.capacity.comfortable },
    { key: "maximum", title: "Maximum", hint: "Stops just before any debt test reaches its watch zone", level: borrowing.capacity.maximum },
  ] as const;

  return (
    <section className="surface loan-panel debt-panel">
      <div className="section-title-row">
        <div className="section-icon"><Landmark size={17} /></div>
        <div>
          <h2>Borrowing and debt</h2>
          <p>Is the business over-indebted, and could it take on another loan?</p>
        </div>
      </div>

      <div className="debt-verdicts">
        <div className="debt-verdict">
          <span className="eyebrow">OVER-INDEBTEDNESS</span>
          <span className={`status-pill ${statusTone(status.status)}`}>{status.label}</span>
          <ul>{status.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
        </div>
        <div className="debt-verdict">
          <span className="eyebrow">SHOULD IT BORROW MORE?</span>
          <span className={`status-pill ${recommendationTone(borrowing.recommendation)}`}>{borrowing.label}</span>
          <ul>{borrowing.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
        </div>
      </div>

      <div className="debt-checks" role="table" aria-label="Over-indebtedness tests">
        {status.checks.map((check) => (
          <div className="debt-check" role="row" key={check.key}>
            <span role="cell" className="debt-check-name">{check.label}<small>{check.rule}</small></span>
            <strong role="cell">{checkValue(check)}</strong>
            <span role="cell"><span className={`status-pill ${ZONE_TONE[check.status]}`}>{ZONE_LABEL[check.status]}</span></span>
          </div>
        ))}
      </div>

      {showCapacity ? (
        <div className="debt-capacity">
          {levels.map(({ key, title, hint, level }) => (
            <div className="debt-capacity-card" key={key}>
              <span className="eyebrow">{title.toUpperCase()} NEW BORROWING</span>
              <small>{hint}</small>
              <dl>
                <div><dt>Extra monthly repayment</dt><dd>{money(level.additional_monthly_payment)}</dd></div>
                <div><dt>Extra debt in total</dt><dd>{money(level.additional_debt)}</dd></div>
              </dl>
              <table>
                <thead><tr><th>Loan term</th><th>Largest loan</th></tr></thead>
                <tbody>
                  {(["12", "24", "36"] as const).map((term) => (
                    <tr key={term}><td>{term} months</td><td>{money(level.by_term[term])}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      ) : null}

      <p className="loan-note">
        Based on the latest {basis.months_used} complete months: cash earnings (EBITDA) of {money(basis.monthly_ebitda)} a month
        against {money(basis.monthly_debt_service)} a month of scheduled loan repayments and interest; loans of {money(basis.debt)} against
        assets of {money(basis.total_assets)}. {debt.note}
      </p>
    </section>
  );
}
