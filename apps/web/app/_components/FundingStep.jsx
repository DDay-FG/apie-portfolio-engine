export function FundingStep({
  locked,
  providers,
  selectedProvider,
  onSelectProvider,
  providerLabel,
  providerModeLabel,
  onConnect,
  busy,
}) {
  return (
    <article
      className={`panel onboarding-step onboarding-step-funding ${locked ? "panel-locked" : ""}`}
    >
      <div className="panel-heading">
        <p className="eyebrow-label">Step 02</p>
        <h2>Connect accounts</h2>
        <p>
          Start with the demo path. Plaid appears automatically when it is available.
        </p>
      </div>

      {locked ? (
        <div className="inline-note">
          <strong>Save the mandate first.</strong>
          <p>
            Account linking opens once the goal is set.
          </p>
        </div>
      ) : null}

      <div className="provider-list">
        {providers.map((provider) => (
          <label
            key={provider.provider_name}
            className={`provider-card ${selectedProvider === provider.provider_name ? "selected" : ""}`}
          >
            <input
              checked={selectedProvider === provider.provider_name}
              name="provider"
              onChange={() => onSelectProvider(provider.provider_name)}
              type="radio"
              value={provider.provider_name}
            />
            <div>
              <span>{providerModeLabel(provider)}</span>
              <strong>{provider.label ?? provider.provider_name}</strong>
              <p>
                {provider.description ??
                  `Use ${provider.provider_name} to build the household baseline.`}
              </p>
            </div>
          </label>
        ))}
      </div>

      <div className="button-row">
        <button
          className="button-primary"
          disabled={locked || busy}
          onClick={onConnect}
          type="button"
        >
          {busy ? "Connecting accounts..." : `Connect ${providerLabel}`}
        </button>
      </div>
    </article>
  );
}
