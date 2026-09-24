# /documents/view/<token>/, the only way a stored document is ever read
# over HTTP. See views.py and storage.py.
from django.urls import path

from . import views

app_name = "documents"

urlpatterns = [
    path("view/<str:token>/", views.view_document, name="view"),
]
