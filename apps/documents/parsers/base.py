"""Shared data structures for all document parsers."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass
class ParsedTransaction:
    transaction_date: date
    description: str
    debit: Decimal = Decimal("0")
    credit: Decimal = Decimal("0")
    balance: Decimal | None = None
    value_date: date | None = None
    utr_ref: str = ""
    raw_row: dict = field(default_factory=dict)


@dataclass
class ParseResult:
    success: bool = False
    bank_name: str = ""
    account_number_last4: str = ""
    account_type: str = "savings"
    transactions: list[ParsedTransaction] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    raw_metadata: dict = field(default_factory=dict)
