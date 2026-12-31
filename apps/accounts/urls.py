from django.urls import path

from apps.accounts.views import (
    AdminDetailView,
    AdminInviteAcceptView,
    AdminInviteDetailView,
    AdminInviteSendView,
    AdminListView,
    MeView,
    ReferralListView,
    UserProfileDetailView,
    UserProfileListView,
)

app_name = "accounts"

urlpatterns = [
    path("me/", MeView.as_view(), name="me"),
    path("admins/", AdminListView.as_view(), name="admin-list"),
    path("admins/<uuid:pk>/", AdminDetailView.as_view(), name="admin-detail"),
    path("admins/<uuid:pk>/invite/", AdminInviteSendView.as_view(), name="admin-invite-send"),
    path("admin-invites/<str:token>/", AdminInviteDetailView.as_view(), name="admin-invite"),
    path("admin-invites/<str:token>/accept/", AdminInviteAcceptView.as_view(), name="admin-invite-accept"),
    path("profiles/", UserProfileListView.as_view(), name="profile-list"),
    path("profiles/<uuid:pk>/", UserProfileDetailView.as_view(), name="profile-detail"),
    path("referrals/", ReferralListView.as_view(), name="referral-list"),
]
