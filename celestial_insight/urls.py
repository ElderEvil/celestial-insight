from allauth.socialaccount.providers.google.views import oauth2_callback
from allauth.socialaccount.providers.microsoft.views import oauth2_callback as microsoft_callback
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.templatetags.static import static as static_url
from django.urls import include, path
from django.views.generic import RedirectView

from celestial_insight import health
from celestial_insight.api import api
from users import telegram
from users import views as accounts

urlpatterns = [
    path("favicon.ico", RedirectView.as_view(url=static_url("tarot/favicon.ico"), permanent=True)),
    path("telegram/", telegram.launch, name="telegram-launch"),
    path("telegram/webhook/", telegram.webhook, name="telegram-webhook"),
    path("account/sign-in/", accounts.account, name="sign-in"),
    path("account/register/", accounts.account, {"register": True}, name="register"),
    path("account/sign-out/", accounts.sign_out, name="sign-out"),
    path("health/", health.health),
    path("ready/", health.ready),
    path("", include("tarot.urls")),
    path("admin/", admin.site.urls),
    path("_allauth/", include("allauth.headless.urls")),
    path("api/", api.urls),
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
]

google = settings.SOCIALACCOUNT_PROVIDERS["google"]["APP"]
if google["client_id"] and google["secret"]:
    urlpatterns.append(path("account/google/login/callback/", oauth2_callback, name="google_callback"))

microsoft = settings.SOCIALACCOUNT_PROVIDERS["microsoft"]["APP"]
if microsoft["client_id"] and microsoft["secret"]:
    urlpatterns.append(path("account/microsoft/login/callback/", microsoft_callback, name="microsoft_callback"))

urlpatterns += [path("i18n/", include("django.conf.urls.i18n"))]
