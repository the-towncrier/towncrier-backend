from django.contrib import admin

from .models import UserStory


@admin.register(UserStory)
class UserStoryAdmin(admin.ModelAdmin):
    list_display = ("title", "author_name", "slug", "is_published", "is_coming_soon", "is_archived", "updated_at")
    search_fields = ("title", "slug", "author_name")
    list_filter = ("is_published", "is_coming_soon", "is_archived")
