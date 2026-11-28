from django.urls import path

from apps.stories.views import (
    SitemapView,
    SocialPreviewView,
    StoryImageSearchView,
    StorySynthesisView,
    TopicAnalysisView,
)

app_name = "stories"

urlpatterns = [
    path("stories/topic-analysis/", TopicAnalysisView.as_view(), name="topic-analysis"),
    path("stories/synthesis/", StorySynthesisView.as_view(), name="synthesis"),
    path("stories/images/", StoryImageSearchView.as_view(), name="image-search"),
    path("stories/social-preview/", SocialPreviewView.as_view(), name="social-preview"),
    path("sitemap/", SitemapView.as_view(), name="sitemap"),
]
