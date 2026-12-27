# 骑手招聘 Agent 化信息收集平台 · 任务 4/5 MVP — 管理驾驶舱与配置后台

Runnable MVP slice for ClawHunt problem 1805 (task 4/5 of 5, $600 escrow-funded).
It proves the shared contract end-to-end: synthetic events in → aggregate
metrics API → React dashboard. It is **not** the full 2–3 week system;
see [Full-delivery plan](#full-delivery-plan-2-3-weeks) for what remains.

> **Data notice:** everything here is synthetic. Candidate tokens look like
> `cand-000123`. No real names, phone numbers, or personal info exist in
> this repo, its database, or its tests.

## Quick start (Docker — one command)

```bash
docker compose up --build        # api :8000, web :8080, postgres :5432, redis :6379
docker compose --profile seed run --rm seed   # first run only: 12,000 synthetic events
```

- Dashboard: <http://localhost:8080>
- API docs (OpenAPI): <http://localhost:8000/docs>
- Staff token for the demo: `demo-staff-token`
  (`Authorization: Bearer demo-staff-token`)

## Quick start (local, no Docker)

```bash
# 1. Seed the demo database (SQLite, deterministic seed 42)
python3 scripts/generate_data.py            # writes ./data/app.db (12,001 events)

# 2. Backend
python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements.txt
DATABASE_URL='sqlite:////home/hatch/workspace/clawhunt-task4-mvp/data/app.db' \
  backend/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir backend

# 3. Frontend (new terminal)
cd web && npm install && npm run dev       # or: npm run build && npm run preview
```

## Stack & reused open-source components

| Layer | Component | License |
|---|---|---|
| API | FastAPI 0.169, Uvicorn 0.58 | MIT / BSD |
| ORM / DB driver | SQLAlchemy 2.1, pg8000 1.31 (Postgres), SQLite (dev/tests) | MIT / BSD-3-Clause / public domain |
| Database | PostgreSQL 16 + pgvector (`pgvector/pgvector:pg16`) | PostgreSQL |
| Cache | Redis 7.2 (`redis:7.2-alpine`) | BSD-3-Clause |
| Frontend | React 18, Vite 5, Ant Design 5 | MIT |
| Web server | nginx:alpine | BSD-2-Clause |
| Tests | pytest 9.2, httpx 0.29 | MIT / BSD |

No GPL/AGPL dependencies anywhere. No psycopg (LGPL) — Postgres is reached
via pg8000. Vector search (pgvector) is provisioned for the full delivery;
the MVP does not use vector columns yet.

## API (all under `/api/v1`, JSON)

Staff auth: `Authorization: Bearer <STAFF_TOKEN>` (env `STAFF_TOKEN`,
demo default `demo-staff-token`). Every error returns
`{"code": "<snake_case>", "message": "..."}` — codes: `unauthorized` (401),
`bad_request` (400), `not_found` (404), `internal` (500).

| Endpoint | Returns |
|---|---|
| `GET /health` (no auth) | `{"status": "ok"}` |
| `GET /api/v1/metrics/overview` | 8 KPIs: total inbound, AI reception rate, signup completion rate, AI first-response mean + P95 (ms), booking-to-interview rate, handoff rate, hires |
| `GET /api/v1/metrics/funnel` | inbound → signup complete → booked → interviewed → hired, with per-stage conversion |
| `GET /api/v1/metrics/channels` | Per-channel table (inbound, signup/booking/interview/handoff rates, hires) |
| `GET /api/v1/metrics/concurrency` | Hourly active-session buckets + design capacity line (120) |
| `GET /api/v1/metrics/qa` | QA summary (sampled, violations, top knowledge gaps) — **mocked**, see below |

All metrics endpoints accept `?channel=&city=&station_id=&date_from=&date_to=`
(ISO dates). All responses contain **aggregates only** — no candidate
tokens, names, phones, or per-candidate rows (enforced by contract tests).

Definitions: inbound = `candidate.created` events; signup = `candidate.completed`
/ inbound; AI reception = 1 − handoff/inbound; booking-to-interview =
bookings `done` / bookings created (excl. cancelled); hires = candidates
with status `hired`; first-response mean/P95 from `candidates.first_response_ms`.

## Dashboard

React + Ant Design single page: filter bar (channel / city / station / date
range), 8 KPI cards, funnel bars, channel table, concurrency SVG curve with
capacity line, QA summary cards. All panels re-fetch on filter change; API
failures surface as an error alert, never a crash.

## Synthetic data

```bash
python3 scripts/generate_data.py [--count 12000] [--db DATABASE_URL] [--seed 42]
```

Deterministic (`random.seed(42)`): re-runs reproduce the same dataset.
Default run: 4,245 candidates, 1,973 bookings, **12,001 events** across
5 channels （微信/抖音/百度/线下/转介绍）, 5 cities, 12 stations, 30 days.
Events: `candidate.created/updated/completed`, `booking.created/cancelled`,
`handoff.requested`. `--reset` (default) clears and re-seeds; `--append` adds
without collisions.

## Tests — one command, all green

```bash
python -m pytest tests -q        # uses the repo-root .venv (pytest + httpx)
```

32 contract tests: health, 401 on missing/wrong token for all 5 metrics
endpoints, exact `{code, message}` error shape, all endpoint shapes,
**no-PII scan of every response body** (digit-bounded mobile regex, no
`cand-` tokens, no phone/name keys), **metrics == raw-SQL recomputation**
(overview + funnel, incl. channel-filtered), filter consistency, funnel
monotonicity. Tests run against the real backend app on a fresh temp SQLite
DB seeded by the generator.

## What is mocked (per the shared contract)

- **Task 3 events / business data** — replaced by `scripts/generate_data.py`
  (synthetic, ≥10k events). Real task-3 integration is full-delivery work.
- **Task 1 QA data** — `GET /api/v1/metrics/qa` returns fixed mock values
  (sampled 240, violations 9, top gaps: 保险政策/入职体检/电动车补贴).
- **Task 5 permissions** — staff auth is a Bearer-token stub (`demo-staff-token`).
  Roles, vault tokenize/detokenize, and audit logging are not in the MVP.
- **Redis** — service is provisioned in compose but the MVP API does not
  call it yet (caching / rate-limiting come with the full delivery).
- **Config backend** (fields, dialogue-flow nodes, knowledge base, stations &
  quotas, publish flow with second-person review) — **not in this MVP slice**;
  it is the largest remaining chunk, see plan below.

## Verification records (run on the build VM, 2026-12-27)

| Check | Command | Result |
|---|---|---|
| Generator | `python scripts/generate_data.py` | 12,001 events; 4,245 candidates; 1,973 bookings; 0 non-conforming tokens; 0 phone-like values — on SQLite **and** on live PostgreSQL 16 (`postgresql+pg8000`) |
| Contract tests | `python -m pytest tests -q` | **32 passed**, 3 warnings (pre-existing FastAPI `on_event` + TestClient deprecations) — re-run after the Postgres fixes below, still green |
| API vs SQL (real seeded DB) | `uvicorn` + `curl` + raw SQL | overview inbound 4245 / hires 425 / signup 0.7324 / mean 4886.4 ms / P95 8590.0 ms — **identical to SQL**; funnel 4245/3109/1973/1089/425 — **identical to SQL** — verified on SQLite **and** on live PostgreSQL 16 |
| Postgres seed bug, found + fixed 2026-12-27 | `generate_data.py` on Postgres 16 | First run failed with FK violation 23503: SQLAlchemy flushed bookings before candidates (no `relationship()` → no insert ordering; SQLite masks it, FKs off by default). Fixed two ways: generator now flushes candidates first, then bookings/events; `models.py` gained `Candidate.bookings` / `Booking.candidate` relationships (zero DDL) so any writer gets correct ordering. Re-verified: 4245/1973/12001 on a fresh Postgres DB, 0 orphan bookings, API == SQL, pytest 32 green |
| `docker compose up` | `docker compose up --build` | **Not executed on this VM.** Docker 29.1.3 installed; all 5 images pulled (via `crane`, proxy tokens rotate) and `docker load`ed; but this VM's sandbox blocks container init (session-keyring creation + a further EPERM in `runc create`, under both runc and crun, even with a `--no-new-keyring` wrapper and vfs storage). Compose YAML parses OK; Dockerfiles use the same pinned deps and build steps verified locally (`pip install -r requirements.txt`, `npm run build` exit 0); the seed service runs the generator verified live on Postgres 16 above. **First run on a normal Docker host is still untested** — expected to work, but run it once before relying on it. |
| Auth / errors | `curl` without token; bad `date_from` | 401 `{"code":"unauthorized",...}`; 400 `{"code":"bad_request",...}` |
| No-PII scan | regex over all 5 endpoint bodies | clean (no `cand-`, no mobile pattern, no phone/name keys) |
| Frontend build | `npm run build` | exit 0, 1473 modules, 12.59s (1 chunk-size warning, antd bundle) |
| Frontend serve | `vite preview` + `curl` | index 200, root div + bundle 200; API reachable, live overview returned |
| Backend smoke | 50 hand-seeded candidates | all 8 KPIs hand-verified against seed |

## Repo layout

```
docker-compose.yml            api + postgres:16/pgvector + redis:7.2 + web (+ seed profile)
.env.example
backend/                      FastAPI app (app/main.py, routers/, services/, models.py)
  requirements.txt            pinned, license-checked
  Dockerfile                  python:3.12-slim (repo-root build context)
web/                          Vite + React + Ant Design dashboard
  src/App.jsx, src/api.js, src/components/
  Dockerfile                  node:20-alpine build -> nginx:alpine
scripts/generate_data.py      synthetic data generator (>=10k events)
tests/                        pytest contract tests (conftest.py, test_api.py)
requirements-dev.txt          pytest + httpx
data/                         generated locally by scripts/generate_data.py (app.db, 12,001 events) — not committed
```

## Full-delivery plan (2–3 weeks)

- **Week 1 — Config backend + integration.** Field config (required/optional,
  L1–L3 grading, LLM-visible flag, retention), dialogue-flow nodes (on/off,
  order, underage-termination branch), policy knowledge base (per-city
  versioned upload / publish / rollback), stations & quotas, accounts &
  roles. Draft → second-person review → publish flow with version history
  and diff view; publish notifies task 1 per contract. Replace QA mock with
  real task-1 feed; replace synthetic events with task-3 event stream
  (outbox + webhook, HMAC-SHA256).
- **Week 2 — Export, permissions, hardening.** CSV/Excel export with
  watermark + export audit records; task-5 vault integration
  (tokenize/detokenize, masking `138****8000` / `王**`, audit log);
  `LLM-visible = 否` fields flagged as model-forbidden in the task-1
  config JSON (contract test); station quota-gap panel; Redis caching;
  first `docker compose up` run on a normal Docker host (the Postgres path
  itself is already verified live on Postgres 16 — see Verification records);
  load test on the aggregation queries.
- **Week 3 — Acceptance evidence.** Re-run acceptance criteria 1–7 from
  the task (dashboard metrics == SQL check script; PII scan under all
  parameters; all five panels filterable; second-person publish + rollback
  use-case; LLM-visibility contract test; watermarked export + record;
  one-command green tests + verification records). Docs, handover, bid
  package (repo + README + OpenAPI + verification records).
