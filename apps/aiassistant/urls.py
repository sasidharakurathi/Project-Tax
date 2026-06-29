from django.urls import path

from apps.aiassistant import views

app_name = "aiassistant"

urlpatterns = [
    path("chat/", views.chat, name="chat"),
    path("settings/", views.settings_page, name="settings"),
    path("new/", views.new_conversation, name="new_conversation"),
]
