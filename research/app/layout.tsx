import type { Metadata } from "next";
import "@fontsource-variable/inter";
import "@fontsource-variable/newsreader";
import "./globals.css";
import "./library.css";
import "./audits.css";
import "./protocols.css";
import "./synthesis.css";
import "./timeline.css";
import "./integrity.css";
import "./forensics.css";
import "./vaccines.css";
import "./outcomes.css";
import "./fatality.css";
import "./fatality-print.css";
import "./comparison.css";
import "./comparison-print.css";
import "./dayzero.css";
import "./dayzero-print.css";
import "./older.css";
import "./older-print.css";
import "./dcci.css";
import "./dcci-print.css";
import "./ade.css";
import "./causes.css";
import "./authors.css";
import "./claims.css";

export const metadata: Metadata = {
  title: "COVID Lens · Evidence review",
  description:
    "Trace COVID-19 trial findings back to the studies, versions and calculations behind them.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
