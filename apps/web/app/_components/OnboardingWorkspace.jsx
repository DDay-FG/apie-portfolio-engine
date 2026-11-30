"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import gsap from "gsap";

import { AppFrame } from "./AppFrame";
import { MandateStep } from "./MandateStep";
import { FundingStep } from "./FundingStep";
import { ConfirmStep } from "./ConfirmStep";
import { OnboardingProgress } from "./OnboardingProgress";
import { apiRequest, DEFAULT_API_BASE_URL } from "../_lib/api";
import { compactNumber, currency } from "../_lib/format";
import { prefersReducedMotion, ease, duration } from "../_lib/motion";

function defaultGoalFromPersona(persona) {
  if (!persona) {
    return {
      goal_name: "Long-horizon wealth plan",
      goal_target_amount: "350000",
      goal_target_date: "2035-12-31",
    };
  }

  return {
    goal_name: persona.goal_name,
    goal_target_amount: String(persona.goal_target_amount),
    goal_target_date: persona.goal_target_date,
  };
}

function providerPathLabel(providerRecord, fallback = "Guided funding path") {
  return providerRecord?.label ?? fallback;
}

function providerModeLabel(providerRecord) {
  if (!providerRecord?.mode) return "Source pending";
  if (providerRecord.mode === "deterministic") return "Deterministic demo source";
  if (providerRecord.mode === "sandbox") return "Sandbox bank source";
  return providerRecord.mode.replaceAll("_", " ");
}

function milestoneStripClass(state) {
  if (state === "Captured" || state === "Connected" || state === "Ready") {
    return "strip-ok";
  }
  if (state === "Pending") return "strip-pending";
  return "";
}

