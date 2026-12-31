import html
import json
import logging
import math
import re
import secrets
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import PurePosixPath
from urllib.parse import quote, unquote, urlparse

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone

from apps.accounts import selectors as accounts_selectors
from apps.accounts import services as accounts_services
from apps.accounts.exceptions import InsufficientTokensError
from apps.messaging import services as messaging
from apps.stories import constants, prompts, selectors
from apps.stories.exceptions import (
    StoryForbiddenError,
    StoryGenerationFailedError,
    StoryGenerationInProgressError,
    TopicRejectedError,
)
from apps.stories.models import StoryGeneration, StoryUnlock, UserStory, is_editorial
from apps.stories.serializers import GeneratedStorySerializer
from integrations import cloud_tasks, europeana, gemini, groq, neon_storage, openverse, unsplash, wikipedia
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

logger = logging.getLogger(__name__)

GEMINI_MODELS = ["gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
# Story jobs run in the background, so a slow model can be given time instead of being cut off.
GEMINI_PER_MODEL_TIMEOUT_SECONDS = 45
GEMINI_MIN_TIMEOUT_SECONDS = 2
GEMINI_TOTAL_BUDGET_SECONDS = 120
GEMINI_MIN_REMAINING_SECONDS = 5
GEMINI_MAX_OUTPUT_TOKENS = 8192
GEMINI_RETRYABLE_STATUSES = {429, 500, 503}
GEMINI_RETRY_DELAY_SECONDS = 1.2

GROQ_MODELS = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]
GROQ_TIMEOUT_SECONDS = 30

ANALYSIS_TEMPERATURE = 0.2
SYNTHESIS_TEMPERATURE = 0.65

URL_SAFE_CHARACTERS = "!~*'()"

STORY_JOB_TASK_PATH = "/api/tasks/run-story-generation/"
STORY_JOB_STALE_AFTER = timedelta(minutes=10)
STORY_JOB_FAILED_REASON = "Something went wrong while we were writing it."
STORY_JOB_REJECTED_REASON = "We couldn't make a story from that topic. Try a real event, person or place from history."
STORY_JOB_SUGGESTION_LIMIT = 3
EDITORIAL_AUTHOR_NAME = "Towncrier Editorial"
REFUNDED_TOKENS = 1

STEP_CHECKING_TOPIC = 1
STEP_RESEARCHING = 2
STEP_WRITING = 3
STEP_FINDING_PHOTOS = 4
STEP_LAYING_OUT = 5

IMAGE_QUERY_LIMIT = 5
PHOTO_RESULTS_PER_QUERY = 6
PORTRAIT_LIMIT = 3
MAX_STORY_PHOTOS = 10
MIN_PHOTO_WIDTH = 800
IMAGE_SEARCH_WORKERS = 8
CAPTION_LENGTH = 140
WORDS_READ_PER_MINUTE = 200
WORDS_SPOKEN_PER_MINUTE = 150
MIN_READ_MINUTES = 3
SLUG_SUFFIX_BYTES = 3
WIKIPEDIA_STOP_WORDS = {"story", "about", "history", "nigeria", "african", "the", "and", "for", "with"}


def save_user_story(
    *, slug: str, user_id: str, user_email: str | None, user_name: str | None, is_admin: bool, **fields
) -> UserStory:
    if is_editorial(fields.get("content")) and not is_admin:
        raise StoryForbiddenError("Only admins can save editorial stories.")
    story = selectors.get_story_by_slug(slug=slug)
    if story is None:
        story = UserStory.objects.create(slug=slug, author_id=user_id, **fields)
        if user_email and not is_editorial(story.content):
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
    if (newsletter or status == "coming-soon") and not is_admin:
        raise StoryForbiddenError("Only admins can send a newsletter or announce a story.")
    is_published = status == "published"
    story.is_published = is_published
    story.is_coming_soon = status == "coming-soon"
    if story.content is not None:
        content = dict(story.content) if isinstance(story.content, dict) else {}
        if isinstance(content.get("story"), dict):
            content["story"] = {**content["story"], "status": constants.STORY_STATUS_LABELS[status]}
        else:
            content.pop("story", None)
        story.content = content
    update_fields = ["is_published", "is_coming_soon", "content"]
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


