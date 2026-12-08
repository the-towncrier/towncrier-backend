from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts import selectors as accounts_selectors
from apps.accounts.permissions import IsAdmin
from apps.core.authentication import CloudTasksAuthentication
from apps.core.permissions import IsCloudTask
from apps.payments import selectors, services
from apps.payments.serializers import (
    BillingActionInputSerializer,
    BillingActionOutputSerializer,
    CancelSubscriptionInputSerializer,
    CancelSubscriptionOutputSerializer,
    CheckoutInputSerializer,
    CheckoutOutputSerializer,
    DonationOutputSerializer,
    DonationStatusInputSerializer,
    PaymentStatusOutputSerializer,
    PriceListOutputSerializer,
    PublicStoryRequestOutputSerializer,
    StoryRequestOutputSerializer,
    StoryRequestStatusInputSerializer,
    SubscriptionTaskInputSerializer,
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


class StoryRequestDetailView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(request=StoryRequestStatusInputSerializer, responses=StoryRequestOutputSerializer)
    def patch(self, request, pk):
        serializer = StoryRequestStatusInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        story_request = services.update_story_request_status(story_request_id=pk, **serializer.validated_data)
        return Response(StoryRequestOutputSerializer(story_request).data)


class DonationListView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(responses=DonationOutputSerializer(many=True))
    def get(self, request):
        return Response(DonationOutputSerializer(selectors.list_donations(), many=True).data)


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


class ExpireSubscriptionGraceView(APIView):
    authentication_classes = (CloudTasksAuthentication,)
    permission_classes = (IsCloudTask,)

    @extend_schema(exclude=True)
    def post(self, request):
        serializer = SubscriptionTaskInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.expire_subscription_grace(**serializer.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PriceListView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(responses=PriceListOutputSerializer)
    def get(self, request):
        return Response(PriceListOutputSerializer(selectors.get_price_list()).data)


class CheckoutView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "checkout"

    @extend_schema(request=CheckoutInputSerializer, responses={201: CheckoutOutputSerializer})
    def post(self, request):
        serializer = CheckoutInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payment = services.start_checkout(user=request.user, **serializer.validated_data)
        return Response(CheckoutOutputSerializer(payment).data, status=status.HTTP_201_CREATED)


class VerifyPaymentView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "payment_verify"

    @extend_schema(request=None, responses=PaymentStatusOutputSerializer)
    def post(self, request, reference):
        return Response(PaymentStatusOutputSerializer(services.verify_payment(reference=reference)).data)


class PaystackWebhookView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    @extend_schema(exclude=True)
    def post(self, request):
        services.handle_paystack_webhook(
            raw_body=request.body, signature=request.headers.get("x-paystack-signature", "")
        )
        return Response(status=status.HTTP_200_OK)


class CancelSubscriptionView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "subscription_cancel"

    @extend_schema(request=CancelSubscriptionInputSerializer, responses=CancelSubscriptionOutputSerializer)
    def post(self, request):
        serializer = CancelSubscriptionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        subscription = services.cancel_subscription_from_link(**serializer.validated_data)
        return Response(CancelSubscriptionOutputSerializer(subscription).data)
