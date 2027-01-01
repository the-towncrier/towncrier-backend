from django.urls import path

from apps.stories.views import (
    MediaUploadView,
    RunStoryGenerationTaskView,
    SitemapView,
    SocialPreviewView,
    StoryGenerationDetailView,
    StoryGenerationListView,
    StoryUnlockListView,
    StoryUnlockView,
    SweepStoryGenerationsTaskView,
    UserStoryDetailView,
    UserStoryListView,
)

app_name = "stories"

urlpatterns = [
    path("user-stories/", UserStoryListView.as_view(), name="user-story-list"),
    path("user-stories/<str:slug>/", UserStoryDetailView.as_view(), name="user-story-detail"),
    path("stories/generations/", StoryGenerationListView.as_view(), name="story-generation-list"),
    path(
        "stories/generations/<uuid:generation_id>/",
        StoryGenerationDetailView.as_view(),
        name="story-generation-detail",
    ),
    path("stories/unlocks/", StoryUnlockListView.as_view(), name="story-unlock-list"),
    path("stories/<str:slug>/unlock/", StoryUnlockView.as_view(), name="story-unlock"),
    path("stories/social-preview/", SocialPreviewView.as_view(), name="social-preview"),
    path("tasks/run-story-generation/", RunStoryGenerationTaskView.as_view(), name="run-story-generation"),
    path("tasks/sweep-story-generations/", SweepStoryGenerationsTaskView.as_view(), name="sweep-story-generations"),
    path("stories/media-uploads/", MediaUploadView.as_view(), name="media-upload"),
    path("sitemap/", SitemapView.as_view(), name="sitemap"),
]
