import { useEffect, useMemo, useState } from "react";
import { Activity, AlertTriangle, CheckCircle2, RefreshCw, ShieldAlert } from "lucide-react";

import { api, type FinancialRatio, type LoanScenarioAssessment, type RiskAnalysis, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
import DebtPanel from "../components/DebtPanel";
import LoadingState from "../components/LoadingState";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";

interface RiskDashboardPageProps {
  businessId: UUID;
}

function money(value: string | number | undefined): string {
  const numeric = Number(value ?? 0);
  return numeric.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function percent(value: string | number | undefined): string {
  const numeric = Number(value ?? 0);
  return `${numeric.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%`;
}

function ratioValue(ratio: FinancialRatio): string {
  if (ratio.value === null) return "Not available";
  const value = Number(ratio.value);
  const formatted = value.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return ratio.unit === "%" ? `${formatted}%` : ratio.unit === "days" ? `${formatted} days` : `${formatted}x`;
}

function ratioStatusLabel(status: FinancialRatio["status"]): string {
  if (status === "red") return "Act";
  if (status === "yellow") return "Watch";
  if (status === "green") return "Within range";
  if (status === "baseline_building") return "Building baseline";
  return "Not yet available";
}

function signalValue(metric: string, value: string | number): string {
  if (metric.endsWith("_pct")) return `${Number(value).toFixed(2)}%`;
  if (metric === "negative_operating_cash_flow_streak") return `${value} months`;
  return money(value);
}

function zoneWord(zone: string): string {
  if (zone === "red") return "act";
  if (zone === "yellow") return "watch";
  if (zone === "green") return "within range";
  return "not available";
}

function scoreTone(label: string) {
  if (label === "Healthy") return "status-good";
  if (label === "Needs Attention") return "status-warning";
  return "status-danger";
}

function readinessTone(label: string) {
  if (label === "High") return "status-good";
  if (label === "Moderate") return "status-warning";
  return "status-danger";
}

export default function RiskDashboardPage({ businessId }: RiskDashboardPageProps) {
  const [data, setData] = useState<RiskAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [proposedAmount, setProposedAmount] = useState("");
  const [proposedMonthlyPayment, setProposedMonthlyPayment] = useState("");
  const [scenario, setScenario] = useState<LoanScenarioAssessment | null>(null);
  const [scenarioLoading, setScenarioLoading] = useState(false);
  const [scenarioError, setScenarioError] = useState<string | null>(null);
  const [selectedRiskCategory, setSelectedRiskCategory] = useState<string | null>(null);
  const [selectedRatioKey, setSelectedRatioKey] = useState("");

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(null);
    setScenario(null);
    setScenarioError(null);

    api.getRiskAnalysis(businessId)
      .then((result) => {
        if (!current) return;
        setData(result);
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

  async function assessScenario() {
    setScenarioLoading(true);
    setScenarioError(null);
    setScenario(null);
    try {
      const result = await api.assessLoanScenario(businessId, {
        proposed_amount: proposedAmount,
        proposed_monthly_payment: proposedMonthlyPayment,
      });
      setScenario(result);
    } catch (cause) {
      setScenarioError(describeError(cause));
    } finally {
      setScenarioLoading(false);
    }
  }

  const metrics = useMemo(() => {
    if (!data) return [];
    return [
      { label: "Gross profit margin", value: percent(data.metrics.gross_profit_margin), note: "Profitability" },
      { label: "Net profit margin", value: percent(data.metrics.net_profit_margin), note: "Profitability" },
      { label: "Current ratio", value: data.metrics.current_ratio === null ? "N/A" : money(data.metrics.current_ratio), note: "Liquidity" },
      { label: "Debt-to-equity", value: money(data.metrics.debt_to_equity_ratio), note: "Debt" },
      { label: "Working capital", value: money(data.metrics.working_capital), note: "Working capital" },
      { label: "Operating cash flow", value: money(data.metrics.operating_cash_flow), note: "Cash flow" },
    ];
  }, [data]);

  const riskCategories = useMemo(
    () => Object.entries(data?.risk_aggregation.category_points ?? {}).sort((a, b) => b[1] - a[1]),
    [data],
  );
  const selectedRatio = data?.ratio_framework.ratios.find((ratio) => ratio.key === selectedRatioKey)
    ?? data?.ratio_framework.ratios[0];
  const filteredSignals = selectedRiskCategory
    ? data?.signals.filter((signal) => signal.category === selectedRiskCategory) ?? []
    : data?.signals ?? [];

  const ratioChartScale = useMemo(() => {
    if (!selectedRatio) return null;
    const values = [
      Number(selectedRatio.value ?? 0),
      Number(selectedRatio.benchmark),
      Number(selectedRatio.yellow),
      Number(selectedRatio.red),
      ...(selectedRatio.comparison_value === null ? [] : [Number(selectedRatio.comparison_value)]),
    ];
    const minimum = Math.min(0, ...values);
    const maximum = Math.max(0, ...values);
    const padding = Math.max((maximum - minimum) * 0.12, 0.5);
    return { minimum: minimum - padding, maximum: maximum + padding };
  }, [selectedRatio]);

  return (
    <div className="page-stack">
      <PageHeading
        eyebrow="WORKSPACE / RISK & PATTERN ANALYSIS"
        title="Financial health dashboard"
        description="Review rule-based financial health, ratio thresholds, and early-warning signals from your recorded transactions, each with a suggested next step."
        action={
          <button className="button button-secondary" type="button" disabled={loading} onClick={() => setRefreshKey((value) => value + 1)}>
            <RefreshCw size={16} /> {loading ? "Analyzing…" : "Run analysis"}
          </button>
        }
      />

      {error ? <Notice kind="error">{error}</Notice> : null}
      {loading ? <LoadingState label="Loading risk analysis" /> : null}

      {!loading && data ? (
        <>
          <section className={`surface risk-summary ${scoreTone(data.overall_health)}`}>
            <div className="summary-icon"><ShieldAlert size={25} /></div>
            <div className="summary-copy">
              <span className="eyebrow">CURRENT FINANCIAL HEALTH</span>
              <h2>{data.overall_health}</h2>
              <p>
                {data.signals.length > 0
                  ? `${data.signals.length} current or persistent risk signal(s) detected.`
                  : "No current threshold breaches detected."}
                {" "}Severity-weighted indicator score: {data.overall_risk_score}/100.
              </p>
              {Object.keys(data.risk_aggregation.category_points).length > 0 ? (
                <small className="risk-score-breakdown">
                  {Object.entries(data.risk_aggregation.category_points)
                    .map(([category, points]) => `${category}: ${points} pts`)
                    .join(" · ")}
                </small>
              ) : null}
            </div>
            <span className={`status-pill ${scoreTone(data.overall_health)}`}>{data.overall_health}</span>
          </section>

          <div className="risk-chart-grid">
            <section className="surface risk-chart-panel">
              <div className="section-title-row">
                <div className="section-icon"><Activity size={17} /></div>
                <div>
                  <h2>Risk score by category</h2>
                  <p>Severity-weighted points in the current assessment. Select a category to filter its signals.</p>
                </div>
              </div>
              {riskCategories.length > 0 ? (
                <>
                  <div className="risk-category-chart" role="group" aria-label="Risk points by category">
                    {riskCategories.map(([category, points]) => {
                      const maximum = Math.max(...riskCategories.map(([, score]) => score), 1);
                      const selected = selectedRiskCategory === category;
                      return (
                        <button
                          className={`risk-category-bar${selected ? " risk-category-bar-selected" : ""}`}
                          key={category}
                          type="button"
                          aria-pressed={selected}
                          onClick={() => setSelectedRiskCategory(selected ? null : category)}
                        >
                          <span className="risk-category-label">{category}</span>
                          <span className="risk-category-track">
                            <span style={{ width: `${(points / maximum) * 100}%` }} />
                          </span>
                          <strong>{points} pts</strong>
                        </button>
                      );
                    })}
                  </div>
                  <small className="risk-chart-note">
                    Scores are a rule-based heuristic, not a probability. Categories with no detected points are not shown.
                  </small>
                </>
              ) : (
                <div className="chart-empty-state">No category points in the current assessment.</div>
              )}
            </section>

            <section className="surface risk-chart-panel">
              <div className="section-title-row">
                <div className="section-icon"><Activity size={17} /></div>
                <div>
                  <h2>Explore a financial ratio</h2>
                  <p>Compare the current value with guide thresholds and, when available, your own baseline.</p>
                </div>
              </div>
              {data.ratio_framework.ratios.length > 0 ? (
                <>
                  <label className="field risk-chart-select">
                    <span>Select ratio</span>
                    <select value={selectedRatio?.key ?? ""} onChange={(event) => setSelectedRatioKey(event.target.value)}>
                      {data.ratio_framework.ratios.map((ratio) => (
                        <option key={ratio.key} value={ratio.key}>{ratio.label}</option>
                      ))}
                    </select>
                  </label>
                  {selectedRatio?.value !== null && selectedRatio && ratioChartScale ? (
                    <>
                      <div className="ratio-chart-value">
                        <strong>{ratioValue(selectedRatio)}</strong>
                        <span className={`ratio-status ratio-status-${selectedRatio.status}`}>{ratioStatusLabel(selectedRatio.status)}</span>
                      </div>
                      <div
                        className="ratio-threshold-chart"
                        role="img"
                        aria-label={`${selectedRatio.label}: current ${ratioValue(selectedRatio)}, reference ${selectedRatio.benchmark}${selectedRatio.unit}, watch threshold ${selectedRatio.yellow}${selectedRatio.unit}, act threshold ${selectedRatio.red}${selectedRatio.unit}${selectedRatio.comparison_value === null ? "" : `, own baseline ${selectedRatio.comparison_value}${selectedRatio.unit}`}`}
                      >
                        {[
                          { label: "Guide reference", value: Number(selectedRatio.benchmark), className: "ratio-marker-reference" },
                          { label: "Watch", value: Number(selectedRatio.yellow), className: "ratio-marker-watch" },
                          { label: "Act", value: Number(selectedRatio.red), className: "ratio-marker-act" },
                          ...(selectedRatio.comparison_type === "own_baseline" && selectedRatio.comparison_value !== null
                            ? [{ label: "Own baseline", value: Number(selectedRatio.comparison_value), className: "ratio-marker-own" }]
                            : []),
                        ].map((marker) => {
                          const range = ratioChartScale.maximum - ratioChartScale.minimum;
                          const position = Math.min(100, Math.max(0, ((marker.value - ratioChartScale.minimum) / range) * 100));
                          return (
                            <span
                              className={`ratio-chart-marker ${marker.className}`}
                              key={marker.label}
                              style={{ left: `${position}%` }}
                              title={`${marker.label}: ${marker.value}${selectedRatio.unit}`}
                            />
                          );
                        })}
                        {selectedRatio.value !== null ? (
                          <span
                            className={`ratio-chart-marker ratio-marker-current ratio-marker-${selectedRatio.status}`}
                            style={{ left: `${Math.min(100, Math.max(0, ((Number(selectedRatio.value) - ratioChartScale.minimum) / (ratioChartScale.maximum - ratioChartScale.minimum)) * 100))}%` }}
                            title={`Current: ${ratioValue(selectedRatio)}`}
                          />
                        ) : null}
                      </div>
                      <div className="ratio-chart-legend">
                        <span><i className="ratio-marker-current" />Current: {ratioValue(selectedRatio)}</span>
                        <span><i className="ratio-marker-reference" />Guide: {Number(selectedRatio.benchmark).toFixed(2)}{selectedRatio.unit}</span>
                        <span><i className="ratio-marker-watch" />Watch: {Number(selectedRatio.yellow).toFixed(2)}{selectedRatio.unit}</span>
                        <span><i className="ratio-marker-act" />Act: {Number(selectedRatio.red).toFixed(2)}{selectedRatio.unit}</span>
                        {selectedRatio.comparison_type === "own_baseline" && selectedRatio.comparison_value !== null ? (
                          <span><i className="ratio-marker-own" />Own avg: {Number(selectedRatio.comparison_value).toFixed(2)}{selectedRatio.unit}</span>
                        ) : null}
                      </div>
                      <small className="risk-chart-note">
                        Threshold direction: {selectedRatio.direction === "higher" ? "higher values are generally preferable" : "lower values are generally preferable"}.
                      </small>
                    </>
                  ) : (
                    <div className="chart-empty-state">This ratio is not yet available for the current reporting period.</div>
                  )}
                </>
              ) : (
                <div className="chart-empty-state">No ratio data is available.</div>
              )}
            </section>
          </div>

          <section className="surface ratio-framework-panel">
            <div className="section-title-row">
              <div className="section-icon"><Activity size={17} /></div>
              <div>
                <h2>Financial ratio monitoring</h2>
                <p>
                  Stage: {data.ratio_framework.completed_months <= 6
                    ? "onboarding to month 6"
                    : "month 7 onward"}
                  {" · "}Primary comparison: {data.ratio_framework.comparison_primary}
                  {data.ratio_framework.comparison_secondary
                    ? ` · ${data.ratio_framework.comparison_secondary} retained as reference`
                    : ""}
                </p>
              </div>
            </div>
            <p className="ratio-framework-note">
              {data.ratio_framework.completed_months} complete month(s) since setup. Threshold references are from your supplied FINEXT guide and are not independently validated Cambodia-specific industry benchmarks.
              {!data.ratio_framework.quarterly_review_available
                ? " Quarterly review ratios become available after the first three complete months."
                : ""}
            </p>
            <div className="ratio-table-wrap">
              <table className="ratio-table">
                <thead>
                  <tr>
                    <th scope="col">Ratio</th>
                    <th scope="col">Actual</th>
                    <th scope="col">Cadence</th>
                    <th scope="col">Comparison</th>
                    <th scope="col">Guide benchmark</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {data.ratio_framework.ratios.map((ratio) => (
                    <tr key={ratio.key}>
                      <th scope="row">{ratio.label}</th>
                      <td>{ratioValue(ratio)}</td>
                      <td>{ratio.frequency}{ratio.period ? ` · ${ratio.period.slice(0, 7)}` : ""}</td>
                      <td>
                        {ratio.comparison_type === "own_baseline" && ratio.comparison_value !== null
                          ? `Own avg ${Number(ratio.comparison_value).toFixed(2)}${ratio.unit} (${ratio.baseline_periods} periods)`
                          : ratio.comparison_type === "baseline_building"
                            ? "Own baseline developing"
                            : ratio.comparison_type === "industry_reference_while_baseline_builds"
                              ? `Reference ${Number(ratio.benchmark).toFixed(2)}${ratio.unit} (own baseline developing)`
                              : `Reference ${Number(ratio.benchmark).toFixed(2)}${ratio.unit}`}
                      </td>
                      <td>
                        {ratio.unit === "%" ? `${Number(ratio.benchmark).toFixed(1)}%` : `${Number(ratio.benchmark).toFixed(2)}${ratio.unit}`}
                        {" · watch "}
                        {ratio.unit === "%" ? `${Number(ratio.yellow).toFixed(1)}%` : `${Number(ratio.yellow).toFixed(2)}${ratio.unit}`}
                        {" · act "}
                        {ratio.unit === "%" ? `${Number(ratio.red).toFixed(1)}%` : `${Number(ratio.red).toFixed(2)}${ratio.unit}`}
                      </td>
                      <td><span className={`ratio-status ratio-status-${ratio.status}`}>{ratioStatusLabel(ratio.status)}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <small className="ratio-framework-note">
              Interest coverage uses quarterly EBIT ÷ recorded interest expense. DSCR uses quarterly EBITDA ÷ the principal scheduled on each loan's term plus interest, so a missed repayment lowers it.
            </small>
          </section>

          {data.debt_assessment ? <DebtPanel debt={data.debt_assessment} /> : null}

          {data.loan_readiness ? (
            <section className="surface loan-panel">
              <div className="section-title-row">
                <div className="section-icon"><ShieldAlert size={17} /></div>
                <div>
                  <h2>Financing readiness indicators</h2>
                  <p>Financing suitability based on debt pressure, liquidity, and repayment capacity.</p>
                </div>
              </div>
              <div className="loan-summary-row">
                <div>
                  <span className="eyebrow">READINESS SCORE</span>
                  <strong>{data.loan_readiness.score}/100</strong>
                </div>
                <div>
                  <span className="eyebrow">READINESS LEVEL</span>
                  <span className={`status-pill ${readinessTone(data.loan_readiness.readiness_level)}`}>
                    {data.loan_readiness.readiness_level}
                  </span>
                </div>
              </div>
              <div
                className="loan-readiness-chart"
                role="progressbar"
                aria-label="Loan readiness score"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={data.loan_readiness.score}
                aria-valuetext={`${data.loan_readiness.readiness_level} readiness, ${data.loan_readiness.score} out of 100`}
              >
                <div className="loan-readiness-track">
                  <span
                    className="loan-readiness-marker"
                    style={{ left: `${Math.min(100, Math.max(0, data.loan_readiness.score))}%` }}
                  />
                </div>
                <div className="loan-readiness-labels">
                  <span className={data.loan_readiness.readiness_level === "Low" ? "loan-readiness-current" : ""}>Low <small>0–44</small></span>
                  <span className={data.loan_readiness.readiness_level === "Moderate" ? "loan-readiness-current" : ""}>Moderate <small>45–69</small></span>
                  <span className={data.loan_readiness.readiness_level === "High" ? "loan-readiness-current" : ""}>High <small>70–100</small></span>
                </div>
              </div>
              <p className="loan-note">{data.loan_readiness.summary}</p>
              {data.loan_readiness.repayment_capacity ? (
                <div className="risk-metric-grid">
                  <div className="surface risk-metric-card">
                    <span className="eyebrow">Average monthly operating cash flow</span>
                    <strong>
                      {data.loan_readiness.repayment_capacity.monthly_cash_generation === null
                        ? "N/A"
                        : money(data.loan_readiness.repayment_capacity.monthly_cash_generation)}
                    </strong>
                    <small>
                      {data.loan_readiness.repayment_capacity.months_used >= 3
                        ? `Latest ${data.loan_readiness.repayment_capacity.months_used} completed months`
                        : "At least three completed months are needed"}
                    </small>
                  </div>
                </div>
              ) : null}
              {data.loan_readiness.key_factors.length > 0 ? (
                <ul className="loan-factor-list">
                  {data.loan_readiness.key_factors.map((factor) => (
                    <li key={factor}>{factor}</li>
                  ))}
                </ul>
              ) : null}
              <div className="loan-scenario">
                <div>
                  <h3 className="risk-subheading">Explore a proposed repayment</h3>
                  <p className="loan-note">
                    Compare a proposed monthly payment with recent operating cash flow. This is an educational scenario, not loan approval.
                  </p>
                </div>
                <div className="loan-scenario-inputs">
                  <label className="field">
                    <span>Proposed loan amount</span>
                    <input min="0.01" required step="0.01" type="number" value={proposedAmount} onChange={(event) => setProposedAmount(event.target.value)} />
                  </label>
                  <label className="field">
                    <span>Proposed monthly payment</span>
                    <input min="0.01" required step="0.01" type="number" value={proposedMonthlyPayment} onChange={(event) => setProposedMonthlyPayment(event.target.value)} />
                  </label>
                  <button className="button button-secondary" disabled={scenarioLoading || !proposedAmount || !proposedMonthlyPayment} onClick={assessScenario} type="button">
                    {scenarioLoading ? "Checking…" : "Check scenario"}
                  </button>
                </div>
                {scenarioError ? <Notice kind="error">{scenarioError}</Notice> : null}
                {scenario ? (
                  <div className={`loan-scenario-result ${scenario.assessment === "Strained" ? "scenario-strained" : ""}`}>
                    <strong>{scenario.available ? scenario.assessment : "More history needed"}</strong>
                    {scenario.available ? (
                      <p>
                        Proposed amount: {money(scenario.proposed_amount)} ·
                        {" "}average monthly operating cash flow: {money(scenario.monthly_operating_cash_flow)} ·
                        {" "}remaining after proposed payment: {money(scenario.remaining_monthly_cash_flow)}
                        {scenario.payment_coverage_ratio !== null && scenario.payment_coverage_ratio !== undefined
                          ? ` · payment coverage: ${money(scenario.payment_coverage_ratio)}x`
                          : ""}
                      </p>
                    ) : null}
                    {scenario.available && scenario.debt_after_loan ? (
                      <p>
                        <strong>{scenario.debt_after_loan.verdict}.</strong>{" "}
                        After this loan: debt-to-equity {scenario.debt_after_loan.after.debt_to_equity ?? "—"}× ({zoneWord(scenario.debt_after_loan.zones.debt_to_equity)}),
                        {" "}debt-to-asset {scenario.debt_after_loan.after.debt_to_asset ?? "—"}% ({zoneWord(scenario.debt_after_loan.zones.debt_to_asset)}),
                        {" "}debt service coverage {scenario.debt_after_loan.after.debt_service_coverage ?? "—"}× ({zoneWord(scenario.debt_after_loan.zones.debt_service_coverage)}).
                      </p>
                    ) : null}
                    <small>{scenario.message}</small>
                  </div>
                ) : null}
              </div>
            </section>
          ) : null}

          <div className="risk-metric-grid">
            {metrics.map((metric) => (
              <div className="surface risk-metric-card" key={metric.label}>
                <span className="eyebrow">{metric.note}</span>
                <strong>{metric.value}</strong>
                <small>{metric.label}</small>
              </div>
            ))}
          </div>

          <div className="risk-panel-grid">
            <section className="surface risk-panel">
              <div className="section-title-row">
                <div className="section-icon"><Activity size={17} /></div>
                <div>
                  <h2>Current risk signals</h2>
                  <p>
                    {selectedRiskCategory ? `Filtered to ${selectedRiskCategory}.` : "Detected from the active threshold rules."}
                    {selectedRiskCategory ? (
                      <button className="risk-filter-clear" type="button" onClick={() => setSelectedRiskCategory(null)}>Show all</button>
                    ) : null}
                  </p>
                </div>
              </div>

              {filteredSignals.length > 0 ? (
                <div className="risk-signal-list">
                  {filteredSignals.map((signal) => (
                    <div className="risk-signal-item" key={`${signal.category}-${signal.metric}`}>
                      <div className="risk-signal-head">
                        <strong>{signal.category}</strong>
                        <span className={`risk-severity risk-${signal.severity}`}>{signal.severity}</span>
                      </div>
                      <p>{signal.detected_pattern}</p>
                      <div className="risk-signal-meta">
                        <span>{signal.supporting_indicator}</span>
                        <span>{signal.metric}: {signalValue(signal.metric, signal.value)}</span>
                      </div>
                      <small>{signal.explanation}</small>
                      {signal.suggested_action ? <small><strong>Suggested action:</strong> {signal.suggested_action}</small> : null}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty-state compact-empty">
                  <div className="empty-icon"><CheckCircle2 size={18} /></div>
                  <h3>{selectedRiskCategory ? "No signals in this category" : "No active risk signals"}</h3>
                  <p>{selectedRiskCategory ? "Clear the category filter to see all signals." : "Current metrics remain within the configured thresholds."}</p>
                </div>
              )}
            </section>

            <section className="surface risk-panel">
              <div className="section-title-row">
                <div className="section-icon"><AlertTriangle size={17} /></div>
                <div>
                  <h2>Risk interpretation</h2>
                  <p>Guidance based on the current threshold analysis.</p>
                </div>
              </div>

              <div className="risk-rule-list">
                <div className="risk-rule-item">
                  <strong>Ratio review cadence</strong>
                  <span>Current ratio and profitability/efficiency ratios are reviewed monthly. Debt ratios and quarterly coverage are reviewed on a quarterly basis after their history requirements are met.</span>
                </div>
                <div className="risk-rule-item">
                  <strong>Cash flow</strong>
                  <span>Operating cash flow below zero</span>
                </div>
                <div className="risk-rule-item">
                  <strong>Comparison stage</strong>
                  <span>Use the guide thresholds during the first six complete months; from month seven, compare with the business’s own prior periods first and retain guide values as secondary context.</span>
                </div>
                <div className="risk-rule-item">
                  <strong>Working capital</strong>
                  <span>Working capital below zero</span>
                </div>
                <div className="risk-rule-item">
                  <strong>Persistent trends</strong>
                  <span>Revenue, cash, payables, debt, and negative operating cash flow are compared across available completed months.</span>
                </div>
                <div className="risk-rule-item">
                  <strong>Overall current risk</strong>
                  <span>Severity-weighted by distinct categories; the 0–100 score is a transparent heuristic, not a probability.</span>
                </div>
              </div>
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}
