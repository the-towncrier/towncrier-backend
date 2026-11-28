from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import selectors, services
from apps.accounts.serializers import (
    AdminCreateInputSerializer,
    AdminLoginInputSerializer,
    AdminOutputSerializer,
    AdminRoleInputSerializer,
    AdminRoleLookupInputSerializer,
    AdminRoleLookupOutputSerializer,
    MeOutputSerializer,
    ReferralInputSerializer,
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
        return Response(MeOutputSerializer(request.user).data)


class AdminLoginView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(request=AdminLoginInputSerializer, responses=AdminOutputSerializer)
    def post(self, request):
        serializer = AdminLoginInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        admin = services.authenticate_admin(**serializer.validated_data)
        return Response(AdminOutputSerializer(admin).data)


class AdminListView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(responses=AdminOutputSerializer(many=True))
    def get(self, request):
        return Response(AdminOutputSerializer(selectors.list_admins(), many=True).data)

    @extend_schema(request=AdminCreateInputSerializer, responses={201: AdminOutputSerializer})
    def post(self, request):
        serializer = AdminCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        admin = services.create_admin(**serializer.validated_data)
        return Response(AdminOutputSerializer(admin).data, status=status.HTTP_201_CREATED)


class AdminDetailView(APIView):
    permission_classes = (AllowAny,)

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


class AdminRoleLookupView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(parameters=[AdminRoleLookupInputSerializer], responses=AdminRoleLookupOutputSerializer)
    def get(self, request):
        serializer = AdminRoleLookupInputSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        role = selectors.get_admin_role(**serializer.validated_data)
        return Response(AdminRoleLookupOutputSerializer({"role": role}).data)


class UserProfileListView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(parameters=[UserProfileListInputSerializer], responses=UserProfileOutputSerializer(many=True))
    def get(self, request):
        serializer = UserProfileListInputSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        profiles = selectors.list_user_profiles(**serializer.validated_data)
        return Response(UserProfileOutputSerializer(profiles, many=True).data)


class UserProfileDetailView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(responses=UserProfileOutputSerializer)
    def get(self, request, pk):
        return Response(UserProfileOutputSerializer(selectors.get_user_profile(user_id=pk)).data)

    @extend_schema(request=UserProfileSyncInputSerializer, responses=UserProfileOutputSerializer)
    def put(self, request, pk):
        serializer = UserProfileSyncInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = services.sync_user_profile(user_id=pk, **serializer.validated_data)
        return Response(UserProfileOutputSerializer(profile).data)

    @extend_schema(request=UserProfileUpdateInputSerializer, responses=UserProfileOutputSerializer)
    def patch(self, request, pk):
        serializer = UserProfileUpdateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = services.update_user_profile(user_id=pk, **serializer.validated_data)
        return Response(UserProfileOutputSerializer(profile).data)


class ReferralListView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(responses=ReferralOutputSerializer(many=True))
    def get(self, request):
        return Response(ReferralOutputSerializer(selectors.list_referrals(), many=True).data)

    @extend_schema(request=ReferralInputSerializer, responses={201: ReferralOutputSerializer})
    def post(self, request):
        serializer = ReferralInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        referral = services.create_referral(**serializer.validated_data)
        return Response(ReferralOutputSerializer(referral).data, status=status.HTTP_201_CREATED)
