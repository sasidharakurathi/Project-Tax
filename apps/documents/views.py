from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.models import AuditLog
from apps.core.services.audit import record as audit
from apps.documents.forms import DocumentUploadForm
from apps.documents.models import Document, DocumentStatus


@login_required
def document_list(request: HttpRequest) -> HttpResponse:
    docs = Document.objects.filter(user=request.user).order_by("-created_at")
    return render(request, "documents/list.html", {"documents": docs})


@login_required
def document_upload(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = DocumentUploadForm(request.POST, request.FILES)
        if form.is_valid():
            f = request.FILES["file"]
            doc = Document.objects.create(
                user=request.user,
                file=f,
                original_filename=f.name,
                doc_type=form.cleaned_data["doc_type"],
                financial_year=form.cleaned_data.get("financial_year", ""),
                file_size=f.size,
                mime_type=f.content_type or "",
                status=DocumentStatus.PENDING,
            )
            audit(
                action=AuditLog.Action.UPLOAD,
                summary=f"Uploaded {f.name} ({doc.get_doc_type_display()})",
                target=doc,
            )
            # Fire parsing task (runs eagerly in dev if CELERY_TASK_ALWAYS_EAGER=True,
            # which mutates this row in the DB synchronously — reload it so the
            # rendered status reflects what actually happened, not the stale
            # in-memory PENDING state).
            from apps.documents.tasks import process_document
            process_document.delay(str(doc.pk))
            doc.refresh_from_db()

            if request.headers.get("HX-Request"):
                resp = render(request, "documents/_document_row.html", {"doc": doc})
                resp["HX-Trigger"] = "documentUploaded"
                return resp
            messages.success(request, f"'{f.name}' uploaded — processing in background.")
            return redirect("documents:list")
        # form invalid — htmx only swaps 2xx/3xx responses by default, so we
        # render the error partial with a 200; the request succeeded, it's
        # just showing the user a validation message rather than the result.
        if request.headers.get("HX-Request"):
            return render(
                request,
                "documents/_upload_form.html",
                {"form": form},
            )
    else:
        form = DocumentUploadForm()

    return render(request, "documents/upload.html", {"form": form})


@login_required
def document_detail(request: HttpRequest, pk: str) -> HttpResponse:
    doc = get_object_or_404(Document, pk=pk, user=request.user)
    return render(request, "documents/detail.html", {"doc": doc})


@login_required
def document_status_poll(request: HttpRequest, pk: str) -> HttpResponse:
    """HTMX polling endpoint — returns just the status badge fragment."""
    doc = get_object_or_404(Document, pk=pk, user=request.user)
    return render(request, "documents/_status_badge.html", {"doc": doc})


@login_required
def document_unlock(request: HttpRequest, pk: str) -> HttpResponse:
    """
    Accept a password for a NEEDS_PASSWORD document, store it temporarily,
    and re-queue the processing task.

    The password is stored only in the DB column long enough for the Celery
    task to read and immediately clear it. It is never logged or shown in the UI.
    """
    doc = get_object_or_404(Document, pk=pk, user=request.user)

    if doc.status != DocumentStatus.NEEDS_PASSWORD:
        return redirect("documents:detail", pk=pk)

    if request.method == "POST":
        password = request.POST.get("pdf_password", "").strip()
        if not password:
            if request.headers.get("HX-Request"):
                return HttpResponse(
                    '<p class="text-sm text-rose-600">Please enter the document password.</p>',
                )
            messages.error(request, "Please enter the document password.")
            return render(request, "documents/unlock.html", {"doc": doc})

        doc._pdf_password = password
        doc.status = DocumentStatus.PENDING
        doc.error_message = ""
        doc.save(update_fields=["_pdf_password", "status", "error_message", "updated_at"])

        from apps.documents.tasks import process_document
        process_document.delay(str(doc.pk))
        # Eager mode (dev default) runs the task synchronously above and may
        # already have set NEEDS_PASSWORD again (wrong password) or FAILED —
        # reload so we don't show the stale pre-task state.
        doc.refresh_from_db()

        if request.headers.get("HX-Request"):
            resp = render(
                request,
                "documents/_unlock_result.html",
                {"doc": doc},
            )
            resp["HX-Trigger"] = "documentUnlocked"
            return resp
        if doc.status == DocumentStatus.NEEDS_PASSWORD:
            messages.error(request, doc.error_message or "Incorrect password.")
            return render(request, "documents/unlock.html", {"doc": doc})
        messages.success(request, "Password accepted — re-processing your document.")
        return redirect("documents:detail", pk=pk)

    return render(request, "documents/unlock.html", {"doc": doc})


@login_required
@require_POST
def document_delete(request: HttpRequest, pk: str) -> HttpResponse:
    doc = get_object_or_404(Document, pk=pk, user=request.user)
    name = doc.original_filename
    doc.file.delete(save=False)
    doc.delete()
    messages.success(request, f"'{name}' deleted.")
    if request.headers.get("HX-Request"):
        return HttpResponse("")  # HTMX removes the row via hx-swap="outerHTML"
    return redirect("documents:list")
