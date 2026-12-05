def test_health_returns_ok(api_client):
    response = api_client.get("/api/health/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_the_frontend_may_send_sentry_trace_headers(client):
    response = client.options(
        "/api/health/",
        HTTP_ORIGIN="http://localhost:3000",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization, sentry-trace, baggage",
    )

    allowed = response["Access-Control-Allow-Headers"]
    assert "sentry-trace" in allowed
    assert "baggage" in allowed
