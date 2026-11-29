import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Enterprise MCP Control Center",
  description:
    "Real-time full-stack dashboard for Blast Radius Graph Analysis, AWS IAM Auditing, Redis 7 Telemetry, and RAG Guardrails.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="dark h-full antialiased">
      <body className="min-h-full flex flex-col bg-[#070b14] text-slate-100 selection:bg-cyan-500/30">
        {children}
      </body>
    </html>
  );
}
