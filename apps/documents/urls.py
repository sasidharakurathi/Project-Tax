from django.urls import path

from apps.documents import views

app_name = "documents"

urlpatterns = [
    path("", views.document_list, name="list"),
    path("upload/", views.document_upload, name="upload"),
    path("<uuid:pk>/", views.document_detail, name="detail"),
    path("<uuid:pk>/status/", views.document_status_poll, name="status_poll"),
    path("<uuid:pk>/unlock/", views.document_unlock, name="unlock"),
    path("<uuid:pk>/delete/", views.document_delete, name="delete"),
]
