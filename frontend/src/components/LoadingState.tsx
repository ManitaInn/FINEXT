interface LoadingStateProps {
  label: string;
  variant?: "page" | "widget";
}

export default function LoadingState({ label, variant = "widget" }: LoadingStateProps) {
  if (variant === "page") {
    return (
      <main className="loading-screen" aria-busy="true" aria-live="polite">
        <section className="loading-panel">
          <div className="loading-brand-mark">F</div>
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
    <div className="loading-widget" aria-busy="true" aria-live="polite">
      <div className="loading-widget-heading">
        <span className="loading-skeleton loading-skeleton-label" />
        <span className="loading-skeleton loading-skeleton-title" />
      </div>
      <div className="loading-widget-grid">
        <span className="loading-skeleton" />
        <span className="loading-skeleton" />
        <span className="loading-skeleton loading-skeleton-wide" />
      </div>
      <span className="loading-widget-label">{label}</span>
    </div>
  );
}