import { useEffect, useState } from "react";
import { Activity, ArrowLeft, ChevronDown, Database, ShieldCheck, type LucideIcon } from "lucide-react";

import { api, type PlatformPolicy } from "../lib/api";
import { describeError } from "../lib/errors";
import LoadingState from "../components/LoadingState";
import Notice from "../components/Notice";
import PageHeading from "../components/PageHeading";

interface PlatformPolicyPageProps {
  onBack?: () => void;
  backLabel?: string;
}

interface PolicyGroup {
  title: string;
  description: string;
  sectionTitles: string[];
  icon: LucideIcon;
}

const POLICY_GROUPS: PolicyGroup[] = [
  {
    title: "Data & privacy",
    description: "How business records are entered, protected, and corrected.",
    sectionTitles: ["Financial data and records", "Access, privacy, and security"],
    icon: Database,
  },
  {
    title: "Risk & AI",
    description: "How to interpret financial health, readiness, and forecast results.",
    sectionTitles: ["Risk and loan-readiness decisions", "AI use and oversight"],
    icon: Activity,
  },
  {
    title: "Purpose & accountability",
    description: "Who FINEXT serves, user responsibilities, and review requirements.",
    sectionTitles: ["Purpose and scope", "Corrections, review, and accountability", "Status and review"],
    icon: ShieldCheck,
  },
];

export default function PlatformPolicyPage({ onBack, backLabel = "Back to overview" }: PlatformPolicyPageProps) {
  const [policy, setPolicy] = useState<PlatformPolicy | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    api.getPlatformPolicy()
      .then((result) => { if (current) setPolicy(result); })
      .catch((cause: unknown) => { if (current) setError(describeError(cause)); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, []);

  const groupedSectionTitles = new Set(POLICY_GROUPS.flatMap((group) => group.sectionTitles));

  return (
    <div className="page-stack">
      <div className="policy-page-header">
        {onBack ? <button className="button button-primary policy-back-button" type="button" onClick={onBack}><ArrowLeft size={18} /> {backLabel}</button> : null}
        <PageHeading
          eyebrow="FINEXT / GOVERNANCE"
          title="Platform policy"
          description="Core safeguards and responsibilities across FINEXT’s financial and AI features."
        />
      </div>
      {error ? <Notice kind="error">{error}</Notice> : null}
      {loading ? <LoadingState label="Loading platform policy" /> : null}
      {policy ? (
        <>
          <section className="policy-banner">
            <div className="policy-banner-icon"><ShieldCheck size={21} /></div>
            <div className="policy-banner-copy">
              <div className="policy-status-line"><span>{policy.status}</span><span>Version {policy.version}</span><span>Prepared {policy.prepared_on}</span></div>
              <p>{policy.notice}</p>
            </div>
          </section>
          <div className="policy-sections">
            {POLICY_GROUPS.map((group, index) => {
              const Icon = group.icon;
              const sections = policy.sections.filter((section) => group.sectionTitles.includes(section.title));
              return (
                <details className="policy-group" key={group.title}>
                  <summary className="policy-group-summary">
                    <span className="policy-group-icon"><Icon size={19} /></span>
                    <div className="policy-group-copy">
                      <span className="eyebrow">AREA {String(index + 1).padStart(2, "0")}</span>
                      <h2>{group.title}</h2>
                      <p>{group.description}</p>
                    </div>
                    <span className="policy-group-count">{sections.length} topics</span>
                    <ChevronDown className="policy-chevron" size={20} />
                  </summary>
                  <div className="policy-group-content">
                    {sections.map((section) => (
                      <section className="policy-topic" key={section.title}>
                        <h3>{section.title}</h3>
                        <p>{section.summary}</p>
                        <ul>{section.controls.map((control) => <li key={control}>{control}</li>)}</ul>
                      </section>
                    ))}
                  </div>
                </details>
              );
            })}
            {policy.sections.some((section) => !groupedSectionTitles.has(section.title)) ? (
              <details className="policy-group">
                <summary className="policy-group-summary">
                  <span className="policy-group-icon"><ShieldCheck size={19} /></span>
                  <div className="policy-group-copy"><h2>Additional topics</h2><p>Other current policy requirements.</p></div>
                  <span className="policy-group-count">{policy.sections.filter((section) => !groupedSectionTitles.has(section.title)).length} topics</span>
                  <ChevronDown className="policy-chevron" size={20} />
                </summary>
              </details>
            ) : null}
          </div>
        </>
      ) : null}
    </div>
  );
}