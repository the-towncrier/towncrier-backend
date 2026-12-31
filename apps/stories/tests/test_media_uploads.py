from urllib.parse import parse_qs, urlsplit

import pytest

URL = "/api/stories/media-uploads/"
JPEG = {"content_type": "image/jpeg", "size": 1000}


def test_an_admin_gets_a_link_locked_to_that_size_and_type(admin_client):
    response = admin_client.post(URL, JPEG, format="json")

    assert response.status_code == 201
    body = response.json()
    link = urlsplit(body["upload_url"])
    assert link.path == f"/media{body['path']}"
    assert parse_qs(link.query)["X-Amz-SignedHeaders"] == ["cache-control;content-length;content-type;host"]
    assert body["headers"] == {"Content-Type": "image/jpeg", "Cache-Control": "public, max-age=31536000, immutable"}


@pytest.mark.parametrize(
    ("content_type", "folder", "extension"),
    [("image/png", "images", ".png"), ("image/webp", "images", ".webp"), ("video/mp4", "videos", ".mp4")],
)
def test_each_upload_gets_a_new_name_under_uploads(admin_client, content_type, folder, extension):
    body = {"content_type": content_type, "size": 1000}

    first = admin_client.post(URL, body, format="json").json()["path"]
    second = admin_client.post(URL, body, format="json").json()["path"]

    assert first.startswith(f"/uploads/{folder}/")
    assert first.endswith(extension)
    assert first != second


@pytest.mark.parametrize(
    ("content_type", "size", "status"),
    [
        ("image/jpeg", 5 * 1024 * 1024, 201),
        ("image/jpeg", 5 * 1024 * 1024 + 1, 400),
        ("video/mp4", 25 * 1024 * 1024, 201),
        ("video/mp4", 25 * 1024 * 1024 + 1, 400),
        ("image/svg+xml", 100, 400),
        ("image/jpeg", 0, 400),
    ],
)
def test_wrong_types_and_oversize_files_are_refused(admin_client, content_type, size, status):
    response = admin_client.post(URL, {"content_type": content_type, "size": size}, format="json")

    assert response.status_code == status


def test_visitors_cannot_upload(api_client):
    assert api_client.post(URL, JPEG, format="json").status_code == 401


def test_readers_cannot_upload(authenticated_client):
    assert authenticated_client.post(URL, JPEG, format="json").status_code == 403


def test_missing_storage_settings_say_so(admin_client, settings):
    settings.STORAGE_SECRET_ACCESS_KEY = ""

    response = admin_client.post(URL, JPEG, format="json")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "integration_not_configured"
