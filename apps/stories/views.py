from django.shortcuts import render
from django.views import View
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.stories import services
from apps.stories.serializers import (
    SocialPreviewInputSerializer,
    StoryImageSearchInputSerializer,
    StoryImageSearchOutputSerializer,
    StorySynthesisInputSerializer,
    StorySynthesisOutputSerializer,
    TopicAnalysisInputSerializer,
    TopicAnalysisOutputSerializer,
)


class TopicAnalysisView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(request=TopicAnalysisInputSerializer, responses=TopicAnalysisOutputSerializer)
    def post(self, request):
        serializer = TopicAnalysisInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        analysis = services.analyze_topic(**serializer.validated_data)
        return Response(TopicAnalysisOutputSerializer({"success": True, "analysis": analysis}).data)


class StorySynthesisView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(request=StorySynthesisInputSerializer, responses=StorySynthesisOutputSerializer)
    def post(self, request):
        serializer = StorySynthesisInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        story = services.synthesize_story(**serializer.validated_data)
        return Response(StorySynthesisOutputSerializer({"success": True, "story": story}).data)


class StoryImageSearchView(APIView):
    permission_classes = (AllowAny,)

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
