from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from celestial_insight import health
from celestial_insight.api import api
from users import telegram
from users import views as accounts

urlpatterns = [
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

urlpatterns += [path("i18n/", include("django.conf.urls.i18n"))]
