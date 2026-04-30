"use client";

import { useEffect, useState } from "react";
import {
  API_BASE,
  createTransaction,
  getSeedStreamStatus,
  seedTransactions,
  startSeedStream,
  stopSeedStream,
  type SeedStreamStatus,
} from "@/lib/api";
import { useToastNotifications } from "@/app/providers";

export default function SeedPage() {
  const [message, setMessage] = useState("");
  const [seedStatus, setSeedStatus] = useState<SeedStreamStatus | null>(null);
  const [manual, setManual] = useState({
    merchant_raw: "",
    amount: "",
    currency: "GBP",
    country: "GB",
    description: "",
  });
  const { notify } = useToastNotifications();

  useEffect(() => {
    getSeedStreamStatus().then(setSeedStatus).catch(() => setSeedStatus(null));
  }, []);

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
          <div className="mt-4 rounded-2xl border border-white/10 p-3 text-sm">
            <p className="text-slate-300">Continuous seed: {seedStatus?.running ? "running" : "stopped"}</p>
            <p className="text-xs text-slate-500">Inserted: {seedStatus?.inserted ?? 0}</p>
            <div className="mt-2 flex gap-2">
              <button
                className="rounded-full bg-emerald-600 px-3 py-1.5 text-xs font-semibold"
                onClick={async () => {
                  const next = await startSeedStream(2);
                  setSeedStatus(next);
                  setMessage("Continuous seed started.");
                }}
              >
                Start 2s loop
              </button>
              <button
                className="rounded-full bg-rose-600 px-3 py-1.5 text-xs font-semibold"
                onClick={async () => {
                  const next = await stopSeedStream();
                  setSeedStatus(next);
                  setMessage("Continuous seed stopped.");
                }}
              >
                Stop loop
              </button>
            </div>
          </div>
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
      <div className="glass rounded-3xl p-5">
        <h3 className="text-lg font-semibold">Manual transaction</h3>
        <div className="mt-3 grid gap-2 md:grid-cols-2">
          <input
            value={manual.merchant_raw}
            onChange={(event) => setManual((v) => ({ ...v, merchant_raw: event.target.value }))}
            placeholder="Merchant"
            className="fin-input"
          />
          <input
            value={manual.amount}
            onChange={(event) => setManual((v) => ({ ...v, amount: event.target.value }))}
            type="number"
            step="0.01"
            placeholder="Amount"
            className="fin-input"
          />
          <input
            value={manual.currency}
            onChange={(event) => setManual((v) => ({ ...v, currency: event.target.value.toUpperCase() }))}
            placeholder="Currency"
            className="fin-input"
          />
          <input
            value={manual.country}
            onChange={(event) => setManual((v) => ({ ...v, country: event.target.value.toUpperCase() }))}
            placeholder="Country"
            className="fin-input"
          />
          <input
            value={manual.description}
            onChange={(event) => setManual((v) => ({ ...v, description: event.target.value }))}
            placeholder="Description (optional)"
            className="fin-input md:col-span-2"
          />
        </div>
        <button
          className="mt-3 rounded-full bg-violet-500 px-4 py-2 text-sm font-semibold"
          onClick={async () => {
            if (!manual.merchant_raw.trim() || !manual.amount.trim()) return;
            await createTransaction({
              merchant_raw: manual.merchant_raw.trim(),
              amount: Number(manual.amount),
              currency: manual.currency || "GBP",
              country: manual.country || "GB",
              description: manual.description || undefined,
            });
            setMessage("Manual transaction inserted.");
            notify(`Inserted ${manual.merchant_raw}`);
            setManual((v) => ({ ...v, merchant_raw: "", amount: "", description: "" }));
          }}
        >
          Insert transaction
        </button>
      </div>
      {message ? <p className="rounded-3xl bg-white/10 p-4 text-sm text-slate-200">{message}</p> : null}
    </section>
  );
}
