# Root URL routing: Django admin, the OpenAPI schema (feeds `make types`,
# CLAUDE.md section 5.8), and a health check. Each app adds its own
# api/urls.py and gets included here once it has endpoints (build step 2+).
from django.contrib import admin
from django.http import JsonResponse
from django.urls import path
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
]
