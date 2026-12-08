import json
import logging
import re
import time
from collections.abc import Callable
from urllib.parse import quote

from django.conf import settings
from django.db import transaction
from django.http import Http404
from django.utils import timezone

from apps.accounts import selectors as accounts_selectors
from apps.accounts import services as accounts_services
from apps.accounts.exceptions import InsufficientTokensError
from apps.messaging import services as messaging
from apps.stories import constants, prompts, selectors
from apps.stories.exceptions import StoryForbiddenError, StoryGenerationFailedError
from apps.stories.models import StoryUnlock, UserStory
from apps.stories.serializers import GeneratedStorySerializer
from integrations import gemini, groq, unsplash
from integrations.exceptions import IntegrationError

logger = logging.getLogger(__name__)

GEMINI_MODELS = ["gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
GEMINI_PER_MODEL_TIMEOUT_SECONDS = 20
GEMINI_MIN_TIMEOUT_SECONDS = 2
GEMINI_TOTAL_BUDGET_SECONDS = 50
GEMINI_MIN_REMAINING_SECONDS = 3
GEMINI_MAX_OUTPUT_TOKENS = 2500
GEMINI_RETRYABLE_STATUSES = {429, 500, 503}
GEMINI_RETRY_DELAY_SECONDS = 1.2

GROQ_MODELS = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]
GROQ_TIMEOUT_SECONDS = 12

ANALYSIS_TEMPERATURE = 0.2
SYNTHESIS_TEMPERATURE = 0.65

URL_SAFE_CHARACTERS = "!~*'()"


def save_user_story(
    *, slug: str, user_id: str, user_email: str | None, user_name: str | None, is_admin: bool, **fields
) -> UserStory:
    if _is_editorial(fields.get("content")) and not is_admin:
        raise StoryForbiddenError("Only admins can save editorial stories.")
    story = selectors.get_story_by_slug(slug=slug)
    if story is None:
        story = UserStory.objects.create(slug=slug, author_id=user_id, **fields)
        if user_email and not _is_editorial(story.content):
            _send_story_ready_email(story=story, email=user_email, name=user_name)
        return story
    _ensure_can_change(story=story, user_id=user_id, is_admin=is_admin)
    for name, value in fields.items():
        setattr(story, name, value)
    story.save()
    return story


@transaction.atomic
def set_user_story_status(
    *, slug: str, status: str, user_id: str, is_admin: bool, newsletter: dict | None = None
) -> UserStory:
    """A newsletter goes to every active subscriber once per story, however often the story is published."""
    story = selectors.get_user_story(slug=slug, for_update=True)
    _ensure_can_change(story=story, user_id=user_id, is_admin=is_admin)
    if newsletter and not is_admin:
        raise StoryForbiddenError("Only admins can send a newsletter.")
    is_published = status == "published"
    story.is_published = is_published
    if story.content is not None:
        content = dict(story.content) if isinstance(story.content, dict) else {}
        if isinstance(content.get("story"), dict):
            content["story"] = {**content["story"], "status": "published" if is_published else "in-research"}
        else:
            content.pop("story", None)
        story.content = content
    update_fields = ["is_published", "content"]
    if newsletter and is_published and story.newsletter_sent_at is None:
        messaging.queue_broadcast(
            **newsletter, audience=messaging.SUBSCRIBERS_AUDIENCE, category="newsletter", admin_name="Story publish"
        )
        story.newsletter_sent_at = timezone.now()
        update_fields.append("newsletter_sent_at")
    story.save(update_fields=update_fields)
    return story


def delete_user_story(*, slug: str, user_id: str, is_admin: bool) -> None:
    story = selectors.get_user_story(slug=slug)
    _ensure_can_change(story=story, user_id=user_id, is_admin=is_admin)
    story.delete()


def _ensure_can_change(*, story: UserStory, user_id: str, is_admin: bool) -> None:
    if not is_admin and str(story.author_id) != user_id:
        raise StoryForbiddenError


