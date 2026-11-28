# Errors

## Response envelope

Every error response from the API has the same shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Invalid input.",
    "details": {"email": ["Enter a valid email address."]}
  }
}
```

| Field | Meaning |
|---|---|
| `code` | Stable, snake_case, machine-readable. Frontend logic branches on this. |
| `message` | Human-readable, safe to show to users. Never contains internals. |
| `details` | Field errors for `validation_error`, extra context for domain errors, otherwise `null`. |

`apps.core.exceptions.exception_handler` produces this for both our exceptions and DRF's (`not_authenticated`, `authentication_failed`, `permission_denied`, `not_found`, `method_not_allowed`, …). Unexpected exceptions are not caught; they become a 500 and are logged.

## Raising domain errors

Define errors per app in `apps/<domain>/exceptions.py`:

```python
from rest_framework import status

from apps.core.exceptions import ApplicationError


class StoryNotFoundError(ApplicationError):
    status_code = status.HTTP_404_NOT_FOUND
    default_code = "story_not_found"
    default_message = "Story not found."
```

Raise them from services or selectors: `raise StoryNotFoundError(details={"slug": slug})`. Views do not catch them.

External provider failures are raised by integrations as `IntegrationError` (status 502, code `integration_error`, `upstream_status` attribute for services that branch on it). A missing provider key raises `IntegrationNotConfiguredError` (500, `integration_not_configured`). Services decide whether to retry, fall back or let the error reach the client.
