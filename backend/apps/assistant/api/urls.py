# /api/assistant/ route, see views.py.
from django.urls import path

from . import views

urlpatterns = [
    path("assistant/", views.AskView.as_view(), name="assistant-ask"),
]
