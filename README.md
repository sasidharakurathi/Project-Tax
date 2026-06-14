# TaxPilot AI

A self-hosted, **privacy-first personal Chartered Accountant** for Indian
taxpayers — salaried, freelancers, consultants, and mixed-income earners. It
ingests your financial documents, computes your tax liability with a fully
**explainable** engine (every rupee cites its formula and Income Tax Act
section), recommends the optimal regime, and guides you to file and pay — all
running on your own machine with local AI.

> **Status: foundation milestone.** The architecture, the configurable
> explainable tax engine, the dashboard, Docker, and tests are working today.
> Income ingestion, RAG, and the document pipeline are scaffolded on the
> [roadmap](#roadmap). See [What works right now](#what-works-right-now).

---

## What works right now

- ✅ **Configurable, DB-driven tax engine** — slabs, rebates, surcharge, cess
  and deduction caps live in the database (FY 2024-25 & FY 2025-26 seeded for
  both regimes). Update tax law in the admin, no code deploy.
- ✅ **Explainable calculations** — every figure carries its formula, Act
  section, source reference, assumptions and a confidence level. No bare numbers.
- ✅ **Old vs New regime comparison** with a recommendation and savings.
- ✅ **Section 44ADA** presumptive taxation.
- ✅ **What-If simulator** — HTMX-powered calculator that recomputes live as you
  edit any field.
- ✅ **Dashboard** — Financial-Year overview with metric cards, compliance,
  deadlines, dark/light mode.
- ✅ **DDD architecture** — service layer, repository pattern, audit log,
  custom user + tax profile.
- ✅ **Tests** — hand-verified tax outcomes; `pytest` green.
- ✅ **Docker / Compose / Nginx / Gunicorn** deployment.

## Tech stack

Django 5 · DRF · PostgreSQL (prod) / SQLite (dev) · Celery + Redis · HTMX +
Alpine.js + Tailwind · Docker. Local AI via Ollama/llama.cpp and a local RAG
store (ChromaDB) are integrated on the roadmap and degrade gracefully when absent.

---

## Quick start (development)

```bash
# 1. Create a virtualenv and install dev deps
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS/Linux
pip install -r requirements/dev.txt

# 2. Configure
copy .env.example .env            # then edit secrets

# 3. Migrate, seed tax law, create an admin
python manage.py migrate
python manage.py seed_tax_rules
python manage.py createsuperuser

# 4. Run
python manage.py runserver
```

Open http://127.0.0.1:8000/ for the dashboard, `/tax/calculator/` for the
explainable calculator, and `/admin/` to edit tax rules.

Run the tests:

```bash
pytest
```

## Quick start (Docker)

```bash
docker compose up --build
# App via Nginx at http://localhost:8080/
```

---

## Architecture

Domain-Driven Design with one Django app per bounded context under `apps/`:

```
config/                 Django project (split settings: base/dev/prod), Celery
apps/
  core/                 Shared kernel: TimeStampedModel, AuditLog, BaseRepository,
                        audit middleware + service
  accounts/             Custom User (email login) + India-specific TaxProfile
  taxengine/            ★ Configurable tax law (models) + explainable calculator
                          ├ models.py         FinancialYear, TaxSlab, SurchargeBand,
                          │                    TaxParameter, DeductionLimit, TaxCalculation
                          ├ dto.py            Pure dataclasses for the calc pipeline
                          ├ repositories.py   Reads tax law from the DB
                          ├ services/         TaxCalculatorService (no hardcoded law)
                          └ management/…/seed_tax_rules.py
  dashboard/            Financial-Year overview service + views
templates/              Tailwind + HTMX UI (base, dashboard, calculator)
docker/                 nginx.conf
```

**Layering:** views → services → repositories → ORM. Business logic never
touches the ORM directly; tax law never lives in Python.

### Why the tax engine is the heart

The product promise is that it can always answer *"how much do I owe, why, how
was it calculated, and how do I reduce it?"* The engine returns a
`TaxComputationResult` whose `steps` are a list of `CalculationStep`s — each with
a label, amount, formula, `law_section`, and `source_reference`. The UI and (on
the roadmap) the local AI render exactly these, so no number is ever unexplained.

---

## Roadmap

The original product brief is large (a full personal-CA platform). This repo
delivers a production-grade **foundation + the explainable tax engine** end to
end, then builds outward in vertical slices. Tracked in
[`ROADMAP.md`](ROADMAP.md).

| Phase | Scope | State |
|------|-------|-------|
| 0 | Architecture, tax engine, dashboard, Docker, tests | ✅ Done |
| 1 | Document ingestion (PDF/Excel/OCR), bank-statement parser, transaction categorisation | ⏳ Next |
| 2 | Income modules (salary, freelance/clients/invoices), expenses, investments | ⏳ |
| 3 | Local AI (Ollama/llama.cpp) + RAG over tax-law corpus with citations | ⏳ |
| 4 | GST compliance, advance-tax engine (234B/234C), foreign income/FIRC | ⏳ |
| 5 | ITR preparation centre, reports/exports (PDF/Excel/CSV), 2FA/RBAC hardening | ⏳ |

---

## Disclaimer

TaxPilot AI produces **estimates** to help you understand and plan your taxes.
Verify figures against the latest CBDT notifications and consult a registered
tax professional before filing. Seeded tax figures reflect the Finance Acts 2024
and 2025 to the best of current knowledge and are fully editable in the admin.
