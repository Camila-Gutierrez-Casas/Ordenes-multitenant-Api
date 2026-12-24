from django.db import connection, transaction
from django.http import JsonResponse
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from orders.views import (
    CustomerViewSet,
    DeliveryViewSet,
    InventoryMovementViewSet,
    OrderViewSet,
    ProductViewSet,
)
from tenants.api import LoginView


@transaction.non_atomic_requests
def live(request):
    """¿El proceso responde? No toca la base: reiniciar la app no arregla una base caída."""
    return JsonResponse({"status": "ok"})


@transaction.non_atomic_requests
def ready(request):
    """¿Puede recibir tráfico? MongoDB no cuenta: sin él las órdenes siguen funcionando."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return JsonResponse({"status": "database unavailable"}, status=503)
    return JsonResponse({"status": "ok"})


router = DefaultRouter()
router.register("products", ProductViewSet, basename="product")
router.register("customers", CustomerViewSet, basename="customer")
router.register("inventory-movements", InventoryMovementViewSet, basename="movement")
router.register("orders", OrderViewSet, basename="order")
router.register("deliveries", DeliveryViewSet, basename="delivery")

urlpatterns = [
    path("health/live", live),
    path("health/ready", ready),
    path("api/v1/auth/token/", LoginView.as_view()),
    path("api/v1/", include(router.urls)),
]
