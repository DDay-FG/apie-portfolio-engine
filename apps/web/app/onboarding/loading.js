import { AppFrame } from "../_components/AppFrame";

export default function Loading() {
  return (
    <AppFrame
      eyebrow="Route 01 · Intake"
      title="Loading onboarding."
      summary="Fetching personas, provider options, and the intake scaffolding."
    >
      <div className="panel loading-panel">Preparing the onboarding route…</div>
    </AppFrame>
  );
}
