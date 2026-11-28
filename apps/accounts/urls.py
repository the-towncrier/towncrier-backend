from django.urls import path

from apps.accounts.views import (
    AdminDetailView,
    AdminListView,
    AdminLoginView,
    AdminRoleLookupView,
    MeView,
    ReferralListView,
    UserProfileDetailView,
    UserProfileListView,
)

app_name = "accounts"

urlpatterns = [
    path("me/", MeView.as_view(), name="me"),
    path("admins/", AdminListView.as_view(), name="admin-list"),
    path("admins/login/", AdminLoginView.as_view(), name="admin-login"),
    path("admins/role/", AdminRoleLookupView.as_view(), name="admin-role"),
    path("admins/<uuid:pk>/", AdminDetailView.as_view(), name="admin-detail"),
    path("profiles/", UserProfileListView.as_view(), name="profile-list"),
    path("profiles/<uuid:pk>/", UserProfileDetailView.as_view(), name="profile-detail"),
    path("referrals/", ReferralListView.as_view(), name="referral-list"),
]
