<div align="center">

# 📊 DocIntel
### Enterprise Institutional Document Intelligence & Financial Audit Platform

[![Live App](https://img.shields.io/badge/Live%20Demo-docintel--sage.vercel.app-0F766E?style=flat-square&logo=vercel&logoColor=white)](https://docintel-sage.vercel.app)
[![Use Cases & Video](https://img.shields.io/badge/Walkthrough-Video%20%26%20Use%20Cases-7C3AED?style=flat-square&logo=youtube&logoColor=white)](Use_case.md)
[![CI Pipeline](https://img.shields.io/github/actions/workflow/status/Prabhu-Jethi/Financial_Doc/ci.yml?branch=main&style=flat-square&logo=github&label=CI%20Tests)](https://github.com/Prabhu-Jethi/Financial_Doc/actions/workflows/ci.yml)
[![CD to AWS EC2](https://img.shields.io/github/actions/workflow/status/Prabhu-Jethi/Financial_Doc/cd.yml?branch=main&style=flat-square&logo=amazonaws&label=CD%20AWS%20EC2)](https://github.com/Prabhu-Jethi/Financial_Doc/actions/workflows/cd.yml)
[![Unit Tests](https://img.shields.io/badge/Unit%20Tests-101%20Deterministic-2563EB?style=flat-square&logo=pytest&logoColor=white)](Setup_and_Testing.md)
[![DEV-20 Accuracy](https://img.shields.io/badge/DEV--20%20Accuracy-100%25%20Verified-success?style=flat-square&logo=checkmarx&logoColor=white)](Benchmarks.md)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg?style=flat-square)](https://www.apache.org/licenses/LICENSE-2.0)

<p align="center">
  <b>An audit-grade AI document intelligence platform for querying SEC Form 10-Ks and uploaded PDFs with deterministic Decimal arithmetic, scale-aware evidence validation, and calibrated PDF page provenance.</b>
</p>

[Live App](https://docintel-sage.vercel.app) • [🎬 Walkthrough & Use Cases](Use_case.md) • [How It Works](#-how-it-works) • [Core Capabilities](#-core-capabilities) • [Cloud Architecture](#-production-cloud-architecture) • [Benchmarks](#-verified-qa-benchmarks) • [Quickstart](#-quickstart-guide) • [Documentation](#-in-depth-documentation)

</div>

---

## 💡 Why DocIntel?

Standard RAG chatbots fail on enterprise financial reports due to **hallucinated figures**, **floating-point rounding drift** (`0.1 + 0.2`), and **unverifiable citations / PDF page offsets** caused by Form 10-K cover and TOC pages.

**DocIntel eliminates these failure modes** via hybrid retrieval (`pgvector` HNSW + PostgreSQL lexical RRF), Python `Decimal` calculation ledgers, numerical grounding audits, and a Split-View PDF canvas synced to physical and printed report pages.

### Demo preview

Try the [live guest workspace](https://docintel-sage.vercel.app), watch the [1:23 walkthrough](docs/media/docintel-walkthrough.mp4), or follow the [worked examples](Use_case.md). Select a screenshot to open it at full size.

| Guest workspace with 11 SEC filings | FY2024 benchmark matrix |
| --- | --- |
| [![Guest workspace with public filings and example questions](docs/media/guest-workspace.png)](docs/media/guest-workspace.png) | [![Four companies compared by revenue, growth and margins](docs/media/benchmark-matrix.png)](docs/media/benchmark-matrix.png) |

---

## 🔄 How It Works

```mermaid
flowchart LR
    A["👤 User Query\nor PDF Upload"] --> B["⚡ Hybrid Retrieval\n(1536-dim HNSW + Lexical RRF)"]
    B --> C["🧮 Deterministic Decimal Math\n(Zero Mental LLM Arithmetic)"]
    C --> D["🔍 Scale-Aware Evidence Audit\n(Numerical Grounding Check)"]
    D --> E["📄 Interactive Response\n(Answer + Formula + Calibrated Citation)"]

    classDef blue fill:#DBEAFE,stroke:#2563EB,color:#172554
    classDef purple fill:#EDE9FE,stroke:#7C3AED,color:#3B0764
    classDef green fill:#DCFCE7,stroke:#16A34A,color:#14532D
    class A blue
    class B,C purple
    class D,E green
```

1. **Dual-Engine Ingestion**: `Sec10kParser` structures Form 10-K pages, tables, and row chunks; `GeneralPDFParser` extracts GFM Markdown tables (`outside_bbox` masking) and 2-column sliding-window text (`500` chars / `100` overlap).
2. **Hybrid RRF Search**: Fuses `text-embedding-3-small` (1536-dim) cosine search and PostgreSQL `websearch_to_tsquery` lexical search ($k=60$, $top\_k=10$) with balanced multi-company retrieval (`retrieve_comparative`).
3. **Deterministic Math**: Extracts operands via `AnswerService` and computes verified formulas in `FinancialCalculator` (`Decimal` `ROUND_HALF_UP`).
4. **Evidence Audit & Guardrails**: `EvidenceService` checks all response numbers against chunks, ledgers, and `$N/1000` scale conversions—flagging unverified numbers as `partial`, empty retrievals as `insufficient_evidence`, and advice/scripting prompts as `out_of_scope`.
5. **Calibrated Provenance**: Resolves 1-based physical `source_page` alongside printed footer `printed_page` for exact highlighting in `PdfViewerModal`.

---

## ✨ Core Capabilities

* **Guest Explorer & Multi-Tenant Workspace**: Query all 11 curated SEC 10-Ks without signing in; authenticated users unlock private PDF uploads isolated via verified Supabase JWTs and PostgreSQL RLS (`user_id = auth.uid()`).
* **Calibrated Split-View PDF Provenance**: Inspect illuminated verbatim quotes side-by-side with the target PDF sheet (`Split View`, `Full PDF`, `Evidence Text`), dual page offset badges (`PAGE 26 (Report P. 23)`), and `InspectorDrawer`.
* **Resilient BFF & Responsive UI**: Next.js 14 BFF proxies requests with automatic fallback (`mockEngine.js`) for general SEC queries if FastAPI is offline, zero-flash Light/Dark theme persistence, and mobile/tablet drawer breakpoints.

👉 **Full visual walkthroughs & real query examples:** [`Use_case.md`](Use_case.md)

---

## 📐 Audited Decimal Arithmetic, Charts & Exports

* **Deterministic Calculation Ledger**: Computes **Operating Margin, Gross Margin, Net Margin, YoY Percentage Growth, Dollar Variance, Working Capital, and Free Cash Flow** using exact Python `Decimal` arithmetic—complete with expandable formulas, operands, and source pages.
* **Cross-Company Matrix & Charts**: Compare **AAPL, MSFT, AMZN, and META** (`FY2024` / `FY2023`) in `CompareMatrixModal` and visualize metrics via interactive SVG comparison bars and YoY growth bridges (`FinancialChart`).
* **One-Click Deliverables**: Export Markdown audit memos (`DocIntel_Memo_*.md`), Spreadsheet XML `.xls` models with live Excel formulas & DDE sanitization (`exportExcel.js`), or listen to synthesized audio briefings.

---

## 📑 Curated SEC 10-K Corpus & Custom Uploads

* **Curated SEC 10-K Corpus**: 11 annual filings cataloged in [`data/source_manifest.jsonl`](data/source_manifest.jsonl) covering **Apple (`AAPL`, FY22–24)**, **Microsoft (`MSFT`, FY22–24)**, **Amazon (`AMZN`, FY23–25)**, and **Meta (`META`, FY23–24)** (`6,174` chunks and `544` tables in the hosted Supabase index per [`docs/memory.md`](docs/memory.md); raw PDFs in `data/originals/` are `.gitignore`d).
* **Custom PDF uploads in this release** use a signed token to send PDFs up to **30 MiB** directly to private Supabase Storage. FastAPI verifies the bytes and ownership, deduplicates by SHA-256 per user and starts asynchronous ingestion (`HTTP 202`). The hosted demo still uses the earlier upload flow until this release is promoted.

---

## ☁️ Production Cloud Architecture

The live demo runs Next.js on Vercel and FastAPI in Docker on EC2. Supabase provides PostgreSQL, pgvector, authentication and private PDF storage. AWS budget and anomaly alerts are active. The diagram shows the **planned release** with Caddy, direct uploads and deployment after CI. See the [deployment guide](deploy/README.md) for the rollout and rollback checks.

```mermaid
flowchart LR
    USER["🌐 Browser Client"] -->|"HTTPS"| VERCEL["▲ Vercel (Next.js 14 SSR & BFF Proxy)"]
    VERCEL -->|"HTTPS + Bearer JWT"| EC2["☁️ AWS EC2 (Caddy + Dockerized FastAPI)"]
    USER -->|"Signed PDF upload"| SUPA_ST
    EC2 -->|"1536-dim Embeddings & Chat"| LLM["🤖 Experiential Labs / OpenAI API"]
    EC2 -->|"psycopg + pgvector HNSW"| SUPA_DB["🐘 Supabase PostgreSQL"]
    EC2 -->|"Pre-signed PDF URLs"| SUPA_ST["📦 Supabase Storage"]
    GH["🐙 GitHub Actions (ci.yml + cd.yml)"] -.->|"CI-gated deploy from main"| EC2

    classDef blue fill:#DBEAFE,stroke:#2563EB,color:#172554
    classDef orange fill:#FFEDD5,stroke:#EA580C,color:#7C2D12
    classDef green fill:#DCFCE7,stroke:#16A34A,color:#14532D
    class USER,VERCEL blue
    class EC2,GH orange
    class LLM,SUPA_DB,SUPA_ST green
```

* **Frontend & BFF (Vercel)**: Next.js 14 App Router, `@supabase/ssr` cookies, CSP/HSTS headers, and server-side FastAPI proxy.
* **Backend API (AWS EC2)**: Zero-PyTorch Dockerized FastAPI (`python:3.12-slim`, ~60 MB RAM, non-root `appuser`), sliding-window rate limits, and automated CD via [`.github/workflows/cd.yml`](.github/workflows/cd.yml).
* **Data, Auth & Storage (Supabase)**: PostgreSQL + `pgvector` HNSW, Row Level Security across all 9 core tables, OAuth 2.0 PKCE, and private PDF storage.

👉 **Detailed architecture & security model:** [`docs/Architecture.md`](docs/Architecture.md) • **API contracts:** [`API_Reference.md`](API_Reference.md)

---

## 🏆 Verified QA Benchmarks

| Metric | DEV-20 (20 Cases) | RELEASE-40 (40 Held-Out) |
|---|:---:|:---:|
| **Overall Accuracy** | **100.0%** (20/20) | **60.0%** (24/40) |
| **Calculation Precision** | **100.0%** | **55.6%** |
| **Zero-Hallucination Rate** | **100.0%** (20/20) | **100.0%** (40/40) |
| **Average Evaluation Latency** | **11.29s** | **16.85s** |

👉 **Full historical progression, task/company breakdowns & CLI runner:** [`Benchmarks.md`](Benchmarks.md)

---

## 🚀 Quickstart Guide

### Docker Compose (Recommended)

```bash
git clone https://github.com/Prabhu-Jethi/Financial_Doc.git
cd Financial_Doc
cp .env.example .env   # Configure Supabase, DATABASE_URL, EXPLABS_API_KEY (add DEBUG=true for /docs)
docker compose up --build -d
```

* **Web App:** `http://localhost:3000` • **API Health:** `http://localhost:8000/health/ready` • **Swagger UI:** `http://localhost:8000/docs` *(requires `DEBUG=true`)*

### Local Bare-Metal (Summary)

* **Backend (`Python 3.12`):** `cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000`
* **Frontend (`Node 20+`):** `cd frontend && npm install && npm run dev`

👉 **Full env-var matrix, Supabase SQL migrations, corpus ingestion & 101-test CI commands:** [`Setup_and_Testing.md`](Setup_and_Testing.md)

---

## 🗂 Project Structure

```plaintext
Financial_Doc/
├── .github/workflows/      # ci.yml (101 unit tests, Next.js & Docker checks) + cd.yml (AWS EC2 deploy)
├── backend/                # FastAPI API, parsers (Sec10kParser, GeneralPDFParser), services & 101 unit tests
├── frontend/               # Next.js 14 App Router UI, BFF /api/* proxies, modals & Excel export
├── supabase/migrations/    # PostgreSQL pgvector schema, HNSW index, user_query_history & RLS hardening
├── deploy/                 # Caddy, rollout and rollback, AWS budgets, ingress and cost reporting
├── data/                   # source_manifest.jsonl (11 SEC 10-Ks); originals/ is .gitignored
├── evaluation/             # DEV-20 & RELEASE-40 questions, references & JSON evaluation reports
├── docs/                   # Architecture, TRD, phases, memory, rules & media/ walkthrough video
├── Use_case.md             # Dedicated product use cases & 1:23 walkthrough video guide
├── Benchmarks.md           # Full DEV-20 & RELEASE-40 scorecards and CLI runner
├── API_Reference.md        # FastAPI & BFF endpoint contracts and schema-validated JSON samples
├── Setup_and_Testing.md    # Env vars, SQL migrations, ingestion & CI test commands
├── .env.example            # Full-stack environment template
└── docker-compose.yml      # Local multi-container orchestration (:3000 + :8000)
```

---

## 📚 In-Depth Documentation

* [🎬 **Use Cases & Video Walkthrough (`Use_case.md`)**](Use_case.md) — 1:23 live walkthrough video and step-by-step product workflows.
* [🏆 **QA Benchmarks (`Benchmarks.md`)**](Benchmarks.md) — DEV-20 & RELEASE-40 scorecards, category breakdowns, and evaluation commands.
* [📡 **API Reference (`API_Reference.md`)**](API_Reference.md) — FastAPI endpoints, rate limits, Next.js BFF routes, and schema-validated JSON samples.
* [🛠 **Setup, Migrations & Testing (`Setup_and_Testing.md`)**](Setup_and_Testing.md) — Env vars, SQL migrations, SEC ingestion, and running the 101-case test suite.
* [🏛 **Architecture Specification (`docs/Architecture.md`)**](docs/Architecture.md) — 3-layer security, pluggable parsers, page alignment, and cloud topology.
* [📊 **Product Requirements (`docs/Trd.md`)**](docs/Trd.md) • [🟧 **Delivery Phases (`docs/phases.md`)**](docs/phases.md) • [🟩 **Project Memory (`docs/memory.md`)**](docs/memory.md) • [📜 **Rules (`docs/rules.md`)**](docs/rules.md) • [🖥 **Frontend Guide (`frontend/README.md`)**](frontend/README.md)

---

## 📄 License

This project is declared under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0).
