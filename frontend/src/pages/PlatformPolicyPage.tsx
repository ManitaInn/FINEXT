import { ArrowLeft, Building2, Calculator, Gauge, KeyRound, Lock, RotateCcw, type LucideIcon } from "lucide-react";

import PageHeading from "../components/PageHeading";

interface PlatformPolicyPageProps {
  onBack?: () => void;
  backLabel?: string;
}

interface PolicyPoint {
  icon: LucideIcon;
  title: string;
  text: string;
}

const POINTS: PolicyPoint[] = [
  {
    icon: Building2,
    title: "What FINEXT is",
    text: "A bookkeeping and financial-health tool for small businesses. FINEXT is not a bank, a lender, an accountant or a financial adviser.",
  },
  {
    icon: Calculator,
    title: "Results come from your entries",
    text: "Statements, scores and warnings are calculated only from what you record. If entries are missing or wrong, the results will be too, so check your records before you share a report.",
  },
  {
    icon: Gauge,
    title: "The health score is a guide, not a loan decision",
    text: "Labels such as Healthy or At Risk, and any borrowing estimate, help you understand your business. They are not a loan approval, a credit decision or a guarantee. Lenders make their own checks.",
  },
  {
    icon: Lock,
    title: "Your business data stays private",
    text: "Only signed-in members of your business can see its records. FINEXT does not share your data with other businesses or use it to train AI.",
  },
  {
    icon: KeyRound,
    title: "Keep your account safe",
    text: "Don't share your password. Don't enter card numbers or personal details your bookkeeping doesn't need.",
  },
  {
    icon: RotateCcw,
    title: "Fixing mistakes",
    text: "Entries are never deleted. If something is wrong, reverse the entry and record it again, so your history stays complete and easy to check.",
  },
];

export default function PlatformPolicyPage({ onBack, backLabel = "Back to overview" }: PlatformPolicyPageProps) {
  return (
    <div className="page-stack">
      <div className="policy-page-header">
        {onBack ? <button className="button button-primary policy-back-button" type="button" onClick={onBack}><ArrowLeft size={18} /> {backLabel}</button> : null}
        <PageHeading
          eyebrow="FINEXT"
          title="Terms & disclaimer"
          description="The few things to know when you use FINEXT."
        />
      </div>
      <section className="surface policy-points">
        {POINTS.map(({ icon: Icon, title, text }) => (
          <div className="policy-point" key={title}>
            <span className="policy-point-icon" aria-hidden="true"><Icon size={19} /></span>
            <div>
              <h2>{title}</h2>
              <p>{text}</p>
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}