def unlock_story(*, user, slug: str) -> int | None:
    """Spend one token to unlock a community story, once. Authors, editorial stories and admins are free."""
    story = selectors.get_published_story_by_slug(slug=slug)
    if story is None:
        raise Http404
    if accounts_selectors.is_admin(user=user):
        return None
    profile = accounts_selectors.find_user_profile(user_id=user.id)
    if str(story.author_id) != str(user.id) and not is_editorial(story.content):
        if profile is None:
            raise InsufficientTokensError
        with transaction.atomic():
            _, created = StoryUnlock.objects.get_or_create(user=profile, story=story)
            if created:
                accounts_services.spend_token(user_id=profile.id)
        profile.refresh_from_db(fields=["token_balance"])
    return profile.token_balance if profile else 0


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


def start_story_generation(
    *,
    user,
    topic: str,
    era: str = "",
    tone: str = StoryGeneration.Tone.DRAMATIC,
    region: str = StoryGeneration.Region.NIGERIA,
    editorial: bool = False,
    target_slug: str = "",
    story_request_id=None,
) -> StoryGeneration:
    """Take the token now and give it back if the job fails, so one token can never pay for two jobs."""
    is_admin = accounts_selectors.is_admin(user=user)
    if (editorial or target_slug or story_request_id) and not is_admin:
        raise StoryForbiddenError("Only admins can write editorial stories.")
    profile = accounts_selectors.find_user_profile(user_id=user.id)
    try:
        with transaction.atomic():
            if not is_admin:
                accounts_services.spend_token(user_id=user.id)
            generation = StoryGeneration.objects.create(
                author_id=user.id,
                author_email=user.email or "",
                author_name=user.name or (profile.name if profile else ""),
                author_avatar=(profile.avatar_url if profile else "") or "",
                topic=topic.strip(),
                era=era.strip(),
                tone=tone,
                region=region,
                editorial=editorial or bool(target_slug) or bool(story_request_id),
                target_slug=target_slug,
                story_request_id=story_request_id,
                charged=not is_admin,
            )
    except IntegrityError as exc:
        raise StoryGenerationInProgressError from exc
    generation_id = generation.id
    transaction.on_commit(lambda: _queue_story_generation(generation_id=generation_id))
    return generation


def run_story_generation(*, generation_id) -> None:
    """Safe to call twice: only a queued job is picked up."""
    with transaction.atomic():
        generation = selectors.find_queued_story_generation_for_update(generation_id=generation_id)
        if generation is None:
            return
        generation.status = StoryGeneration.Status.RUNNING
        generation.started_at = timezone.now()
        generation.step = STEP_CHECKING_TOPIC
        generation.save(update_fields=["status", "started_at", "step"])

    try:
        story = _write_story(generation=generation)
    except TopicRejectedError as rejection:
        _end_story_generation(
            generation=generation,
            status=StoryGeneration.Status.REJECTED,
            reason=rejection.message,
            suggestions=rejection.suggestions,
        )
    # Any failure must give the reader's token back, whatever raised it.
    except Exception:
        logger.exception("Story generation %s failed", generation.id)
        _end_story_generation(
            generation=generation, status=StoryGeneration.Status.FAILED, reason=STORY_JOB_FAILED_REASON
        )
    else:
        StoryGeneration.objects.filter(id=generation.id, status=StoryGeneration.Status.RUNNING).update(
            status=StoryGeneration.Status.SUCCEEDED, story=story, finished_at=timezone.now()
        )


def run_queued_story_generations() -> int:
    generation_ids = selectors.list_queued_story_generation_ids()
    for generation_id in generation_ids:
        run_story_generation(generation_id=generation_id)
    return len(generation_ids)


