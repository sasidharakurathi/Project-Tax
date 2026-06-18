"""
Rule-based transaction categorizer.

On every import, each transaction's description is matched (case-insensitively)
against all active CategorizationRules ordered by descending priority. The
first match wins and its category is applied. Unmatched transactions are left
uncategorized for manual labelling.

The ``match_count`` field on each rule increments in bulk after a batch run,
providing a feedback signal for future rule management.
"""
from __future__ import annotations

import logging
import re
from collections import defaultdict

from django.db.models import F

logger = logging.getLogger(__name__)


class CategorizationService:
    """Categorize a list of BankTransaction objects using DB rules."""

    def __init__(self) -> None:
        self._rules: list | None = None

    def _load_rules(self) -> list:
        if self._rules is None:
            from apps.banking.models import CategorizationRule

            self._rules = list(
                CategorizationRule.objects.filter(is_active=True)
                .select_related("category")
                .order_by("-priority")
            )
        return self._rules

    def categorize_bulk(self, transactions) -> int:
        """
        Apply rules to an iterable of BankTransaction instances (already saved).

        Returns the number of transactions that received a category.
        """
        rules = self._load_rules()
        if not rules:
            return 0

        compiled = [(re.compile(r.pattern, re.IGNORECASE), r) for r in rules]
        match_tally: dict[int, int] = defaultdict(int)
        categorized = 0

        updates = []
        for txn in transactions:
            if txn.is_categorized_manually:
                continue
            for regex, rule in compiled:
                if regex.search(txn.description):
                    txn.category = rule.category
                    updates.append(txn)
                    match_tally[rule.pk] += 1
                    categorized += 1
                    break

        if updates:
            from apps.banking.models import BankTransaction

            BankTransaction.objects.bulk_update(updates, ["category", "updated_at"])

        # Update match counts in bulk.
        if match_tally:
            from apps.banking.models import CategorizationRule

            for rule_id, count in match_tally.items():
                CategorizationRule.objects.filter(pk=rule_id).update(
                    match_count=F("match_count") + count
                )

        return categorized
