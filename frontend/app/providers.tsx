"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { API_BASE, type Transaction } from "@/lib/api";

type Toast = { id: string; message: string };
type ToastContextType = { notify: (message: string) => void };

const ToastContext = createContext<ToastContextType | null>(null);

function ToastViewport({ toasts }: { toasts: Toast[] }) {
  return (
    <div className="fixed right-3 top-3 z-[70] flex w-full max-w-sm flex-col gap-2">
      {toasts.map((toast) => (
        <div key={toast.id} className="rounded-xl border border-violet-400/40 bg-slate-950/95 px-3 py-2 text-sm text-slate-100 shadow-xl">
          {toast.message}
        </div>
      ))}
    </div>
  );
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(() => new QueryClient());
  const [toasts, setToasts] = useState<Toast[]>([]);

  const notify = useCallback((message: string) => {
    const id = crypto.randomUUID();
    setToasts((items) => [...items, { id, message }]);
    window.setTimeout(() => setToasts((items) => items.filter((item) => item.id !== id)), 5000);
  }, []);

  useEffect(() => {
    const statusByTx = new Map<string, string>();
    const source = new EventSource(`${API_BASE}/api/finint/transactions/events`);
    source.addEventListener("transaction", (event) => {
      try {
        const tx = JSON.parse((event as MessageEvent).data) as Transaction;
        const prev = statusByTx.get(tx.id);
        statusByTx.set(tx.id, tx.status);
        if (prev === tx.status) return;
        if (tx.status === "needs_review") notify(`Review needed: ${tx.merchant_raw}`);
        if (tx.status === "fraud_confirmed") notify(`Fraud confirmed: ${tx.merchant_raw}`);
      } catch {
        notify("Live event parsing error.");
      }
    });
    source.addEventListener("summary", () => client.invalidateQueries({ queryKey: ["transactions"] }));
    return () => source.close();
  }, [client, notify]);

  const value = useMemo(() => ({ notify }), [notify]);
  return (
    <QueryClientProvider client={client}>
      <ToastContext.Provider value={value}>
        {children}
        <ToastViewport toasts={toasts} />
      </ToastContext.Provider>
    </QueryClientProvider>
  );
}

export function useToastNotifications() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToastNotifications must be used inside Providers.");
  return ctx;
}
