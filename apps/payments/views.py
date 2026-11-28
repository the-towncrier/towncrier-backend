from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.payments import services
from apps.payments.serializers import BillingActionInputSerializer, BillingActionOutputSerializer


class BillingActionView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(request=BillingActionInputSerializer, responses=BillingActionOutputSerializer)
    def post(self, request):
        serializer = BillingActionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.process_billing_action(**serializer.validated_data)
        return Response(BillingActionOutputSerializer(result).data)
