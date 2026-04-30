import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "FinIntel Agent",
  description: "Financial Intelligence review cockpit",
};

const nav = [
  ["Live", "/"],
  ["Review", "/review"],
  ["Transactions", "/transactions"],
  ["Seed", "/seed"],
] as const;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Providers>
          <main className="mx-auto flex min-h-screen w-full max-w-6xl flex-col px-4 py-4 sm:px-6">
            <header className="mb-6 flex flex-col gap-4 rounded-3xl border border-white/10 bg-white/5 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <p className="text-xs uppercase tracking-[0.35em] text-violet-300">Track 2</p>
                <h1 className="text-2xl font-semibold">FinIntel Agent</h1>
                <p className="text-sm text-slate-400">Categorise, detect fraud, escalate uncertainty.</p>
              </div>
              <nav className="grid grid-cols-4 gap-2 text-sm">
                {nav.map(([label, href]) => (
                  <Link key={href} href={href} className="rounded-full bg-white/10 px-3 py-2 text-center hover:bg-white/20">
                    {label}
                  </Link>
                ))}
              </nav>
            </header>
            {children}
          </main>
        </Providers>
      </body>
    </html>
  );
}
