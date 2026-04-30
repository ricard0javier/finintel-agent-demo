"use client";

import { useState } from "react";
import { API_BASE, seedTransactions } from "@/lib/api";

export default function SeedPage() {
  const [message, setMessage] = useState("");

  async function uploadCsv(file: File | null) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`${API_BASE}/api/finint/transactions/bulk`, {
      method: "POST",
      body: form,
    });
    if (!res.ok) throw new Error(await res.text());
    const data = (await res.json()) as { inserted: number };
    setMessage(`Uploaded ${data.inserted} transactions.`);
  }

  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold">Demo Ingest</h2>
        <p className="text-sm text-slate-400">Seed synthetic transactions or upload a CSV with merchant_raw, amount, currency, posted_at.</p>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <div className="glass rounded-3xl p-5">
          <h3 className="text-lg font-semibold">Synthetic seed</h3>
          <p className="mt-2 text-sm text-slate-400">Creates obvious, normal, and ambiguous transactions for the live demo.</p>
          <button
            className="mt-4 rounded-full bg-violet-500 px-4 py-2 text-sm font-semibold"
            onClick={async () => setMessage(`Seeded ${(await seedTransactions(50)).inserted} transactions.`)}
          >
            Seed 50
          </button>
        </div>
        <div className="glass rounded-3xl p-5">
          <h3 className="text-lg font-semibold">CSV upload</h3>
          <input
            type="file"
            accept=".csv,text/csv"
            className="mt-4 block w-full rounded-2xl bg-white/10 p-3 text-sm"
            onChange={(event) => uploadCsv(event.currentTarget.files?.[0] ?? null).catch((err) => setMessage(err.message))}
          />
        </div>
      </div>
      {message ? <p className="rounded-3xl bg-white/10 p-4 text-sm text-slate-200">{message}</p> : null}
    </section>
  );
}
