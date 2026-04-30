"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { TransactionCard } from "@/components/TransactionCard";
import { explainTransaction, getTransaction } from "@/lib/api";

export default function TransactionDetail() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [answer, setAnswer] = useState("");
  const { data: tx } = useQuery({
    queryKey: ["transaction", id],
    queryFn: () => getTransaction(id),
    refetchInterval: 2500,
  });

  if (!tx) return <p className="text-slate-400">Loading transaction...</p>;

  return (
    <section className="space-y-4">
      <TransactionCard tx={tx} />
      <div className="glass rounded-3xl p-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">Explain this charge</h2>
            <p className="text-sm text-slate-400">Customer-safe answer with agent confidence and risk context.</p>
          </div>
          <button
            className="rounded-full bg-violet-500 px-4 py-2 text-sm font-semibold"
            onClick={async () => setAnswer((await explainTransaction(tx.id)).answer)}
          >
            Explain
          </button>
        </div>
        {answer ? <p className="mt-4 rounded-2xl bg-white/10 p-4 text-sm leading-6 text-slate-200">{answer}</p> : null}
      </div>
    </section>
  );
}
