"use client";

const STEPS = [
  { label: "Mandate", key: "mandate" },
  { label: "Funding", key: "funding" },
  { label: "Handoff", key: "handoff" },
];

export function OnboardingProgress({ milestones = [] }) {
  const stateMap = {};
  for (const m of milestones) {
    stateMap[m.label.toLowerCase()] = m.state;
  }

  function dotClass(key, index) {
    const state = stateMap[key];
    if (
      state === "Captured" ||
      state === "Connected" ||
      state === "Ready"
    ) {
      return "progress-dot progress-dot-done";
    }
    if (state === "Open" || state === "Pending") {
      return "progress-dot progress-dot-active";
    }
    return "progress-dot";
  }

  function labelClass(key) {
    const state = stateMap[key];
    if (
      state === "Open" ||
      state === "Pending" ||
      state === "Captured" ||
      state === "Connected" ||
      state === "Ready"
    ) {
      return "progress-label progress-label-active";
    }
    return "progress-label";
  }

  function fillScale(index) {
    const key = STEPS[index]?.key;
    const state = stateMap[key];
    if (
      state === "Captured" ||
      state === "Connected" ||
      state === "Ready"
    ) {
      return 1;
    }
    if (state === "Open" || state === "Pending") return 0.4;
    return 0;
  }

  return (
    <div className="onboarding-progress" role="progressbar" aria-label="Intake progress">
      {STEPS.map((step, i) => (
        <div className="progress-step" key={step.key}>
          <span className={dotClass(step.key, i)} />
          <div className="progress-bar">
            <div
              className="progress-fill"
              style={{ "--progress-scale": fillScale(i) }}
            />
          </div>
          <span className={labelClass(step.key)}>{step.label}</span>
        </div>
      ))}
    </div>
  );
}
