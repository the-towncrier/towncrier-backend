from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from apps.payments.models import Donation, StoryRequest


def list_story_requests() -> QuerySet[StoryRequest]:
    return StoryRequest.objects.order_by("-created_at")


def get_story_request(*, story_request_id) -> StoryRequest:
    return get_object_or_404(StoryRequest, id=story_request_id)


def list_donations() -> QuerySet[Donation]:
    return Donation.objects.order_by("-created_at")


def get_donation(*, donation_id) -> Donation:
    return get_object_or_404(Donation, id=donation_id)
