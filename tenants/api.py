"""Aislamiento entre empresas, en un solo lugar para no depender de recordarlo en cada vista."""

from django.db import IntegrityError
from django.db.models import ProtectedError
from rest_framework import serializers, viewsets
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.exceptions import APIException
from rest_framework.permissions import SAFE_METHODS
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import exception_handler as drf_exception_handler


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"
    default_detail = "La operación no es posible en el estado actual."


def exception_handler(exc, context):
    if isinstance(exc, ProtectedError):
        exc = Conflict("No se puede eliminar: otros registros lo usan.")
    elif isinstance(exc, IntegrityError):
        exc = Conflict("Ya existe un registro con ese identificador.")
    return drf_exception_handler(exc, context)


class LoginView(ObtainAuthToken):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class TenantRelatedField(serializers.PrimaryKeyRelatedField):
    """Relación que solo acepta registros de la empresa del usuario."""

    def get_queryset(self):
        return super().get_queryset().filter(tenant=self.context["request"].user.tenant_id)


class TenantViewSet(viewsets.ModelViewSet):
    """La empresa sale del usuario autenticado, nunca de un dato enviado por el cliente."""

    lookup_value_regex = r"\d{1,18}"

    def get_queryset(self):
        queryset = super().get_queryset().filter(tenant=self.request.user.tenant_id)
        if self.request.method not in SAFE_METHODS:
            # Bloquea la fila para que dos cambios simultáneos no se pisen.
            queryset = queryset.select_for_update(of=("self",))
        return queryset

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.user.tenant)
