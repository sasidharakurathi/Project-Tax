"""
Transaction importer: converts ParseResult → BankAccount + BankTransaction rows.

Deduplication: we skip rows where an identical (account, date, description,
debit, credit, utr_ref) already exists so re-importing the same statement is
safe and idempotent.
"""
from __future__ import annotations

import logging
from datetime import date

logger = logging.getLogger(__name__)


def financial_year_for(d: date) -> str:
    """Return the FY label for a calendar date (India: Apr–Mar)."""
    if d.month >= 4:
        return f"{d.year}-{str(d.year + 1)[2:]}"
    return f"{d.year - 1}-{str(d.year)[2:]}"


def import_transactions(doc, parse_result) -> int:  # noqa: ANN001
    """
    Persist parsed transactions from ``parse_result`` into the database.

    Creates (or reuses) a BankAccount and bulk-inserts BankTransactions,
    then runs the categorizer over the new batch.

    Returns the number of rows inserted.
    """
    from apps.banking.models import BankAccount, BankTransaction
    from apps.banking.services.categorizer import CategorizationService

    account, _ = BankAccount.objects.get_or_create(
        user=doc.user,
        bank_name=parse_result.bank_name or "Unknown Bank",
        account_number_last4=parse_result.account_number_last4 or "",
        defaults={
            "account_type": parse_result.account_type,
            "source_document": doc,
        },
    )

    existing_keys = set(
        BankTransaction.objects.filter(account=account).values_list(
            "transaction_date", "description", "debit", "credit", "utr_ref"
        )
    )

    to_create = []
    for txn in parse_result.transactions:
        key = (txn.transaction_date, txn.description, txn.debit, txn.credit, txn.utr_ref)
        if key in existing_keys:
            continue
        existing_keys.add(key)
        to_create.append(
            BankTransaction(
                account=account,
                transaction_date=txn.transaction_date,
                value_date=txn.value_date,
                description=txn.description,
                debit=txn.debit,
                credit=txn.credit,
                balance=txn.balance,
                utr_ref=txn.utr_ref,
                financial_year=financial_year_for(txn.transaction_date),
                source_document=doc,
                raw_row=txn.raw_row,
            )
        )

    if not to_create:
        logger.info("import_transactions: 0 new rows (all duplicates)")
        return 0

    created = BankTransaction.objects.bulk_create(to_create, batch_size=500)
    logger.info("import_transactions: inserted %d rows into %s", len(created), account)

    CategorizationService().categorize_bulk(created)
    return len(created)
