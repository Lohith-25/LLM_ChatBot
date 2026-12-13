export function StatusCard({ status, details, error, lastChecked, onRetry }) {
  const statusLabels = {
    checking: "Checking connection...",
    connected: "Connected",
    disconnected: "Disconnected",
  };

  return (
    <section className="status-card" aria-live="polite">
      <div className="status-card__header">
        <span className="status-card__label">Backend Status</span>
        <span className={`status-badge status-badge--${status}`}>
          <span className="status-badge__dot" aria-hidden="true" />
          {statusLabels[status]}
        </span>
      </div>

      <dl className="status-card__meta">
        <div className="status-card__row">
          <dt>Endpoint</dt>
          <dd>
            <code>GET /api/health</code>
          </dd>
        </div>
        {details?.version && (
          <div className="status-card__row">
            <dt>API Version</dt>
            <dd>{details.version}</dd>
          </div>
        )}
        {lastChecked && (
          <div className="status-card__row">
            <dt>Last Checked</dt>
            <dd>{lastChecked}</dd>
          </div>
        )}
      </dl>

      {error && (
        <p className="status-card__error" role="alert">
          {error}
        </p>
      )}

      <div className="status-card__actions">
        <button
          type="button"
          className="btn-secondary"
          onClick={onRetry}
          disabled={status === "checking"}
        >
          {status === "checking" ? "Checking..." : "Refresh Status"}
        </button>
      </div>
    </section>
  );
}
