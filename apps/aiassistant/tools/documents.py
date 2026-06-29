"""Document status tools — upload status, missing documents."""
from __future__ import annotations

from apps.aiassistant.tools.base import ToolResult
from apps.aiassistant.tools.registry import tool


@tool(
    name="get_document_status",
    description=(
        "Get the status of tax documents uploaded by the user — Form 16, Form 26AS, AIS, "
        "bank statements. Shows which are uploaded and processed vs still missing."
    ),
    parameters={
        "type": "object",
        "properties": {},
        "required": [],
    },
)
def get_document_status(user) -> ToolResult:
    from apps.documents.models import Document, DocumentStatus, DocumentType

    docs = list(Document.objects.filter(user=user).order_by("-uploaded_at"))

    doc_list = [
        {
            "filename": d.original_filename,
            "type": d.doc_type,
            "status": d.status,
            "uploaded_at": str(d.uploaded_at.date()),
        }
        for d in docs
    ]

    done_types = {d.doc_type for d in docs if d.status == DocumentStatus.DONE}
    all_types = {DocumentType.FORM16, DocumentType.FORM26AS, DocumentType.AIS}
    missing = all_types - done_types

    missing_labels = {
        DocumentType.FORM16: "Form 16",
        DocumentType.FORM26AS: "Form 26AS",
        DocumentType.AIS: "Annual Information Statement (AIS)",
    }

    return ToolResult(
        data={
            "uploaded": doc_list,
            "total_uploaded": len(docs),
            "missing_types": [missing_labels.get(m, m) for m in missing],
            "has_form16": DocumentType.FORM16 in done_types,
            "has_form26as": DocumentType.FORM26AS in done_types,
            "has_ais": DocumentType.AIS in done_types,
        },
        summary=(
            f"{len(docs)} document(s) uploaded. "
            + (
                f"Missing: {', '.join(missing_labels.get(m, m) for m in missing)}."
                if missing else "All key documents uploaded."
            )
        ),
    )


@tool(
    name="get_bank_accounts",
    description="Get the user's linked bank accounts and a summary of statements imported.",
    parameters={
        "type": "object",
        "properties": {},
        "required": [],
    },
)
def get_bank_accounts(user) -> ToolResult:
    from apps.banking.models import BankAccount, BankTransaction
    from django.db.models import Count, Min, Max

    accounts = list(BankAccount.objects.filter(user=user))
    if not accounts:
        return ToolResult(
            data={"accounts": []},
            summary="No bank accounts linked. Upload a bank statement to get started.",
        )

    account_list = []
    for acc in accounts:
        stats = BankTransaction.objects.filter(account=acc).aggregate(
            count=Count("id"),
            earliest=Min("transaction_date"),
            latest=Max("transaction_date"),
        )
        account_list.append({
            "bank": acc.bank_name,
            "account_number": acc.account_number[-4:] if acc.account_number else "—",
            "transaction_count": stats["count"],
            "from_date": str(stats["earliest"]) if stats["earliest"] else "—",
            "to_date": str(stats["latest"]) if stats["latest"] else "—",
        })

    return ToolResult(
        data={"accounts": account_list, "total_accounts": len(accounts)},
        summary=(
            f"{len(accounts)} bank account(s) linked: "
            + "; ".join(
                f"{a['bank']} ...{a['account_number']} ({a['transaction_count']} txns)"
                for a in account_list
            )
        ),
    )
