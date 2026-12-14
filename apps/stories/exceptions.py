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


class StoryGenerationInProgressError(ApplicationError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "story_generation_in_progress"
    default_message = "You already have a story being written. Wait for it to finish."


class TopicRejectedError(ApplicationError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_code = "topic_rejected"
    default_message = "We couldn't make a story from that topic. Try a real event, person or place from history."

    def __init__(self, message=None, *, suggestions: list[str] | None = None):
        super().__init__(message)
        self.suggestions = suggestions or []
