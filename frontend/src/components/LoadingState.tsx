interface LoadingStateProps {
  label: string;
  variant?: "page" | "widget";
  /** Placeholder shaped like the content that is loading. */
  shape?: "cards" | "statement" | "list" | "form";
}

const bar = (width: string, height = 12) => <span className="loading-skeleton" style={{ width, height }} />;

function Placeholder({ shape }: { shape: NonNullable<LoadingStateProps["shape"]> }) {
  if (shape === "cards") {
    return (
      <div className="skeleton-cards">
        {[0, 1, 2, 3].map((card) => (
          <div className="skeleton-card" key={card}>
            {bar("40%", 16)}
            {[0, 1, 2, 3].map((row) => <div className="skeleton-line" key={row}>{bar(`${50 - row * 6}%`)}{bar("22%")}</div>)}
            <span className="loading-skeleton skeleton-total" />
          </div>
        ))}
      </div>
    );
  }
  if (shape === "statement") {
    return (
      <div className="skeleton-paper">
        {bar("30%", 20)}
        {bar("45%", 14)}
        <div className="skeleton-gap" />
        {Array.from({ length: 9 }, (_, row) => (
          <div className={`skeleton-line${row === 4 || row === 8 ? " skeleton-line-total" : ""}`} key={row}>{bar(`${58 - (row % 4) * 8}%`)}{bar("18%")}</div>
        ))}
      </div>
    );
  }
  if (shape === "list") {
    return (
      <div className="skeleton-list">
        {[0, 1, 2].map((row) => (
          <div className="skeleton-list-row" key={row}>
            <div>{bar("55%", 14)}{bar("30%", 10)}</div>
            {bar("70px", 14)}
          </div>
        ))}
      </div>
    );
  }
  return (
    <div className="skeleton-form">
      {bar("35%", 18)}
      {[0, 1, 2].map((row) => <div className="skeleton-form-row" key={row}>{bar("100%", 42)}{bar("100%", 42)}</div>)}
      {bar("140px", 42)}
    </div>
  );
}

export default function LoadingState({ label, variant = "widget", shape = "form" }: LoadingStateProps) {
  if (variant === "page") {
    return (
      <main className="loading-screen" aria-busy="true" aria-live="polite">
        <section className="loading-panel">
          <img className="loading-brand-mark" src="/finext-logo.png" alt="FINEXT" />
          <div className="loading-copy">
            <span className="eyebrow">FINEXT / SME FINANCE</span>
            <strong>{label}</strong>
            <span>Preparing your workspace</span>
          </div>
          <div className="loading-progress" aria-hidden="true"><span /></div>
        </section>
      </main>
    );
  }

  return (
    <div className="loading-widget" role="status" aria-busy="true" aria-live="polite">
      <span className="visually-hidden">{label}</span>
      <div aria-hidden="true"><Placeholder shape={shape} /></div>
    </div>
  );
}