def fail_stale_story_generations() -> int:
    """A job whose worker died never finishes on its own; end it so the reader gets their token back."""
    cutoff = timezone.now() - STORY_JOB_STALE_AFTER
    generation_ids = selectors.list_stale_story_generation_ids(started_before=cutoff, queued_before=cutoff)
    for generation in StoryGeneration.objects.filter(id__in=generation_ids):
        _end_story_generation(
            generation=generation, status=StoryGeneration.Status.FAILED, reason=STORY_JOB_FAILED_REASON
        )
    return len(generation_ids)


def _queue_story_generation(*, generation_id) -> None:
    if not cloud_tasks.is_configured():
        logger.info("Cloud Tasks is not configured; story job %s waits for run_story_generations", generation_id)
        return
    try:
        cloud_tasks.enqueue_http_task(
            path=STORY_JOB_TASK_PATH,
            payload={"generation_id": str(generation_id)},
            name=f"story-generation-{generation_id}",
        )
    except IntegrationError:
        logger.exception("Could not queue story job %s; run_story_generations will pick it up", generation_id)


def _end_story_generation(*, generation: StoryGeneration, status: str, reason: str, suggestions=()) -> None:
    with transaction.atomic():
        ended = StoryGeneration.objects.filter(id=generation.id, status__in=StoryGeneration.ACTIVE_STATUSES).update(
            status=status, failure_reason=reason, suggestions=list(suggestions), finished_at=timezone.now()
        )
        if not ended:
            return
        if generation.charged:
            accounts_services.credit_tokens(user_id=generation.author_id, tokens=REFUNDED_TOKENS)
    if generation.author_email and not generation.editorial:
        messaging.send_story_failed_email(
            email=generation.author_email,
            name=generation.author_name,
            story_prompt=generation.topic,
            reason=reason,
            suggestions=list(suggestions),
            refunded=generation.charged,
        )


def _set_step(*, generation: StoryGeneration, step: int) -> None:
    StoryGeneration.objects.filter(id=generation.id).update(step=step)
    generation.step = step


def _write_story(*, generation: StoryGeneration) -> UserStory:
    analysis = analyze_topic(topic=generation.topic)
    if not analysis["isValid"]:
        suggestions = [str(item) for item in analysis.get("suggestions") or [] if str(item).strip()]
        raise TopicRejectedError(
            _text(analysis.get("reason")) or STORY_JOB_REJECTED_REASON,
            suggestions=suggestions[:STORY_JOB_SUGGESTION_LIMIT],
        )
    title = _text(analysis.get("canonicalTitle")) or generation.topic

    _set_step(generation=generation, step=STEP_RESEARCHING)
    # The model's title can be too polished to match a page; what the reader typed often does.
    wiki = _find_wikipedia_page(title=title)
    if wiki is None and generation.topic.lower() != title.lower():
        wiki = _find_wikipedia_page(title=generation.topic)
    notes = _text(wiki.get("extract")) if wiki else _text(analysis.get("subjectContext"))

    _set_step(generation=generation, step=STEP_WRITING)
    written = synthesize_story(topic=title, context_extract=notes)

    _set_step(generation=generation, step=STEP_FINDING_PHOTOS)
    photos, portraits, modern_photos = _collect_photos(title=title, analysis=analysis, written=written, wiki=wiki)

    _set_step(generation=generation, step=STEP_LAYING_OUT)
    slug = generation.target_slug or _new_story_slug(title=_text(written.get("title")) or title)
    content = _build_story_content(
        generation=generation,
        slug=slug,
        analysis=analysis,
        written=written,
        wiki=wiki,
        photos=photos,
        portraits=portraits,
        modern_photos=modern_photos,
    )
    story_meta = content["story"]
    # A regenerated story keeps whether it is live; a new one starts as a draft.
    visibility = {} if generation.target_slug else {"is_published": False, "is_archived": False}
    return save_user_story(
        slug=slug,
        user_id=str(generation.author_id),
        user_email=None if generation.editorial else generation.author_email,
        user_name=generation.author_name,
        is_admin=generation.editorial,
        title=story_meta["title"],
        prompt=generation.topic,
        author_name=story_meta["authorName"],
        author_avatar=generation.author_avatar or None,
        cover_image=story_meta["image"] or None,
        content=content,
        **visibility,
    )


