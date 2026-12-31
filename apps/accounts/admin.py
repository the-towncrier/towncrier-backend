from django.contrib import admin

from .models import Admin, AdminInvite, Referral, UserProfile


@admin.register(Admin)
class AdminAdmin(admin.ModelAdmin):
    list_display = ("email", "name", "role", "created_at")
    search_fields = ("email", "name")


@admin.register(AdminInvite)
class AdminInviteAdmin(admin.ModelAdmin):
    list_display = ("admin", "expires_at", "accepted_at")
    exclude = ("token_hash",)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("email", "name", "token_balance", "status", "last_active_at")
    search_fields = ("email", "name", "referral_code")
    list_filter = ("status",)


@admin.register(Referral)
class ReferralAdmin(admin.ModelAdmin):
    list_display = ("referrer_code", "referred_email", "tokens_awarded", "status", "created_at")
    search_fields = ("referrer_code", "referred_email")
