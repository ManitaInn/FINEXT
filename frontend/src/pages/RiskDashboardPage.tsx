import { useEffect, useMemo, useState } from "react";
import { Activity, AlertTriangle, CheckCircle2, RefreshCw, ShieldAlert } from "lucide-react";

import { api, type RiskAnalysis, type UUID } from "../lib/api";
import { describeError } from "../lib/errors";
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

function scoreTone(label: string) {
  if (label === "Healthy") return "status-good";
  if (label === "Needs Attention") return "status-warning";
  return "status-danger";
}

function decisionTone(label: string) {
  if (label === "Approved") return "status-good";
  if (label === "Review") return "status-warning";
  return "status-danger";
}

export default function RiskDashboardPage({ businessId }: RiskDashboardPageProps) {
  const [data, setData] = useState<RiskAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(null);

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

  const metrics = useMemo(() => {
    if (!data) return [];
    return [
      { label: "Gross profit margin", value: percent(data.metrics.gross_profit_margin), note: "Profitability" },
      { label: "Net profit margin", value: percent(data.metrics.net_profit_margin), note: "Profitability" },
      { label: "Current ratio", value: money(data.metrics.current_ratio), note: "Liquidity" },
      { label: "Debt-to-equity", value: money(data.metrics.debt_to_equity_ratio), note: "Debt" },
      { label: "Working capital", value: money(data.metrics.working_capital), note: "Working capital" },
      { label: "Operating cash flow", value: money(data.metrics.operating_cash_flow), note: "Cash flow" },
    ];
  }, [data]);

  return (
    <div className="page-stack">
      <PageHeading
        eyebrow="WORKSPACE / RISK & PATTERN ANALYSIS"
        title="Financial health dashboard"
        description="Current risk signals generated from the platform’s rule-based financial metrics and ratio analysis."
        action={
          <button className="button button-secondary" type="button" onClick={() => setRefreshKey((value) => value + 1)}>
            <RefreshCw size={16} /> Refresh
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
              <p>{data.signals.length > 0 ? `${data.signals.length} active risk signal(s) detected.` : "No current threshold breaches detected."}</p>
            </div>
            <span className={`status-pill ${scoreTone(data.overall_health)}`}>{data.overall_health}</span>
          </section>

          {data.loan_readiness ? (
            <section className="surface loan-panel">
              <div className="section-title-row">
                <div className="section-icon"><ShieldAlert size={17} /></div>
                <div>
                  <h2>Loan readiness profile</h2>
                  <p>Financing suitability based on debt pressure, liquidity, and repayment capacity.</p>
                </div>
              </div>
              <div className="loan-summary-row">
                <div>
                  <span className="eyebrow">READINESS SCORE</span>
                  <strong>{data.loan_readiness.score}/100</strong>
                </div>
                <div>
                  <span className="eyebrow">STATUS</span>
                  <strong>{data.loan_readiness.status}</strong>
                </div>
                <div>
                  <span className="eyebrow">DECISION</span>
                  <span className={`status-pill ${decisionTone(data.loan_readiness.decision)}`}>{data.loan_readiness.decision}</span>
                </div>
              </div>
              <p className="loan-note">{data.loan_readiness.summary}</p>
              {data.loan_readiness.repayment_capacity ? (
                <div className="risk-metric-grid">
                  <div className="surface risk-metric-card">
                    <span className="eyebrow">Debt service coverage</span>
                    <strong>{money(data.loan_readiness.repayment_capacity.debt_service_coverage_ratio)}x</strong>
                    <small>Coverage ratio</small>
                  </div>
                  <div className="surface risk-metric-card">
                    <span className="eyebrow">Monthly cash generation</span>
                    <strong>{money(data.loan_readiness.repayment_capacity.monthly_cash_generation)}</strong>
                    <small>Operating cash flow / 12</small>
                  </div>
                  <div className="surface risk-metric-card">
                    <span className="eyebrow">Recommended limit</span>
                    <strong>{money(data.loan_readiness.repayment_capacity.recommended_limit)}</strong>
                    <small>Indicative facility size</small>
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
            </section>
          ) : null}

          {data.ai_prediction ? (
            <section className="surface ai-panel">
              <div className="section-title-row">
                <div className="section-icon"><Activity size={17} /></div>
                <div>
                  <h2>AI risk forecast</h2>
                  <p>Starter XGBoost prediction using the current financial metrics.</p>
                </div>
              </div>
              <div className="ai-prediction-row">
                <div>
                  <span className="eyebrow">MODEL OUTPUT</span>
                  <strong>{data.ai_prediction.prediction}</strong>
                </div>
                <div>
                  <span className="eyebrow">CONFIDENCE</span>
                  <strong>{Math.round((data.ai_prediction.confidence || 0) * 100)}%</strong>
                </div>
              </div>
              <p className="ai-note">{data.ai_prediction.message}</p>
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
                  <p>Detected from the active threshold rules.</p>
                </div>
              </div>

              {data.signals.length > 0 ? (
                <div className="risk-signal-list">
                  {data.signals.map((signal) => (
                    <div className="risk-signal-item" key={`${signal.category}-${signal.metric}`}>
                      <div className="risk-signal-head">
                        <strong>{signal.category}</strong>
                        <span className={`risk-severity risk-${signal.severity}`}>{signal.severity}</span>
                      </div>
                      <p>{signal.detected_pattern}</p>
                      <div className="risk-signal-meta">
                        <span>{signal.supporting_indicator}</span>
                        <span>{signal.metric}: {money(signal.value)}</span>
                      </div>
                      <small>{signal.explanation}</small>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty-state compact-empty">
                  <div className="empty-icon"><CheckCircle2 size={18} /></div>
                  <h3>No active risk signals</h3>
                  <p>Current metrics remain within the configured thresholds.</p>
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
                  <strong>Profitability</strong>
                  <span>Net profit margin below 5%</span>
                </div>
                <div className="risk-rule-item">
                  <strong>Liquidity</strong>
                  <span>Current ratio below 1.0</span>
                </div>
                <div className="risk-rule-item">
                  <strong>Cash flow</strong>
                  <span>Operating cash flow below zero</span>
                </div>
                <div className="risk-rule-item">
                  <strong>Debt</strong>
                  <span>Debt-to-equity above 2.0</span>
                </div>
                <div className="risk-rule-item">
                  <strong>Working capital</strong>
                  <span>Working capital below zero</span>
                </div>
              </div>
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}
