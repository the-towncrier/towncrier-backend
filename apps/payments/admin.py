from django.contrib import admin

from .models import Donation, StoryRequest


@admin.register(StoryRequest)
class StoryRequestAdmin(admin.ModelAdmin):
    list_display = ("topic", "email", "fee_amount", "status", "created_at")
    search_fields = ("topic", "email", "payment_ref")
    list_filter = ("status",)


@admin.register(Donation)
class DonationAdmin(admin.ModelAdmin):
    list_display = ("email", "amount", "frequency", "status", "created_at")
    search_fields = ("email", "payment_ref")
    list_filter = ("status", "frequency")
