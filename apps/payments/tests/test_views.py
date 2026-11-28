from integrations import paystack


def test_billing_action_defaults_to_refund(api_client):
    response = api_client.post("/api/payments/billing-actions/", {"reference": "T1"}, format="json")

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "gateway": "ledger_only",
        "message": "Refund processed and recorded in Towncrier ledger.",
    }


def test_billing_action_returns_paystack_data(api_client, monkeypatch, settings):
    settings.PAYSTACK_SECRET_KEY = "sk_test_x"
    monkeypatch.setattr(paystack, "create_refund", lambda **kwargs: {"status": True, "message": "Queued", "data": {}})

    response = api_client.post(
        "/api/payments/billing-actions/",
        {"action": "refund", "reference": "T1", "amount": "500", "note": "dup"},
        format="json",
    )

    assert response.json() == {"success": True, "gateway": "paystack_live", "message": "Queued", "data": {}}


def test_billing_action_rejects_unknown_actions(api_client):
    response = api_client.post("/api/payments/billing-actions/", {"action": "chargeback"}, format="json")

    assert response.status_code == 400
    assert "action" in response.json()["error"]["details"]