def _new_story_slug(*, title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "story"
    while True:
        slug = f"{base}-{secrets.token_hex(SLUG_SUFFIX_BYTES)}"
        if not selectors.story_slug_exists(slug=slug):
            return slug


def _find_wikipedia_page(*, title: str) -> dict | None:
    try:
        page = wikipedia.page_summary(title=title)
        if not _is_relevant_page(title=title, page=page):
            matches = wikipedia.search_pages(query=title, limit=1)
            page = wikipedia.page_summary(title=matches[0]) if matches else None
    except IntegrationError as exc:
        logger.warning("Wikipedia lookup for %r failed: %s", title, exc.message)
        return None
    return page if _is_relevant_page(title=title, page=page) else None


def _is_relevant_page(*, title: str, page: dict | None) -> bool:
    if not page or page.get("type") == "disambiguation" or not page.get("title"):
        return False
    wanted, found = title.lower().strip(), page["title"].lower().strip()
    if wanted == found or wanted in found or found in wanted:
        return True
    wanted_words, found_words = _significant_words(wanted), _significant_words(found)
    matches = found_words & wanted_words
    return len(matches) >= 2 or (len(matches) == 1 and len(wanted_words) == 1)


def _significant_words(text: str) -> set[str]:
    words = re.sub(r"[^a-z0-9\s]", "", text).split()
    return {word for word in words if len(word) > 3 and word not in WIKIPEDIA_STOP_WORDS}


def _collect_photos(*, title: str, analysis: dict, written: dict, wiki: dict | None):
    """Real, credited photos only: nothing is drawn or invented when a search finds nothing."""
    keywords = [title, *(analysis.get("imageSearchKeywords") or []), *(written.get("imageSearchKeywords") or [])]
    queries = list(dict.fromkeys(q.strip() for q in keywords if isinstance(q, str) and q.strip()))[:IMAGE_QUERY_LIMIT]
    names = [_text(person.get("name")) for person in written.get("people") or []][:PORTRAIT_LIMIT]
    place = _text(written.get("place")) or title

    with ThreadPoolExecutor(max_workers=IMAGE_SEARCH_WORKERS) as pool:
        commons = [pool.submit(_safely, _commons_photos, query) for query in queries]
        openverse_results = [pool.submit(_safely, _openverse_photos, query) for query in queries]
        europeana_results = [pool.submit(_safely, _europeana_photos, query) for query in queries]
        portraits = {name: pool.submit(_safely, _portrait, name) for name in names if name}
        modern = pool.submit(_safely, _unsplash_photos, place) if written.get("hasContrast") else None

    per_query = [
        commons_found.result() + openverse_found.result() + europeana_found.result()
        for commons_found, openverse_found, europeana_found in zip(
            commons, openverse_results, europeana_results, strict=True
        )
    ]
    lead = _commons_photo_from_page(page=wiki)
    photos = _unique_photos([*([lead] if lead else []), *_interleave(per_query)])[:MAX_STORY_PHOTOS]
    found_portraits = {name: future.result()[0] for name, future in portraits.items() if future.result()}
    return photos, found_portraits, modern.result() if modern else []


def _safely(search: Callable[[str], list[dict]], query: str) -> list[dict]:
    try:
        return search(query)
    except (IntegrationError, IntegrationNotConfiguredError) as exc:
        logger.warning("Photo search %s for %r failed: %s", search.__name__, query, exc.message)
        return []


def _commons_photos(query: str) -> list[dict]:
    photos = []
    for file in wikipedia.search_commons_images(query=query, limit=PHOTO_RESULTS_PER_QUERY):
        info = (file.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        license_name = _plain(meta.get("LicenseShortName", {}).get("value"))
        if info.get("mime") not in constants.PHOTO_MIME_TYPES or (info.get("width") or 0) < MIN_PHOTO_WIDTH:
            continue
        if not license_name or not (info.get("thumburl") or info.get("url")):
            continue
        photos.append(
            _photo(
                src=info.get("thumburl") or info.get("url"),
                caption=_plain(meta.get("ImageDescription", {}).get("value")) or _file_title(file.get("title")),
                creator=_plain(meta.get("Artist", {}).get("value")),
                license_name=license_name,
                license_url=_plain(meta.get("LicenseUrl", {}).get("value")),
                source="Wikimedia Commons",
                source_url=info.get("descriptionurl"),
            )
        )
    return photos


def _openverse_photos(query: str) -> list[dict]:
    photos = []
    for result in openverse.search_images(query=query, page_size=PHOTO_RESULTS_PER_QUERY):
        if (result.get("filetype") or "jpg").lower() not in constants.PHOTO_FILE_TYPES:
            continue
        if result.get("width") and result["width"] < MIN_PHOTO_WIDTH:
            continue
        if not result.get("url") or not result.get("license"):
            continue
        photos.append(
            _photo(
                src=result["url"],
                caption=_text(result.get("title")),
                creator=_text(result.get("creator")),
                license_name=_openverse_license(result),
                license_url=_text(result.get("license_url")),
                source=_text(result.get("source")).replace("_", " ").title() or "Openverse",
                source_url=result.get("foreign_landing_url"),
            )
        )
    return photos


def _openverse_license(result: dict) -> str:
    code = result["license"].lower()
    if code in constants.OPENVERSE_LICENSE_NAMES:
        return constants.OPENVERSE_LICENSE_NAMES[code]
    return f"CC {code.upper()} {result.get('license_version') or ''}".strip()


def _europeana_photos(query: str) -> list[dict]:
    photos = []
    for item in europeana.search_images(query=query, rows=PHOTO_RESULTS_PER_QUERY):
        src, rights = _first(item.get("edmIsShownBy")), _first(item.get("rights"))
        provider = _first(item.get("dataProvider"))
        # Museum links often have no extension (image servers); skip only files known not to be web images.
        extension = PurePosixPath(urlparse(src).path).suffix.lower().lstrip(".")
        if not src or not rights or extension not in ("", *constants.PHOTO_FILE_TYPES):
            continue
        creator = _first(item.get("dcCreator"))
        photos.append(
            _photo(
                src=src,
                caption=_first(item.get("title")),
                creator="" if creator.startswith("http") else creator,
                license_name=_europeana_license(rights),
                license_url=rights,
                source=f"Europeana ({provider})" if provider else "Europeana",
                source_url=_text(item.get("guid")).split("?")[0],
            )
        )
    return photos


def _europeana_license(rights_url: str) -> str:
    if rights_url in constants.EUROPEANA_LICENSE_NAMES:
        return constants.EUROPEANA_LICENSE_NAMES[rights_url]
    match = re.search(r"creativecommons\.org/licenses/([a-z-]+)/([\d.]+)", rights_url)
    return f"CC {match[1].upper()} {match[2]}" if match else "See source"


def _first(values) -> str:
    return _text(values[0]) if isinstance(values, list) and values else ""


def _unsplash_photos(query: str) -> list[dict]:
    return [
        _photo(
            src=(result.get("urls") or {}).get("regular"),
            caption=_text(result.get("description") or result.get("alt_description")),
            creator=_text((result.get("user") or {}).get("name")),
            license_name=constants.UNSPLASH_LICENSE,
            license_url=constants.UNSPLASH_LICENSE_URL,
            source="Unsplash",
            source_url=(result.get("links") or {}).get("html"),
        )
        for result in unsplash.search_photos(query=f"{query} today", per_page=2)
        if (result.get("urls") or {}).get("regular")
    ]


def _portrait(name: str) -> list[dict]:
    page = wikipedia.page_summary(title=name)
    if not _is_relevant_page(title=name, page=page):
        return []
    photo = _commons_photo_from_page(page=page)
    return [photo] if photo else []


def _commons_photo_from_page(*, page: dict | None) -> dict | None:
    """The lead image of a Wikipedia page, only when it is a free Commons file and not a local fair-use one."""
    if not page:
        return None
    src = (page.get("originalimage") or page.get("thumbnail") or {}).get("source") or ""
    if constants.WIKIMEDIA_COMMONS_PATH not in src:
        return None
    return _photo(
        src=src,
        caption=_text(page.get("description")) or _text(page.get("title")),
        creator="",
        license_name="See source",
        license_url="",
        source="Wikimedia Commons",
        source_url=f"{constants.COMMONS_FILE_URL}{quote(_file_name(src))}",
    )


def _photo(*, src, caption, creator, license_name, license_url, source, source_url) -> dict:
    return {
        "src": src or "",
        "caption": _clamp(caption, CAPTION_LENGTH),
        "credit": {
            "creator": creator or "Unknown",
            "license": license_name,
            "licenseUrl": license_url or "",
            "source": source,
            "sourceUrl": source_url or "",
        },
    }


def _interleave(lists: list[list[dict]]) -> list[dict]:
    merged = []
    for index in range(max((len(items) for items in lists), default=0)):
        merged += [items[index] for items in lists if index < len(items)]
    return merged


def _unique_photos(photos: list[dict]) -> list[dict]:
    seen, unique = set(), []
    for photo in photos:
        key = _file_name(photo["src"]).lower()
        if key and key not in seen:
            seen.add(key)
            unique.append(photo)
    return unique


def _file_name(url: str) -> str:
    """The same Commons file, as the original or as a sized thumbnail, gets the same name."""
    parts = [part for part in unquote(urlparse(url).path).split("/") if part]
    if "thumb" in parts and len(parts) >= 2:
        return parts[-2]
    return parts[-1] if parts else ""


def _file_title(title: str | None) -> str:
    name = re.sub(r"^File:", "", title or "")
    return re.sub(r"_+", " ", re.sub(r"\.[a-z0-9]+$", "", name, flags=re.IGNORECASE)).strip()


def _plain(value) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", _text(value)))).strip()


def _text(value) -> str:
    return str(value).strip() if value is not None else ""


def _clamp(text: str, length: int) -> str:
    text = _text(text)
    return text if len(text) <= length else text[: length - 1].rsplit(" ", 1)[0] + "…"


def _build_story_content(*, generation, slug, analysis, written, wiki, photos, portraits, modern_photos) -> dict:
    archetype = analysis.get("archetype")
    archetype = archetype if archetype in constants.STORY_ARCHETYPES else constants.DEFAULT_ARCHETYPE
    title = _text(written.get("title"))
    hero = photos[0] if photos else None
    photo_sources = [photo["src"] for photo in photos]

    def photo_at(index: int) -> str:
        return photo_sources[index % len(photo_sources)] if photo_sources else ""

    chapters = [
        {"title": _text(chapter["title"]), "body": _text(chapter["body"]), "image": photo_at(index + 1)}
        for index, chapter in enumerate(written["chapters"])
    ]
    people = [_person(person=person, portraits=portraits) for person in written.get("people") or []]
    has_journey = _has_journey(title=f"{generation.topic} {title}", written=written)
    compare = _compare_section(title=title, written=written, photos=photos, modern_photos=modern_photos)
    transcript = [_text(line) for line in written.get("mediaTranscript") or written["body"]]
    spoken_seconds = math.ceil(sum(len(line.split()) for line in transcript) / WORDS_SPOKEN_PER_MINUTE * 60)
    words = sum(len(_text(part).split()) for part in [written["summary"], *written["body"]])
    read_minutes = max(MIN_READ_MINUTES, math.ceil(words / WORDS_READ_PER_MINUTE))
    credited = _unique_photos([*photos, *portraits.values(), *modern_photos])
    accent = constants.ARCHETYPE_ACCENTS.get(archetype, constants.DEFAULT_ACCENT)
    soundscape = constants.SOLEMN_SOUNDSCAPE if generation.tone == StoryGeneration.Tone.SOLEMN else None
    soundscape = soundscape or constants.ARCHETYPE_SOUNDSCAPES[archetype]

    ai_story = {
        "id": slug,
        "prompt": generation.topic,
        "title": title,
        "short": _text(written.get("short")) or " ".join(title.split()[:2]),
        "kicker": _text(written.get("kicker")),
        "place": _text(written.get("place")),
        "coords": "",
        "period": _text(written.get("period")) or generation.era,
        "year": _text(written.get("year")),
        "hook": _text(written["hook"]),
        "summary": _text(written["summary"]),
        "image": hero["src"] if hero else "",
        "imageAlt": hero["caption"] if hero else title,
        "gallery": photo_sources,
        "accent": accent,
        "readMinutes": read_minutes,
        "chapters": chapters,
        "photos": photos,
        "body": [_text(paragraph) for paragraph in written["body"]],
        "media": {
            "title": f"{title}, read aloud",
            "length": f"{spoken_seconds // 60}:{spoken_seconds % 60:02d}",
            "seconds": spoken_seconds,
            "note": "Read aloud by your device",
            "transcript": transcript,
        },
        "sources": _sources(wiki=wiki, credited=credited),
        "credits": [{**photo["credit"], "src": photo["src"], "caption": photo["caption"]} for photo in credited],
        "soundscape": soundscape,
    }
    for key in ("timeline", "stats", "facts", "claims", "takeaways", "terms", "legacy", "quiz"):
        if written.get(key):
            ai_story[key] = written[key]
    if written.get("quote"):
        ai_story["quote"] = {"note": "", **written["quote"]}
    if people:
        ai_story["people"] = people
    if compare:
        ai_story["compare"] = compare
    if has_journey:
        ai_story["places"] = written["journeyStops"]
        ai_story["routeNote"] = "The route, drawn from the historical record."

    plan = {
        "archetype": archetype,
        "accent": accent,
        "sequence": _section_sequence(
            written=written, people=people, photos=photos, compare=compare, has_journey=has_journey
        ),
        "templateChoice": {},
    }
    story_meta = {
        "slug": slug,
        "title": title,
        "hook": ai_story["hook"],
        "summary": ai_story["summary"],
        "period": ai_story["period"],
        "categories": constants.ARCHETYPE_CATEGORIES.get(archetype, constants.DEFAULT_CATEGORIES),
        "region": generation.region,
        "image": ai_story["image"],
        "imageAlt": ai_story["imageAlt"],
        "status": constants.STORY_STATUS_LABELS["draft"],
        "readMinutes": read_minutes,
        "formats": [*(["Photos"] if photos else []), "Soundscape", "Interactive story"],
        "theme": constants.STORY_THEME,
        "chapters": [chapter["title"] for chapter in chapters],
        "reads": 0,
        "isNew": True,
        "authorName": EDITORIAL_AUTHOR_NAME if generation.editorial else generation.author_name or "Storyteller",
        "authorAvatar": generation.author_avatar,
        "authorId": str(generation.author_id),
        "isUserStory": not generation.editorial,
        "draft": True,
        "soundscape": soundscape,
        "aiStoryData": ai_story,
        "templatePlan": plan,
    }
    if year := _year_number(ai_story["year"] or ai_story["period"]):
        story_meta["year"] = year
    if generation.editorial:
        story_meta["isEditorial"] = True
    if generation.story_request_id:
        request = generation.story_request
        story_meta |= {
            "requestId": str(request.id),
            "requesterEmail": request.email or "",
            "requesterName": (request.email or "").split("@")[0],
        }
    return {"story": story_meta, "script": None}


def _person(*, person: dict, portraits: dict) -> dict:
    name = _text(person["name"])
    entry = {"name": name, "role": _text(person["role"]), "line": _text(person["line"])}
    if name in portraits:
        entry["image"] = portraits[name]["src"]
    return entry


def _has_journey(*, title: str, written: dict) -> bool:
    stops = written.get("journeyStops") or []
    names = {_text(stop.get("name")).lower() for stop in stops[:2]}
    return bool(
        written.get("hasJourney")
        and re.search(constants.EXPEDITION_PATTERN, title, flags=re.IGNORECASE)
        and len(stops) >= 2
        and len(names) == 2
        and "" not in names
    )


def _compare_section(*, title: str, written: dict, photos: list[dict], modern_photos: list[dict]) -> dict | None:
    if not written.get("hasContrast") or not photos or not modern_photos:
        return None
    timeline = written.get("timeline") or []
    legacy = written.get("legacy") or []
    return {
        "subject": title,
        "then": {
            "image": photos[0]["src"],
            "year": _text(written.get("year")) or _text(written.get("period")),
            "caption": _text(timeline[0]["body"]) if timeline else photos[0]["caption"],
        },
        "now": {
            "image": modern_photos[0]["src"],
            "year": "Today",
            "caption": _text(legacy[-1]["body"]) if legacy else modern_photos[0]["caption"],
        },
    }


def _section_sequence(*, written, people, photos, compare, has_journey) -> list[str]:
    """A section is shown only when the story has real material for it."""
    sequence = ["hero"]
    if len(written.get("takeaways") or []) >= 2:
        sequence.append("intro")
    sequence += ["media", "chapter", "prose"]
    if has_journey:
        sequence.append("map")
    if len(photos) >= 2:
        sequence.append("gallery")
    if len(people) >= 2:
        sequence.append("people")
    if compare:
        sequence.append("compare")
    if written.get("quote"):
        sequence.append("quote")
    if len(written.get("timeline") or []) >= 3:
        sequence.append("timeline")
    if len(written.get("stats") or []) >= 2:
        sequence.append("stats")
    elif len(written.get("facts") or []) >= 2:
        sequence.append("facts")
    if len(written.get("terms") or []) >= 2:
        sequence.append("glossary")
    if len(written.get("legacy") or []) >= 2:
        sequence.append("legacy")
    if written.get("quiz"):
        sequence.append("game")
    sequence.append("ending")
    return sequence


def _sources(*, wiki: dict | None, credited: list[dict]) -> list[str]:
    sources = []
    page_url = ((wiki or {}).get("content_urls") or {}).get("desktop", {}).get("page")
    if page_url:
        sources.append(f"Wikipedia: {wiki['title']} ({page_url})")
    credits = (f"Photo: {p['credit']['creator']}, {p['credit']['license']}, {p['credit']['source']}" for p in credited)
    return sources + list(dict.fromkeys(credits))


def _year_number(text: str) -> int | None:
    match = re.search(r"\b(\d{3,4})\b", text or "")
    return int(match.group(1)) if match else None


def create_media_upload(*, content_type: str, size: int) -> dict:
    folder, extension, _ = constants.MEDIA_UPLOAD_TYPES[content_type]
    key = f"uploads/{folder}/{uuid.uuid4().hex}.{extension}"
    upload_url = neon_storage.presign_upload(
        key=key, content_type=content_type, size=size, cache_control=constants.MEDIA_UPLOAD_CACHE_CONTROL
    )
    headers = {"Content-Type": content_type, "Cache-Control": constants.MEDIA_UPLOAD_CACHE_CONTROL}
    return {"upload_url": upload_url, "headers": headers, "path": f"/{key}"}
