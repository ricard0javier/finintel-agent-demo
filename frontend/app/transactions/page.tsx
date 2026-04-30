"use client";

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { TransactionRow } from "@/components/TransactionRow";
import { listTransactions, type TxStatus } from "@/lib/api";
import { deletePreset, loadPresets, savePreset, type SearchPreset } from "@/lib/searchPresets";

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
  const [presetName, setPresetName] = useState("");
  const [presets, setPresets] = useState<Array<SearchPreset<{ status?: TxStatus; category: string; minFraud: string; nlQuery: string }>>>([]);

  const currentFilters = useMemo(
    () => ({
      status,
      category,
      minFraud,
      nlQuery,
    }),
    [status, category, minFraud, nlQuery],
  );

  useEffect(() => {
    setPresets(loadPresets("tx-filter-presets"));
  }, []);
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
          className="fin-input"
        />
        <input
          type="number"
          min="0"
          max="1"
          step="0.1"
          value={minFraud}
          onChange={(event) => setMinFraud(event.target.value)}
          placeholder="Min fraud score (0-1)"
          className="fin-input"
        />
        <input
          value={nlQuery}
          onChange={(event) => setNlQuery(event.target.value)}
          placeholder='Natural language search: "high risk travel in UK"'
          className="fin-input"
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
      <div className="glass rounded-2xl p-3">
        <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
          <span className="text-slate-400">Active filters:</span>
          {status ? <button className="rounded-full bg-white/10 px-2 py-1" onClick={() => setStatus(undefined)}>status: {status} x</button> : null}
          {category ? <button className="rounded-full bg-white/10 px-2 py-1" onClick={() => setCategory("")}>category: {category} x</button> : null}
          {minFraud ? <button className="rounded-full bg-white/10 px-2 py-1" onClick={() => setMinFraud("")}>min_fraud: {minFraud} x</button> : null}
          {nlQuery ? <button className="rounded-full bg-white/10 px-2 py-1" onClick={() => setNlQuery("")}>q: {nlQuery} x</button> : null}
          <button
            className="rounded-full border border-white/20 px-2 py-1"
            onClick={() => {
              setStatus(undefined);
              setCategory("");
              setMinFraud("");
              setNlQuery("");
            }}
          >
            Clear all
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input value={presetName} onChange={(event) => setPresetName(event.target.value)} placeholder="Preset name" className="fin-input max-w-48" />
          <button
            className="rounded-full bg-violet-500 px-3 py-2 text-xs font-semibold"
            onClick={() => {
              if (!presetName.trim()) return;
              setPresets(savePreset("tx-filter-presets", presetName, currentFilters));
              setPresetName("");
            }}
          >
            Save preset
          </button>
          {presets.map((preset) => (
            <div key={preset.id} className="flex items-center gap-1 rounded-full bg-white/10 px-2 py-1 text-xs">
              <button
                onClick={() => {
                  setStatus(preset.filters.status);
                  setCategory(preset.filters.category);
                  setMinFraud(preset.filters.minFraud);
                  setNlQuery(preset.filters.nlQuery);
                }}
              >
                {preset.name}
              </button>
              <button className="text-slate-400" onClick={() => setPresets(deletePreset("tx-filter-presets", preset.id))}>
                x
              </button>
            </div>
          ))}
        </div>
      </div>
      {isLoading ? <p className="text-slate-400">Loading...</p> : null}
      <div className="glass overflow-x-auto rounded-2xl">
        <div className="table-row-grid border-b border-white/10 bg-white/5 px-3 py-2 text-xs uppercase tracking-[0.16em] text-slate-400">
          <div>Merchant</div>
          <div>Status</div>
          <div>Category</div>
          <div>Conf</div>
          <div>Amount</div>
          <div>Posted</div>
          <div className="text-right">Actions</div>
        </div>
        {(data?.items ?? []).map((tx) => (
          <TransactionRow key={tx.id} tx={tx} />
        ))}
      </div>
    </section>
  );
}
