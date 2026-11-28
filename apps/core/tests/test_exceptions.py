import pytest
from django.http import Http404
from rest_framework import exceptions

from apps.core.exceptions import ApplicationError, exception_handler


def handle(exc):
    return exception_handler(exc, context={})


def test_application_error_uses_its_status_code_and_message():
    response = handle(ApplicationError("Story is archived.", code="story_archived", details={"slug": "x"}))

    assert response.status_code == 400
    assert response.data == {
        "error": {"code": "story_archived", "message": "Story is archived.", "details": {"slug": "x"}}
    }


def test_application_error_subclass_defaults():
    class StoryNotFoundError(ApplicationError):
        status_code = 404
        default_code = "story_not_found"
        default_message = "Story not found."

    response = handle(StoryNotFoundError())

    assert response.status_code == 404
    assert response.data == {"error": {"code": "story_not_found", "message": "Story not found.", "details": None}}


def test_validation_error_lists_field_errors_in_details():
    response = handle(exceptions.ValidationError({"email": ["Enter a valid email address."]}))

    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"
    assert response.data["error"]["message"] == "Invalid input."
    assert response.data["error"]["details"] == {"email": ["Enter a valid email address."]}


@pytest.mark.parametrize(
    ("exc", "status_code", "code"),
    [
        (exceptions.NotAuthenticated(), 401, "not_authenticated"),
        (exceptions.PermissionDenied(), 403, "permission_denied"),
        (Http404(), 404, "not_found"),
        (exceptions.MethodNotAllowed("POST"), 405, "method_not_allowed"),
    ],
)
def test_framework_errors_use_the_same_envelope(exc, status_code, code):
    response = handle(exc)

    assert response.status_code == status_code
    assert response.data["error"]["code"] == code
    assert response.data["error"]["message"]
    assert response.data["error"]["details"] is None


def test_unexpected_errors_are_left_to_django():
    assert handle(RuntimeError("boom")) is None
