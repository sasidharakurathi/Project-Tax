"""
Query complexity classifier.

Classifies a user message as simple or complex so the system can
decide how to handle it (direct answer vs full tool-calling pipeline).
"""
from __future__ import annotations

import re
from enum import Enum


class QueryComplexity(str, Enum):
    SIMPLE = "simple"    # factual lookup, definition, explanation
    COMPLEX = "complex"  # needs DB data, calculations, comparisons, personalised advice


_SIMPLE_PATTERNS = [
    r"what is (the )?section",
    r"what is (the )?\d+[a-z]",
    r"explain\b",
    r"definition of",
    r"what does .{0,30} mean",
    r"when is (the )?deadline",
    r"what (are|is) the (tax )?slab",
    r"how (does|do) .{0,30} work",
    r"what is (the )?standard deduction",
    r"(what|how much) is (the )?(cess|surcharge)",
]

_COMPLEX_PATTERNS = [
    r"my (tax|income|salary|investment|regime)",
    r"how much (tax|refund|tds|advance)",
    r"(should|shall) i (switch|choose|use|go with)",
    r"(compare|which) regime",
    r"am i eligible",
    r"(calculate|compute|estimate) (my|the) tax",
    r"how much (more|can i|should i) invest",
    r"(show|give me|list) my (transaction|expense|investment|salary)",
    r"what (did|do) i spend",
    r"analyse (my|the) (form|statement|document)",
    r"(refund|dues|advance tax)",
    r"(do i owe|do i get)",
]


def classify(message: str) -> QueryComplexity:
    lower = message.lower()

    for pattern in _COMPLEX_PATTERNS:
        if re.search(pattern, lower):
            return QueryComplexity.COMPLEX

    for pattern in _SIMPLE_PATTERNS:
        if re.search(pattern, lower):
            return QueryComplexity.SIMPLE

    # Default: complex (better to use tools than miss data)
    return QueryComplexity.COMPLEX
