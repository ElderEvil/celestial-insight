import re

from django import template
from django.conf import settings

register = template.Library()


@register.simple_tag
def stripe_tip_url(request) -> str:
    """Allow only plain Stripe Payment Links, without referral or customer parameters."""
    url = settings.STRIPE_TIP_URL
    if not re.fullmatch(r"https://buy\.stripe\.com/[a-zA-Z0-9_-]+", url):
        return ""
    if request.session.get("telegram_mini_app"):
        return ""
    if not settings.DEBUG and url.startswith("https://buy.stripe.com/test_"):
        return ""
    return url
