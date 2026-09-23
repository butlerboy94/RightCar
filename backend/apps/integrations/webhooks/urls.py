from django.urls import path

from . import views

urlpatterns = [
    path("<str:provider>/", views.receive_webhook, name="receive-webhook"),
]
