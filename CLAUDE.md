# TaxPilot AI — Project Context

Self-hosted Django app that helps an individual (Indian taxpayer) track
income/expenses from bank statements and computes tax liability via a
DB-driven, explainable tax engine. See `ROADMAP.md` for the full phase plan.

## Standing constraint

**Only fix/improve Phase 0 and Phase 1. Do not implement Phase 2+ features**
(income/expense/investment records, AI/RAG, compliance engines, ITR prep)
unless the user explicitly asks for that phase. This was an explicit,
repeated instruction — default to "improve what's implemented," not "add
the next thing."

Phase 0 = DB-driven tax engine (`apps/taxengine`, `apps/dashboard`).
Phase 1 = document ingestion & bookkeeping (`apps/documents`, `apps/banking`).

## Architecture

- Django 5.1.4, DDD-style apps: `apps/core`, `apps/accounts`, `apps/taxengine`,
  `apps/dashboard`, `apps/banking`, `apps/documents`.
- Celery with `CELERY_TASK_ALWAYS_EAGER=True` in dev (`config/settings/dev.py`)
  — tasks run synchronously inline, no broker needed for local dev.
- HTMX 2.0.3 for partial-page updates (only auto-swaps 2xx/3xx responses).
- Tailwind via CDN script tag — **it only scans `class="..."` in HTML at
  request time. It does NOT process `@apply` inside `<style>` blocks** (no
  PostCSS build available). Style form widgets via Django `attrs={"class": ...}`,
  never via CSS `@apply`.
- Venv at `./.venv` — use `./.venv/Scripts/python.exe` (Windows) for all
  scripts/management commands/tests.
- DB: SQLite at `db.sqlite3` (gitignored). Pytest runs against an **in-memory**
  test DB by default (Django's sqlite test creation falls back to
  `:memory:` when no `TEST.NAME` is set) — confirmed empirically that running
  the full suite does not touch the real dev `db.sqlite3`.

## Bank statement pipeline (Phase 1 core flow)

`apps/documents/parsers/bank_csv.py` (parse CSV/XLSX, detect bank profile,
extract metadata) → `apps/banking/services/importer.py::import_transactions`
(idempotent insert, dedup by hash — **returns only newly-inserted count**, by
design, so re-processing the same statement legitimately returns 0) →
`apps/banking/services/categorizer.py::CategorizationService.categorize_bulk`
(regex rules, first-match-wins ordered by `priority` desc) →
`apps/dashboard/services.py::DashboardService._aggregate_banking` (sums by
`category__category_type`; `transfer`-type transactions are excluded from
both income and expense totals; uncategorized credits fold into "other
income" as a fallback).

Password-protected Excel: `_decrypt_office_bytes()` in `bank_csv.py` uses
`msoffcrypto-tool`. **Do not use `load_key(verify_password=True)`** — it
falsely rejects correct passwords on some real-world files. Use
`verify_password=False` and catch `InvalidKeyError` from `decrypt()` itself,
which is the reliable source of truth.

`seed_categories` management command
(`apps/banking/management/commands/seed_categories.py`) seeds
`TransactionCategory` + `CategorizationRule` rows, idempotent via
`get_or_create`. Re-run after editing the `RULES`/`CATEGORIES` lists:
```
./.venv/Scripts/python.exe manage.py seed_categories
```
Editing rules does **not** retroactively recategorize existing transactions —
`categorize_bulk()` only runs at import time. After changing rules, re-run
against existing data:
```python
from apps.banking.models import BankTransaction
from apps.banking.services.categorizer import CategorizationService
CategorizationService().categorize_bulk(
    list(BankTransaction.objects.filter(is_categorized_manually=False))
)
```

### Categorization gotcha: direction-blind rules swallow income

Real Indian bank narrations encode debit/credit direction in free text (e.g.
`UPI/DR/...` vs `UPI/CR/...`, or a `WDL TFR` vs `DEP TFR` prefix) even when
the bank's own category (UPI/NEFT/IMPS/RTGS) doesn't distinguish "transfer"
from "income." A broad rule like `UPI/|UPI-|@|VPA` → `upi-transfer` (a
`transfer`-type category, excluded from income totals) will silently eat
real income credits unless a higher-priority, direction-aware rule (matching
`UPI/CR` or `DEP TFR`) routes credits to `other-income` first. Same applies
to NEFT/IMPS/RTGS. If dashboard income looks suspiciously low/zero despite
real credited transactions, check whether a transfer-type rule is
catching credits it shouldn't — see the `RULES` list comments in
`seed_categories.py` for the pattern to follow.

### Admin bulk-delete risk

`TransactionCategory` and `CategorizationRule` are registered in
`apps/banking/admin.py` with Django's default "Delete selected" bulk action
enabled. Deleting categories there cascades: `CategorizationRule.category`
is `on_delete=CASCADE` (rules vanish too), and
`BankTransaction.category` is `on_delete=SET_NULL` (all transactions silently
become uncategorized, no data loss but dashboard goes to zero). This has
happened once already. If categories/rules are unexpectedly empty, re-run
`seed_categories` then re-run `categorize_bulk` as above — transaction data
itself is never deleted by this.

## Known gaps (intentional, not bugs)

- `estimated_tax_liability` on the dashboard does not yet derive from
  bank-statement-parsed income — it only reads data entered through the
  explicit Phase 0 tax-profile/income forms. Wiring bank-derived income into
  the tax engine is Phase 2 scope ("Wire real figures into the dashboard +
  tax engine inputs" in `ROADMAP.md`) — do not build this without being
  asked, per the standing constraint above.

## Windows-specific

- Console is cp1252, not UTF-8. Non-ASCII characters in management-command
  `stdout` crash on Windows and roll back the transaction (if the command is
  wrapped in `@transaction.atomic`). Keep all `self.stdout.write(...)` text
  ASCII-only in management commands. (Source code itself can use proper
  Unicode like em-dashes — e.g. `apps/dashboard/services.py` — that's fine
  since it's rendered in the browser as UTF-8 HTML, not printed to a Windows
  console.)
- Use `Bash` tool (Git Bash/POSIX) or `PowerShell` tool as appropriate; this
  repo's tooling has been driven from both in past sessions interchangeably.

## Testing

```
./.venv/Scripts/python.exe -m pytest -q
```
50 tests passing as of the last session (grew from 42 after Phase 3
aiassistant app was added). Settings module: `config.settings.dev` (set in
`pytest.ini`).
