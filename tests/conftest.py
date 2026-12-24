import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from orders import audit
from orders.models import Customer, Product
from tenants.models import Tenant, User


@pytest.fixture(autouse=True)
def clean_state(settings):
    """Historial y contador de intentos de login vacíos en cada prueba."""
    assert settings.MONGO_DB.startswith("test_")
    cache.clear()
    audit.events().delete_many({})


class Company:
    """Una empresa con un usuario conectado y un cliente y un producto con stock 10."""

    def __init__(self, slug):
        self.tenant = Tenant.objects.create(slug=slug, name=slug.title())
        self.user = User.objects.create_user(slug, password="clave-de-prueba", tenant=self.tenant)
        self.product = Product.objects.create(
            tenant=self.tenant, sku="A-1", name="Teclado", price="100.50", stock=10
        )
        self.customer = Customer.objects.create(
            tenant=self.tenant, name="Cliente Uno", email="uno@correo.example"
        )
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def order(self, number="OC-1", quantity=2, **extra):
        body = {
            "number": number,
            "customer": self.customer.pk,
            "items": [{"product": self.product.pk, "quantity": quantity}],
        } | extra
        return self.api.post("/api/v1/orders/", body, format="json")

    def stock(self):
        self.product.refresh_from_db()
        return self.product.stock


@pytest.fixture
def andina(db):
    return Company("andina")


@pytest.fixture
def caribe(db):
    return Company("caribe")
