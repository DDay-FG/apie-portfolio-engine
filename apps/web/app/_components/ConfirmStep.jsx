import { compactNumber, currency } from "../_lib/format";

function sentenceLabel(value, fallback) {
  if (!value) return fallback;
  return value.replaceAll("_", " ");
}

export function ConfirmStep({
  locked,
  session,
  activeConnection,
  cashFlowSummary,
  providerLabel,
  onConfirm,
  busy,
}) {
  return (
    <article
      className={`panel onboarding-step onboarding-step-confirm ${locked ? "panel-locked" : ""}`}
    >
      <div className="panel-heading">
        <p className="eyebrow-label">Step 03</p>
        <h2>Open the dashboard</h2>
        <p>
          Only continue once the cash picture looks right. The dashboard keeps the goal, evidence, and trade logic in view.
        </p>
      </div>

      {locked ? (
        <div className="inline-note">
          <strong>Accounts not connected yet.</strong>
          <p>
            Connect accounts to estimate free cash flow and unlock the handoff.
          </p>
        </div>
      ) : null}

      <div className="proof-grid">
        <div className="proof-card">
          <span>Session</span>
          <strong>{session?.session_id ?? "Not created yet"}</strong>
          <p>{sentenceLabel(session?.status, "Draft goal framing")}</p>
        </div>
        <div className="proof-card">
          <span>Funding path</span>
          <strong>{providerLabel}</strong>
          <p>
            {sentenceLabel(
              activeConnection?.status,
              "No funding path connected yet",
            )}
          </p>
        </div>
        <div className="proof-card">
          <span>Projected free cash flow</span>
          <strong>
            {cashFlowSummary
              ? currency.format(cashFlowSummary.projected_monthly_free_cash_flow)
              : "Pending"}
          </strong>
          <p>
            {cashFlowSummary
              ? `${compactNumber.format(cashFlowSummary.linked_account_count)} linked accounts, income ${currency.format(cashFlowSummary.monthly_income)}, outflows ${currency.format(cashFlowSummary.monthly_outflows)}.`
              : "Connect a provider to compute the intake baseline."}
          </p>
        </div>
      </div>

      <div className="button-row">
        <button
          className="button-primary"
          disabled={locked || busy}
          onClick={onConfirm}
          type="button"
        >
          {busy ? "Opening dashboard..." : "Open dashboard"}
        </button>
      </div>
    </article>
  );
}
