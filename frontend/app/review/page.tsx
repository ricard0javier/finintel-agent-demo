"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { TransactionCard } from "@/components/TransactionCard";
import { listTransactions, reviewTransaction } from "@/lib/api";

const CATEGORY_OPTIONS = [
  "Transport",
  "Groceries",
  "Food & Drink",
  "Software",
  "Travel",
  "Income",
  "Finance",
  "Utilities",
  "Health",
  "Shopping",
  "Other",
];

export default function ReviewPage() {
  const queryClient = useQueryClient();
  const [recategoriseTxId, setRecategoriseTxId] = useState<string | null>(null);
  const [customCategory, setCustomCategory] = useState("");
  const [minFraud, setMinFraud] = useState("0.5");
  const [nlQuery, setNlQuery] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["transactions", "needs_review", minFraud, nlQuery],
    queryFn: () =>
      listTransactions({
        status: "needs_review",
        minFraud: minFraud ? Number(minFraud) : undefined,
        q: nlQuery || undefined,
      }),
    refetchInterval: 2500,
  });

  async function decide(id: string, decision: string, category?: string) {
    await reviewTransaction(id, {
      decision,
      category,
      notes: "Reviewed during live demo; persist as future memory.",
    });
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["transactions"] }),
      queryClient.invalidateQueries({ queryKey: ["transaction", id] }),
    ]);
  }

  const selectedTx = (data?.items ?? []).find((tx) => tx.id == recategoriseTxId) ?? null;

  async function submitRecategorise(category: string) {
    if (!recategoriseTxId) return;
    const trimmed = category.trim();
    if (!trimmed) return;
    await decide(recategoriseTxId, "correct", trimmed);
    setRecategoriseTxId(null);
    setCustomCategory("");
  }

  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold">Human Review Queue</h2>
        <p className="text-sm text-slate-400">Uncertain or risky transactions pause here before downstream decisions.</p>
      </div>
      <div className="grid gap-2 md:grid-cols-2">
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
          placeholder='Natural language search: "suspicious groceries in UK"'
          className="rounded-xl bg-white/10 px-3 py-2 text-sm"
        />
      </div>
      {isLoading ? <p className="text-slate-400">Loading...</p> : null}
      <div className="grid gap-3">
        {(data?.items ?? []).map((tx) => (
          <TransactionCard
            key={tx.id}
            tx={tx}
            actions={
              <>
                <button className="rounded-full bg-emerald-500 px-4 py-2 text-sm font-semibold" onClick={() => decide(tx.id, "approve")}>
                  Approve
                </button>
                <button className="rounded-full bg-rose-500 px-4 py-2 text-sm font-semibold" onClick={() => decide(tx.id, "mark_fraud")}>
                  Mark fraud
                </button>
                <button
                  className="rounded-full bg-white/10 px-4 py-2 text-sm font-semibold"
                  onClick={() => {
                    setRecategoriseTxId(tx.id);
                    setCustomCategory(tx.classification?.category ?? "");
                  }}
                >
                  Re-categorise
                </button>
              </>
            }
          />
        ))}
      </div>
      {selectedTx ? (
        <div className="fixed inset-0 z-50 flex items-end bg-black/60 p-4 sm:items-center sm:justify-center">
          <div className="w-full max-w-md rounded-3xl border border-white/10 bg-ink p-4 shadow-2xl">
            <div className="mb-3">
              <h3 className="text-lg font-semibold">Re-categorise transaction</h3>
              <p className="text-sm text-slate-400">{selectedTx.merchant_raw}</p>
            </div>
            <div className="mb-4">
              <label className="mb-1 block text-xs uppercase tracking-[0.2em] text-slate-500">Custom category</label>
              <input
                value={customCategory}
                onChange={(event) => setCustomCategory(event.target.value)}
                placeholder="Type a new category"
                className="w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-sm outline-none ring-violet-400 focus:ring-2"
              />
              <button
                className="mt-2 w-full rounded-xl bg-violet-500 px-3 py-2 text-sm font-semibold"
                onClick={() => submitRecategorise(customCategory)}
              >
                Use custom category
              </button>
            </div>
            <div className="mb-4">
              <p className="mb-2 text-xs uppercase tracking-[0.2em] text-slate-500">Quick options</p>
              <div className="flex max-h-44 flex-wrap gap-2 overflow-auto pr-1">
                {CATEGORY_OPTIONS.map((category) => (
                  <button
                    key={category}
                    className="rounded-full bg-white/10 px-3 py-1.5 text-sm hover:bg-white/20"
                    onClick={() => submitRecategorise(category)}
                  >
                    {category}
                  </button>
                ))}
              </div>
            </div>
            <button
              className="w-full rounded-xl border border-white/20 px-3 py-2 text-sm font-semibold"
              onClick={() => {
                setRecategoriseTxId(null);
                setCustomCategory("");
              }}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}
      {!isLoading && !data?.items.length ? <p className="rounded-3xl bg-white/5 p-6 text-slate-400">Queue clear. Seed data to generate review cases.</p> : null}
    </section>
  );
}
