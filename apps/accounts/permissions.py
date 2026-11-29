from rest_framework.permissions import BasePermission

from apps.accounts import selectors
from apps.accounts.models import Admin


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return selectors.get_admin_for_user(user=request.user) is not None


class IsSuperAdmin(BasePermission):
    def has_permission(self, request, view):
        admin = selectors.get_admin_for_user(user=request.user)
        return admin is not None and admin.role == Admin.Role.SUPER_ADMIN


class IsProfileOwnerOrAdmin(BasePermission):
    def has_permission(self, request, view):
        if request.user is None:
            return False
        return str(view.kwargs["pk"]) == request.user.id or selectors.get_admin_for_user(user=request.user) is not None


class IsProfileOwner(BasePermission):
    def has_permission(self, request, view):
        return request.user is not None and str(view.kwargs["pk"]) == request.user.id
