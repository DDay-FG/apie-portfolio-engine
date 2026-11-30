import { AppFrame } from "../_components/AppFrame";

export default function Loading() {
  return (
    <AppFrame
      eyebrow="Route 02 · Dashboard"
      title="Loading dashboard."
      summary="Hydrating the latest household state, quote evidence, and audit history."
    >
      <div className="panel loading-panel">Preparing the dashboard route…</div>
    </AppFrame>
  );
}
