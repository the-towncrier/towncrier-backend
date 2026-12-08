import uuid

import pytest
from django.db import IntegrityError, transaction

from apps.accounts.models import Referral, UserProfile


def test_profile_status_defaults_to_active(db):
    profile = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co")

    assert profile.status == UserProfile.Status.ACTIVE


def test_the_database_rejects_an_unknown_profile_status(db):
    with pytest.raises(IntegrityError), transaction.atomic():
        UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co", status="banana")


def test_referral_status_defaults_to_completed(db):
    referral = Referral.objects.create(referrer_code="ABC", referred_email="a@b.co")

    assert referral.status == Referral.Status.COMPLETED


def test_the_database_rejects_an_unknown_referral_status(db):
    with pytest.raises(IntegrityError), transaction.atomic():
        Referral.objects.create(referrer_code="ABC", referred_email="a@b.co", status="banana")
