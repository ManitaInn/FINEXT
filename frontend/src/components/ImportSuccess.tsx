import { ArrowRight, CheckCircle2 } from "lucide-react";

import type { OpeningPosition } from "../lib/api";

const FIELDS: { key: keyof OpeningPosition; label: string }[] = [
  { key: "cash", label: "Cash on hand" },
  { key: "bank_balance", label: "Bank balance" },
  { key: "mobile_wallet_balance", label: "Mobile wallet" },
  { key: "inventory", label: "Inventory value" },
  { key: "accounts_receivable", label: "Accounts receivable" },
  { key: "fixed_assets", label: "Fixed assets" },
  { key: "outstanding_loans", label: "Outstanding loans" },
  { key: "accounts_payable", label: "Accounts payable" },
  { key: "owners_equity", label: "Owner equity" },
];

interface ImportSuccessProps {
  position: OpeningPosition;
  onContinue: () => void;
}

export default function ImportSuccess({ position, onContinue }: ImportSuccessProps) {
  return (
    <section className="surface saved-position" role="status">
      <div className="saved-position-top">
        <div>
          <span className="eyebrow">IMPORT COMPLETE</span>
          <h2>
            <CheckCircle2 size={20} style={{ verticalAlign: "-4px", marginRight: 8 }} />
            Your opening balances were imported successfully
          </h2>
        </div>
        <span className="status-pill status-good">Saved</span>
      </div>

      <div className="balance-chip-grid">
        {FIELDS.map(({ key, label }) => (
          <div className="balance-chip" key={key}>
            <span>{label}</span>
            <strong>
              {position[key] == null
                ? "0.00"
                : Number(position[key]).toLocaleString(undefined, {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  })}
            </strong>
          </div>
        ))}
      </div>

      <div className="form-actions">
        <button className="button button-primary" type="button" onClick={onContinue}>
          Go to Overview <ArrowRight size={16} />
        </button>
      </div>
    </section>
  );
}