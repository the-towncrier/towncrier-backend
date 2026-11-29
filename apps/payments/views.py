from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import selectors as accounts_selectors
from apps.accounts.permissions import IsAdmin
from apps.payments import selectors, services
from apps.payments.serializers import (
    BillingActionInputSerializer,
    BillingActionOutputSerializer,
    DonationInputSerializer,
    DonationOutputSerializer,
    DonationStatusInputSerializer,
    PublicStoryRequestOutputSerializer,
    StoryRequestInputSerializer,
    StoryRequestOutputSerializer,
    StoryRequestStatusInputSerializer,
)


class StoryRequestListView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(responses=StoryRequestOutputSerializer(many=True))
    def get(self, request):
        serializer_class = (
            StoryRequestOutputSerializer
            if accounts_selectors.is_admin(user=request.user)
            else PublicStoryRequestOutputSerializer
        )
        return Response(serializer_class(selectors.list_story_requests(), many=True).data)

    @extend_schema(request=StoryRequestInputSerializer, responses={201: StoryRequestOutputSerializer})
    def post(self, request):
        serializer = StoryRequestInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        story_request = services.create_story_request(**serializer.validated_data)
        return Response(StoryRequestOutputSerializer(story_request).data, status=status.HTTP_201_CREATED)


class StoryRequestDetailView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(request=StoryRequestStatusInputSerializer, responses=StoryRequestOutputSerializer)
    def patch(self, request, pk):
        serializer = StoryRequestStatusInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        story_request = services.update_story_request_status(story_request_id=pk, **serializer.validated_data)
        return Response(StoryRequestOutputSerializer(story_request).data)


class DonationListView(APIView):
    def get_permissions(self):
        return [AllowAny()] if self.request.method == "POST" else [IsAdmin()]

    @extend_schema(responses=DonationOutputSerializer(many=True))
    def get(self, request):
        return Response(DonationOutputSerializer(selectors.list_donations(), many=True).data)

    @extend_schema(request=DonationInputSerializer, responses={201: DonationOutputSerializer})
    def post(self, request):
        serializer = DonationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        donation = services.create_donation(**serializer.validated_data)
        return Response(DonationOutputSerializer(donation).data, status=status.HTTP_201_CREATED)


class DonationDetailView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(request=DonationStatusInputSerializer, responses=DonationOutputSerializer)
    def patch(self, request, pk):
        serializer = DonationStatusInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        donation = services.update_donation_status(donation_id=pk, **serializer.validated_data)
        return Response(DonationOutputSerializer(donation).data)


class BillingActionView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(request=BillingActionInputSerializer, responses=BillingActionOutputSerializer)
    def post(self, request):
        serializer = BillingActionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.process_billing_action(**serializer.validated_data)
        return Response(BillingActionOutputSerializer(result).data)