def _is_editorial(content) -> bool:
    return (
        isinstance(content, dict)
        and isinstance(content.get("story"), dict)
        and bool(content["story"].get("isEditorial"))
    )


def _send_story_ready_email(*, story: UserStory, email: str, name: str | None) -> None:
    story_content = story.content.get("story") if isinstance(story.content, dict) else None
    story_content = story_content if isinstance(story_content, dict) else {}
    chapters = [
        (chapter if isinstance(chapter, str) else chapter.get("title") or "").strip()
        for chapter in story_content.get("chapters") or []
        if isinstance(chapter, str | dict)
    ]
    profile = accounts_selectors.find_user_profile(user_id=story.author_id)
    messaging.send_story_ready_email(
        email=email,
        name=name,
        story_prompt=story.prompt,
        story_title=story.title,
        story_slug=story.slug,
        chapters=[chapter for chapter in chapters if chapter],
        tokens_left=profile.token_balance if profile else 0,
        story_image_url=story.cover_image or story_content.get("image") or "",
    )


def analyze_topic(*, topic: str) -> dict:
    return _generate_json(
        instruction=prompts.TOPIC_ANALYSIS_INSTRUCTION,
        user_prompt=f'Prompt to analyze: "{topic}"',
        temperature=ANALYSIS_TEMPERATURE,
        accept=lambda analysis: isinstance(analysis.get("isValid"), bool),
    )


def synthesize_story(*, topic: str, context_extract: str = "") -> dict:
    notes = context_extract or "None provided. Research the authentic historical record."
    return _generate_json(
        instruction=prompts.STORY_SYNTHESIS_INSTRUCTION,
        user_prompt=f'Topic: "{topic}"\nHistorical Notes & Records:\n{notes}',
        temperature=SYNTHESIS_TEMPERATURE,
        accept=lambda story: GeneratedStorySerializer(data=story).is_valid(),
    )


def synthesize_story_for_reader(*, user, topic: str, context_extract: str = "") -> tuple[dict, int | None]:
    """Charge one token, but only for a story that passed validation. Admins write for free."""
    charged = not accounts_selectors.is_admin(user=user)
    if charged and not accounts_selectors.has_tokens(user_id=user.id):
        raise InsufficientTokensError
    story = synthesize_story(topic=topic, context_extract=context_extract)
    return story, accounts_services.spend_token(user_id=user.id) if charged else None


def unlock_story(*, user, slug: str) -> int | None:
    """Spend one token to unlock a community story, once. Authors, editorial stories and admins are free."""
    story = selectors.get_published_story_by_slug(slug=slug)
    if story is None:
        raise Http404
    if accounts_selectors.is_admin(user=user):
        return None
    profile = accounts_selectors.find_user_profile(user_id=user.id)
    if str(story.author_id) != str(user.id) and not _is_editorial(story.content):
        if profile is None:
            raise InsufficientTokensError
        with transaction.atomic():
            _, created = StoryUnlock.objects.get_or_create(user=profile, story=story)
            if created:
                accounts_services.spend_token(user_id=profile.id)
        profile.refresh_from_db(fields=["token_balance"])
    return profile.token_balance if profile else 0


def search_story_images(*, query: str, max_results: int) -> list[dict]:
    clean_query = re.sub(r"[^\w\s-]", " ", query, flags=re.ASCII).strip()
    return unsplash.search_photos(query=clean_query, per_page=max_results)


