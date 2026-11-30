"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const CHAPTERS = [
  { href: "/", label: "Overview", step: "01" },
  { href: "/onboarding", label: "Intake", step: "02" },
  { href: "/dashboard", label: "Dashboard", step: "03" },
];

function chapterIndex(pathname) {
  if (pathname === "/") return 0;
  if (pathname?.startsWith("/onboarding")) return 1;
  if (pathname?.startsWith("/dashboard")) return 2;
  return 0;
}

export function AppFrame({
  eyebrow,
  title,
  summary,
  cta,
  children,
  variant,
  proofStrip,
}) {
  const pathname = usePathname();
  const frameVariant = variant ?? (pathname === "/" ? "landing" : "workspace");
  const activeChapter = chapterIndex(pathname);

  return (
    <main className={`app-frame app-frame-${frameVariant}`}>
      <header className="app-header">
        <div className="brand-block">
          <span className="breadcrumb-parent">Portfolio Engine</span>
          <Link className="wordmark" href="/">
            Adaptive Portfolio Intelligence Engine
          </Link>
        </div>
        <nav className="chapter-rail" aria-label="Platform chapters">
          {CHAPTERS.map((chapter, index) => {
            const isActive = index === activeChapter;
            const isCompleted = index < activeChapter;
            let stateClass = "";
            if (isActive) stateClass = "chapter-active";
            else if (isCompleted) stateClass = "chapter-done";

            return (
              <Link
                className={`chapter-pill ${stateClass}`}
                href={chapter.href}
                key={chapter.href}
                aria-current={isActive ? "step" : undefined}
              >
                <span className="chapter-step">{chapter.step}</span>
                {chapter.label}
              </Link>
            );
          })}
        </nav>
      </header>

      {proofStrip ? (
        <div className="proof-strip" role="status" aria-label="Intake progress">
          {proofStrip}
        </div>
      ) : null}

      <section className={`hero-panel hero-panel-${frameVariant}`}>
        <div className="hero-copy">
          <p className="hero-eyebrow">{eyebrow}</p>
          <h1>{title}</h1>
          <p className="hero-summary">{summary}</p>
        </div>
        {cta ? (
          <div className={`hero-cta hero-cta-${frameVariant}`}>{cta}</div>
        ) : null}
      </section>

      <section className="page-panel">{children}</section>
    </main>
  );
}
