from decimal import Decimal

import pytest

from apps.payments import services
from apps.payments.constants import BillingAction
from integrations.exceptions import IntegrationError


@pytest.fixture
def refunds(monkeypatch, settings):
    settings.PAYSTACK_SECRET_KEY = "sk_test_x"
    calls = []

    def fake_create_refund(**kwargs):
        calls.append(kwargs)
        return {"status": True, "message": "Refund has been queued", "data": {"id": 7}}

    monkeypatch.setattr(services.paystack, "create_refund", fake_create_refund)
    return calls


def test_refund_without_paystack_key_is_recorded_in_the_ledger_only():
    result = services.process_billing_action(action=BillingAction.REFUND, reference="T1", amount=Decimal(500))

    assert result == {
        "success": True,
        "gateway": "ledger_only",
        "message": "Refund processed and recorded in Towncrier ledger.",
    }


def test_refund_with_paystack_key_calls_paystack(refunds):
    result = services.process_billing_action(
        action=BillingAction.REFUND, reference="T1", amount=Decimal("500.005"), note="Duplicate"
    )

    assert refunds == [{"transaction": "T1", "amount_kobo": 50001, "merchant_note": "Duplicate"}]
    assert result == {
        "success": True,
        "gateway": "paystack_live",
        "message": "Refund has been queued",
        "data": {"id": 7},
    }


def test_refund_without_amount_refunds_in_full(refunds):
    services.process_billing_action(action=BillingAction.REFUND, reference="T1")

    assert refunds == [{"transaction": "T1", "amount_kobo": None, "merchant_note": None}]


def test_failed_paystack_refund_is_still_recorded(monkeypatch, settings):
    settings.PAYSTACK_SECRET_KEY = "sk_test_x"

    def fail(**kwargs):
        raise IntegrationError(upstream_status=400)

    monkeypatch.setattr(services.paystack, "create_refund", fail)

    result = services.process_billing_action(action=BillingAction.REFUND, reference="T1")

    assert result["gateway"] == "ledger_recorded"
    assert result["success"] is True


def test_refund_without_reference_skips_paystack(refunds):
    result = services.process_billing_action(action=BillingAction.REFUND)

    assert refunds == []
    assert result["gateway"] == "ledger_recorded"


def test_subscription_cancellation_is_recorded(refunds):
    result = services.process_billing_action(action=BillingAction.CANCEL_SUBSCRIPTION, reference="T1")

    assert refunds == []
    assert result["message"] == "Monthly subscription cancelled and recorded."
