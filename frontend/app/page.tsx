"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { MetricCard } from "@/components/MetricCard";
import { TransactionCard } from "@/components/TransactionCard";
import { API_BASE, listTransactions, seedTransactions, type Transaction } from "@/lib/api";

export default function Home() {
  const queryClient = useQueryClient();
  const [live, setLive] = useState<Transaction[]>([]);
  const [streamError, setStreamError] = useState<string | null>(null);
  const { data, refetch } = useQuery({ queryKey: ["transactions"], queryFn: () => listTransactions() });

  useEffect(() => {
    const source = new EventSource(`${API_BASE}/api/finint/transactions/events`);
    source.addEventListener("transaction", (event) => {
      try {
        const tx = JSON.parse((event as MessageEvent).data) as Transaction;
        setLive((items) => [tx, ...items.filter((item) => item.id !== tx.id)].slice(0, 8));
        setStreamError(null);
        queryClient.invalidateQueries({ queryKey: ["transactions"] });
      } catch (error) {
        console.error("Malformed transaction event payload.", error);
        setStreamError("Live stream payload error: received malformed transaction event.");
      }
    });
    source.addEventListener("summary", () => queryClient.invalidateQueries({ queryKey: ["transactions"] }));
    source.addEventListener("error", () => {
      setStreamError("Live stream disconnected. The browser will keep retrying automatically.");
    });
    return () => source.close();
  }, [queryClient]);

  const summary = data?.summary ?? {};
  const autoRate = summary.total ? Math.round(((summary.auto_categorised ?? 0) / summary.total) * 100) : 0;

  return (
    <section className="space-y-6">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <MetricCard label="Total" value={summary.total ?? 0} />
        <MetricCard label="Auto-cleared" value={`${autoRate}%`} />
        <MetricCard label="Needs review" value={summary.needs_review ?? 0} />
        <MetricCard label="Fraud confirmed" value={summary.fraud_confirmed ?? 0} />
      </div>

      <div className="glass rounded-3xl p-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">Live Agent Feed</h2>
            <p className="text-sm text-slate-400">MongoDB change stream → classifier → UI update.</p>
            {streamError ? <p className="mt-2 text-sm text-amber-300">{streamError}</p> : null}
          </div>
          <button
            className="rounded-full bg-violet-500 px-4 py-2 text-sm font-semibold"
            onClick={async () => {
              await seedTransactions(50);
              await refetch();
            }}
          >
            Seed 50
          </button>
        </div>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        {(live.length ? live : data?.items ?? []).slice(0, 8).map((tx) => (
          <TransactionCard key={tx.id} tx={tx} />
        ))}
      </div>
    </section>
  );
}
