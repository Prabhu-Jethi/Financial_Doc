# 🛠 Setup, Migrations & Testing Guide

Complete guide for configuring environment variables, running DocIntel via Docker or bare metal, initializing Supabase migrations & corpus ingestion, and running the CI/CD verification suite.

---

## 1. Prerequisites

* **Docker Deployment (Recommended)**: Docker & Docker Compose v2.
* **Bare-Metal Development**: **Python 3.12** ([`.python-version`](.python-version)), **Node.js 20+**, and **npm**.
* **External Services**: A **Supabase** project (`pgvector` PostgreSQL, Auth, Storage) and an **`EXPLABS_API_KEY`** (Experiential Labs OpenAI-compatible API).

---

## 2. Environment Variables (`.env`)

Copy [`.env.example`](.env.example) to `.env` at the repository root:

| Variable | Required? | Purpose |
|---|:---:|---|
| `DATABASE_URL` | **Yes** | Supabase PostgreSQL URI (Supavisor pooler `:6543` or direct session `:5432`) |
| `SUPABASE_URL` | **Yes** | Supabase project URL (`https://<project-ref>.supabase.co`) |
| `SUPABASE_SECRET_KEY` | **Yes** | Supabase service-role/secret key for backend storage & DB access |
| `EXPLABS_API_KEY` | **Yes** | Required by `ModelService.get_chat_llm()` (`gpt-6-luna` via `https://api.experientiallabs.ai/v1`) and embeddings |
| `NEXT_PUBLIC_SUPABASE_URL` | **Yes** | Public Supabase URL bundled for Next.js SSR and browser clients |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | **Yes** | Public Supabase anon key bundled for Next.js SSR and browser clients |
| `FASTAPI_BASE_URL` | **Yes** | HTTPS origin on Vercel, `http://localhost:8000` locally (`http://backend:8000` inside `docker-compose.yml`) |
| `OPENAI_API_KEY` | Optional | Fallback key for `OpenAIEmbeddings` only (`EXPLABS_API_KEY` is still required for chat) |
| `SUPABASE_JWT_SECRET` | Optional | Symmetric HS256 JWT secret; if omitted, FastAPI verifies tokens via Supabase JWKS |
| `SUPABASE_PUBLISHABLE_KEY` | Optional | Supabase publishable API key listed in `.env.example` |
| `HF_TOKEN` | Optional | Legacy Hugging Face token if needed for offline/HF tooling |
| `DEBUG` | Optional | Set `DEBUG=true` locally to expose Swagger UI (`/docs`), `/redoc`, and `/openapi.json` (`False` by default) |

> [!WARNING]
> **Swagger UI (`/docs`) is disabled when `DEBUG=false` (the default).** Set `DEBUG=true` in `.env` during local development if you want to browse `http://localhost:8000/docs`.

---

## 3. Running Locally

### Option A: Docker Compose

```bash
cp .env.example .env
# Edit .env with your credentials (add DEBUG=true for local Swagger UI)

docker compose up --build -d
```

* `docker-compose.yml` starts `docintel-backend` (`:8000`) and `docintel-frontend` (`:3000`) on `docintel-network`, mounting `./data/originals:/data/originals:ro` for local SEC 10-K PDF fallback viewing.
* Web UI: `http://localhost:3000`
* Health probes: `http://localhost:8000/health/live`, `http://localhost:8000/health/ready`

### Option B: Bare-Metal Development

#### Backend (FastAPI)
```bash
cd backend
python -m venv venv

# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt
# Ensure .env is present in backend/ (or repo root) because config.py reads env_file=".env"
uvicorn app.main:app --reload --port 8000
```

#### Frontend (Next.js 14)
```bash
# In a separate terminal
cd frontend
npm install
# Create frontend/.env.local with NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY, and FASTAPI_BASE_URL=http://localhost:8000
npm run dev
```

---

## 4. Fresh Supabase Database & Corpus Setup

