import { ReceiptText, ShieldAlert, TrendingUp } from "lucide-react";

interface WelcomePageProps {
  onSetUp: () => void;
  onLogin: () => void;
  onViewPolicy: () => void;
  onViewGlossary: () => void;
}

const BENEFITS = [
  { icon: ReceiptText, label: "Record transactions" },
  { icon: TrendingUp, label: "Track your finances" },
  { icon: ShieldAlert, label: "Understand financial risks" },
];

function ShopIllustration() {
  return (
    <svg viewBox="0 0 520 420" role="img" aria-label="A small retail shop with a sales chart, a risk indicator and coins">
      <rect width="520" height="420" rx="16" fill="#E3F2FD" />
      <ellipse cx="250" cy="374" rx="215" ry="14" fill="#90CAF9" opacity=".6" />
      {/* shop */}
      <rect x="80" y="172" width="250" height="200" fill="#fff" stroke="#0D47A1" strokeWidth="3" />
      <path d="M68 172l16-64h242l16 64z" fill="#2196F3" />
      <path d="M68 172q21 26 42 0q21 26 42 0q21 26 42 0q21 26 42 0q21 26 42 0q21 26 42 0z" fill="#FFC107" />
      <rect x="140" y="126" width="80" height="24" rx="6" fill="#fff" />
      <text x="180" y="143" textAnchor="middle" fontSize="13" fontWeight="700" fill="#0D47A1" fontFamily="DM Sans, sans-serif">OPEN</text>
      <rect x="102" y="214" width="100" height="72" rx="6" fill="#E3F2FD" stroke="#0D47A1" strokeWidth="2" />
      <path d="M114 272l20-22 16 12 22-26 20 14" stroke="#2196F3" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      <rect x="230" y="214" width="70" height="158" rx="4" fill="#0D47A1" />
      <circle cx="288" cy="296" r="4" fill="#90CAF9" />
      <rect x="112" y="312" width="80" height="14" rx="3" fill="#FFC107" />
      <rect x="120" y="326" width="64" height="46" fill="#90CAF9" opacity=".5" />
      {/* profit chart card */}
      <g transform="translate(340 56)">
        <rect width="160" height="116" rx="12" fill="#fff" stroke="#90CAF9" strokeWidth="2" />
        <text x="14" y="26" fontSize="12" fontWeight="700" fill="#4F7193" fontFamily="DM Sans, sans-serif">Daily profit</text>
        <rect x="16" y="58" width="18" height="38" rx="3" fill="#90CAF9" />
        <rect x="44" y="48" width="18" height="48" rx="3" fill="#64B5F6" />
        <rect x="72" y="64" width="18" height="32" rx="3" fill="#42A5F5" />
        <rect x="100" y="38" width="18" height="58" rx="3" fill="#2196F3" />
        <rect x="128" y="28" width="18" height="68" rx="3" fill="#0D47A1" />
      </g>
      {/* risk badge */}
      <g transform="translate(350 200)">
        <rect width="146" height="58" rx="12" fill="#fff" stroke="#90CAF9" strokeWidth="2" />
        <circle cx="30" cy="29" r="13" fill="#FFC107" />
        <path d="M30 22v9M30 35v.5" stroke="#0D47A1" strokeWidth="3" strokeLinecap="round" />
        <text x="52" y="26" fontSize="11" fill="#4F7193" fontFamily="DM Sans, sans-serif">Risk check</text>
        <text x="52" y="44" fontSize="14" fontWeight="700" fill="#0D47A1" fontFamily="DM Sans, sans-serif">1 to review</text>
      </g>
      {/* coins */}
      <g>
        <ellipse cx="392" cy="356" rx="26" ry="8" fill="#E0A800" />
        <rect x="366" y="342" width="52" height="14" fill="#FFC107" />
        <ellipse cx="392" cy="342" rx="26" ry="8" fill="#FFD54F" />
        <ellipse cx="436" cy="364" rx="22" ry="7" fill="#E0A800" />
        <rect x="414" y="352" width="44" height="12" fill="#FFC107" />
        <ellipse cx="436" cy="352" rx="22" ry="7" fill="#FFD54F" />
      </g>
    </svg>
  );
}

export default function WelcomePage({ onSetUp, onLogin, onViewPolicy, onViewGlossary }: WelcomePageProps) {
  return (
    <main className="welcome-page">

      <div className="welcome-body">
        <section className="welcome-copy">
          <span className="eyebrow">WELCOME TO FINEXT</span>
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
          <div className="welcome-resource-links">
            <button type="button" className="link-button" onClick={onViewGlossary}>Finance glossary</button>
            <button type="button" className="link-button" onClick={onViewPolicy}>Platform policy</button>
          </div>
        </section>

        <div className="surface welcome-art">
          <ShopIllustration />
        </div>
      </div>
    </main>
  );
}