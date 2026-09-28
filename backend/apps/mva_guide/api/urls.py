# /api/deals/<deal_id>/checklist/ routes, see views.py.
from django.urls import path

from . import views

urlpatterns = [
    path("deals/<uuid:deal_id>/checklist/", views.ChecklistView.as_view(), name="checklist"),
    path(
        "deals/<uuid:deal_id>/checklist/steps/<uuid:step_id>/",
        views.ChecklistStepView.as_view(),
        name="checklist-step",
    ),
]
