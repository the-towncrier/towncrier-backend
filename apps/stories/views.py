from django.shortcuts import render
from django.views import View
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts import selectors as accounts_selectors
from apps.core.authentication import CloudTasksAuthentication
from apps.core.permissions import IsCloudTask
from apps.stories import selectors, services
from apps.stories.serializers import (
    MediaUploadInputSerializer,
    MediaUploadOutputSerializer,
    SocialPreviewInputSerializer,
    StoryGenerationInputSerializer,
    StoryGenerationOutputSerializer,
    StoryGenerationTaskInputSerializer,
    StoryUnlockListOutputSerializer,
    StoryUnlockOutputSerializer,
    UserStoryInputSerializer,
    UserStoryListInputSerializer,
    UserStoryOutputSerializer,
    UserStoryStatusInputSerializer,
)

RECENT_STORY_GENERATIONS = 5


class UserStoryListView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(parameters=[UserStoryListInputSerializer], responses=UserStoryOutputSerializer(many=True))
    def get(self, request):
        serializer = UserStoryListInputSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        stories = selectors.list_user_stories(**_viewer(request), **serializer.validated_data)
        return Response(UserStoryOutputSerializer(stories, many=True, context={"viewer": _viewer(request)}).data)


class UserStoryDetailView(APIView):
    def get_permissions(self):
        return [AllowAny()] if self.request.method == "GET" else [IsAuthenticated()]

    @extend_schema(responses=UserStoryOutputSerializer)
    def get(self, request, slug):
        viewer = _viewer(request)
        story = selectors.get_visible_user_story(slug=slug, **viewer)
        context = {"viewer": viewer, "unlocked_slugs": selectors.list_unlocked_slugs(user_id=viewer["viewer_id"])}
        return Response(UserStoryOutputSerializer(story, context=context).data)

    @extend_schema(request=UserStoryInputSerializer, responses=UserStoryOutputSerializer)
    def put(self, request, slug):
        serializer = UserStoryInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        story = services.save_user_story(
            slug=slug,
            user_id=request.user.id,
            user_email=request.user.email,
            user_name=request.user.name,
            is_admin=accounts_selectors.is_admin(user=request.user),
            **serializer.validated_data,
        )
        return Response(UserStoryOutputSerializer(story).data)

    @extend_schema(request=UserStoryStatusInputSerializer, responses=UserStoryOutputSerializer)
    def patch(self, request, slug):
        serializer = UserStoryStatusInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        story = services.set_user_story_status(
            slug=slug,
            user_id=request.user.id,
            is_admin=accounts_selectors.is_admin(user=request.user),
            **serializer.validated_data,
        )
        return Response(UserStoryOutputSerializer(story).data)

    @extend_schema(responses={204: None})
    def delete(self, request, slug):
        services.delete_user_story(
            slug=slug, user_id=request.user.id, is_admin=accounts_selectors.is_admin(user=request.user)
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


def _viewer(request) -> dict:
    user = request.user
    return {"viewer_id": user.id if user else None, "is_admin": accounts_selectors.is_admin(user=user)}


class StoryGenerationListView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "story_generation"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    @extend_schema(responses=StoryGenerationOutputSerializer(many=True))
    def get(self, request):
        generations = selectors.list_story_generations(author_id=request.user.id, limit=RECENT_STORY_GENERATIONS)
        return Response(StoryGenerationOutputSerializer(generations, many=True).data)

    @extend_schema(request=StoryGenerationInputSerializer, responses={202: StoryGenerationOutputSerializer})
    def post(self, request):
        serializer = StoryGenerationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        generation = services.start_story_generation(user=request.user, **serializer.validated_data)
        return Response(StoryGenerationOutputSerializer(generation).data, status=status.HTTP_202_ACCEPTED)


class StoryGenerationDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=StoryGenerationOutputSerializer)
    def get(self, request, generation_id):
        generation = selectors.get_story_generation(
            generation_id=generation_id,
            viewer_id=request.user.id,
            is_admin=accounts_selectors.is_admin(user=request.user),
        )
        return Response(StoryGenerationOutputSerializer(generation).data)


class RunStoryGenerationTaskView(APIView):
    authentication_classes = (CloudTasksAuthentication,)
    permission_classes = (IsCloudTask,)

    @extend_schema(exclude=True)
    def post(self, request):
        serializer = StoryGenerationTaskInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.run_story_generation(**serializer.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SweepStoryGenerationsTaskView(APIView):
    authentication_classes = (CloudTasksAuthentication,)
    permission_classes = (IsCloudTask,)

    @extend_schema(exclude=True)
    def post(self, request):
        services.fail_stale_story_generations()
        services.run_queued_story_generations()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MediaUploadView(APIView):
    @extend_schema(request=MediaUploadInputSerializer, responses={201: MediaUploadOutputSerializer})
    def post(self, request):
        serializer = MediaUploadInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        upload = services.create_media_upload(**serializer.validated_data)
        return Response(MediaUploadOutputSerializer(upload).data, status=status.HTTP_201_CREATED)


class SocialPreviewView(View):
    def get(self, request):
        serializer = SocialPreviewInputSerializer(data=request.GET)
        serializer.is_valid(raise_exception=True)
        preview = services.build_social_preview(**serializer.validated_data)
        response = render(request, "stories/social_preview.html", {"preview": preview})
        response["Cache-Control"] = "public, s-maxage=600, stale-while-revalidate=3600"
        return response


class SitemapView(View):
    def get(self, request):
        entries = services.build_sitemap_entries()
        response = render(
            request, "stories/sitemap.xml", {"entries": entries}, content_type="application/xml; charset=utf-8"
        )
        response["Cache-Control"] = "public, s-maxage=3600, stale-while-revalidate=86400"
        return response


class StoryUnlockView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses=StoryUnlockOutputSerializer)
    def post(self, request, slug):
        token_balance = services.unlock_story(user=request.user, slug=slug)
        return Response(StoryUnlockOutputSerializer({"unlocked": True, "token_balance": token_balance}).data)


class StoryUnlockListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=StoryUnlockListOutputSerializer)
    def get(self, request):
        slugs = selectors.list_unlocked_slugs(user_id=request.user.id)
        return Response(StoryUnlockListOutputSerializer({"slugs": slugs}).data)
