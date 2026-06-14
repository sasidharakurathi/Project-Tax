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

## Phase 1 — Document Ingestion & Bookkeeping
- [ ] `documents` app: secure upload, virus/type checks, storage, audit
- [ ] Parsers: PDF (pypdf), Excel/CSV (openpyxl/pandas/polars), OCR fallback
- [ ] Bank-statement engine: SBI + generic Indian banks → date, description,
      debit/credit, balance, UTR/ref, merchant
- [ ] Transaction model + rule-based + ML-assisted categorisation, manual
      correction loop that improves the model
- [ ] Form 16 / 26AS / AIS / TIS extractors

## Phase 2 — Income, Expenses, Investments
- [ ] `income`: salary records, freelance income, `clients`, `invoices`
- [ ] `expenses`: categorised expenses, receipts
- [ ] `investments`: 80C/ELSS/PPF/NPS tracking, deduction-utilisation view
- [ ] Wire real figures into the dashboard + tax engine inputs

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

## Cross-cutting (continuous)
- Type hints everywhere; ruff + mypy in CI
- Audit logging on every significant action
- Tests alongside each slice
