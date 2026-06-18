from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from apps.banking.models import BankTransaction, TransactionCategory


@login_required
def transaction_list(request: HttpRequest) -> HttpResponse:
    qs = (
        BankTransaction.objects.filter(account__user=request.user)
        .select_related("category", "account")
        .order_by("-transaction_date")
    )

    # Filters.
    fy = request.GET.get("fy", "")
    cat_type = request.GET.get("type", "")
    search = request.GET.get("q", "")
    category_slug = request.GET.get("cat", "")

    if fy:
        qs = qs.filter(financial_year=fy)
    if cat_type:
        qs = qs.filter(category__category_type=cat_type)
    if category_slug:
        qs = qs.filter(category__slug=category_slug)
    if search:
        qs = qs.filter(description__icontains=search)

    # Available FYs for filter dropdown.
    fys = (
        BankTransaction.objects.filter(account__user=request.user)
        .values_list("financial_year", flat=True)
        .distinct()
        .order_by("-financial_year")
    )
    categories = TransactionCategory.objects.all().order_by("category_type", "name")

    ctx = {
        "transactions": qs[:500],
        "financial_years": fys,
        "categories": categories,
        "active_fy": fy,
        "active_type": cat_type,
        "active_cat": category_slug,
        "search": search,
    }
    if request.headers.get("HX-Request"):
        return render(request, "banking/_transaction_table.html", ctx)
    return render(request, "banking/transactions.html", ctx)


@login_required
@require_POST
def transaction_categorize(request: HttpRequest, pk: str) -> HttpResponse:
    """HTMX inline: update category and mark as manually categorized."""
    txn = get_object_or_404(
        BankTransaction.objects.select_related("category", "account"),
        pk=pk,
        account__user=request.user,
    )
    cat_slug = request.POST.get("category_slug", "").strip()
    if cat_slug:
        try:
            cat = TransactionCategory.objects.get(slug=cat_slug)
            txn.category = cat
        except TransactionCategory.DoesNotExist:
            pass
    else:
        txn.category = None

    txn.is_categorized_manually = True
    txn.save(update_fields=["category", "is_categorized_manually", "updated_at"])

    categories = TransactionCategory.objects.all().order_by("category_type", "name")
    return render(
        request,
        "banking/_transaction_row.html",
        {"txn": txn, "categories": categories},
    )
