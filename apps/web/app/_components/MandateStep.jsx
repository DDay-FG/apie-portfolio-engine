import { currency } from "../_lib/format";

export function MandateStep({
  personas,
  selectedPersonaKey,
  onSelectPersona,
  goalForm,
  onGoalChange,
  onSave,
  busy,
}) {
  return (
    <article className="panel onboarding-step onboarding-step-mandate">
      <div className="panel-heading">
        <p className="eyebrow-label">Step 01</p>
        <h2>Set the goal</h2>
        <p>
          Pick the goal, target amount, and date before the account data comes in.
        </p>
      </div>

      <div className="card-grid">
        {personas.map((persona) => (
          <button
            key={persona.key}
            className={`selection-card ${selectedPersonaKey === persona.key ? "selected" : ""}`}
            onClick={() => onSelectPersona(persona.key)}
            type="button"
          >
            <span>{persona.label}</span>
            <strong>{persona.goal_name}</strong>
            <p>
              Target {currency.format(persona.goal_target_amount)} by{" "}
              {persona.goal_target_date}.
            </p>
          </button>
        ))}
      </div>

      <div className="form-grid">
        <label>
          Goal name
          <input
            onChange={(e) => onGoalChange({ goal_name: e.target.value })}
            value={goalForm.goal_name}
          />
        </label>
        <label>
          Target amount
          <input
            min="10000"
            onChange={(e) => onGoalChange({ goal_target_amount: e.target.value })}
            step="1000"
            type="number"
            value={goalForm.goal_target_amount}
          />
        </label>
        <label>
          Target date
          <input
            onChange={(e) => onGoalChange({ goal_target_date: e.target.value })}
            type="date"
            value={goalForm.goal_target_date}
          />
        </label>
      </div>

      <div className="button-row">
        <button
          className="button-primary"
          disabled={busy}
          onClick={onSave}
          type="button"
        >
          {busy ? "Saving mandate..." : "Save mandate"}
        </button>
      </div>
    </article>
  );
}