export default function OnboardingWorkspace({
  apiBaseUrl = DEFAULT_API_BASE_URL,
}) {
  const router = useRouter();
  const stepsRef = useRef(null);
  const [personas, setPersonas] = useState([]);
  const [providers, setProviders] = useState([]);
  const [selectedPersonaKey, setSelectedPersonaKey] = useState("");
  const [selectedProvider, setSelectedProvider] = useState("demo");
  const [goalForm, setGoalForm] = useState(defaultGoalFromPersona(null));
  const [session, setSession] = useState(null);
  const [status, setStatus] = useState("Loading personas and bank providers...");
  const [error, setError] = useState("");
  const [busyStep, setBusyStep] = useState("");

  const selectedPersona = useMemo(
    () => personas.find((p) => p.key === selectedPersonaKey) ?? null,
    [personas, selectedPersonaKey],
  );
  const selectedProviderRecord = useMemo(
    () => providers.find((p) => p.provider_name === selectedProvider) ?? null,
    [providers, selectedProvider],
  );
  const activeConnection = session?.connection ?? null;
  const cashFlowSummary =
    session?.connected_profile ?? activeConnection?.cash_flow_summary ?? null;

  const milestones = useMemo(
    () => [
      {
        label: "Mandate",
        state: session ? "Captured" : "Open",
        detail: session
          ? `${goalForm.goal_name} · ${currency.format(Number(goalForm.goal_target_amount || 0))}`
          : "Choose the planning lens.",
      },
      {
        label: "Funding",
        state: cashFlowSummary ? "Connected" : session ? "Pending" : "Locked",
        detail: cashFlowSummary
          ? `${compactNumber.format(cashFlowSummary.linked_account_count)} linked`
          : "Connect a funding path.",
      },
      {
        label: "Handoff",
        state: cashFlowSummary ? "Ready" : "Waiting",
        detail: cashFlowSummary
          ? "Dashboard ready."
          : "Confirm after funding.",
      },
    ],
    [cashFlowSummary, goalForm.goal_name, goalForm.goal_target_amount, session],
  );

  // ── Data loading ──
  useEffect(() => {
    let isMounted = true;
    async function loadSeedData() {
      try {
        const [personaPayload, providerPayload] = await Promise.all([
          apiRequest("/api/demo/personas", { apiBaseUrl }),
          apiRequest("/api/banks/providers", { apiBaseUrl }),
        ]);
        if (!isMounted) return;

        setPersonas(personaPayload.personas);
        setProviders(providerPayload.providers);
        const firstPersona = personaPayload.personas[0];
        const firstProvider =
          providerPayload.providers.find((p) => p.provider_name === "demo") ??
          providerPayload.providers[0];

        if (firstPersona) {
          setSelectedPersonaKey(firstPersona.key);
          setGoalForm(defaultGoalFromPersona(firstPersona));
        }
        if (firstProvider) setSelectedProvider(firstProvider.provider_name);
        setStatus("Capture the mandate, connect a funding view, then hand off.");
      } catch (loadError) {
        if (!isMounted) return;
        setError(
          loadError instanceof Error
            ? loadError.message
            : "Failed to load onboarding defaults.",
        );
      }
    }
    loadSeedData();
    return () => { isMounted = false; };
  }, [apiBaseUrl]);

  useEffect(() => {
    if (!selectedPersona || session) return;
    setGoalForm(defaultGoalFromPersona(selectedPersona));
  }, [selectedPersona, session]);

  useEffect(() => {
    if (
      providers.length > 0 &&
      !providers.some((p) => p.provider_name === selectedProvider)
    ) {
      setSelectedProvider(providers[0].provider_name);
    }
  }, [providers, selectedProvider]);

  // ── Step entry animation ──
  useEffect(() => {
    if (prefersReducedMotion() || !stepsRef.current) return;
    const steps = stepsRef.current.querySelectorAll(".onboarding-step");
    gsap.fromTo(
      steps,
      { autoAlpha: 0, y: 24, scale: 0.97, rotateX: 6 },
      {
        autoAlpha: 1,
        y: 0,
        scale: 1,
        rotateX: 0,
        duration: duration.enter,
        ease: ease.reveal,
        stagger: 0.14,
      },
    );
  }, [personas.length]);

  // ── Actions ──
  async function createSession() {
    setBusyStep("session");
    setError("");
    try {
      const payload = await apiRequest("/api/onboarding/sessions", {
        apiBaseUrl,
        method: "POST",
        body: {
          provider_name: selectedProvider,
          goal_name: goalForm.goal_name,
          goal_target_amount: Number(goalForm.goal_target_amount),
          goal_target_date: goalForm.goal_target_date,
        },
      });
      setSession(payload.session);
      setStatus("Mandate saved. Connect a funding path to compute free cash flow.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create session.");
    } finally {
      setBusyStep("");
    }
  }

  async function connectProvider() {
    if (!session) return;
    setBusyStep("connection");
    setError("");
    try {
      const payload = await apiRequest(
        `/api/onboarding/sessions/${session.session_id}/connect-bank`,
        {
          apiBaseUrl,
          method: "POST",
          body: {
            provider_name: selectedProvider,
            ...(selectedProvider === "demo"
              ? { persona: selectedPersonaKey || "stable_saver" }
              : {}),
          },
        },
      );
      setSession(payload.session);
      setStatus(
        `${providerPathLabel(selectedProviderRecord, selectedProvider)} connected. Review the funding view.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect funding.");
    } finally {
      setBusyStep("");
    }
  }

  async function confirmSession() {
    if (!session) return;
    setBusyStep("confirm");
    setError("");
    try {
      const payload = await apiRequest(
        `/api/onboarding/sessions/${session.session_id}/confirm`,
        { apiBaseUrl, method: "POST" },
      );
      setStatus("Household confirmed. Opening the live dashboard.");
      router.push(`/dashboard?household=${payload.snapshot.household_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to confirm session.");
    } finally {
      setBusyStep("");
    }
  }

  return (
    <AppFrame
      eyebrow="Intake"
      title="Build the plan in three short steps."
      summary="Set the goal, connect accounts, then open the dashboard."
      proofStrip={
        <>
          {milestones.map((m) => (
            <span
              className={`proof-strip-item ${milestoneStripClass(m.state)}`}
              key={m.label}
            >
              {m.label}: {m.state}
            </span>
          ))}
        </>
      }
    >
      {error ? <div className="banner error">{error}</div> : null}

      <OnboardingProgress milestones={milestones} />

      <div className="route-grid onboarding-grid" ref={stepsRef}>
        <MandateStep
          personas={personas}
          selectedPersonaKey={selectedPersonaKey}
          onSelectPersona={(key) => {
            setSelectedPersonaKey(key);
            if (!session) {
              const persona = personas.find((p) => p.key === key);
              if (persona) setGoalForm(defaultGoalFromPersona(persona));
            }
          }}
          goalForm={goalForm}
          onGoalChange={(patch) => setGoalForm((prev) => ({ ...prev, ...patch }))}
          onSave={createSession}
          busy={busyStep === "session"}
        />

        <FundingStep
          locked={!session}
          providers={providers}
          selectedProvider={selectedProvider}
          onSelectProvider={setSelectedProvider}
          providerLabel={providerPathLabel(selectedProviderRecord, "funding path")}
          providerModeLabel={providerModeLabel}
          onConnect={connectProvider}
          busy={busyStep === "connection"}
        />

        <ConfirmStep
          locked={!cashFlowSummary}
          session={session}
          activeConnection={activeConnection}
          cashFlowSummary={cashFlowSummary}
          providerLabel={providerPathLabel(selectedProviderRecord, "Awaiting selection")}
          onConfirm={confirmSession}
          busy={busyStep === "confirm"}
        />
      </div>
    </AppFrame>
  );
}
