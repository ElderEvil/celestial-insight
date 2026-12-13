from django.http import HttpResponsePermanentRedirect
from django.utils.cache import patch_vary_headers
from django.views.decorators.cache import never_cache


def canonical_site(get_response):
    """Keep existing host-only reading sessions usable when moving to Arcana."""

    @never_cache
    def redirect(request):
        response = HttpResponsePermanentRedirect("https://arcana.evillab.tech" + request.get_full_path())
        patch_vary_headers(response, ["Cookie"])
        return response

    def middleware(request):
        if (
            request.method in {"GET", "HEAD"}
            and request.get_host().partition(":")[0].lower() == "celestial-insight.evillab.tech"
            and not request.path.startswith(("/health/", "/ready/", "/api/", "/static/", "/_allauth/"))
            and not request.session.keys()
        ):
            return redirect(request)
        return get_response(request)

    return middleware
