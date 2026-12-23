from django.db.models import Count, Sum
from django.http import Http404
from pymongo.errors import PyMongoError
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response

from orders import audit, services
from orders.filters import DeliveryFilter, OrderFilter, ProductFilter
from orders.models import Delivery, Order, Product
from orders.serializers import DeliverySerializer, OrderSerializer, ProductSerializer
from tenants.api import TenantViewSet


class HistoryUnavailable(APIException):
    status_code = 503
    default_detail = "El historial no está disponible en este momento."


class ProductViewSet(TenantViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    filterset_class = ProductFilter


class OrderViewSet(TenantViewSet):
    # Trae ítems y productos en 2 consultas fijas, sin importar cuántas órdenes haya.
    queryset = Order.objects.prefetch_related("items__product")
    serializer_class = OrderSerializer
    filterset_class = OrderFilter

    def perform_destroy(self, order):
        services.delete_order(order, self.request.user)

    def _run(self, operation):
        order = self.get_object()
        operation(order, self.request.user)
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        return self._run(services.confirm_order)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._run(services.cancel_order)

    @action(detail=False)
    def summary(self, request):
        """Cantidad y valor por estado, calculado en la base. Acepta los mismos filtros."""
        orders = self.filter_queryset(Order.objects.filter(tenant=request.user.tenant_id))
        rows = (
            orders.order_by("status")
            .values("status")
            .annotate(orders=Count("id"), amount=Sum("total"))
        )
        # Dinero como texto, igual que "total": en JSON un número perdería precisión.
        return Response([row | {"amount": str(row["amount"])} for row in rows])

    @action(detail=True)
    def history(self, request, pk=None):
        """Une la orden (PostgreSQL) con sus eventos (MongoDB), incluso si ya fue eliminada."""
        order = self.get_queryset().filter(pk=pk).first()
        try:
            events = audit.history(request.user.tenant_id, int(pk))
        except PyMongoError as exc:
            raise HistoryUnavailable from exc
        if order is None and not events:
            raise Http404
        return Response(
            {"order": self.get_serializer(order).data if order else None, "events": events}
        )


class DeliveryViewSet(TenantViewSet):
    queryset = Delivery.objects.select_related("order")
    serializer_class = DeliverySerializer
    filterset_class = DeliveryFilter

    def get_object(self):
        if self.request.method not in SAFE_METHODS:
            # Primero la orden y luego la entrega, igual que al cancelar: evita bloqueos cruzados.
            list(
                Order.objects.select_for_update(of=("self",)).filter(
                    tenant=self.request.user.tenant_id, delivery__pk=self.kwargs["pk"]
                )
            )
        return super().get_object()

    def perform_destroy(self, delivery):
        services.delete_delivery(delivery, self.request.user)

    def _run(self, operation):
        delivery = self.get_object()
        operation(delivery, self.request.user)
        return Response(self.get_serializer(delivery).data)

    @action(detail=True, methods=["post"])
    def ship(self, request, pk=None):
        return self._run(services.ship_delivery)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        return self._run(services.complete_delivery)
