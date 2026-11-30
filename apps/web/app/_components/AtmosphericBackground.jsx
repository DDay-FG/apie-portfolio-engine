"use client";

import { useEffect, useRef } from "react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { prefersReducedMotion, ease } from "../_lib/motion";

gsap.registerPlugin(ScrollTrigger);

const PHASES = [
  { bg: "rgba(193, 201, 196, 0.95)" },
  { bg: "rgba(204, 211, 203, 0.95)" },
  { bg: "rgba(216, 220, 210, 0.95)" },
];

export function AtmosphericBackground() {
  const containerRef = useRef(null);
  const orb1Ref = useRef(null);
  const orb2Ref = useRef(null);
  const ribbon1Ref = useRef(null);
  const ribbon2Ref = useRef(null);

  useEffect(() => {
    if (prefersReducedMotion() || !containerRef.current) return;

    const cleanups = [];

    if (orb1Ref.current) {
      const tween = gsap.to(orb1Ref.current, {
        x: 60,
        y: 30,
        scale: 1.15,
        duration: 18,
        ease: "sine.inOut",
        repeat: -1,
        yoyo: true,
      });
      cleanups.push(() => tween.kill());
    }

    if (orb2Ref.current) {
      const tween = gsap.to(orb2Ref.current, {
        x: -40,
        y: -20,
        scale: 0.9,
        duration: 22,
        ease: "sine.inOut",
        repeat: -1,
        yoyo: true,
      });
      cleanups.push(() => tween.kill());
    }

    if (ribbon1Ref.current) {
      const tween = gsap.to(ribbon1Ref.current, {
        xPercent: 8,
        yPercent: -6,
        rotate: 8,
        duration: 24,
        ease: "sine.inOut",
        repeat: -1,
        yoyo: true,
      });
      cleanups.push(() => tween.kill());
    }

    if (ribbon2Ref.current) {
      const tween = gsap.to(ribbon2Ref.current, {
        xPercent: -10,
        yPercent: 8,
        rotate: -6,
        duration: 26,
        ease: "sine.inOut",
        repeat: -1,
        yoyo: true,
      });
      cleanups.push(() => tween.kill());
    }

    const sections = document.querySelectorAll(".narrative-section");
    sections.forEach((section, i) => {
      const phase = PHASES[i % PHASES.length];
      const tween = gsap.to(containerRef.current, {
        backgroundColor: phase.bg,
        scrollTrigger: {
          trigger: section,
          start: "top 60%",
          end: "bottom 40%",
          scrub: 0.8,
        },
      });
      cleanups.push(() => {
        tween.scrollTrigger?.kill();
        tween.kill();
      });
    });

    return () => cleanups.forEach((fn) => fn());
  }, []);

  if (typeof window !== "undefined" && prefersReducedMotion()) return null;

  return (
    <div ref={containerRef} className="atmospheric-bg" aria-hidden="true">
      <div ref={ribbon1Ref} className="atmo-ribbon atmo-ribbon-1" />
      <div ref={ribbon2Ref} className="atmo-ribbon atmo-ribbon-2" />
      <div ref={orb1Ref} className="atmo-orb atmo-orb-1" />
      <div ref={orb2Ref} className="atmo-orb atmo-orb-2" />
    </div>
  );
}
