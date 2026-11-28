from rest_framework import status

from apps.core.exceptions import ApplicationError


class StoryGenerationFailedError(ApplicationError):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_code = "story_generation_failed"
    default_message = "All Gemini model attempts exhausted without valid response"
