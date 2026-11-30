import { IBM_Plex_Mono, Manrope } from "next/font/google";

import { SmoothScroller } from "./_components/SmoothScroller";
import "lenis/dist/lenis.css";
import "./globals.css";

const manrope = Manrope({
  subsets: ["latin"],
  variable: "--font-display",
  display: "swap",
  weight: ["400", "500", "600", "700", "800"],
});

const plexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
  weight: ["400", "500"],
});

export const metadata = {
  title: "APIE Portfolio Engine",
  description:
    "Adaptive Portfolio Intelligence Engine: deterministic onboarding, Level-0 risk-parity order compilation, and tax-aware rebalance previews.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body
        className={`${manrope.variable} ${plexMono.variable}`}
      >
        <SmoothScroller>{children}</SmoothScroller>
      </body>
    </html>
  );
}
