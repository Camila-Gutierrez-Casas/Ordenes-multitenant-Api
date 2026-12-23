from rest_framework.permissions import IsAuthenticated


class HasTenant(IsAuthenticated):
    message = "El usuario no pertenece a ninguna empresa."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.tenant_id is not None
