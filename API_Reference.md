# 📡 API Reference & Contracts

DocIntel exposes a **FastAPI** backend service (port `8000`) and a **Next.js 14 App Router BFF proxy** (port `3000`). All schemas below reflect [`backend/app/schemas.py`](backend/app/schemas.py) and [`backend/app/api/v1/`](backend/app/api/v1/).

---

## 1. FastAPI Backend Endpoints (`:8000`)

| Method | Endpoint | Description | Auth | Rate Limit |
|---|---|---|:---:|:---:|
| `GET` / `HEAD` | `/` | Service name, version, health-check pointer (`docs_url` when `DEBUG=true`). | Public | — |
| `GET` / `HEAD` | `/health/live` | FastAPI liveness probe (zero DB/LLM overhead). | Public | — |
| `GET` | `/health/ready` | Database readiness probe executing `SELECT 1` via `psycopg`. | Public | — |
| `GET` | `/api/v1/auth/me` | Returns validated Supabase JWT claims (`user_id`, `email`, `role`). | **Required (Bearer JWT)** | — |
| `GET` | `/api/v1/documents` | Guests receive public SEC 10-K filings only; authenticated users also receive their own uploads. | Optional Bearer JWT | — |
| `POST` | `/api/v1/documents/upload/sign` | Validates JSON metadata and issues a create-only Storage token for a server-generated path. | **Required** | `5 / 300s` |
| `POST` | `/api/v1/documents/upload/complete` | Revalidates staged bytes and starts ingestion (`202`). Shares the multipart quota. | **Required** | `5 / 300s` |
| `POST` | `/api/v1/documents/upload` | Multipart upload (`file` PDF $\le$ 30 MB, `doc_type` = `general` \| `sec_10k` \| `10-k` \| `financial`). Returns `HTTP 202 Accepted`. | **Required (Bearer JWT)** | `5 / 300s` |
| `GET` | `/api/v1/documents/{document_id}/status` | Polls live chunk parsing & embedding progress (owner-restricted for uploads). | Optional Bearer JWT | — |
| `GET` | `/api/v1/documents/{document_id}/pdf_url` | Generates a 1-hour pre-signed Supabase Storage URL (owner-checked for uploads). | Optional Bearer JWT | `60 / 60s` |
| `POST` | `/api/v1/query` | Executes hybrid search, deterministic Decimal calculation, and numerical grounding audit. | Optional Bearer JWT | `20 / 60s` |

