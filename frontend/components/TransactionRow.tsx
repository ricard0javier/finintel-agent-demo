import Link from "next/link";
import type { Transaction } from "@/lib/api";

const statusTone: Record<string, string> = {
  needs_review: "text-amber-300",
  fraud_confirmed: "text-rose-300",
  approved: "text-emerald-300",
  auto_categorised: "text-cyan-300",
};

export function TransactionRow({ tx, actions }: { tx: Transaction; actions?: React.ReactNode }) {
  const cls = tx.classification;
  return (
    <div className="table-row-grid border-b border-white/10 px-3 py-3 text-sm last:border-b-0">
      <div>
        <Link href={`/transactions/${tx.id}`} className="font-semibold hover:text-violet-300">
          {tx.merchant_raw}
        </Link>
        <p className="text-xs text-slate-400">{tx.description ?? "No description"}</p>
      </div>
      <div className={statusTone[tx.status] ?? "text-slate-300"}>{tx.status.replaceAll("_", " ")}</div>
      <div>{cls?.category ?? "Pending"}</div>
      <div>{cls ? `${Math.round(cls.confidence * 100)}%` : "-"}</div>
      <div className={tx.amount < 0 ? "text-rose-300" : "text-emerald-300"}>
        {tx.currency} {tx.amount.toFixed(2)}
      </div>
      <div>{new Date(tx.posted_at).toLocaleString()}</div>
      <div className="flex flex-wrap justify-end gap-2">{actions}</div>
    </div>
  );
}
