"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

export const ease = {
  reveal: "power2.out",
  smooth: "power3.inOut",
  drift: "sine.inOut",
};

export const duration = {
  micro: 0.15,
  state: 0.26,
  layout: 0.42,
  enter: 0.68,
};

export function prefersReducedMotion() {
  if (typeof window === "undefined") {
    return false;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function scrollReveal(trigger, targets, options = {}) {
  if (prefersReducedMotion()) {
    gsap.set(targets, { autoAlpha: 1 });
    return () => {};
  }

  const tl = gsap.fromTo(
    targets,
    {
      autoAlpha: 0,
      y: options.y ?? 24,
    },
    {
      autoAlpha: 1,
      y: 0,
      duration: options.duration ?? duration.enter,
      ease: options.ease ?? ease.reveal,
      scrollTrigger: {
        trigger,
        start: options.start ?? "top 85%",
        once: true,
        ...options.scrollTrigger,
      },
    },
  );

  return () => {
    tl.scrollTrigger?.kill();
    tl.kill();
  };
}

export function countUp(target, endValue, options = {}) {
  if (prefersReducedMotion()) {
    if (target && typeof target === "object" && "textContent" in target) {
      target.textContent = options.formatter
        ? options.formatter(endValue)
        : String(endValue);
    }
    return () => {};
  }

  const obj = { val: options.startValue ?? 0 };
  const tween = gsap.to(obj, {
    val: endValue,
    duration: options.duration ?? duration.enter,
    ease: options.ease ?? ease.reveal,
    onUpdate() {
      if (target) {
        target.textContent = options.formatter
          ? options.formatter(obj.val)
          : Math.round(obj.val).toLocaleString();
      }
    },
    scrollTrigger: options.scrollTrigger
      ? {
          trigger: options.scrollTrigger,
          start: options.start ?? "top 85%",
          once: true,
        }
      : undefined,
  });

  return () => {
    tween.scrollTrigger?.kill();
    tween.kill();
  };
}

export function parallaxY(trigger, target, yRange = 40, options = {}) {
  if (prefersReducedMotion()) return () => {};

  const tween = gsap.fromTo(
    target,
    { y: -yRange / 2 },
    {
      y: yRange / 2,
      ease: "none",
      scrollTrigger: {
        trigger,
        start: options.start ?? "top bottom",
        end: options.end ?? "bottom top",
        scrub: options.scrub ?? true,
      },
    },
  );

  return () => {
    tween.scrollTrigger?.kill();
    tween.kill();
  };
}

export function drawSVGPath(path, options = {}) {
  if (prefersReducedMotion() || !path) {
    if (path) gsap.set(path, { strokeDashoffset: 0 });
    return () => {};
  }

  const length = path.getTotalLength();
  gsap.set(path, { strokeDasharray: length, strokeDashoffset: length });

  const tween = gsap.to(path, {
    strokeDashoffset: 0,
    duration: options.duration ?? duration.enter * 1.5,
    ease: options.ease ?? ease.smooth,
    scrollTrigger: options.scrollTrigger
      ? {
          trigger: options.scrollTrigger,
          start: options.start ?? "top 85%",
          once: true,
        }
      : undefined,
  });

  return () => {
    tween.scrollTrigger?.kill();
    tween.kill();
  };
}

export function staggerReveal(trigger, targets, staggerMs = 100, options = {}) {
  if (prefersReducedMotion()) {
    gsap.set(targets, { autoAlpha: 1 });
    return () => {};
  }

  const tl = gsap.fromTo(
    targets,
    {
      autoAlpha: 0,
      y: options.y ?? 18,
    },
    {
      autoAlpha: 1,
      y: 0,
      duration: options.duration ?? duration.layout,
      ease: options.ease ?? ease.reveal,
      stagger: staggerMs / 1000,
      scrollTrigger: {
        trigger,
        start: options.start ?? "top 85%",
        once: true,
        ...options.scrollTrigger,
      },
    },
  );

  return () => {
    tl.scrollTrigger?.kill();
    tl.kill();
  };
}
