import { AppFrame } from "./_components/AppFrame";
import { LandingHeroScene } from "./_components/LandingHeroScene";
import { LandingNarrative } from "./_components/LandingNarrative";
import { AtmosphericBackground } from "./_components/AtmosphericBackground";

export default function Page() {
  return (
    <>
      <AtmosphericBackground />
      <AppFrame
        variant="landing"
        eyebrow="Adaptive Portfolio Intelligence Engine"
        title="A roboadvisor you can actually follow."
        summary="Set the goal, connect live cash behavior, and review the rebalance before anything trades."
        cta={<LandingHeroScene />}
      >
        <LandingNarrative />
      </AppFrame>
    </>
  );
}
