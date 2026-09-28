# /api/auth/ routes. See views.py for what each endpoint does.
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("csrf/", views.CSRFView.as_view(), name="csrf"),
    path("me/", views.MeView.as_view(), name="me"),
    path("register/", views.RegisterView.as_view(), name="register"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("passkeys/", views.PasskeyListView.as_view(), name="passkey-list"),
    path("passkeys/<uuid:passkey_id>/", views.PasskeyDetailView.as_view(), name="passkey-detail"),
    path(
        "passkeys/register/options/",
        views.PasskeyRegisterOptionsView.as_view(),
        name="passkey-register-options",
    ),
    path(
        "passkeys/register/verify/",
        views.PasskeyRegisterVerifyView.as_view(),
        name="passkey-register-verify",
    ),
    path("passkeys/login/options/", views.PasskeyLoginOptionsView.as_view(), name="passkey-login-options"),
    path("passkeys/login/verify/", views.PasskeyLoginVerifyView.as_view(), name="passkey-login-verify"),
    path("totp/", views.TOTPRemoveView.as_view(), name="totp-remove"),
    path("totp/setup/", views.TOTPSetupView.as_view(), name="totp-setup"),
    path("totp/confirm/", views.TOTPConfirmView.as_view(), name="totp-confirm"),
    path("totp/login/", views.TOTPLoginView.as_view(), name="totp-login"),
    path("step-up/options/", views.StepUpOptionsView.as_view(), name="step-up-options"),
    path("step-up/verify/", views.StepUpVerifyView.as_view(), name="step-up-verify"),
]
