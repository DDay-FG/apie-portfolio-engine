"use client";

import { useEffect, useMemo, useRef } from "react";
import gsap from "gsap";
import { prefersReducedMotion, ease, duration } from "../../_lib/motion";

function segmentColor(index) {
  const palette = [
    "var(--accent-blue)",
    "var(--accent-success)",
    "var(--accent)",
    "var(--warn)",
    "var(--ink-soft)",
    "var(--muted)",
  ];
  return palette[index % palette.length];
}

export function AllocationRing({ segments = [], size = 180, strokeWidth = 22 }) {
  const svgRef = useRef(null);
  const tooltipRef = useRef(null);
  const hasAnimated = useRef(false);

  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const center = size / 2;

  const total = segments.reduce((sum, s) => sum + (s.value ?? 0), 0) || 1;
  const ringSegments = useMemo(
    () =>
      segments.map((segment, index) => {
        const value = segment.value ?? 0;
        const startValue = segments
          .slice(0, index)
          .reduce((sum, current) => sum + (current.value ?? 0), 0);

        return {
          ...segment,
          color: segmentColor(index),
          pct: value / total,
          rotation: (startValue / total) * 360 - 90,
        };
      }),
    [segments, total],
  );

  useEffect(() => {
    if (hasAnimated.current || !svgRef.current) return;
    hasAnimated.current = true;

    const circles = svgRef.current.querySelectorAll(".ring-segment");
    if (!circles.length) return;

    if (prefersReducedMotion()) {
      circles.forEach((circle, i) => {
        const dashLen = (ringSegments[i]?.pct ?? 0) * circumference;
        gsap.set(circle, { strokeDasharray: `${dashLen} ${circumference}` });
      });
      return;
    }

    circles.forEach((circle, i) => {
      const dashLen = (ringSegments[i]?.pct ?? 0) * circumference;
      gsap.fromTo(
        circle,
        { strokeDasharray: `0 ${circumference}` },
        {
          strokeDasharray: `${dashLen} ${circumference}`,
          duration: duration.enter,
          ease: ease.reveal,
          delay: i * 0.09,
        },
      );
    });
  }, [circumference, ringSegments]);

  return (
    <div className="allocation-ring-wrap" aria-label="Portfolio allocation ring" role="img">
      <svg
        ref={svgRef}
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        className="allocation-ring-svg"
      >
        <circle
          cx={center}
          cy={center}
          r={radius}
          fill="none"
          stroke="var(--border)"
          strokeWidth={strokeWidth}
          opacity="0.4"
        />
        {ringSegments.map((seg, i) => {
          return (
            <circle
              key={seg.label ?? i}
              className="ring-segment"
              cx={center}
              cy={center}
              r={radius}
              fill="none"
              stroke={seg.color}
              strokeWidth={strokeWidth}
              strokeLinecap="round"
              strokeDasharray={`0 ${circumference}`}
              transform={`rotate(${seg.rotation} ${center} ${center})`}
              style={{ cursor: "pointer" }}
              onMouseEnter={(e) => {
                gsap.to(e.currentTarget, {
                  strokeWidth: strokeWidth + 4,
                  duration: duration.micro,
                  ease: ease.reveal,
                });
                if (tooltipRef.current) {
                  tooltipRef.current.textContent = `${seg.label}: ${(seg.pct * 100).toFixed(1)}%`;
                  tooltipRef.current.style.opacity = "1";
                }
              }}
              onMouseLeave={(e) => {
                gsap.to(e.currentTarget, {
                  strokeWidth,
                  duration: duration.micro,
                  ease: ease.reveal,
                });
                if (tooltipRef.current) {
                  tooltipRef.current.style.opacity = "0";
                }
              }}
            />
          );
        })}
      </svg>
      <span ref={tooltipRef} className="ring-tooltip" aria-live="polite" />
      {ringSegments.length > 0 && (
        <div className="ring-legend">
          {ringSegments.map((seg, i) => (
            <span key={seg.label ?? i} className="ring-legend-item">
              <span
                className="ring-legend-dot"
                style={{ background: seg.color }}
              />
              {seg.label}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
