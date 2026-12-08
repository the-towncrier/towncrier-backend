from rest_framework.permissions import BasePermission

from apps.core.authentication import CloudTasksCaller


class IsCloudTask(BasePermission):
    def has_permission(self, request, view):
        return isinstance(request.user, CloudTasksCaller)
