ME_URL = "/api/me/"


def test_me_returns_the_signed_in_user(authenticated_client):
    response = authenticated_client.get(ME_URL)

    assert response.status_code == 200
    assert response.json() == {
        "id": "00000000-0000-0000-0000-000000000001",
        "email": "reader@example.com",
        "name": "Reader",
    }


def test_me_requires_authentication(api_client):
    response = api_client.get(ME_URL)

    assert response.status_code == 401
