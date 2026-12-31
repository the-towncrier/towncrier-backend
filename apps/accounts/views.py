from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts import selectors, services
from apps.accounts.permissions import IsAdmin, IsProfileOwner, IsProfileOwnerOrAdmin, IsSuperAdmin
from apps.accounts.serializers import (
    AdminCreateInputSerializer,
    AdminInviteAcceptInputSerializer,
    AdminInviteAcceptOutputSerializer,
    AdminInviteOutputSerializer,
    AdminOutputSerializer,
    AdminRoleInputSerializer,
    MeOutputSerializer,
    ReferralOutputSerializer,
    UserProfileListInputSerializer,
    UserProfileOutputSerializer,
    UserProfileSyncInputSerializer,
    UserProfileUpdateInputSerializer,
)


class MeView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=MeOutputSerializer)
    def get(self, request):
        admin = selectors.get_admin_for_user(user=request.user)
        me = {"id": request.user.id, "email": request.user.email, "name": request.user.name}
        return Response(MeOutputSerializer({**me, "admin_role": admin.role if admin else None}).data)


class AdminListView(APIView):
    def get_permissions(self):
        return [IsSuperAdmin()] if self.request.method == "POST" else [IsAdmin()]

    @extend_schema(responses=AdminOutputSerializer(many=True))
    def get(self, request):
        return Response(AdminOutputSerializer(selectors.list_admins(), many=True).data)

    @extend_schema(request=AdminCreateInputSerializer, responses={201: AdminOutputSerializer})
    def post(self, request):
        serializer = AdminCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        admin = services.create_admin(**serializer.validated_data)
        return Response(AdminOutputSerializer(admin).data, status=status.HTTP_201_CREATED)


class AdminInviteSendView(APIView):
    permission_classes = (IsSuperAdmin,)

    @extend_schema(request=None, responses=AdminOutputSerializer)
    def post(self, request, pk):
        return Response(AdminOutputSerializer(services.resend_admin_invite(admin_id=pk)).data)


class AdminInviteDetailView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "admin_invite"

    @extend_schema(responses=AdminInviteOutputSerializer)
    def get(self, request, token):
        invite = selectors.get_invite_by_token(token=token)
        services.ensure_invite_usable(invite)
        admin = invite.admin
        return Response(
            AdminInviteOutputSerializer({"email": admin.email, "name": admin.name, "role": admin.role}).data
        )


class AdminInviteAcceptView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "admin_invite"

    @extend_schema(request=AdminInviteAcceptInputSerializer, responses=AdminInviteAcceptOutputSerializer)
    def post(self, request, token):
        serializer = AdminInviteAcceptInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = services.accept_admin_invite(token=token, **serializer.validated_data)
        return Response(AdminInviteAcceptOutputSerializer({"email": email}).data)


class AdminDetailView(APIView):
    permission_classes = (IsSuperAdmin,)

    @extend_schema(request=AdminRoleInputSerializer, responses=AdminOutputSerializer)
    def patch(self, request, pk):
        serializer = AdminRoleInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        admin = services.update_admin_role(admin_id=pk, **serializer.validated_data)
        return Response(AdminOutputSerializer(admin).data)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        services.delete_admin(admin_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserProfileListView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(parameters=[UserProfileListInputSerializer], responses=UserProfileOutputSerializer(many=True))
    def get(self, request):
        serializer = UserProfileListInputSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        profiles = selectors.list_user_profiles(**serializer.validated_data)
        return Response(UserProfileOutputSerializer(profiles, many=True).data)


class UserProfileDetailView(APIView):
    def get_permissions(self):
        return [IsProfileOwner()] if self.request.method == "PUT" else [IsProfileOwnerOrAdmin()]

    @extend_schema(responses=UserProfileOutputSerializer)
    def get(self, request, pk):
        return Response(UserProfileOutputSerializer(selectors.get_user_profile(user_id=pk)).data)

    @extend_schema(request=UserProfileSyncInputSerializer, responses=UserProfileOutputSerializer)
    def put(self, request, pk):
        serializer = UserProfileSyncInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = services.sync_user_profile(user_id=pk, email=request.user.email, **serializer.validated_data)
        return Response(UserProfileOutputSerializer(profile).data)

    @extend_schema(request=UserProfileUpdateInputSerializer, responses=UserProfileOutputSerializer)
    def patch(self, request, pk):
        serializer = UserProfileUpdateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = services.update_user_profile(
            user_id=pk, is_admin=selectors.is_admin(user=request.user), **serializer.validated_data
        )
        return Response(UserProfileOutputSerializer(profile).data)


class ReferralListView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(responses=ReferralOutputSerializer(many=True))
    def get(self, request):
        return Response(ReferralOutputSerializer(selectors.list_referrals(), many=True).data)
