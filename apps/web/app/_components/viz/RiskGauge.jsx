"use client";

import { useEffect, useRef } from "react";
import gsap from "gsap";
import { prefersReducedMotion, ease, duration } from "../../_lib/motion";

function gaugeColor(normalizedValue) {
  if (normalizedValue < 0.33) return "var(--accent-success)";
  if (normalizedValue < 0.66) return "var(--warn)";
  return "var(--accent)";
}

export function RiskGauge({
  value = 0,
  max = 100,
  label = "Risk",
  size = 160,
}) {
  const arcRef = useRef(null);
  const needleRef = useRef(null);
  const labelRef = useRef(null);
  const hasAnimated = useRef(false);

  const strokeWidth = 14;
  const radius = (size - strokeWidth) / 2;
  const center = size / 2;
  const normalized = Math.min(Math.max(value / max, 0), 1);

  const arcLength = Math.PI * radius;

  const arcPath = `M ${strokeWidth / 2} ${center} A ${radius} ${radius} 0 0 1 ${size - strokeWidth / 2} ${center}`;

  useEffect(() => {
    if (hasAnimated.current) return;
    hasAnimated.current = true;

    const finalDash = normalized * arcLength;
    const needleAngle = -180 + normalized * 180;

    if (prefersReducedMotion()) {
      if (arcRef.current) {
        gsap.set(arcRef.current, {
          strokeDasharray: `${finalDash} ${arcLength}`,
          stroke: gaugeColor(normalized),
        });
      }
      if (needleRef.current) {
        gsap.set(needleRef.current, { rotation: needleAngle });
      }
      if (labelRef.current) {
        labelRef.current.textContent = Math.round(value).toString();
      }
      return;
    }

    if (arcRef.current) {
      gsap.fromTo(
        arcRef.current,
        { strokeDasharray: `0 ${arcLength}` },
        {
          strokeDasharray: `${finalDash} ${arcLength}`,
          stroke: gaugeColor(normalized),
          duration: duration.enter * 1.2,
          ease: ease.reveal,
        },
      );
    }

    if (needleRef.current) {
      gsap.fromTo(
        needleRef.current,
        { rotation: -180 },
        {
          rotation: needleAngle,
          duration: duration.enter * 1.4,
          ease: "back.out(1.4)",
          transformOrigin: "50% 100%",
        },
      );
    }

    if (labelRef.current) {
      const obj = { val: 0 };
      gsap.to(obj, {
        val: value,
        duration: duration.enter,
        ease: ease.reveal,
        onUpdate() {
          if (labelRef.current) {
            labelRef.current.textContent = Math.round(obj.val).toString();
          }
        },
      });
    }
  }, [value, normalized, arcLength]);

  return (
    <div
      className="risk-gauge-wrap"
      role="img"
      aria-label={`${label}: ${Math.round(value)} out of ${max}`}
    >
      <svg
        width={size}
        height={size / 2 + 12}
        viewBox={`0 0 ${size} ${center + 12}`}
        className="risk-gauge-svg"
      >
        <path
          d={arcPath}
          fill="none"
          stroke="var(--border)"
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          opacity="0.4"
        />
        <path
          ref={arcRef}
          d={arcPath}
          fill="none"
          stroke="var(--accent-success)"
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={`0 ${arcLength}`}
        />
        <line
          ref={needleRef}
          x1={center}
          y1={center}
          x2={center}
          y2={strokeWidth + 6}
          stroke="var(--ink)"
          strokeWidth="2"
          strokeLinecap="round"
          style={{ transformOrigin: `${center}px ${center}px` }}
        />
        <circle cx={center} cy={center} r="4" fill="var(--ink)" />
      </svg>
      <div className="gauge-label">
        <strong ref={labelRef} aria-live="polite">
          {prefersReducedMotion() ? Math.round(value) : 0}
        </strong>
        <span>{label}</span>
      </div>
    </div>
  );
}
