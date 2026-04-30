import Link from "next/link";
import type { Transaction } from "@/lib/api";

export function TransactionCard({ tx, actions }: { tx: Transaction; actions?: React.ReactNode }) {
  const cls = tx.classification;
  return (
    <article className="glass rounded-3xl p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs uppercase tracking-[0.25em] text-slate-500">{tx.status.replaceAll("_", " ")}</p>
          <Link href={`/transactions/${tx.id}`} className="mt-1 block text-lg font-semibold hover:text-violet-300">
            {tx.merchant_raw}
          </Link>
          <p className="text-sm text-slate-400">{tx.description ?? "No description"}</p>
        </div>
        <p className={tx.amount < 0 ? "text-xl font-semibold text-rose-300" : "text-xl font-semibold text-emerald-300"}>
          {tx.currency} {tx.amount.toFixed(2)}
        </p>
      </div>
      {cls ? (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap gap-2 text-xs">
            <span className="rounded-full bg-violet-500/20 px-3 py-1 text-violet-200">{cls.category}</span>
            <span className="rounded-full bg-slate-500/20 px-3 py-1 text-slate-200">
              confidence {(cls.confidence * 100).toFixed(0)}%
            </span>
            <span className="rounded-full bg-rose-500/20 px-3 py-1 text-rose-200">
              fraud {(cls.fraud_score * 100).toFixed(0)}%
            </span>
          </div>
          <p className="text-sm text-slate-300">{cls.rationale}</p>
        </div>
      ) : (
        <p className="mt-4 text-sm text-slate-400">Waiting for the change-stream agent...</p>
      )}
      {actions ? <div className="mt-4 flex flex-wrap gap-2">{actions}</div> : null}
    </article>
  );
}
