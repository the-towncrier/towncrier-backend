from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAdmin
from apps.core.authentication import CloudTasksAuthentication
from apps.core.permissions import IsCloudTask
from apps.messaging import selectors, services
from apps.messaging.serializers import (
    BroadcastInputSerializer,
    BroadcastOutputSerializer,
    EmailInputSerializer,
    InboxMessageInputSerializer,
    InboxMessageOutputSerializer,
    InboxMessageUpdateInputSerializer,
    OutboxEmailOutputSerializer,
)


class SendQueuedEmailsTaskView(APIView):
    authentication_classes = (CloudTasksAuthentication,)
    permission_classes = (IsCloudTask,)

    @extend_schema(exclude=True)
    def post(self, request):
        services.send_queued_emails(limit=services.SCHEDULED_SEND_LIMIT)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EmailSendView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(request=EmailInputSerializer, responses=OutboxEmailOutputSerializer(many=True))
    def post(self, request):
        serializer = EmailInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        emails = services.send_admin_email(**serializer.validated_data)
        return Response(OutboxEmailOutputSerializer(emails, many=True).data)


class BroadcastListView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(request=BroadcastInputSerializer, responses={201: BroadcastOutputSerializer})
    def post(self, request):
        serializer = BroadcastInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        broadcast, queued = services.queue_broadcast(**serializer.validated_data)
        return Response(
            BroadcastOutputSerializer({"id": broadcast.id, "queued": queued}).data, status=status.HTTP_201_CREATED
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
