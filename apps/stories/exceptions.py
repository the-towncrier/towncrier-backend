from rest_framework import status

from apps.core.exceptions import ApplicationError


class StoryForbiddenError(ApplicationError):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "story_forbidden"
    default_message = "You can only change your own stories."


class StoryGenerationFailedError(ApplicationError):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_code = "story_generation_failed"
    default_message = "All Gemini model attempts exhausted without valid response"
