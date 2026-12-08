from django.urls import path

from apps.stories.views import (
    SitemapView,
    SocialPreviewView,
    StoryImageSearchView,
    StorySynthesisView,
    StoryUnlockListView,
    StoryUnlockView,
    TopicAnalysisView,
    UserStoryDetailView,
    UserStoryListView,
)

app_name = "stories"

urlpatterns = [
    path("user-stories/", UserStoryListView.as_view(), name="user-story-list"),
    path("user-stories/<str:slug>/", UserStoryDetailView.as_view(), name="user-story-detail"),
    path("stories/topic-analysis/", TopicAnalysisView.as_view(), name="topic-analysis"),
    path("stories/synthesis/", StorySynthesisView.as_view(), name="synthesis"),
    path("stories/images/", StoryImageSearchView.as_view(), name="image-search"),
    path("stories/unlocks/", StoryUnlockListView.as_view(), name="story-unlock-list"),
    path("stories/<str:slug>/unlock/", StoryUnlockView.as_view(), name="story-unlock"),
    path("stories/social-preview/", SocialPreviewView.as_view(), name="social-preview"),
    path("sitemap/", SitemapView.as_view(), name="sitemap"),
]
