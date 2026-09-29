# Root URL routing: Django admin, the OpenAPI schema (feeds `make types`,
# CLAUDE.md section 5.8), a health check, inbound webhooks, and expiring
# document view links, and each app's own api/urls.py under /api/.
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def healthcheck(request):
    """Used by Docker/deploy health checks. Not authenticated, no data."""
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz/", healthcheck),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    # /api/auth/, sign-in, passkeys, authenticator codes, step-up.
    path("api/auth/", include("apps.accounts.api.urls")),
    # /api/deals/ and /api/invites/, the deal workflow.
    path("api/", include("apps.deals.api.urls")),
    # /api/deals/<id>/checklist/, the buyer's Maryland titling checklist.
    path("api/", include("apps.mva_guide.api.urls")),
    # /api/assistant/, the AI assistant (CLAUDE.md section 9).
    path("api/", include("apps.assistant.api.urls")),
    # /webhooks/<provider>/, CLAUDE.md section 5.4.
    path("webhooks/", include("apps.integrations.webhooks.urls")),
    # /documents/view/<token>/, CLAUDE.md section 8 and D14.
    path("documents/", include("apps.documents.urls")),
]
