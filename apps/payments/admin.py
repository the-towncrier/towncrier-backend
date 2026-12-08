from django.contrib import admin

from .models import Donation, DonationPlan, DonationSubscription, Payment, PaystackEvent, StoryRequest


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


@admin.register(DonationSubscription)
class DonationSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("email", "amount", "status", "grace_period_ends_at", "created_at")
    search_fields = ("email", "paystack_subscription_code")
    list_filter = ("status",)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("reference", "kind", "status", "email", "amount", "paid_at", "created_at")
    search_fields = ("reference", "email")
    list_filter = ("kind", "status")


@admin.register(PaystackEvent)
class PaystackEventAdmin(admin.ModelAdmin):
    list_display = ("event_type", "reference", "status", "created_at")
    search_fields = ("reference",)
    list_filter = ("status", "event_type")


@admin.register(DonationPlan)
class DonationPlanAdmin(admin.ModelAdmin):
    list_display = ("amount", "paystack_plan_code", "created_at")
