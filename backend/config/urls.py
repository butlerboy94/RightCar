# Root URL routing: Django admin, the OpenAPI schema (feeds `make types`,
# CLAUDE.md section 5.8), a health check, inbound webhooks, and expiring
# document view links. Each app
# adds its own api/urls.py and gets included here once it has endpoints
# (build step 7).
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
    # /webhooks/<provider>/, CLAUDE.md section 5.4.
    path("webhooks/", include("apps.integrations.webhooks.urls")),
    # /documents/view/<token>/, CLAUDE.md section 8 and D14.
    path("documents/", include("apps.documents.urls")),
]
