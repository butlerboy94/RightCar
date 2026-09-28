# /api/deals/ and /api/invites/ routes. The router generates
# /api/deals/, /api/deals/<id>/, and /api/deals/<id>/<action>/ for every
# @action in views.DealViewSet.
from rest_framework.routers import SimpleRouter

from . import views

# Path converters instead of regexes, so a deal id that isn't a UUID is a
# plain 404 before any view code runs (see DealViewSet.lookup_value_converter).
router = SimpleRouter(use_regex_path=False)
router.register("deals", views.DealViewSet, basename="deal")
router.register("invites", views.ClaimInviteViewSet, basename="invite")

urlpatterns = router.urls
