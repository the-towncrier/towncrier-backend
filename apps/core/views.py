from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.serializers import HealthOutputSerializer


class HealthView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    @extend_schema(responses=HealthOutputSerializer)
    def get(self, request):
        return Response(HealthOutputSerializer({"status": "ok"}).data)
