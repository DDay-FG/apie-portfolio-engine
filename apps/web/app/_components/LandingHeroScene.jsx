"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState, startTransition } from "react";
import { createPortal } from "react-dom";
import gsap from "gsap";

import { prefersReducedMotion, ease, duration } from "../_lib/motion";

const HERO_STOPS = [
  {
    step: "01",
    title: "Set the goal",
    detail: "Target, date, and reason for the money.",
  },
  {
    step: "02",
    title: "Connect behavior",
    detail: "Accounts and cash flow make risk feel earned.",
  },
  {
    step: "03",
    title: "Review the move",
    detail: "Preview drift, trades, and tax swaps before anything changes.",
  },
];

const ORBIT_SPIN_DURATION_S = 26;
/** Locks step 01 at 6 o’clock (south) so the guide meets the ring at its lowest point. */
const BRANCH_ROTATION_DEG = 180;
const SNAP_THRESHOLD_DEG = 2.8;
/** ~20% faster while hovered (not 2×). */
const HOVER_TIME_SCALE = 1.2;
const HANDOFF_EVENT = "apie:hero-intake-handoff";

/** Pause dot when its center sits within this many px of the viewport bottom. */
const VIEWPORT_BOTTOM_MARGIN_PX = 72;

function normalizeDeg(value) {
  return ((value % 360) + 360) % 360;
}

function signedAngleDelta(fromDeg, to) {
  const a = normalizeDeg(fromDeg);
  const b = normalizeDeg(to);
  let d = b - a;
  if (d > 180) d -= 360;
  if (d < -180) d += 360;
  return d;
}

function dotCenterGapFromViewportBottom(el) {
  if (!el) return Number.POSITIVE_INFINITY;
  const r = el.getBoundingClientRect();
  const cy = r.top + r.height / 2;
  return window.innerHeight - cy;
}

function findPauseU(applyPoint, dotEl, marginPx) {
  const steps = 96;
  applyPoint(0);
  if (dotCenterGapFromViewportBottom(dotEl) <= marginPx) return 0;
  applyPoint(1);
  if (dotCenterGapFromViewportBottom(dotEl) > marginPx) return 1;
  for (let i = 1; i < steps; i++) {
    const u = i / steps;
    applyPoint(u);
    if (dotCenterGapFromViewportBottom(dotEl) <= marginPx) {
      return u;
    }
  }
  return 1;
}

/**
 * One continuous stroke in main-local coordinates:
 * southernmost point on ring → stay outside disc (depart downward, then sweep) → vertical tangent at story spine.
 */
function buildLandingGuidePath(p0, p3) {
  const dx = p3.x - p0.x;
  const dy = p3.y - p0.y;
  // Single cubic removes mid-join curvature artifacts entirely.
  const c1 = {
    x: p0.x + dx * 0.08,
    y: p0.y + Math.max(56, Math.abs(dy) * 0.3),
  };
  const vArm = Math.min(132, Math.max(58, Math.abs(dy) * 0.24));
  const c2 = { x: p3.x, y: p3.y - vArm };
  return `M ${p0.x} ${p0.y} C ${c1.x} ${c1.y} ${c2.x} ${c2.y} ${p3.x} ${p3.y}`;
}

