from rest_framework import status

from apps.core.exceptions import ApplicationError


class StoryAuthorRequiredError(ApplicationError):
    default_code = "story_author_required"
    default_message = "A story needs an author_id."


class StoryGenerationFailedError(ApplicationError):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_code = "story_generation_failed"
    default_message = "All Gemini model attempts exhausted without valid response"
