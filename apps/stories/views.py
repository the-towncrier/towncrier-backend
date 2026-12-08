from django.shortcuts import render
from django.views import View
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts import selectors as accounts_selectors
from apps.stories import selectors, services
from apps.stories.serializers import (
    SocialPreviewInputSerializer,
    StoryImageSearchInputSerializer,
    StoryImageSearchOutputSerializer,
    StorySynthesisInputSerializer,
    StorySynthesisOutputSerializer,
    StoryUnlockListOutputSerializer,
    StoryUnlockOutputSerializer,
    TopicAnalysisInputSerializer,
    TopicAnalysisOutputSerializer,
    UserStoryInputSerializer,
    UserStoryListInputSerializer,
    UserStoryOutputSerializer,
    UserStoryStatusInputSerializer,
)


class UserStoryListView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(parameters=[UserStoryListInputSerializer], responses=UserStoryOutputSerializer(many=True))
    def get(self, request):
        serializer = UserStoryListInputSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        stories = selectors.list_user_stories(**_viewer(request), **serializer.validated_data)
        return Response(UserStoryOutputSerializer(stories, many=True).data)


class UserStoryDetailView(APIView):
    def get_permissions(self):
        return [AllowAny()] if self.request.method == "GET" else [IsAuthenticated()]

    @extend_schema(responses=UserStoryOutputSerializer)
    def get(self, request, slug):
        story = selectors.get_visible_user_story(slug=slug, **_viewer(request))
        return Response(UserStoryOutputSerializer(story).data)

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


class TopicAnalysisView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "topic_analysis"

    @extend_schema(request=TopicAnalysisInputSerializer, responses=TopicAnalysisOutputSerializer)
    def post(self, request):
        serializer = TopicAnalysisInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        analysis = services.analyze_topic(**serializer.validated_data)
        return Response(TopicAnalysisOutputSerializer({"success": True, "analysis": analysis}).data)


class StorySynthesisView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "story_synthesis"

    @extend_schema(request=StorySynthesisInputSerializer, responses=StorySynthesisOutputSerializer)
    def post(self, request):
        serializer = StorySynthesisInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        story, token_balance = services.synthesize_story_for_reader(user=request.user, **serializer.validated_data)
        return Response(
            StorySynthesisOutputSerializer({"success": True, "story": story, "token_balance": token_balance}).data
        )


class StoryImageSearchView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "image_search"

    @extend_schema(parameters=[StoryImageSearchInputSerializer], responses=StoryImageSearchOutputSerializer)
    def get(self, request):
        serializer = StoryImageSearchInputSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        results = services.search_story_images(**serializer.validated_data)
        return Response(StoryImageSearchOutputSerializer({"results": results}).data)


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
