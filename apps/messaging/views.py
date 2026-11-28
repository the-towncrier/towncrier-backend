from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.messaging import services
from apps.messaging.serializers import (
    EmailInputSerializer,
    EmailOutputSerializer,
    InboundEmailEventInputSerializer,
    InboundEmailOutputSerializer,
)


class EmailSendView(APIView):
    permission_classes = (AllowAny,)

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