1. **Apply SQL Migrations in Order** (via Supabase SQL Editor or `psql`):
   * [`supabase/migrations/20261004000000_initial_schema.sql`](supabase/migrations/20261004000000_initial_schema.sql) — enables `pgvector`, creates 9 core tables (`corpus_versions`, `documents`, `pages`, `tables`, `cells`, `facts`, `chunks`, `answers`, `calculations`), GIN full-text index, and HNSW vector index (`vector(1536)`).
   * [`supabase/migrations/supabase_auth_rls.sql`](supabase/migrations/supabase_auth_rls.sql) — creates `user_query_history` with per-user RLS and Realtime replication.
   * [`supabase/migrations/20261125000000_harden_rls_and_tenant_isolation.sql`](supabase/migrations/20261125000000_harden_rls_and_tenant_isolation.sql) — adds `documents.user_id`, per-user SHA-256 uniqueness (`uq_documents_user_hash` / `uq_documents_public_hash`), guest/owner SELECT policies on `documents`, and `service_role`-only RLS across core tables.

2. **Create Storage Bucket**: Create a **private** Supabase Storage bucket named `original-documents` (or call `SupabaseStorageService.ensure_bucket_exists()`), then upload SEC 10-K PDFs for signed-URL viewing.

3. **Ingest the SEC 10-K Corpus**: Because `data/originals/` is `.gitignore`d, download or place the 11 filings listed in [`data/source_manifest.jsonl`](data/source_manifest.jsonl) into `data/originals/` and run:
   ```bash
   cd backend
   python -m app.services.ingestion
   ```
   *(Note: `backend/scripts/seed_sec_corpus.py` and `supabase/seed.sql` are currently empty placeholders. To re-embed an existing 384-dim `chunks` table to 1536-dim `text-embedding-3-small`, see [`backend/scripts/migrate_to_openai_embeddings.py`](backend/scripts/migrate_to_openai_embeddings.py).)*

---

## 5. Testing & CI/CD Verification

DocIntel has **101 deterministic unit tests** across 8 modules in [`backend/tests/unit/`](backend/tests/unit/):

| Module | Cases | Coverage |
|---|---:|---|
| [`test_access.py`](backend/tests/unit/test_access.py) | 13 | Pydantic contracts, `/query` validation, `out_of_scope` fast-path, `/upload` auth & re-upload |
| [`test_calculations.py`](backend/tests/unit/test_calculations.py) | 16 | `Decimal` parsing, margins, YoY growth, dollar variance, FCF, working capital |
| [`test_citations.py`](backend/tests/unit/test_citations.py) | 11 | Verbatim quote extraction, deduplication, `-10K` page regex guard, grounding audit |
| [`test_extraction.py`](backend/tests/unit/test_extraction.py) | 7 | Fact extraction across AAPL/MSFT/AMZN/META statements & year filtering |
| [`test_retrieval.py`](backend/tests/unit/test_retrieval.py) | 18 | RRF math, dense/lexical/hybrid modes, SQL scoping, `retrieve_comparative`, `Sec10kParser` |
| [`test_security.py`](backend/tests/unit/test_security.py) | 11 | Tenant SQL scoping, private PDF authorization, rate limiting, sanitized JWT errors |
| [`test_direct_upload.py`](backend/tests/unit/test_direct_upload.py) | 15 | Signed uploads, validation, storage failures and deduplication |
| [`test_analysis_safeguards.py`](backend/tests/unit/test_analysis_safeguards.py) | 10 | Comparison cost, number recognition and source pages |

### Running Tests Locally or Offline (CI Parity)

If `.env` is already populated locally:

```bash
pytest backend/tests/unit/ -v --tb=short
```

Because `backend/app/api/v1/document.py` instantiates `SupabaseStorageService()` at module import time, running `pytest` on a fresh clone **without** `.env` requires the mock environment variables configured in [`.github/workflows/ci.yml`](.github/workflows/ci.yml):

```bash
DATABASE_URL="postgresql://postgres:postgres@localhost:5432/postgres" \
SUPABASE_URL="https://mock-supabase.supabase.co" \
SUPABASE_SECRET_KEY="mock-secret-key" \
EXPLABS_API_KEY="mock-explabs-key" \
PYTHONPATH="backend" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
pytest backend/tests/unit/ -v --tb=short
```

### Frontend & Docker CI Checks

```bash
# Next.js 14 production build validation
(cd frontend && npm ci && node --test tests/*.test.mjs && npm run build)
bash deploy/test-deploy.sh

# Docker Compose syntax check (from repo root)
docker compose config --quiet
```

### Continuous Deployment (AWS EC2)

Follow the [deployment guide](deploy/README.md) before enabling production. The main branch deploys only after CI passes. Caddy routes HTTPS to a loopback-only container and restores the previous route on a failed readiness check. The test branch runs checks without deploying to EC2.