def build_social_preview(*, slug: str) -> dict:
    site_url = settings.SITE_URL
    preview = {
        "title": constants.DEFAULT_PREVIEW_TITLE,
        "description": constants.DEFAULT_PREVIEW_DESCRIPTION,
        "image_url": f"{site_url}{constants.DEFAULT_PREVIEW_IMAGE_PATH}",
        "page_url": _story_url(slug) if slug else f"{site_url}/",
        "og_type": "article" if slug else "website",
    }
    if not slug:
        return preview

    if meta := constants.STATIC_STORY_META.get(slug):
        preview.update(title=meta["title"], description=meta["description"], image_url=f"{site_url}{meta['image']}")
        return preview

    story = selectors.get_published_story_by_slug(slug=slug)
    if story is None:
        return preview

    story_content = story.content.get("story", {}) if isinstance(story.content, dict) else {}
    preview["title"] = f"{story.title or story_content.get('title') or slug} — Towncrier"
    preview["description"] = (
        story_content.get("hook") or story_content.get("summary") or story.prompt or preview["description"]
    )
    image = story.cover_image or story_content.get("image") or ""
    if image.startswith("http"):
        preview["image_url"] = image
    elif image.startswith("/"):
        preview["image_url"] = f"{site_url}{image}"
    return preview


def build_sitemap_entries() -> list[dict]:
    lastmod = constants.SITEMAP_LASTMOD
    entries = [
        {"loc": f"{settings.SITE_URL}{route['path']}", "lastmod": lastmod, **_without_path(route)}
        for route in constants.SITEMAP_STATIC_ROUTES
    ]
    slugs = dict.fromkeys([*constants.SITEMAP_DEFAULT_STORY_SLUGS, *selectors.list_published_story_slugs()])
    entries += [
        {"loc": _story_url(slug), "lastmod": lastmod, "changefreq": "weekly", "priority": "0.9"} for slug in slugs
    ]
    return entries


def _story_url(slug: str) -> str:
    return f"{settings.SITE_URL}/story/{quote(slug, safe=URL_SAFE_CHARACTERS)}"


def _without_path(route: dict) -> dict:
    return {key: value for key, value in route.items() if key != "path"}


def _generate_json(*, instruction: str, user_prompt: str, temperature: float, accept: Callable[[dict], bool]) -> dict:
    started_at = time.monotonic()
    for model in GEMINI_MODELS:
        if _seconds_left(started_at) < GEMINI_MIN_REMAINING_SECONDS:
            break
        prompt = f"{instruction}\n\n{user_prompt}"
        parsed = _parse_json(_call_gemini(model=model, prompt=prompt, temperature=temperature, started_at=started_at))
        if parsed is not None and accept(parsed):
            return parsed

    if groq.is_configured():
        logger.info("Failing over to Groq")
        for model in GROQ_MODELS:
            try:
                text = groq.chat_completion_text(
                    model=model,
                    system_prompt=instruction,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    timeout=GROQ_TIMEOUT_SECONDS,
                )
            except IntegrationError as exc:
                logger.warning("Groq %s failed: %s", model, exc.message)
                continue
            parsed = _parse_json(text)
            if parsed is not None and accept(parsed):
                return parsed

    raise StoryGenerationFailedError


def _call_gemini(*, model: str, prompt: str, temperature: float, started_at: float) -> str | None:
    for attempt in range(2):
        timeout = max(GEMINI_MIN_TIMEOUT_SECONDS, min(GEMINI_PER_MODEL_TIMEOUT_SECONDS, _seconds_left(started_at)))
        try:
            return gemini.generate_text(
                model=model,
                prompt=prompt,
                temperature=temperature,
                max_output_tokens=GEMINI_MAX_OUTPUT_TOKENS,
                timeout=timeout,
            )
        except IntegrationError as exc:
            if attempt == 0 and exc.upstream_status in GEMINI_RETRYABLE_STATUSES:
                logger.warning("Gemini %s returned %s, retrying once", model, exc.upstream_status)
                time.sleep(GEMINI_RETRY_DELAY_SECONDS)
                continue
            logger.warning("Gemini %s failed: %s", model, exc.message)
            return None
    return None


def _seconds_left(started_at: float) -> float:
    return GEMINI_TOTAL_BUDGET_SECONDS - (time.monotonic() - started_at)


def _parse_json(text: str | None) -> dict | None:
    if not text:
        return None
    cleaned = re.sub(r"```\s*$", "", re.sub(r"^```json\s*", "", text, flags=re.IGNORECASE)).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None
