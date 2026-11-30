"use client";

import { useEffect, useState } from "react";
import { ReactLenis, useLenis } from "lenis/react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

const LENIS_OPTIONS = {
  anchors: true,
  autoRaf: true,
  duration: 1.05,
  smoothWheel: true,
  syncTouch: true,
  touchMultiplier: 1.05,
  wheelMultiplier: 0.9,
};

gsap.registerPlugin(ScrollTrigger);

function LenisScrollTriggerBridge() {
  useLenis(() => {
    ScrollTrigger.update();
  }, []);

  useEffect(() => {
    ScrollTrigger.refresh();
  }, []);

  return null;
}

export function SmoothScroller({ children }) {
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(false);

  useEffect(() => {
    const mediaQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    const updatePreference = () => {
      setPrefersReducedMotion(mediaQuery.matches);
    };

    updatePreference();
    mediaQuery.addEventListener("change", updatePreference);

    return () => {
      mediaQuery.removeEventListener("change", updatePreference);
    };
  }, []);

  if (prefersReducedMotion) {
    return <>{children}</>;
  }

  return (
    <ReactLenis root options={LENIS_OPTIONS}>
      <LenisScrollTriggerBridge />
      {children}
    </ReactLenis>
  );
}