### Security & Validation Guarantees
* **JWT Verification (`backend/app/core/security.py`)**: Supports symmetric HS256 (`SUPABASE_JWT_SECRET`) and asymmetric RS256/ES256 (`{SUPABASE_URL}/auth/v1/.well-known/jwks.json`), enforcing `exp`, `aud="authenticated"`, `iss`, and `sub`.
* **Rate Limiting (`backend/app/core/rate_limit.py`)**: Sliding-window per-`user_id` (authenticated) or peer IP (guest; ignores spoofable `X-Forwarded-For`), returning `HTTP 429` with `Retry-After`.
* **Upload Hardening (`backend/app/api/v1/document.py`)**: Streams uploads in 1 MB chunks up to `30 MB`, verifies `%PDF` magic bytes, computes per-user SHA-256 deduplication, and returns `401`/`403` on unauthorized private document access.
* **Response Headers (`backend/app/main.py`)**: Sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Cache-Control: no-store, private` on `/api/*`. OpenAPI `/docs`, `/redoc`, and `/openapi.json` are enabled **only** when `DEBUG=true`.

---

## 2. Next.js BFF Proxy Routes (`frontend/src/app/api/`)

Next.js forwards the Supabase SSR access token to FastAPI. For uploads, send JSON `{"file_name":"report.pdf","size":123456,"doc_type":"general"}` to `?action=sign`. Use the returned `bucket`, `path` and `token` with Supabase `uploadToSignedUrl`. Send the same JSON plus `upload_id` to `?action=complete`. Only metadata crosses the Vercel function. The 30 MiB limit applies to the actual PDF bytes.

| Next.js Route | Upstream FastAPI Route / Role |
|---|---|
| `GET /api/health` | Polls FastAPI `/health/live` + `/health/ready`; reports `active_engine: "fastapi_live"` or `"sec_10k_index"` fallback. |
| `POST /api/query` | Proxies to `POST /api/v1/query` (`maxDuration = 60s`). Falls back to [`mockEngine.js`](frontend/src/lib/server/mockEngine.js) **only** for general curated SEC 10-K queries when FastAPI is unavailable; document-specific queries never return generic SEC answers. |
| `GET /api/documents` | Proxies to `GET /api/v1/documents`, with direct user-scoped Supabase table fallback (`user_id` isolated) and static `CORPUS_DOCUMENTS` fallback. |
| `POST /api/documents/upload?action=sign` and `?action=complete` | Signed-in JSON proxy to the corresponding `/upload/sign` or `/upload/complete` route. |
| `POST /api/documents/upload` | Requires valid Supabase SSR user (`HTTP 401` if guest) before forwarding multipart `FormData` to `POST /api/v1/documents/upload`. |
| `GET /api/documents/[document_id]/status` | Proxies to `GET /api/v1/documents/{document_id}/status`. |
| `GET /api/documents/[document_id]/pdf` | Streams local public SEC 10-K PDFs from `data/originals/` (when mounted) or proxies signed Supabase Storage URLs from `/api/v1/documents/{document_id}/pdf_url`. |
| `GET / POST / DELETE /api/history` | Reads, inserts, and deletes authenticated user records in Supabase `user_query_history` (isolated via RLS `auth.uid() = user_id`). |

---

## 3. Sample Requests & Schema-Validated Responses

### Sample `POST /api/v1/query` Request (`QueryRequest`)

```bash
curl -X POST "http://localhost:8000/api/v1/query" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What was Apple'\''s gross margin percentage in fiscal year 2024?",
    "company": "Apple Inc."
  }'
```

Optional fields on `QueryRequest`:
* `reporting_periods`: `List[str]` (e.g., `["FY2024"]`)
* `document_id`: `str` (scopes retrieval to a single document ID)
* `document_ids`: `List[str]` (scopes retrieval to explicit document IDs, bypassing company inference)

### Sample `QueryResponse`

`AnswerStatus` values: `"answered"` | `"partial"` | `"needs_clarification"` | `"insufficient_evidence"` | `"out_of_scope"`.

```json
{
  "answer_id": "ans_8f3a12c9",
  "request_id": "req_01j9k4m2",
  "status": "answered",
  "question": "What was Apple's gross margin percentage in fiscal year 2024?",
  "company": "Apple Inc.",
  "reporting_periods": ["FY2024"],
  "answer_text": "Apple's gross margin was 46.21% in fiscal year 2024 ($180,683 million / $391,035 million, Consolidated Statements of Operations, Page 29).",
  "calculations": [
    {
      "formula": "(Gross Profit / Total Net Sales) * 100",
      "display_value": "46.21",
      "unit": "%",
      "operands": [
        {
          "name": "Gross Profit FY2024",
          "raw_value": "$180,683",
          "source_statement": "Consolidated Statements of Operations",
          "printed_page": "29"
        },
        {
          "name": "Total Net Sales FY2024",
          "raw_value": "$391,035",
          "source_statement": "Consolidated Statements of Operations",
          "printed_page": "29"
        }
      ]
    }
  ],
  "citations": [
    {
      "citation_id": "AAPL-10K-2024 - P032 - CHK01",
      "company": "Apple Inc.",
      "report_year": 2024,
      "report_type": "10-K",
      "printed_page": "29",
      "source_page": 32,
      "section": "Item 8 - Consolidated Statements of Operations",
      "exact_quote": "Gross margin ... 180,683 ... 391,035",
      "document_id": "AAPL-10K-2024"
    }
  ],
  "facts": [],
  "missing_information": [],
  "corpus_version": "v1.0",
  "timings_ms": {
    "total": 4820.5
  }
}
```

### Sample `GET /api/v1/documents/{document_id}/status` (`DocumentStatusResponse`)

```json
{
  "document_id": "doc_9f4b2a1c8e7d",
  "status": "ready",
  "progress": 100,
  "current_step": "Ingested 42 chunks across 15 pages successfully!",
  "total_pages": 15,
  "chunks_ingested": 42,
  "error": null,
  "file_name": "attention-is-all-you-need.pdf",
  "doc_type": "general"
}
```
