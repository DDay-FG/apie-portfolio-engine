"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import Link from "next/link";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

import { prefersReducedMotion, ease, duration } from "../_lib/motion";

gsap.registerPlugin(ScrollTrigger);

const STORY_BEATS = [
  {
    label: "01",
    title: "Start with the destination.",
    body:
      "Ask for the target, the date, and the reason for the money before anything else.",
    detail: "That should take seconds, not a whole questionnaire.",
  },
  {
    label: "02",
    title: "Ground risk in cash behavior.",
    body:
      "Account history and free cash flow give the risk model a real signal instead of a posture test.",
    detail: "This is where Plaid earns its place.",
  },
  {
    label: "03",
    title: "Review the rebalance first.",
    body:
      "The recommendation, the market state, and any tax-loss swap stay visible before the account changes.",
    detail: "Automation should never hide the logic.",
  },
];

const EVIDENCE_NOTES = [
  {
    label: "Follow it",
    body: "The next move stays visible from intake to trade preview.",
  },
  {
    label: "Ground it",
    body: "Risk is tied to cash behavior instead of a stylized questionnaire.",
  },
  {
    label: "Keep it calm",
    body: "Controls stay close without turning the whole product into a control panel.",
  },
];

function SignalTrace() {
  const pathRef = useRef(null);

  useEffect(() => {
    const path = pathRef.current;
    if (!path || prefersReducedMotion()) return;

    const length = path.getTotalLength();
    gsap.set(path, { strokeDasharray: length, strokeDashoffset: length });
    gsap.to(path, {
      strokeDashoffset: 0,
      duration: duration.enter * 2.2,
      ease: ease.smooth,
      scrollTrigger: {
        trigger: path.closest("svg"),
        start: "top 92%",
        once: true,
      },
    });
  }, []);

  return (
    <svg
      className="signal-trace"
      viewBox="0 0 600 80"
      fill="none"
      aria-hidden="true"
    >
      <path
        ref={pathRef}
        d="M0 42 C74 42, 110 12, 190 12 S314 72, 396 38 S492 8, 600 38"
        stroke="var(--accent-blue)"
        strokeWidth="1.75"
        strokeLinecap="round"
        opacity="0.3"
      />
    </svg>
  );
}

export function LandingNarrative() {
  const storyRef = useRef(null);
  const notesRef = useRef(null);
  const bridgeRef = useRef(null);
  const [intakeHandoff, setIntakeHandoff] = useState(false);

  useLayoutEffect(() => {
    const onHandoff = () => setIntakeHandoff(true);
    window.addEventListener("apie:hero-intake-handoff", onHandoff);
    return () => window.removeEventListener("apie:hero-intake-handoff", onHandoff);
  }, []);

  useEffect(() => {
    if (prefersReducedMotion()) return;

    const cleanups = [];

    if (storyRef.current) {
      const beats = storyRef.current.querySelectorAll(".story-step");
      const tl = gsap.fromTo(
        beats,
        { autoAlpha: 0, y: 40 },
        {
          autoAlpha: 1,
          y: 0,
          duration: duration.enter,
          ease: ease.reveal,
          stagger: 0.12,
          scrollTrigger: { trigger: storyRef.current, start: "top 85%", once: true },
        },
      );
      cleanups.push(() => {
        tl.scrollTrigger?.kill();
        tl.kill();
      });
    }

    if (notesRef.current) {
      const notes = notesRef.current.querySelectorAll(".evidence-note");
      const tl = gsap.fromTo(
        notes,
        { autoAlpha: 0, y: 18 },
        {
          autoAlpha: 1,
          y: 0,
          duration: duration.layout,
          ease: ease.reveal,
          stagger: 0.08,
          scrollTrigger: { trigger: notesRef.current, start: "top 88%", once: true },
        },
      );
      cleanups.push(() => {
        tl.scrollTrigger?.kill();
        tl.kill();
      });
    }

    if (bridgeRef.current) {
      const tl = gsap.fromTo(
        bridgeRef.current,
        { autoAlpha: 0, y: 24 },
        {
          autoAlpha: 1,
          y: 0,
          duration: duration.enter,
          ease: ease.reveal,
          scrollTrigger: { trigger: bridgeRef.current, start: "top 90%", once: true },
        },
      );
      cleanups.push(() => {
        tl.scrollTrigger?.kill();
        tl.kill();
      });
    }

    return () => cleanups.forEach((fn) => fn());
  }, []);

  return (
    <>
      <section className="narrative-section story-stage" ref={storyRef}>
        <div className="story-intro">
          <p className="eyebrow-label">What the customer feels</p>
          <h2 className="section-title">The whole product should feel like one line of thought.</h2>
          <p className="story-intro-copy">
            Set the destination. Connect the cash picture. Review the move. Each step should make the next one feel earned.
          </p>
        </div>

        <div className="story-flow" id="landing-story-flow">
          <div
            className={`story-guide-dot ${intakeHandoff ? "story-guide-dot--live" : "story-guide-dot--dormant"}`}
            aria-hidden="true"
          />
          {STORY_BEATS.map((beat, index) => (
            <div
              className={`story-step ${index % 2 === 1 ? "story-step-right" : "story-step-left"}`}
              key={beat.label}
            >
              <article className="story-beat">
                <p className="story-beat-label">Step {beat.label}</p>
                <h3 className="story-beat-title">{beat.title}</h3>
                <p className="story-beat-body">{beat.body}</p>
                <p className="story-beat-detail">{beat.detail}</p>
              </article>
            </div>
          ))}
        </div>
      </section>

      <section className="narrative-section evidence-band" ref={notesRef}>
        <div className="evidence-band-head">
          <p className="eyebrow-label">What this demo has to prove</p>
          <h2 className="section-title">Reliable before impressive.</h2>
        </div>

        <div className="evidence-note-row">
          {EVIDENCE_NOTES.map((note) => (
            <article className="evidence-note" key={note.label}>
              <strong>{note.label}</strong>
              <p>{note.body}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="narrative-section bridge-section" ref={bridgeRef}>
        <SignalTrace />
        <div className="bridge-content bridge-content-wide">
          <p className="eyebrow-label">Start the walkthrough</p>
          <h2 className="section-title">Open intake. Then follow one decision all the way through.</h2>
          <p className="bridge-summary">
            The point is simple: the customer should understand the rebalance before the product asks for trust.
          </p>
          <div className="button-row">
            <Link className="button-primary" href="/onboarding">
              Open intake
            </Link>
            <Link className="button-secondary" href="/dashboard">
              View dashboard
            </Link>
          </div>
        </div>
      </section>
    </>
  );
}