export function LandingHeroScene() {
  const sceneRef = useRef(null);
  const orbitSpinRef = useRef(null);
  const billboardRefs = useRef([]);
  const vectorPathRef = useRef(null);
  const vectorTaperRef = useRef(null);
  const detachPathRef = useRef(null);
  const runnerGlowRef = useRef(null);
  const runnerDotRef = useRef(null);

  /** Shared angular offset (deg); ring does not rotate—only this drives dots along the stroke. */
  const orbitPhaseRef = useRef({ deg: 0 });
  const orbitPhaseTweenRef = useRef(null);
  const hoverRef = useRef(false);
  const lockedRef = useRef(false);
  const detachStartedRef = useRef(false);
  const detachTweensRef = useRef([]);
  const scrollResumeCleanupRef = useRef(null);
  const waitingForScrollRef = useRef(false);
  const orbitInitRef = useRef(false);
  const vectorIntroRef = useRef(false);
  const orbitCleanupsRef = useRef([]);

  const [orbitLocked, setOrbitLocked] = useState(false);
  const [detachComplete, setDetachComplete] = useState(false);
  const [trailWaiting, setTrailWaiting] = useState(false);
  const scrollHintRef = useRef(null);

  const [guide, setGuide] = useState({
    main: null,
    d: "",
    w: 1,
    h: 1,
  });

  const dispatchHandoff = useCallback(() => {
    if (typeof window === "undefined") return;
    window.dispatchEvent(new CustomEvent(HANDOFF_EVENT));
  }, []);

  /** Pushes phase into CSS for anchor paths; counter-spins billboards so type stays upright. */
  const syncOrbitDisc = useCallback(() => {
    const spinEl = orbitSpinRef.current;
    if (!spinEl) return;
    const phase = orbitPhaseRef.current.deg;
    spinEl.style.setProperty("--hero-orbit-phase", `${phase}deg`);
    billboardRefs.current.filter(Boolean).forEach((el, i) => {
      gsap.set(el, {
        rotationX: 0,
        rotationY: 0,
        rotationZ: -phase - i * 120,
        force3D: true,
      });
    });
  }, []);

  const measureGuide = useCallback(() => {
    const main = orbitSpinRef.current?.closest("main");
    const flow = document.getElementById("landing-story-flow");
    const spin = orbitSpinRef.current;
    if (!main || !flow || !spin) return;

    const ring = spin.querySelector(".landing-hero-orbit-ring-3d");
    if (!ring) return;

    const m = main.getBoundingClientRect();
    const rr = ring.getBoundingClientRect();
    const fr = flow.getBoundingClientRect();
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
    const spineTop = 1.5 * rem;

    /* Outer ring bottom center (6 o’clock); matches circular .landing-hero-orbit-ring-3d border box. */
    const p0 = {
      x: rr.left + rr.width / 2 - m.left,
      y: rr.bottom - m.top,
    };
    const p3 = {
      x: fr.left + fr.width / 2 - m.left,
      y: fr.top - m.top + spineTop,
    };

    const d = buildLandingGuidePath(p0, p3);
    setGuide({
      main,
      d,
      w: main.offsetWidth,
      h: main.offsetHeight,
    });
  }, []);

  useLayoutEffect(() => {
    measureGuide();
    const main = orbitSpinRef.current?.closest("main");
    if (!main) return undefined;
    const ro = new ResizeObserver(() => measureGuide());
    ro.observe(main);
    window.addEventListener("resize", measureGuide);
    return () => {
      ro.disconnect();
      window.removeEventListener("resize", measureGuide);
    };
  }, [measureGuide]);

  useLayoutEffect(() => {
    const p = detachPathRef.current;
    const dot = runnerDotRef.current;
    const glow = runnerGlowRef.current;
    if (!p || !dot || !glow || !guide.d) return;
    try {
      const len = p.getTotalLength();
      if (!Number.isFinite(len) || len <= 0) return;
      const pt = p.getPointAtLength(0);
      dot.setAttribute("cx", String(pt.x));
      dot.setAttribute("cy", String(pt.y));
      glow.setAttribute("cx", String(pt.x));
      glow.setAttribute("cy", String(pt.y));
    } catch {
      /* path not yet rendered */
    }
  }, [guide.d]);

  useEffect(() => {
    if (!trailWaiting) return undefined;
    let raf = 0;
    const tick = () => {
      const el = runnerDotRef.current;
      const hint = scrollHintRef.current;
      if (el && hint) {
        const r = el.getBoundingClientRect();
        hint.style.left = `${r.right + 10}px`;
        hint.style.top = `${r.top + r.height / 2}px`;
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [trailWaiting]);

  useEffect(() => {
    if (!sceneRef.current || !guide.d || orbitInitRef.current) return;
    orbitInitRef.current = true;

    const cleanups = [];
    const reduced = prefersReducedMotion();
    const anchors = sceneRef.current.querySelectorAll(".landing-hero-orbit-anchor");
    const spinEl = orbitSpinRef.current;

    const killDetachTweens = () => {
      detachTweensRef.current.forEach((t) => t.kill());
      detachTweensRef.current = [];
    };

    const applyDetachPoint = (pathEl, t) => {
      const dot = runnerDotRef.current;
      const glow = runnerGlowRef.current;
      if (!pathEl || !dot || !glow) return;
      const len = pathEl.getTotalLength();
      if (!Number.isFinite(len) || len <= 0) return;
      const clamped = Math.min(1, Math.max(0, t));
      const pt = pathEl.getPointAtLength(len * clamped);
      dot.setAttribute("cx", String(pt.x));
      dot.setAttribute("cy", String(pt.y));
      glow.setAttribute("cx", String(pt.x));
      glow.setAttribute("cy", String(pt.y));
    };

    const finishHandoff = () => {
      runnerGlowRef.current?.classList.remove("landing-hero-runner-glow--waiting");
      startTransition(() => {
        setTrailWaiting(false);
        setDetachComplete(true);
      });
      dispatchHandoff();
    };

    const attachScrollResume = (pathEl, uPause, prog) => {
      scrollResumeCleanupRef.current?.();
      waitingForScrollRef.current = true;
      const resume = () => {
        if (!waitingForScrollRef.current) return;
        waitingForScrollRef.current = false;
        scrollResumeCleanupRef.current?.();
        scrollResumeCleanupRef.current = null;
        startTransition(() => setTrailWaiting(false));
        runnerGlowRef.current?.classList.remove("landing-hero-runner-glow--waiting");

        const remain = 1 - uPause;
        const t2 = gsap.to(prog, {
          u: 1,
          duration: reduced ? 0.05 : Math.max(1.8, 5 * remain),
          ease: ease.smooth,
          onUpdate: () => applyDetachPoint(pathEl, prog.u),
          onComplete: finishHandoff,
        });
        detachTweensRef.current.push(t2);
      };
      window.addEventListener("scroll", resume, { passive: true });
      window.addEventListener("wheel", resume, { passive: true });
      scrollResumeCleanupRef.current = () => {
        window.removeEventListener("scroll", resume);
        window.removeEventListener("wheel", resume);
      };
    };

    const runDetachAnimation = () => {
      if (detachStartedRef.current || !detachPathRef.current) return;
      detachStartedRef.current = true;
      const pathEl = detachPathRef.current;
      const dot = runnerDotRef.current;
      const glow = runnerGlowRef.current;
      if (!pathEl || !dot || !glow) return;

      dot.setAttribute("opacity", "1");
      glow.setAttribute("opacity", "1");
      applyDetachPoint(pathEl, 0);

      if (reduced) {
        applyDetachPoint(pathEl, 1);
        finishHandoff();
        return;
      }

      const uPause = findPauseU((u) => applyDetachPoint(pathEl, u), dot, VIEWPORT_BOTTOM_MARGIN_PX);
      const prog = { u: 0 };

      const dur1 = Math.max(1.6, 5.2 * uPause);
      const t1 = gsap.to(prog, {
        u: uPause,
        duration: dur1,
        ease: "none",
        onUpdate: () => applyDetachPoint(pathEl, prog.u),
        onComplete: () => {
          if (uPause >= 0.999) {
            const t2 = gsap.to(prog, {
              u: 1,
              duration: 2.4,
              ease: ease.smooth,
              onUpdate: () => applyDetachPoint(pathEl, prog.u),
              onComplete: finishHandoff,
            });
            detachTweensRef.current.push(t2);
            return;
          }
          glow.classList.add("landing-hero-runner-glow--waiting");
          startTransition(() => setTrailWaiting(true));
          attachScrollResume(pathEl, uPause, prog);
        },
      });
      detachTweensRef.current.push(t1);
    };

    const lockAtBranch = () => {
      if (lockedRef.current) return;
      lockedRef.current = true;
      orbitPhaseTweenRef.current?.kill();
      orbitPhaseTweenRef.current = null;
      gsap.killTweensOf(orbitPhaseRef.current);
      gsap.set(orbitPhaseRef.current, { deg: BRANCH_ROTATION_DEG });
      syncOrbitDisc();
      startTransition(() => setOrbitLocked(true));
      requestAnimationFrame(() => runDetachAnimation());
    };

    if (spinEl) {
      orbitPhaseRef.current.deg = 0;
      spinEl.style.setProperty("--hero-orbit-phase", "0deg");
      gsap.set(spinEl, { clearProps: "transform" });

      if (reduced) {
        gsap.set(orbitPhaseRef.current, { deg: BRANCH_ROTATION_DEG });
        syncOrbitDisc();
        lockedRef.current = true;
        startTransition(() => setOrbitLocked(true));
        if (runnerDotRef.current && runnerGlowRef.current && detachPathRef.current) {
          runnerDotRef.current.setAttribute("opacity", "1");
          runnerGlowRef.current.setAttribute("opacity", "1");
          applyDetachPoint(detachPathRef.current, 1);
          setTimeout(() => finishHandoff(), 0);
        }
      } else {
        syncOrbitDisc();

        const phaseTween = gsap.to(orbitPhaseRef.current, {
          deg: "+=360",
          duration: ORBIT_SPIN_DURATION_S,
          ease: "none",
          repeat: -1,
          onUpdate: () => {
            syncOrbitDisc();
            if (!hoverRef.current || lockedRef.current) return;
            const p = normalizeDeg(orbitPhaseRef.current.deg);
            if (Math.abs(signedAngleDelta(p, BRANCH_ROTATION_DEG)) < SNAP_THRESHOLD_DEG) {
              gsap.delayedCall(0, lockAtBranch);
            }
          },
        });
        orbitPhaseTweenRef.current = phaseTween;
        cleanups.push(() => phaseTween.kill());
      }
    }

    if (runnerDotRef.current && runnerGlowRef.current && !reduced) {
      runnerDotRef.current.setAttribute("opacity", "0");
      runnerGlowRef.current.setAttribute("opacity", "0");
    }

    const introTl = gsap.timeline();
    const ringEl = spinEl?.querySelector(".landing-hero-orbit-ring-3d");
    const introTargets = [ringEl, ...anchors].filter(Boolean);
    introTl.fromTo(
      introTargets,
      { autoAlpha: 0 },
      {
        autoAlpha: 1,
        duration: duration.enter,
        ease: ease.reveal,
        stagger: 0.08,
      },
    );
    cleanups.push(() => introTl.kill());

    orbitCleanupsRef.current = cleanups;
  }, [dispatchHandoff, guide.d, syncOrbitDisc]);

  useEffect(
    () => () => {
      lockedRef.current = true;
      waitingForScrollRef.current = false;
      scrollResumeCleanupRef.current?.();
      detachTweensRef.current.forEach((t) => t.kill());
      detachTweensRef.current = [];
      orbitCleanupsRef.current.forEach((fn) => fn());
      orbitCleanupsRef.current = [];
      orbitInitRef.current = false;
      vectorIntroRef.current = false;
    },
    [],
  );

  useEffect(() => {
    if (!guide.d || vectorIntroRef.current) return;
    const basePath = vectorPathRef.current;
    const taperPath = vectorTaperRef.current;
    if (!basePath || !taperPath) return;
    vectorIntroRef.current = true;
    const reduced = prefersReducedMotion();
    const pathLength = basePath.getTotalLength();
    if (!Number.isFinite(pathLength) || pathLength <= 0) return;
    const drawable = [basePath, taperPath];
    gsap.set(drawable, {
      strokeDasharray: pathLength,
      strokeDashoffset: pathLength,
    });
    const drawTween = gsap.to(drawable, {
      strokeDashoffset: 0,
      duration: duration.enter * 1.7,
      ease: ease.smooth,
      delay: reduced ? 0 : 0.5,
    });
    return () => drawTween.kill();
  }, [guide.d]);

  const onOrbitHoverEnter = useCallback(() => {
    if (lockedRef.current || prefersReducedMotion()) return;
    hoverRef.current = true;
    orbitPhaseTweenRef.current?.timeScale(HOVER_TIME_SCALE);
  }, []);

  const onOrbitHoverLeave = useCallback(() => {
    if (lockedRef.current || prefersReducedMotion()) return;
    hoverRef.current = false;
    orbitPhaseTweenRef.current?.timeScale(1);
  }, []);

  const sceneClass =
    "landing-hero-scene" +
    (orbitLocked ? " landing-hero-scene--locked" : "") +
    (detachComplete ? " landing-hero-scene--handoff-complete" : "");

  const lineSvg =
    guide.main && guide.d ? (
      <svg
        className="landing-hero-line landing-hero-line--portal"
        viewBox={`0 0 ${guide.w} ${guide.h}`}
        fill="none"
        preserveAspectRatio="xMinYMin meet"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="landing-hero-guide-main-gradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="rgba(33, 85, 245, 0.58)" />
            <stop offset="75%" stopColor="rgba(33, 85, 245, 0.58)" />
            <stop offset="88%" stopColor="rgba(33, 85, 245, 0.34)" />
            <stop offset="100%" stopColor="rgba(16, 37, 49, 0.1)" />
          </linearGradient>
          <linearGradient id="landing-hero-guide-taper-gradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="rgba(33, 85, 245, 0.42)" />
            <stop offset="75%" stopColor="rgba(33, 85, 245, 0.26)" />
            <stop offset="100%" stopColor="rgba(33, 85, 245, 0)" />
          </linearGradient>
        </defs>
        <path
          ref={vectorPathRef}
          className="landing-hero-guide-main"
          d={guide.d}
          stroke="url(#landing-hero-guide-main-gradient)"
          strokeWidth="1"
          strokeLinecap="round"
        />
        <path
          ref={vectorTaperRef}
          className="landing-hero-guide-main-taper"
          d={guide.d}
          stroke="url(#landing-hero-guide-taper-gradient)"
          strokeWidth="0.8"
          strokeLinecap="round"
        />
        <path
          ref={detachPathRef}
          className="landing-hero-detach-track"
          d={guide.d}
          fill="none"
          stroke="none"
        />
        <circle
          ref={runnerGlowRef}
          className="landing-hero-runner-glow"
          cx="0"
          cy="0"
          r="15"
          fill="rgba(33, 85, 245, 0.2)"
          opacity="0"
        />
        <circle
          ref={runnerDotRef}
          className="landing-hero-runner-dot"
          cx="0"
          cy="0"
          r="5.2"
          fill="rgba(33, 85, 245, 0.96)"
          opacity="0"
        />
      </svg>
    ) : null;

  return (
    <>
      {typeof document !== "undefined" && guide.main && lineSvg
        ? createPortal(lineSvg, guide.main)
        : null}

      <div className={sceneClass} ref={sceneRef} aria-hidden="true">
        <div className="landing-hero-glow landing-hero-glow-a" />
        <div className="landing-hero-glow landing-hero-glow-b" />

        {trailWaiting ? (
          <div ref={scrollHintRef} className="landing-hero-scroll-hint" aria-hidden="true">
            <span className="landing-hero-scroll-hint-arrow" />
          </div>
        ) : null}

        <div className="landing-hero-orbit-stage">
          <div className="landing-hero-orbit-perspective">
            <div className="landing-hero-orbit-spin" ref={orbitSpinRef}>
              <div className="landing-hero-orbit-ring-3d" aria-hidden="true" />
              {HERO_STOPS.map((stop, i) => (
                <div
                  className="landing-hero-orbit-anchor"
                  key={stop.step}
                  style={{ "--orbit-slot": String(i) }}
                >
                  <div
                    className="landing-hero-orbit-billboard"
                    ref={(el) => {
                      billboardRefs.current[i] = el;
                    }}
                    onMouseEnter={onOrbitHoverEnter}
                    onMouseLeave={onOrbitHoverLeave}
                  >
                    <div
                      className={
                        "landing-hero-dot-stack" +
                        (orbitLocked && i === 0 ? " landing-hero-dot-stack--handed-off" : "")
                      }
                      aria-hidden="true"
                    >
                      <span className="landing-hero-sphere-halo" />
                      <span className="landing-hero-sphere" />
                    </div>
                    <span className="landing-hero-tether" aria-hidden="true" />
                    <div className="landing-hero-cluster landing-hero-cluster-orbit">
                      <span>{stop.step}</span>
                      <strong>{stop.title}</strong>
                      <p>{stop.detail}</p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
