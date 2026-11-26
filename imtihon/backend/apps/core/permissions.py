"""Role based permissions. Roles always come from the database user row,
never from anything the client sends."""
from rest_framework.permissions import SAFE_METHODS, BasePermission


def is_admin(user):
    return bool(user and user.is_authenticated and (user.is_superuser or getattr(user, "role", None) == "admin"))


def is_creator(user):
    return bool(user and user.is_authenticated and (is_admin(user) or getattr(user, "role", None) == "creator"))


class IsAdministrator(BasePermission):
    message = "Administrator access required."

    def has_permission(self, request, view):
        return is_admin(request.user)


class IsCreator(BasePermission):
    message = "Creator access required."

    def has_permission(self, request, view):
        return is_creator(request.user)


class IsCreatorOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return is_creator(request.user)


class IsOwnerOrAdmin(BasePermission):
    """Object-level: only the owner (``owner_field``) or an admin may modify."""

    owner_field = "owner"

    def has_object_permission(self, request, view, obj):
        if is_admin(request.user):
            return True
        field = getattr(view, "owner_field", self.owner_field)
        return getattr(obj, f"{field}_id", None) == request.user.id
