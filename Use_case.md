



# 🎬 DocIntel Use Cases & Product Walkthrough

Explore how **DocIntel** works end-to-end — from zero-friction SEC Form 10-K Q&A and calibrated PDF provenance inspection to private document uploads and cross-company financial benchmarking.

---

## ▶ Live Product Walkthrough Video (1:23)



https://github.com/user-attachments/assets/156a6b1f-58a1-4802-b179-319194554dbe


<video src="docs/media/docintel-walkthrough.mp4" controls width="100%"></video>

> **Direct file link:** [▶ Watch / Download Walkthrough Video (`docintel-walkthrough.mp4`, 1:23)](docs/media/docintel-walkthrough.mp4)  
> *Note for GitHub README inline playback: drag-and-drop `docs/media/docintel-walkthrough.mp4` into GitHub's web editor to replace the relative path with a `https://github.com/user-attachments/assets/...` URL if you want GitHub's inline HTML5 player directly inside Markdown.*

### Timestamped Walkthrough Chapters

| Timestamp | Workflow Demonstrated | Target Use Case |
|:---:|---|---|
| **0:00 – 0:04** | Workspace overview: `SEC 10-K Filings (11)`, `Uploaded Documents (6)`, scope pill (`17 Documents Active`), starter prompt cards | [Workspace & Scoping](#use-case-1--audited-sec-10-k-qa--deterministic-math-ledgers) |
| **0:05 – 0:19** | Running `Amazon Growth` (`DEV-016`), live 3-stage pipeline status, Verified Calculation Ledger (`+11.83 %`), and 8 page-grounded citations | [Use Case 1](#use-case-1--audited-sec-10-k-qa--deterministic-math-ledgers) |
| **0:20 – 0:33** | Excerpt hover preview, **PDF Split-View** modal (`Amazon.com, Inc. • FY2024 Form 10-K`, Page `24 / 91`, `Highlighter: ON`), and **Citation & Page Provenance** drawer | [Use Case 2](#use-case-2--interactive-pdf-page-provenance--split-view-audit) |
| **0:35 – 0:52** | Querying `"Transformer mechanism"` across an uploaded research paper (*Attention Is All You Need*) with grounded `Source Document Citations` | [Use Case 3](#use-case-3--private-custom-pdf-upload--isolated-workspace) |
| **0:53 – 1:23** | Opening **10-K Benchmark Matrix** (`AAPL`, `MSFT`, `AMZN`, `META`), launching `Compare Apple & Microsoft Margins (FY2024)`, and reviewing the 4-formula ledger | [Use Case 4](#use-case-4--cross-company-benchmarking-charts--excel-export) |

---

## Use Case 1 — Audited SEC 10-K Q&A & Deterministic Math Ledgers

**Who it's for:** Equity research analysts, financial auditors, and guest visitors verifying reported numbers and derived ratios directly from SEC Form 10-K filings without risking LLM mental-math errors.

### How to Use It
1. Open the workspace at [`docintel-sage.vercel.app`](https://docintel-sage.vercel.app) (**Guest Explorer Mode** requires no sign-in for all 11 pre-indexed SEC 10-Ks).
2. Either keep all filings active (`All Corporate Filings Active`) or filter/check specific filings under **SEC 10-K Filings** in the left sidebar.
3. Click a starter prompt card (such as **`Amazon Growth` (`DEV-016`)**: *"What was Amazon's revenue growth in 2023?"*) or type your own question in the composer.
4. Watch the 3-stage pipeline progress:
   * `Running Hybrid Search (Dense HNSW + Lexical RRF)...`
   * `Verifying operands in Decimal Ledger...`
   * `Auditing page citations...`
5. Expand **Verified Calculation Ledger** to inspect the exact formula, operand line items, source statements, and page numbers.

### Walkthrough Example (`0:05 – 0:19`)
* **Query:** `"What was Amazon's revenue growth in 2023?"` (`Scope: Comparative: FY2023 vs FY2022`)
* **Formula Computed by `FinancialCalculator`:**  
  `((Amazon Consolidated Net Sales Growth in 2023 Current - Prior) / |Prior|) * 100` = **`+11.83 %`**
* **Verified Operands:**
  * `Consolidated Net Sales 2023` (*Results of Operations — Net Sales*): **`574,785`** (`Page 24`)
  * `Consolidated Net Sales 2022` (*Results of Operations — Net Sales*): **`513,983`** (`Page 24`)
* **Supported Deterministic Formulas:** Operating Margin (`%`), Gross Margin (`%`), Net Margin (`%`), YoY Percentage Growth (`%`), Dollar Variance (`USD in millions`), Working Capital, and Free Cash Flow (`Decimal` with `ROUND_HALF_UP`).

---

## Use Case 2 — Interactive PDF Page Provenance & Split-View Audit

**Who it's for:** Compliance reviewers and analysts who need one-click verification against the exact original PDF sheet and verbatim table/narrative passage.

### How to Use It
1. Hover over any citation chip under **Supporting SEC 10-K Disclosures** (or **Source Document Citations**) to preview the **`SEC VERIFIED EXCERPT`** tooltip inline.
2. Click a citation chip (e.g., `Page 24 Document Passage`) to open **`PdfViewerModal`** and the right-hand **`Citation & Page Provenance`** inspector drawer.
3. Switch between three reader modes:
   * **`Split View`**: Illuminated verbatim chunk card on the left + rendered PDF canvas on the right.
   * **`Full PDF`**: Full-width PDF canvas with a pinned evidence banner.
   * **`Evidence Text`**: Focused verbatim passage reader with amber metric highlighting (`$`, `%`, fiscal years).
4. Toggle **`Highlighter`** (`Highlights: ON/OFF`), copy the verbatim excerpt (`Copy Excerpt`), or click **`Export Memo`** on any response to download a structured `DocIntel_Memo_*.md` audit file.

### Calibrated Physical-to-Printed Page Alignment
Form 10-K filings often have cover pages and tables of contents that shift physical PDF page numbers relative to printed footer numbers (for example, in Apple's FY2024 10-K, printed footer `Page 29` sits on physical PDF `Page 32`, and printed `Page 23` sits on physical `Page 26`). DocIntel resolves both `source_page` (1-based PDF index) and `printed_page` (footer label) so the viewer scrolls to the exact sheet (`PAGE 26 (Report P. 23)`).

---

## Use Case 3 — Private Custom PDF Upload & Isolated Workspace

**Who it's for:** Signed-in users analyzing non-SEC documents—such as research papers, contracts, policy memos, syllabi, or financial statements—within a strictly private tenant workspace.

### How to Use It
1. Sign in via **Google OAuth 2.0 PKCE** or Email/Password (`/login`). *(Guests clicking `Upload General PDF` see a sign-in gate; `POST /api/v1/documents/upload` enforces HTTP `401` without a valid Supabase JWT.)*
2. Click **`Upload General PDF`** in the sidebar (`UploadModal`), drag-and-drop a `.pdf` file (up to **30 MB**), and submit.
3. FastAPI validates `%PDF` magic bytes, deduplicates per-user via SHA-256, returns **`HTTP 202 Accepted`**, and runs `GeneralPDFParser` (`pdfplumber` GFM Markdown tables + `outside_bbox` masking + 2-column reading flow + 500-char/100-char sliding-window chunking) + 1536-dim embedding generation asynchronously while live progress polls `/status`.
4. Check one or more files in **`My Uploaded Documents`** to scope queries strictly to those `document_ids`—preventing any cross-contamination from SEC 10-K filings or other users' uploads (enforced in FastAPI and Supabase RLS `user_id = auth.uid()`).

### Walkthrough Example (`0:35 – 0:52`)
* **Query:** `"Transformer mechanism"` (with uploaded PDFs including *Attention Is All You Need* selected)
* **Output (`6.9s`):** Multi-paragraph grounded summary explaining self-attention, stacked 6-layer encoder/decoder architecture, residual connections, layer normalization, and parallelization—anchored to **`Source Document Citations (6)`** (`Page 2`, `Page 3`, `Page 10`).

---

## Use Case 4 — Cross-Company Benchmarking, Charts & Excel Export

**Who it's for:** Portfolio managers and financial modelers comparing Big Tech peers side-by-side and exporting live spreadsheet models.

### How to Use It
1. Click **`Compare Matrix`** in the top bar (or **`Compare Filings`** in the sidebar) to open the **10-K Benchmark Matrix** across **Apple (`AAPL`)**, **Microsoft (`MSFT`)**, **Amazon (`AMZN`)**, and **Meta (`META`)**.
2. Switch periods between **`FY2024`** and **`FY2023`** to compare Total Revenue, YoY Growth, Operating Margin, Operating Income, R&D Expense, and Core Segment drivers.
3. Click an **Instant Cross-Company Question** (e.g., **`Compare Apple & Microsoft Margins (FY2024)`**) or ask any multi-company question directly in chat—`AnswerService` detects multiple entities and triggers balanced quota retrieval via `FinancialRetriever.retrieve_comparative()`.
4. Use the **`Charts`** / **`Table`** view toggles (`FinancialChart`) to inspect comparison bars and YoY growth bridges, click **`Listen Briefing`** for speech-synthesized audio narration, or click **`Export Model (.xls)`** to download a Spreadsheet XML workbook with live Excel formulas (`=RC[-1]-RC[-2]`, `=(RC[-2]-RC[-3])/RC[-3]`) and formula/DDE injection sanitization.

### Walkthrough Example (`0:53 – 1:23`)
* **Query:** `"Compare Apple and Microsoft's operating margins and revenue growth for FY2024."`
* **Output (`29.9s`):** Compares Apple's **31.51%** GAAP operating margin (`$123,216M / $391,035M`, `+2.02%` YoY growth, `Page 29`) against Microsoft's **44.64%** adjusted operating margin (`$109,433M / $245,122M`, `+15.67%` YoY growth, `Page 42`), explicitly flagging GAAP vs. non-GAAP comparability, backed by **10 citations** and a **4-formula Verified Calculation Ledger**.

---

## Use Case 5 — Zero-Hallucination Guardrails & Boundary Controls

**Who it's for:** Compliance and risk teams verifying that the assistant abstains safely rather than guessing or giving prohibited advice.

| Scenario | Trigger Example | System Behavior | Response `status` |
|---|---|---|---|
| **Investment / Code Requests** | *"Should I buy or sell Apple stock?"* | Short-circuited at route entry by `check_out_of_scope()` before loading embeddings or LLMs | `out_of_scope` |
| **Unfiled / Out-of-Corpus Period** | *"What were Apple's net sales in Q2 FY2025?"* | Empty retrieval returns deterministic abstention without LLM synthesis | `insufficient_evidence` |
| **Ungrounded Numeric Claim** | Any numeric token in prose not matched to chunks, ledger, `$N/1000` scale, or derived variance | Flagged in `missing_information` (`Unverified numerical claims detected: ...`) | `partial` |
