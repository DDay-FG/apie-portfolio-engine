"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

import { AppFrame } from "./AppFrame";
import { AllocationRing } from "./viz/AllocationRing";
import { RiskGauge } from "./viz/RiskGauge";
import { apiRequest, DEFAULT_API_BASE_URL } from "../_lib/api";
import {
  compactNumber,
  currency,
  formatDateTime,
  formatWeight,
  getMarketTelemetry,
} from "../_lib/format";
import { prefersReducedMotion, countUp, ease, duration } from "../_lib/motion";

gsap.registerPlugin(ScrollTrigger);

const QUOTE_OPTIONS = [
  { value: "fresh", label: "Live snapshot" },
  { value: "stale", label: "Delayed snapshot" },
  { value: "shock", label: "Shock drill" },
];

function titleLabel(value, fallback) {
  if (!value) {
    return fallback;
  }

  return value
    .replaceAll("_", " ")
    .split(" ")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function scenarioDisplayName(scenario) {
  return titleLabel(scenario, "Baseline");
}

function sentenceLabel(value, fallback) {
  if (!value) {
    return fallback;
  }

  return value.replaceAll("_", " ");
}

function strategyLabel(level) {
  const labels = {
    level0_risk_parity: "Deterministic balance",
    level1_mvo: "Mean-variance allocation",
    level2_hrp: "Hierarchical risk parity",
  };

  return labels[level] ?? titleLabel(level, "Deterministic balance");
}

function quoteStateLabel(value) {
  return (
    QUOTE_OPTIONS.find((option) => option.value === value)?.label ??
    titleLabel(value, "Live snapshot")
  );
}

function marketProviderLabel(providerName) {
  if (!providerName) {
    return "Waiting on first quote batch";
  }

  if (providerName === "demo") {
    return "Demo market feed";
  }

  if (providerName === "fmp") {
    return "Live FMP feed";
  }

  return titleLabel(providerName, "Configured market feed");
}

function fundingProviderLabel(providerName) {
  if (!providerName) {
    return "Accounts not connected";
  }

  if (providerName === "demo") {
    return "Demo account path";
  }

  if (providerName === "plaid") {
    return "Plaid Sandbox";
  }

  return titleLabel(providerName, "Configured funding path");
}

function quoteBatchValidationDetail(batch) {
  const holdReason = batch?.validation?.hold_reason;
  if (!holdReason) {
    return "Checks are clear.";
  }

  return `Held for ${sentenceLabel(holdReason, "control reasons")}.`;
}

function taxHarvestSummary(preview) {
  const candidates = preview?.harvest_candidates ?? [];
  const approvedCandidates = candidates.filter(
    (candidate) => candidate.blocked_reason === null,
  );

  if (approvedCandidates.length > 0) {
    const leadCandidate = approvedCandidates[0];
    return {
      headline: `${approvedCandidates.length} candidate(s) ready`,
      detail: `${leadCandidate.sell_symbol} can rotate into ${leadCandidate.replacement_symbol}.`,
    };
  }

  if (candidates.length > 0) {
    return {
      headline: "Blocked candidates surfaced",
      detail: candidates[0].blocked_reason
        ? `The lead swap is blocked for ${sentenceLabel(candidates[0].blocked_reason, "control reasons")}.`
        : "Run another preview to see the tax overlay clearly.",
    };
  }

  return {
    headline: "Foundation active",
    detail: "Tax lots and wash-sale windows are loaded, but this preview has no active swap.",
  };
}

function describeDecision(decision) {
  if (!decision) {
    return "Run a preview to see the first decision.";
  }

  if (decision.approved) {
    if (decision.hold_reason === "presentation_override") {
      return "Presenter mode allows a paper trade even though quotes are delayed.";
    }

    return "Checks are clear. The order plan can move to paper trade.";
  }

  if (decision.hold_reason) {
    return `The order plan is on hold for ${sentenceLabel(decision.hold_reason, "control reasons")}.`;
  }

  return "The order plan stays on hold until the checks clear.";
}

function describeAuditEvent(event) {
  const payload = event?.payload ?? {};

  if (event?.event_type === "rebalance_preview") {
    return payload.approved
      ? "Preview recorded with a passing control decision."
      : `Preview recorded with hold reason ${sentenceLabel(payload.hold_reason, "protective hold")}.`;
  }

  if (event?.event_type === "rebalance_execute") {
    return payload.executed
      ? "Paper execution recorded and the household snapshot was updated."
      : `Execution attempt recorded with hold reason ${sentenceLabel(payload.hold_reason, "protective hold")}.`;
  }

  return titleLabel(event?.event_type, "Audit event recorded");
}

function describeScenarioActivation(activation) {
  const route = activation?.payload?.route;

  if (route === "execute") {
    return "Scenario was applied during paper execution.";
  }

  if (route === "evaluate") {
    return "Scenario was applied during preview.";
  }

  return "Scenario activation persisted for review.";
}

function runHeadline(run) {
  if (!run) {
    return "No recorded decisions yet";
  }

  return run.mode === "execute" ? "Paper execution" : "Preview";
}

function runDetail(run) {
  if (!run) {
    return "Preview the household to create the first record.";
  }

  const scenario = run.scenario_name
    ? scenarioDisplayName(run.scenario_name)
    : "Baseline";

  return `${quoteStateLabel(run.preview?.quote_state)} · ${scenario} · ${
    run.decision?.approved
      ? "control clear"
      : sentenceLabel(run.decision?.hold_reason, "hold")
  }`;
}

function buildAllocationSegments(holdings, quotes, totalValue) {
  if (!holdings?.length || !quotes || !totalValue) return [];
  const sectorMap = {};
  for (const h of holdings) {
    const sector = h.sector ?? h.symbol;
    const price = quotes[h.symbol]?.price ?? 0;
    const value = h.shares * price;
    sectorMap[sector] = (sectorMap[sector] ?? 0) + value;
  }
  return Object.entries(sectorMap).map(([label, value]) => ({ label, value }));
}

export default function DashboardWorkspace({
  apiBaseUrl = DEFAULT_API_BASE_URL,
}) {
  const searchParams = useSearchParams();
  const preferredHouseholdId = searchParams.get("household");
  const dashGridRef = useRef(null);
  const metricValueRefs = useRef([]);
  const hasRevealedRef = useRef(false);
  const [households, setHouseholds] = useState([]);
  const [selectedHouseholdId, setSelectedHouseholdId] = useState("");
  const [snapshot, setSnapshot] = useState(null);
  const [activity, setActivity] = useState([]);
  const [history, setHistory] = useState([]);
  const [auditEvents, setAuditEvents] = useState([]);
  const [latestQuoteBatch, setLatestQuoteBatch] = useState(null);
  const [scenarioHistory, setScenarioHistory] = useState([]);
  const [scenarios, setScenarios] = useState([]);
  const [preview, setPreview] = useState(null);
  const [decision, setDecision] = useState(null);
  const [quoteState, setQuoteState] = useState("fresh");
  const [scenarioName, setScenarioName] = useState("");
  const [presentationOverride, setPresentationOverride] = useState(false);
  const [status, setStatus] = useState("Loading the dashboard...");
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isBusy, setIsBusy] = useState(false);

  const marketTelemetry = useMemo(() => getMarketTelemetry(snapshot), [snapshot]);
  const currentHousehold = useMemo(
    () =>
      households.find((household) => household.household_id === selectedHouseholdId) ??
      null,
    [households, selectedHouseholdId],
  );
  const selectedScenarioRecord = useMemo(
    () => scenarios.find((scenario) => scenario.name === scenarioName) ?? null,
    [scenarioName, scenarios],
  );
  const narrativeFeed = useMemo(
    () =>
      activity.map((entry, index) =>
        typeof entry === "string"
          ? {
              entry_id: `${selectedHouseholdId}-narrative-${index}`,
              created_at: snapshot?.updated_at ?? null,
              headline:
                index === 0 ? "Portfolio narrative" : `Narrative note ${index + 1}`,
              detail: entry,
            }
          : entry,
      ),
    [activity, selectedHouseholdId, snapshot?.updated_at],
  );
  const latestRun = history[0] ?? null;
  const taxHarvestState = useMemo(() => taxHarvestSummary(preview), [preview]);
  const operatingRails = useMemo(() => {
    const latestNarrative = narrativeFeed[0] ?? null;
    const latestScenario = scenarioHistory[0] ?? null;

    return [
      {
        name: "Market monitor",
        status: !latestQuoteBatch
          ? "Pending"
          : latestQuoteBatch.effective_state === "fresh"
            ? "Green"
            : "Guarded",
        detail: latestQuoteBatch
          ? `${latestQuoteBatch.provider_name} · ${quoteStateLabel(latestQuoteBatch.effective_state)}`
          : "No persisted quote batch yet.",
      },
      {
        name: "Decision gate",
        status: !latestRun ? "Awaiting" : latestRun.decision?.approved ? "Approved" : "Holding",
        detail: !latestRun
          ? "Run a preview to generate a control decision."
          : latestRun.decision?.hold_reason
            ? sentenceLabel(latestRun.decision.hold_reason, "protective hold")
            : "Latest run cleared all deterministic checks.",
      },
      {
        name: "Narrative layer",
        status: latestNarrative ? "Publishing" : "Waiting",
        detail: latestNarrative?.detail ?? "No narrative emitted yet.",
      },
      {
        name: "Scenario rail",
        status: latestScenario ? "Pinned" : "Baseline",
        detail: latestScenario
          ? `${scenarioDisplayName(latestScenario.scenario_name)} · ${formatDateTime(latestScenario.created_at)}`
          : "No scenario override is pinned.",
      },
    ];
  }, [latestQuoteBatch, latestRun, narrativeFeed, scenarioHistory]);

  const refreshDashboard = useCallback(
    async (householdId, { announce = false } = {}) => {
      if (!householdId) {
        return;
      }

      const [
        snapshotPayload,
        activityPayload,
        historyPayload,
        auditPayload,
        quotePayload,
        scenarioHistoryPayload,
      ] = await Promise.all([
        apiRequest(`/api/portfolio/${householdId}/snapshot`, { apiBaseUrl }),
        apiRequest(`/api/activity/${householdId}`, { apiBaseUrl }),
        apiRequest(`/api/rebalances/${householdId}/history`, { apiBaseUrl }),
        apiRequest(`/api/audit/${householdId}`, { apiBaseUrl }),
        apiRequest(`/api/portfolio/${householdId}/quotes/latest`, { apiBaseUrl }),
        apiRequest(`/api/scenarios/${householdId}/history`, { apiBaseUrl }),
      ]);

      setSnapshot(snapshotPayload.snapshot);
      setActivity(activityPayload.feed);
      setHistory(historyPayload.runs);
      setAuditEvents(auditPayload.events);
      setLatestQuoteBatch(quotePayload.batch);
      setScenarioHistory(scenarioHistoryPayload.activations);

      if (announce) {
        setStatus("Dashboard refreshed.");
      }
    },
    [apiBaseUrl],
  );

  const initializeDashboard = useCallback(async () => {
    setIsLoading(true);
    setError("");

    try {
      const [householdPayload, scenarioPayload] = await Promise.all([
        apiRequest("/api/households", { apiBaseUrl }),
        apiRequest("/api/scenarios", { apiBaseUrl }),
      ]);

      setHouseholds(householdPayload.households);
      setScenarios(scenarioPayload.scenarios);

      const nextHousehold =
        householdPayload.households.find(
          (household) => household.household_id === preferredHouseholdId,
        ) ?? householdPayload.households[0];

      if (!nextHousehold) {
        setSnapshot(null);
        setActivity([]);
        setHistory([]);
        setAuditEvents([]);
        setLatestQuoteBatch(null);
        setScenarioHistory([]);
        setStatus("No household is live yet. Finish intake to unlock the dashboard.");
        setSelectedHouseholdId("");
        return;
      }

      setSelectedHouseholdId(nextHousehold.household_id);
      await refreshDashboard(nextHousehold.household_id, { announce: true });
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : "Failed to initialize the dashboard.",
      );
      setStatus("The dashboard cannot reach the API right now.");
    } finally {
      setIsLoading(false);
    }
  }, [apiBaseUrl, preferredHouseholdId, refreshDashboard]);

  useEffect(() => {
    initializeDashboard();
  }, [initializeDashboard]);

  useEffect(() => {
    if (!selectedHouseholdId) {
      return undefined;
    }

    const intervalId = window.setInterval(() => {
      refreshDashboard(selectedHouseholdId).catch(() => {
        // Polling should not replace the current screen with an exception;
        // the user can still retry manually.
      });
    }, 15000);

    return () => window.clearInterval(intervalId);
  }, [refreshDashboard, selectedHouseholdId]);

  // ── Staggered section reveals + counter animations ──
  useEffect(() => {
    if (
      prefersReducedMotion() ||
      !dashGridRef.current ||
      !snapshot ||
      hasRevealedRef.current
    )
      return;
    hasRevealedRef.current = true;

    const cleanups = [];

    // Panel stagger reveal
    const panels = dashGridRef.current.querySelectorAll(".panel");
    panels.forEach((panel, i) => {
      const tl = gsap.fromTo(
        panel,
        { autoAlpha: 0, y: 22 },
        {
          autoAlpha: 1,
          y: 0,
          duration: duration.layout,
          ease: ease.reveal,
          delay: i * 0.08,
        },
      );
      cleanups.push(() => tl.kill());
    });

    // Table row cascade
    const rows = dashGridRef.current.querySelectorAll(".table-row");
    if (rows.length) {
      const tl = gsap.fromTo(
        rows,
        { autoAlpha: 0, y: 10 },
        {
          autoAlpha: 1,
          y: 0,
          duration: duration.state,
          ease: ease.reveal,
          stagger: 0.04,
          delay: 0.3,
        },
      );
      cleanups.push(() => tl.kill());
    }

    // Feed row cascade
    const feedRows = dashGridRef.current.querySelectorAll(".feed-row");
    if (feedRows.length) {
      const tl = gsap.fromTo(
        feedRows,
        { autoAlpha: 0, y: 8 },
        {
          autoAlpha: 1,
          y: 0,
          duration: duration.state,
          ease: ease.reveal,
          stagger: 0.04,
          delay: 0.4,
        },
      );
      cleanups.push(() => tl.kill());
    }

    // Metric counter animations
    const metricCounterData = [
      { value: snapshot.total_value, formatter: (v) => currency.format(v) },
      { value: snapshot.cash, formatter: (v) => currency.format(v) },
    ];
    metricValueRefs.current.forEach((el, i) => {
      if (!el || !metricCounterData[i]) return;
      cleanups.push(
        countUp(el, metricCounterData[i].value, {
          formatter: metricCounterData[i].formatter,
          duration: 1,
        }),
      );
    });

    return () => cleanups.forEach((fn) => fn());
  }, [snapshot]);

  async function runPreview() {
    if (!snapshot) {
      return;
    }

    setIsBusy(true);
    setError("");

    try {
      const payload = await apiRequest(
        `/api/rebalances/${snapshot.household_id}/evaluate`,
        {
          apiBaseUrl,
          method: "POST",
          body: {
            quote_state: quoteState,
            scenario_name: scenarioName || null,
            market_clock_policy: presentationOverride ? "presentation" : "strict",
            presentation_override: presentationOverride,
          },
        },
      );

      setSnapshot(payload.snapshot);
      setPreview(payload.preview);
      setDecision(payload.decision);
      setStatus(
        payload.decision.approved
          ? "Preview ready. Review the proposal."
          : `Preview held for ${sentenceLabel(payload.decision.hold_reason, "protective reasons")}.`,
      );
      await refreshDashboard(snapshot.household_id);
    } catch (previewError) {
      setError(
        previewError instanceof Error
          ? previewError.message
          : "Failed to evaluate the rebalance.",
      );
    } finally {
      setIsBusy(false);
    }
  }

  async function executeRebalance() {
    if (!snapshot) {
      return;
    }

    setIsBusy(true);
    setError("");

    try {
      const payload = await apiRequest(
        `/api/rebalances/${snapshot.household_id}/execute`,
        {
          apiBaseUrl,
          method: "POST",
          body: {
            quote_state: quoteState,
            scenario_name: scenarioName || null,
            market_clock_policy: presentationOverride ? "presentation" : "strict",
            presentation_override: presentationOverride,
            idempotency_key: `dashboard-${Date.now()}`,
          },
        },
      );

      setSnapshot(payload.report.after);
      setActivity(payload.report.after.feed);
      setDecision(payload.decision);
      setPreview(null);
      setStatus(payload.report.narrative);
      await refreshDashboard(snapshot.household_id);
    } catch (executeError) {
      setError(
        executeError instanceof Error
          ? executeError.message
          : "Failed to execute the paper rebalance.",
      );
    } finally {
      setIsBusy(false);
    }
  }

  async function changeHousehold(nextHouseholdId) {
    setSelectedHouseholdId(nextHouseholdId);
    setPreview(null);
    setDecision(null);
    setIsBusy(true);
    setError("");

    try {
      await refreshDashboard(nextHouseholdId, { announce: true });
    } catch (changeError) {
      setError(
        changeError instanceof Error
          ? changeError.message
          : "Failed to load the selected household.",
      );
    } finally {
      setIsBusy(false);
    }
  }

  if (isLoading) {
    return (
      <AppFrame
        eyebrow="Dashboard"
        title="Loading the dashboard."
        summary="Rebuilding the household, market evidence, and recent runs."
      >
        <div className="panel loading-panel">Connecting to the API and rebuilding the view…</div>
      </AppFrame>
    );
  }

  if (!selectedHouseholdId) {
    return (
      <AppFrame
        eyebrow="Dashboard"
        title="No household is live yet."
        summary="Finish intake once and this view will populate itself."
        cta={
          <div className="button-row">
            <Link className="button-primary" href="/onboarding">
              Open intake
            </Link>
          </div>
        }
      >
        <div className="panel empty-state">
          <strong>Finish intake first.</strong>
          <p>
            The dashboard fills in automatically once the first household is confirmed.
          </p>
        </div>
      </AppFrame>
    );
  }

  if (!snapshot) {
    return (
      <AppFrame
        eyebrow="Dashboard"
        title="The API is not ready yet."
        summary="The household exists, but the latest snapshot could not be rebuilt."
        cta={
          <div className="button-row">
            <button className="button-primary" onClick={initializeDashboard} type="button">
              Retry dashboard
            </button>
          </div>
        }
      >
        <div className="panel empty-state">
          <strong>Snapshot reconstruction failed.</strong>
          <p>{error || "The API did not return a usable household snapshot."}</p>
        </div>
      </AppFrame>
    );
  }

  return (
    <AppFrame
      eyebrow="Dashboard"
      title="One view for the goal, the portfolio, and the next trade."
      summary="Check the household, preview the rebalance, and record the paper trade."
      cta={
        <div className="hero-proof-stack dashboard-hero-stack">
          <div className="hero-proof-primary">
            <span>Household</span>
            <strong>
              {currentHousehold
                ? `${titleLabel(currentHousehold.persona, snapshot.household_id)} · ${currentHousehold.goal}`
                : snapshot.household_id}
            </strong>
            <p>{fundingProviderLabel(currentHousehold?.bank_provider ?? snapshot.bank_provider)}</p>
          </div>
          <div className="hero-proof-grid">
            <div className={`hero-proof-chip tone-${decision && !decision.approved ? "hold" : "ok"}`}>
              <span>Control posture</span>
              <strong>
                {decision
                  ? decision.approved
                    ? "Clear to execute"
                    : "Hold in force"
                  : "Awaiting preview"}
              </strong>
              <p>{describeDecision(decision)}</p>
            </div>
            <div className={`hero-proof-chip tone-${marketTelemetry?.tone ?? "ok"}`}>
              <span>Market source</span>
              <strong>{marketProviderLabel(latestQuoteBatch?.provider_name)}</strong>
              <p>
                {latestQuoteBatch
                  ? `${quoteStateLabel(latestQuoteBatch.effective_state)} · ${
                      marketTelemetry?.detail ?? "Quote evidence is available for review."
                    }`
                  : "Run a preview or refresh the evidence to persist the first quote batch."}
              </p>
            </div>
            <div
              className={`hero-proof-chip tone-${
                preview?.harvest_candidates?.some((candidate) => candidate.blocked_reason)
                  ? "warn"
                  : "ok"
              }`}
            >
              <span>Tax overlay</span>
              <strong>{taxHarvestState.headline}</strong>
              <p>{taxHarvestState.detail}</p>
            </div>
          </div>
        </div>
      }
    >
      {error ? <div className="banner error">{error}</div> : null}

      <div className="route-grid dashboard-grid" ref={dashGridRef}>
        <article className="panel summary-panel">
          <div className="panel-heading">
            <p className="eyebrow-label">Mandate</p>
            <h2>{snapshot.goal.name}</h2>
            <p>
              Household value {currency.format(snapshot.total_value)} · target{" "}
              {currency.format(snapshot.goal.target_amount)} by {snapshot.goal.target_date} ·
              updated {formatDateTime(snapshot.updated_at)}
            </p>
          </div>

          <div className="viz-row">
            <div className="viz-cell">
              <AllocationRing
                segments={buildAllocationSegments(
                  snapshot.holdings,
                  snapshot.quotes,
                  snapshot.total_value,
                )}
              />
            </div>
            <div className="viz-cell">
              <RiskGauge
                value={snapshot.risk_profile.score}
                max={100}
                label={titleLabel(snapshot.risk_profile.bucket, "Risk")}
              />
            </div>
            <div className="viz-cell viz-cell-ledger">
              <span className="eyebrow-label">Capital base</span>
              <div className="viz-ledger">
                <div>
                  <strong className="viz-value" ref={(el) => { metricValueRefs.current[0] = el; }} aria-live="polite">
                    {currency.format(snapshot.total_value)}
                  </strong>
                  <p>Household value</p>
                </div>
                <div>
                  <strong className="viz-value viz-value-secondary" ref={(el) => { metricValueRefs.current[1] = el; }} aria-live="polite">
                    {currency.format(snapshot.cash)}
                  </strong>
                  <p>Cash reserve</p>
                </div>
              </div>
              <p className="viz-ledger-note">
                {preview
                  ? `Current drift ${(preview.drift_score * 100).toFixed(1)}% before trade.`
                  : "Run a preview to surface drift and trade pressure."}
              </p>
            </div>
          </div>

          <div className="table-list">
            {snapshot.holdings.map((holding) => (
              <div className="table-row" key={holding.symbol}>
                <div>
                  <span>{holding.symbol}</span>
                  <strong>{holding.sector ?? "Allocation sleeve"}</strong>
                  <p>
                    {holding.shares.toFixed(2)} shares ·{" "}
                    {formatWeight(
                      holding,
                      snapshot.total_value,
                      snapshot.quotes[holding.symbol],
                    )}{" "}
                    of portfolio
                  </p>
                </div>
                <div className="table-metric">
                  <strong>
                    {currency.format(
                      holding.shares * snapshot.quotes[holding.symbol].price,
                    )}
                  </strong>
                  <p>Target {(holding.target_weight * 100).toFixed(1)}%</p>
                </div>
              </div>
            ))}
          </div>
        </article>

        <article className="panel action-panel">
          <div className="panel-heading">
            <p className="eyebrow-label">Decision lane</p>
            <h2>Preview</h2>
            <p>Choose the household and market state, then run the preview.</p>
          </div>

          <div className="form-grid">
            <label>
              Household
              <select
                onChange={(event) => changeHousehold(event.target.value)}
                value={selectedHouseholdId}
              >
                {households.map((household) => (
                  <option key={household.household_id} value={household.household_id}>
                    {titleLabel(household.persona, household.persona)} · {household.goal} ·{" "}
                    {fundingProviderLabel(household.bank_provider)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Market signal
              <select
                onChange={(event) => setQuoteState(event.target.value)}
                value={quoteState}
              >
                {QUOTE_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Scenario drill
              <select
                onChange={(event) => setScenarioName(event.target.value)}
                value={scenarioName}
              >
                <option value="">Baseline</option>
                {scenarios.map((scenario) => (
                  <option key={scenario.name} value={scenario.name}>
                    {scenarioDisplayName(scenario.name)}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <label className="toggle-row">
            <input
              checked={presentationOverride}
              onChange={(event) => setPresentationOverride(event.target.checked)}
              type="checkbox"
            />
            <div>
              <strong>Presenter mode</strong>
              <p>
                Allow presenter-mode paper execution when delayed quotes would
                otherwise hold the plan.
              </p>
            </div>
          </label>

          {selectedScenarioRecord ? (
            <div className="inline-note">
              <strong>{selectedScenarioRecord.label}</strong>
              <p>{selectedScenarioRecord.description}</p>
            </div>
          ) : null}

          <div className="button-row">
            <button
              className="button-primary"
              disabled={isBusy}
              onClick={runPreview}
              type="button"
            >
              {isBusy ? "Working..." : "Preview order plan"}
            </button>
            <button
              className="button-secondary"
              disabled={isBusy}
              onClick={executeRebalance}
              type="button"
            >
              Record paper trade
            </button>
            <button
              className="button-secondary"
              disabled={isBusy}
              onClick={() => refreshDashboard(selectedHouseholdId, { announce: true })}
              type="button"
            >
              Refresh evidence
            </button>
          </div>

          {decision ? (
            <div className={`decision-card ${decision.approved ? "approved" : "hold"}`}>
              <span>Latest decision</span>
              <strong>{decision.approved ? "Clear to execute" : "Hold in force"}</strong>
              <p>{describeDecision(decision)}</p>
            </div>
          ) : null}
        </article>

        <article className="panel telemetry-panel">
          <div className="panel-heading">
            <p className="eyebrow-label">Market evidence</p>
            <h2>{marketTelemetry?.label ?? "Market proof pending"}</h2>
            <p>{marketTelemetry?.detail ?? "Load a household to inspect quote quality."}</p>
          </div>

          <div className="proof-grid">
            <div className={`proof-card tone-${marketTelemetry?.tone ?? "ok"}`}>
              <span>Latest batch</span>
              <strong>{latestQuoteBatch?.batch_id ?? "Pending"}</strong>
              <p>
                {latestQuoteBatch
                  ? `${marketProviderLabel(latestQuoteBatch.provider_name)} · requested ${quoteStateLabel(latestQuoteBatch.requested_state)} · effective ${quoteStateLabel(latestQuoteBatch.effective_state)}`
                  : "No persisted quote batch yet."}
              </p>
            </div>
            <div className="proof-card">
              <span>Policy</span>
              <strong>{presentationOverride ? "Presenter mode" : "Strict control mode"}</strong>
              <p>
                Scenario {scenarioName ? scenarioDisplayName(scenarioName) : "baseline"} · signal{" "}
                {quoteStateLabel(quoteState)} · {quoteBatchValidationDetail(latestQuoteBatch)}
              </p>
            </div>
            <div className="proof-card">
              <span>Last operating move</span>
              <strong>{runHeadline(latestRun)}</strong>
              <p>{runDetail(latestRun)}</p>
            </div>
          </div>
        </article>

        <article className="panel order-panel">
          <div className="panel-heading">
            <p className="eyebrow-label">Proposal</p>
            <h2>Proposed trade</h2>
            <p>Review the lane, drift, cash residue, and any tax swap before the paper trade.</p>
          </div>

          {preview ? (
            <>
              <div className="proof-grid">
                <div className="proof-card">
                  <span>Allocator lane</span>
                  <strong>{strategyLabel(preview.optimizer_level)}</strong>
                  <p>
                    {preview.optimizer_fallback_reason
                      ? `Requested ${strategyLabel(preview.optimizer_requested_level)} and fell back to the deterministic lane for this demo.`
                      : `Requested ${strategyLabel(preview.optimizer_requested_level)} and compiled without fallback.`}
                  </p>
                </div>
                <div className="proof-card">
                  <span>Portfolio drift</span>
                  <strong>{(preview.drift_score * 100).toFixed(1)}%</strong>
                  <p>Current drift relative to the target posture.</p>
                </div>
                <div className="proof-card">
                  <span>Residual cash</span>
                  <strong>{currency.format(preview.leftover_cash ?? 0)}</strong>
                  <p>Positive residue is routed into SHV so rounding does not leave idle cash behind.</p>
                </div>
              </div>

              <div className="table-list">
                {preview.orders.map((order, index) => (
                  <div
                    className="table-row"
                    key={`${order.symbol}-${order.action}-${order.reason}-${index}`}
                  >
                    <div>
                      <span>{titleLabel(order.action, order.action)}</span>
                      <strong>{order.symbol}</strong>
                      <p>{sentenceLabel(order.reason, "Order rationale")}</p>
                    </div>
                    <div className="table-metric">
                      <strong>{currency.format(order.notional)}</strong>
                      <p>{order.shares} shares</p>
                    </div>
                  </div>
                ))}
              </div>
              {preview.harvest_candidates.length > 0 ? (
                <div className="proof-grid">
                  {preview.harvest_candidates.map((candidate) => (
                    <div
                      className={`proof-card tone-${candidate.blocked_reason ? "hold" : "ok"}`}
                      key={`${candidate.lot_id}-${candidate.replacement_symbol}`}
                    >
                      <span>{candidate.sell_symbol}</span>
                      <strong>
                        {candidate.blocked_reason
                          ? sentenceLabel(candidate.blocked_reason, "Blocked")
                          : `Swap into ${candidate.replacement_symbol}`}
                      </strong>
                      <p>
                        Loss {currency.format(candidate.loss_amount)} · {(
                          candidate.loss_pct * 100
                        ).toFixed(1)}
                        % · {candidate.narrative}
                      </p>
                    </div>
                  ))}
                </div>
              ) : null}
            </>
          ) : (
            <div className="empty-inline">
              Run a preview to inspect the proposed trade and the current drift.
            </div>
          )}
        </article>

        <article className="panel rails-panel">
          <div className="panel-heading">
            <p className="eyebrow-label">Controls</p>
            <h2>Checks</h2>
            <p>The key system checks stay visible.</p>
          </div>

          <div className="feed-list">
            {operatingRails.map((rail) => (
              <div className="feed-row" key={rail.name}>
                <div>
                  <span>{rail.status}</span>
                  <strong>{rail.name}</strong>
                  <p>{rail.detail}</p>
                </div>
              </div>
            ))}
          </div>
        </article>

        <article className="panel narrative-panel">
          <div className="panel-heading">
            <p className="eyebrow-label">Latest note</p>
            <h2>Why it moved</h2>
            <p>Plain language for the latest move.</p>
          </div>

          <div className="feed-list">
            {narrativeFeed.length > 0 ? (
              narrativeFeed.map((entry) => (
                <div className="feed-row" key={entry.entry_id}>
                  <div>
                    <span>{formatDateTime(entry.created_at)}</span>
                    <strong>{entry.headline}</strong>
                    <p>{entry.detail}</p>
                  </div>
                </div>
              ))
            ) : (
              <div className="empty-inline">Run a preview to generate the first note.</div>
            )}
          </div>
        </article>

        <article className="panel history-panel">
          <div className="panel-heading">
            <p className="eyebrow-label">Runs</p>
            <h2>Recent activity</h2>
            <p>Previews and paper trades, newest first.</p>
          </div>

          <div className="feed-list">
            {history.length > 0 ? (
              history.slice(0, 6).map((run) => (
                <div className="feed-row" key={run.rebalance_id}>
                  <div>
                    <span>{formatDateTime(run.created_at)}</span>
                    <strong>{runHeadline(run)}</strong>
                    <p>{runDetail(run)}</p>
                  </div>
                </div>
              ))
            ) : (
              <div className="empty-inline">No previews or paper executions have been recorded yet.</div>
            )}
          </div>
        </article>

        <article className="panel audit-panel">
          <div className="panel-heading">
            <p className="eyebrow-label">Audit trail</p>
            <h2>Audit and scenarios</h2>
            <p>System events and scenario drills.</p>
          </div>

          <div className="feed-list dual-feed">
            <div>
              {auditEvents.length > 0 ? (
                auditEvents.slice(0, 4).map((event) => (
                  <div className="feed-row" key={event.event_id}>
                    <div>
                      <span>{titleLabel(event.event_type, "Audit event")}</span>
                      <strong>{formatDateTime(event.created_at)}</strong>
                      <p>{describeAuditEvent(event)}</p>
                    </div>
                  </div>
                ))
              ) : (
                <div className="empty-inline">No audit events yet.</div>
              )}
            </div>
            <div>
              {scenarioHistory.length > 0 ? (
                scenarioHistory.slice(0, 4).map((activation) => (
                  <div className="feed-row" key={activation.activation_id}>
                    <div>
                      <span>{formatDateTime(activation.created_at)}</span>
                      <strong>{scenarioDisplayName(activation.scenario_name)}</strong>
                      <p>{describeScenarioActivation(activation)}</p>
                    </div>
                  </div>
                ))
              ) : (
                <div className="empty-inline">No scenario drills have been recorded yet.</div>
              )}
            </div>
          </div>
        </article>
      </div>
    </AppFrame>
  );
}
