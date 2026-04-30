export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8080";

export type TxStatus =
  | "pending_classification"
  | "auto_categorised"
  | "needs_review"
  | "approved"
  | "fraud_confirmed"
  | "dismissed";

export type Classification = {
  category: string;
  subcategory?: string | null;
  fraud_score: number;
  confidence: number;
  rationale: string;
  flags: string[];
  model: string;
  agent_run_id: string;
};

export type Transaction = {
  id: string;
  account_id: string;
  customer_id: string;
  posted_at: string;
  amount: number;
  currency: string;
  merchant_raw: string;
  description?: string | null;
  country?: string | null;
  status: TxStatus;
  classification?: Classification | null;
};

export type TxList = {
  items: Transaction[];
  summary: Record<string, number>;
};

export type TxFilters = {
  status?: TxStatus;
  minFraud?: number;
  maxFraud?: number;
  category?: string;
  merchant?: string;
  country?: string;
  q?: string;
  limit?: number;
};

export type NewTransaction = {
  account_id?: string;
  customer_id?: string;
  posted_at?: string;
  amount: number;
  currency?: string;
  merchant_raw: string;
  description?: string;
  mcc?: string;
  country?: string;
};

export type SeedStreamStatus = {
  running: boolean;
  inserted: number;
  interval_seconds: number;
};

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "content-type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<T>;
}

export function listTransactions(filters?: TxStatus | TxFilters) {
  const params = new URLSearchParams();
  if (typeof filters === "string") {
    params.set("status", filters);
  } else if (filters) {
    if (filters.status) params.set("status", filters.status);
    if (filters.minFraud !== undefined) params.set("min_fraud", String(filters.minFraud));
    if (filters.maxFraud !== undefined) params.set("max_fraud", String(filters.maxFraud));
    if (filters.category) params.set("category", filters.category);
    if (filters.merchant) params.set("merchant", filters.merchant);
    if (filters.country) params.set("country", filters.country);
    if (filters.q) params.set("q", filters.q);
    if (filters.limit !== undefined) params.set("limit", String(filters.limit));
  }
  const qs = params.toString();
  return api<TxList>(`/api/finint/transactions${qs ? `?${qs}` : ""}`);
}

export function getTransaction(id: string) {
  return api<Transaction>(`/api/finint/transactions/${id}`);
}

export function seedTransactions(n = 50) {
  return api<{ inserted: number; ids: string[] }>(`/api/finint/transactions/seed?n=${n}`, {
    method: "POST",
  });
}

export function createTransaction(body: NewTransaction) {
  return api<{ ok: boolean; id: string; transaction: Transaction }>(`/api/finint/transactions`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getSeedStreamStatus() {
  return api<SeedStreamStatus>(`/api/finint/transactions/seed/stream`);
}

export function startSeedStream(intervalSeconds = 2) {
  return api<SeedStreamStatus>(`/api/finint/transactions/seed/stream/start?interval_seconds=${intervalSeconds}`, {
    method: "POST",
  });
}

export function stopSeedStream() {
  return api<SeedStreamStatus>(`/api/finint/transactions/seed/stream/stop`, {
    method: "POST",
  });
}

export function reviewTransaction(
  id: string,
  body: { decision: string; category?: string; notes?: string },
) {
  return api<{ ok: boolean; transaction: Transaction }>(`/api/finint/transactions/${id}/review`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function explainTransaction(id: string) {
  return api<{ answer: string }>(`/api/finint/transactions/${id}/explain`, { method: "POST" });
}
