"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { TransactionCard } from "@/components/TransactionCard";
import { listTransactions, type TxStatus } from "@/lib/api";

const filters: Array<{ label: string; value?: TxStatus }> = [
  { label: "All" },
  { label: "Review", value: "needs_review" },
  { label: "Auto", value: "auto_categorised" },
  { label: "Fraud", value: "fraud_confirmed" },
  { label: "Approved", value: "approved" },
];

export default function TransactionsPage() {
  const [status, setStatus] = useState<TxStatus | undefined>();
  const [category, setCategory] = useState("");
  const [minFraud, setMinFraud] = useState("");
  const [nlQuery, setNlQuery] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["transactions", status ?? "all", category, minFraud, nlQuery],
    queryFn: () =>
      listTransactions({
        status,
        category: category || undefined,
        minFraud: minFraud ? Number(minFraud) : undefined,
        q: nlQuery || undefined,
      }),
    refetchInterval: 3000,
  });

  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold">Transactions</h2>
        <p className="text-sm text-slate-400">Filter all agent decisions and review outcomes.</p>
      </div>
      <div className="grid gap-2 md:grid-cols-3">
        <input
          value={category}
          onChange={(event) => setCategory(event.target.value)}
          placeholder="Category filter (e.g. Travel)"
          className="rounded-xl bg-white/10 px-3 py-2 text-sm"
        />
        <input
          type="number"
          min="0"
          max="1"
          step="0.1"
          value={minFraud}
          onChange={(event) => setMinFraud(event.target.value)}
          placeholder="Min fraud score (0-1)"
          className="rounded-xl bg-white/10 px-3 py-2 text-sm"
        />
        <input
          value={nlQuery}
          onChange={(event) => setNlQuery(event.target.value)}
          placeholder='Natural language search: "high risk travel in UK"'
          className="rounded-xl bg-white/10 px-3 py-2 text-sm"
        />
      </div>
      <div className="flex flex-wrap gap-2">
        {filters.map((filter) => (
          <button
            key={filter.label}
            className={`rounded-full px-4 py-2 text-sm ${status === filter.value ? "bg-violet-500" : "bg-white/10"}`}
            onClick={() => setStatus(filter.value)}
          >
            {filter.label}
          </button>
        ))}
      </div>
      {isLoading ? <p className="text-slate-400">Loading...</p> : null}
      <div className="grid gap-3 md:grid-cols-2">
        {(data?.items ?? []).map((tx) => (
          <TransactionCard key={tx.id} tx={tx} />
        ))}
      </div>
    </section>
  );
}
