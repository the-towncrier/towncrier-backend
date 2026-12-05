from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAdmin
from apps.subscribers import selectors, services
from apps.subscribers.models import NewsletterSubscriber
from apps.subscribers.serializers import (
    SubscriberInputSerializer,
    SubscriberLinkInputSerializer,
    SubscriberLinkOutputSerializer,
    SubscriberOutputSerializer,
    SubscriberStatusInputSerializer,
    SubscriberStatusOutputSerializer,
)


class SubscriberListView(APIView):
    def get_permissions(self):
        return [AllowAny()] if self.request.method == "POST" else [IsAdmin()]

    @extend_schema(responses=SubscriberOutputSerializer(many=True))
    def get(self, request):
        return Response(SubscriberOutputSerializer(selectors.list_subscribers(), many=True).data)

    @extend_schema(
        request=SubscriberInputSerializer, responses={200: SubscriberOutputSerializer, 201: SubscriberOutputSerializer}
    )
    def post(self, request):
        serializer = SubscriberInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        subscriber, created = services.subscribe(**serializer.validated_data)
        return Response(
            SubscriberOutputSerializer(subscriber).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class SubscriberStatusView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(request=SubscriberStatusInputSerializer, responses=SubscriberStatusOutputSerializer)
    def patch(self, request):
        serializer = SubscriberStatusInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = services.set_subscriber_status(**serializer.validated_data)
        return Response(SubscriberStatusOutputSerializer({"updated": updated}).data)


class SubscriberUnsubscribeView(APIView):
    """Used by the unsubscribe page (JSON body) and by mail apps' one-click unsubscribe (RFC 8058, token in the URL)."""

    permission_classes = (AllowAny,)

    @extend_schema(request=SubscriberLinkInputSerializer, responses=SubscriberLinkOutputSerializer)
    def post(self, request):
        serializer = SubscriberLinkInputSerializer(
            data={"token": request.data.get("token") or request.query_params.get("token")}
        )
        serializer.is_valid(raise_exception=True)
        subscriber = services.set_status_from_unsubscribe_link(
            **serializer.validated_data, status=NewsletterSubscriber.Status.UNSUBSCRIBED
        )
        return Response(SubscriberLinkOutputSerializer(subscriber).data)


class SubscriberResubscribeView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(request=SubscriberLinkInputSerializer, responses=SubscriberLinkOutputSerializer)
    def post(self, request):
        serializer = SubscriberLinkInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        subscriber = services.set_status_from_unsubscribe_link(
            **serializer.validated_data, status=NewsletterSubscriber.Status.ACTIVE
        )
        return Response(SubscriberLinkOutputSerializer(subscriber).data)
