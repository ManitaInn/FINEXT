import { ReceiptText, ShieldAlert, TrendingUp } from "lucide-react";

interface WelcomePageProps {
  onSetUp: () => void;
  onLogin: () => void;
}

const BENEFITS = [
  { icon: ReceiptText, label: "Record transactions" },
  { icon: TrendingUp, label: "Track your finances" },
  { icon: ShieldAlert, label: "Understand financial risks" },
];

export default function WelcomePage({ onSetUp, onLogin }: WelcomePageProps) {
  return (
    <main className="welcome-page">

      <div className="welcome-body">
        <section className="welcome-copy">
          <img className="welcome-logo" src="/finext-logo.png" alt="FINEXT" />
          <span className="eyebrow">WELCOME</span>
          <h1>Manage your business finances with less accounting complexity.</h1>
          <p className="welcome-lead">
            FINEXT helps small retail businesses record transactions, understand their financial
            position, and spot potential risks early. No accounting background needed.
          </p>

          <ul className="welcome-benefits">
            {BENEFITS.map(({ icon: Icon, label }) => (
              <li key={label}>
                <span className="section-icon"><Icon size={18} strokeWidth={1.9} /></span>
                {label}
              </li>
            ))}
          </ul>

          <button className="button button-primary welcome-cta" type="button" onClick={onSetUp}>
            Set Up My Business
          </button>
          <p className="welcome-login">
            Already have an account?{" "}
            <button type="button" className="link-button" onClick={onLogin}>Log in</button>
          </p>
        </section>

        <div className="welcome-art">
          <img src="/finext-phone-showcase.png" alt="FINEXT finance app displayed on three smartphones" />
        </div>
      </div>
    </main>
  );
}
