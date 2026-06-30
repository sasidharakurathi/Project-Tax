# TaxPilot AI — Roadmap

Maps the full product brief to delivered work and the planned build order. Each
phase is a shippable vertical slice that keeps the app runnable.

## Phase 0 — Foundation & Explainable Tax Engine ✅ (done)
- [x] DDD project layout, split settings, Celery wiring
- [x] Core shared kernel: `TimeStampedModel`, `AuditLog`, `BaseRepository`,
      audit middleware + service
- [x] Custom `User` (email login) + `TaxProfile` (PAN, residential status,
      taxpayer type, GST flags)
- [x] **Configurable tax law in DB**: `FinancialYear`, `TaxSlab`,
      `SurchargeBand`, `TaxParameter`, `DeductionLimit`
- [x] **Explainable `TaxCalculatorService`**: income heads, standard deduction,
      Chapter VI-A deductions, slab tax, 87A rebate, surcharge, cess; Section
      44ADA presumptive; old-vs-new comparison + recommendation
- [x] Seed command for FY 2024-25 & 2025-26 (both regimes)
- [x] Dashboard overview + HTMX What-If calculator with full breakdown
- [x] Admin for all tax-rule tables; unit tests; Docker/Compose/Nginx

## Phase 1 — Document Ingestion & Bookkeeping ✅ (done)
- [x] `documents` app: secure upload (PDF/CSV/XLSX, 20 MB cap), type validation,
      storage (`media/documents/<user_id>/`), audit log on every upload
- [x] `DocumentStatus` pipeline (pending → processing → done/failed) with
      HTMX polling badge so the UI self-updates without a refresh
- [x] Bank-statement CSV/XLSX parser: auto-detects SBI, HDFC, ICICI, Axis,
      Kotak; generic fallback by header keyword scan; handles comma-formatted
      amounts, multiple date formats, UTF-8/cp1252/latin-1 encodings
- [x] PDF text extraction for Form 16, Form 26AS, AIS (structured parsing Phase 2)
- [x] `banking` app: `BankAccount`, `BankTransaction`, `TransactionCategory`,
      `CategorizationRule` models
- [x] Idempotent importer (re-upload of same statement skips duplicates)
- [x] Rule-based categorizer: 31 seeded patterns covering Indian salary, SIP,
      LIC, IRCTC, EMI, advance tax, GST, Zomato/Swiggy, etc.; match_count
      feedback loop; manual override marks `is_categorized_manually`
- [x] `seed_categories` management command (29 categories, 31 rules)
- [x] Transaction list UI: HTMX-filtered by FY/type/category/keyword,
      inline category picker (dropdown per row, saves with HTMX POST)
- [x] Dashboard wired to real banking totals (salary, freelance, other income,
      expenses, net savings, tax estimate from engine, health score)
- [x] Missing-documents widget reflects actually uploaded + processed files

## Phase 2 — Income, Expenses, Investments ✅ (done)
- [x] `income` app: `SalaryRecord` (employer, gross, HRA, prof-tax, TDS) +
      `FreelanceIncome` (per-invoice: client, date, amount, TDS); CRUD views;
      manual records override bank-derived figures in the dashboard
- [x] `expenses` app: `Expense` model (FY, date, description, amount, category,
      is_business_expense); simple list + add/delete views
- [x] `investments` app: `Investment` model (section: 80C/80D/80CCD1B/24B/80E/
      80TTA/80G, instrument, amount, institution, reference); overview with
      per-section utilisation progress bars driven by DB deduction limits
- [x] Dashboard wired to manual income (salary overrides bank-derived when
      present; same for freelance); investments flow as deductions into the
      tax engine estimate; TDS deducted surfaced on overview

## Phase 3 — Local AI + RAG (privacy-first)
- [ ] Provider abstraction: Ollama, llama.cpp, LM Studio, OpenAI-compatible
- [ ] Hardware benchmark + model recommender (8/16/32 GB; CPU-only)
- [ ] Model manager UI: install/remove/switch/benchmark, presets, temperature,
      context length
- [ ] RAG store (ChromaDB) over Income Tax Act, Finance Acts, CBDT circulars,
      GST/FEMA/RBI docs, ITR/AIS/26AS guides
- [ ] Assistant that answers in plain English and **cites sources**, reusing the
      engine's `CalculationStep` provenance

## Phase 4 — Compliance Engines
- [ ] Advance-tax engine: installments, due dates, projected liability, 234B/234C
- [ ] GST: aggregate turnover, domestic/export split, threshold monitoring,
      LUT tracking, missing-invoice/FIRC detection
- [ ] Foreign income & remittances: historical FX, INR equivalents, FIRC &
      purpose codes, FEMA/GST reports
- [ ] Tax Payment Assistant: challan selection, AY selection, step-by-step

## Phase 5 — ITR, Reports, Hardening
- [ ] ITR Preparation Centre: form determination, schedule mapping, gap detection
- [ ] Reports + exports (PDF/Excel/CSV), CA-ready package
- [ ] Security: 2FA (django-otp), RBAC, field-level PII encryption, backups
- [ ] Plotly/Chart.js analytics; full integration test suite

## Phase 6 — Privacy-First Local AI
The AbstractProvider interface (Phase 3) is already in place — adding a local
provider is a new file under `apps/aiassistant/providers/`, no core changes.

- [ ] **Ollama provider**: OpenAI-compatible local API; auto-detect running
      instance at `localhost:11434`; model list pulled live from Ollama API
- [ ] **llama.cpp / LM Studio provider**: OpenAI-compatible endpoint support
      (same provider class as Ollama, configurable base URL)
- [ ] **Hardware benchmark**: one-click test that measures tokens/sec on the
      user's machine for a set of candidate models; stores results in DB
- [ ] **Model recommender**: based on benchmark + RAM available (8/16/32 GB),
      suggest the best model that fits (e.g. Llama 3.2 3B on 8 GB CPU,
      Mistral 7B Q4 on 16 GB, Qwen2.5 14B on 32 GB)
- [ ] **Model manager UI**: install / remove / switch active model,
      temperature + context-length sliders, preset profiles
      (Fast / Balanced / Accurate)
- [ ] **Provider switcher**: settings page lets the user choose Gemini (cloud)
      or local (Ollama/llama.cpp) per session or as default; fallback chain
      if local model is unavailable
- [ ] **Privacy mode**: when local provider is active, no data leaves the
      machine; UI badge confirms "running locally"
- [ ] **RAG on local embeddings**: replace sentence-transformers with a
      llama.cpp-served embedding model so the entire RAG pipeline is offline

## Cross-cutting (continuous)
- Type hints everywhere; ruff + mypy in CI
- Audit logging on every significant action
- Tests alongside each slice
