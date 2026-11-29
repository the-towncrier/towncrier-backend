from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAdmin
from apps.messaging import selectors, services
from apps.messaging.serializers import (
    EmailInputSerializer,
    EmailOutputSerializer,
    InboundEmailEventInputSerializer,
    InboundEmailOutputSerializer,
    InboxMessageInputSerializer,
    InboxMessageOutputSerializer,
    InboxMessageUpdateInputSerializer,
    OutboxEmailInputSerializer,
    OutboxEmailOutputSerializer,
)


class EmailSendView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(request=EmailInputSerializer, responses=EmailOutputSerializer)
    def post(self, request):
        serializer = EmailInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.send_email(**serializer.validated_data)
        return Response(EmailOutputSerializer(result).data)


class ResendInboundWebhookView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    @extend_schema(request=dict, responses=InboundEmailOutputSerializer)
    def post(self, request):
        services.verify_resend_webhook(headers=request.headers, body=request.body)
        serializer = InboundEmailEventInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = services.receive_inbound_email(event=serializer.validated_data)
        return Response(
            InboundEmailOutputSerializer(
                {
                    "success": True,
                    "message": "Inbound email received and saved to inbox_messages",
                    "record": message,
                }
            ).data
        )


class InboxMessageListView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(responses=InboxMessageOutputSerializer(many=True))
    def get(self, request):
        return Response(InboxMessageOutputSerializer(selectors.list_inbox_messages(), many=True).data)

    @extend_schema(request=InboxMessageInputSerializer, responses={201: InboxMessageOutputSerializer})
    def post(self, request):
        serializer = InboxMessageInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = services.create_inbox_message(**serializer.validated_data)
        return Response(InboxMessageOutputSerializer(message).data, status=status.HTTP_201_CREATED)

    @extend_schema(operation_id="inbox_clear", responses={204: None})
    def delete(self, request):
        services.delete_all_inbox_messages()
        return Response(status=status.HTTP_204_NO_CONTENT)


class InboxMessageDetailView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(responses=InboxMessageOutputSerializer)
    def get(self, request, pk):
        return Response(InboxMessageOutputSerializer(selectors.get_inbox_message(message_id=pk)).data)

    @extend_schema(request=InboxMessageUpdateInputSerializer, responses=InboxMessageOutputSerializer)
    def patch(self, request, pk):
        serializer = InboxMessageUpdateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = services.update_inbox_message(message_id=pk, **serializer.validated_data)
        return Response(InboxMessageOutputSerializer(message).data)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        services.delete_inbox_message(message_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class OutboxEmailListView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(responses=OutboxEmailOutputSerializer(many=True))
    def get(self, request):
        return Response(OutboxEmailOutputSerializer(selectors.list_outbox_emails(), many=True).data)

    @extend_schema(request=OutboxEmailInputSerializer, responses={201: OutboxEmailOutputSerializer})
    def post(self, request):
        serializer = OutboxEmailInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = services.record_outbox_email(**serializer.validated_data)
        return Response(OutboxEmailOutputSerializer(email).data, status=status.HTTP_201_CREATED)

    @extend_schema(operation_id="outbox_clear", responses={204: None})
    def delete(self, request):
        services.delete_all_outbox_emails()
        return Response(status=status.HTTP_204_NO_CONTENT)


class OutboxEmailDetailView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        services.delete_outbox_email(email_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)
