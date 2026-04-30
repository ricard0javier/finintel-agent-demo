# Track 2 Financial Intelligence — Decision Log

## Context

Objective: ship a demo-ready Track 2 solution in ~2 hours on top of `bluteksbot`, maximizing hackathon core score and keeping implementation simple, reliable, and extensible.

Scope chosen: backend-first financial intelligence flow + mobile-friendly Next.js UI + hybrid search foundation + future-ready agent interface.

## Key Decisions Taken

### 1) Reuse existing backend architecture instead of rewriting
- Kept existing FastAPI + MongoDB + Deep Agent + scheduler/telegram foundations.
- Added Financial Intelligence vertical as incremental modules.
- Rationale: fastest route to a stable demo and lower integration risk.

### 2) Data model centered on reviewability
- Added transaction domain models (`Transaction`, `Classification`, `HumanReview`, statuses/decisions).
- Added indexes for review and fraud workflows (`status`, `customer_id+posted_at`, `classification.fraud_score`).
- Rationale: optimize query patterns used in judging demo (`needs_review`, suspicious/fraud listing, customer-level drilldown).

### 3) Event-driven processing using MongoDB change streams
- Implemented `TransactionWatcher` to react to inserts and updates.
- Insert triggers classification + embedding refresh; relevant updates trigger embedding refresh.
- Rationale: visible “agent reacts to money events” behavior and async processing for reliability.

### 4) HITL workflow as product centerpiece
- Added review actions (`approve`, `mark_fraud`, `correct`, etc.).
- Preserved and merged review flags to avoid data loss.
- Ensured review updates produce a full valid classification object (no partial shape corruption).
- Rationale: directly addresses Track 2 rubric around confidence, escalation, and safe decisions.

### 5) Mobile-friendly Next.js cockpit for demo clarity
- New `frontend/` app with pages: live feed, review queue, transactions list/detail, seed/upload.
- Re-categorize UX changed from free-text prompt to category picker + custom input.
- Rationale: clear demo narrative and better operator UX under time pressure.

### 6) API compatibility and extension readiness
- Added dedicated `/api/finint` routes (single/bulk ingest, seed, listing, review, explain, SSE events).
- Added Cursor-SDK-shaped Python wrapper (`src/agent/sdk.py`) for future migration.
- Rationale: extensibility for mobile/SDK roadmap without blocking current demo.

### 7) Hybrid search direction
- Initial keyword-style filtering was upgraded to hybrid retrieval path:
  - Atlas Search fuzzy lexical (`$search`)
  - Vector Search semantic (`$vectorSearch`)
  - score fusion
- Switched transaction embeddings to VoyageAI and moved embedding generation async via watcher.
- Rationale: better semantic/fuzzy retrieval while preserving fast filtering controls.

## Assumptions Made

- MongoDB deployment supports replica set + change streams.
- Atlas Search and Vector Search indexes are available (or can be created via startup command).
- VoyageAI key and outbound network access are available in runtime.
- Demo acceptance prioritizes reliability and explainability over perfect model quality.
- Existing unrelated repo changes are intentionally preserved.

## Issues Found and Fixed During Build

- Missing `voyageai` runtime dependency in conda env (`ModuleNotFoundError`) resolved by installing package and adding it to `requirements.txt`.
- Frontend SSE parsing now handles malformed payloads and surfaces stream errors.
- CSV ingest now returns user-friendly `400` errors for bad rows (date/amount format).
- Query invalidation now refreshes both list and transaction detail caches after review.
- Build-time `NEXT_PUBLIC_API_BASE` now passed into frontend Docker build args.

## Current Gaps / Risks

1. **Index creation variance**
   - Atlas search index bootstrap is best-effort; some Mongo variants may reject `createSearchIndexes`.
   - Fallback behavior may degrade to regex-like search quality.

2. **Async embedding eventual consistency**
   - Searchability of very new/updated docs depends on watcher lag.
   - UI may momentarily show stale semantic ranking after edits.

3. **Search quality tuning still basic**
   - Score weights and NL parser heuristics are static.
   - No offline relevance evaluation loop yet.

4. **Tests are limited**
   - Most fixes validated via lint/build/runtime checks, not full automated integration tests.

5. **Ops hardening pending**
   - Need explicit production runbook for Voyage key, Atlas index verification, and watcher health checks.

## Recommended Next Steps (Priority Order)

### P0 — Demo readiness
1. Add `VOYAGE_API_KEY` to `.env`/`.env.prod` and verify import at startup.
2. Verify Atlas text/vector indexes exist and are queryable.
3. Seed data and run full demo path end-to-end:
   - ingest -> classify -> review -> recategorize -> hybrid search query.
4. Capture one clean 90-second demo script/video.

### P1 — Reliability
1. Add integration tests for:
   - change-stream classification path,
   - review update invariants,
   - CSV error handling,
   - hybrid search fallback behavior.
2. Add watcher metrics/log counters for:
   - classification failures,
   - embedding refresh latency,
   - skipped/unsupported index setup.

### P2 — Product polish
1. Add active filter chips + clear-all controls.
2. Persist saved search presets for judges/operators.
3. Expose review queue summary in Telegram (`/review_queue`) as planned.

### P3 — Strategic follow-up
1. Replace local SDK facade backend with real `@cursor/sdk` cloud runtime.
2. Add structured relevance evaluation for hybrid search tuning.
3. Introduce RBAC/audit-friendly reviewer identity handling.

## Final Outcome Snapshot

- Financial Intelligence backend and UI are implemented and running.
- Core Track 2 story is covered: categorize + detect + explain + escalate with HITL.
- Architecture now supports async semantic indexing and hybrid retrieval.
- Remaining work is primarily hardening, test coverage, and productionization.
