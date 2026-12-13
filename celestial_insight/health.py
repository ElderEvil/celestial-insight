from django.db import DatabaseError
from django.http import HttpResponse
from django.views.decorators.http import require_safe

from mentors.models import Mentor
from tarot.models import Card

DECK_SIZE = 78


@require_safe
def health(request):
    return HttpResponse(status=204)


@require_safe
def ready(request):
    try:
        available = Card.objects.count() >= DECK_SIZE and Mentor.objects.filter(is_active=True).exists()
    except DatabaseError:
        available = False
    return HttpResponse(status=204 if available else 503)
