import json

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command

from orders import audit
from orders.models import Customer, Delivery, InventoryMovement, Order, Product
from tenants.models import Tenant, User

MODELS = (Tenant, User, Product, Customer, Order, Delivery, InventoryMovement)
SOURCE = settings.BASE_DIR / "data" / "data.json"


def counts():
    return [model.objects.count() for model in MODELS]


def test_load_keeps_source_values(db, monkeypatch, capsys, django_capture_on_commit_callbacks):
    monkeypatch.setenv("DEMO_PASSWORD", "clave-de-prueba")
    with django_capture_on_commit_callbacks(execute=True):
        call_command("load_data")
    assert counts() == [3, 3, 9, 5, 5, 5, 4]
    assert User.objects.get(username="tenant_a").check_password("clave-de-prueba")

    order = Order.objects.get(tenant__slug="tenant_a", number="1001")
    assert (order.status, order.total, order.customer.name) == ("created", 4660000, "Juan Perez")
    assert order.created_at.isoformat() == "2026-05-01T10:00:00+00:00"
    assert order.delivery.status == "pending"
    # El stock del archivo es el actual: las órdenes importadas no lo descuentan otra vez.
    assert Product.objects.get(sku="LP14-A").stock == 10

    # La 1002 viene confirmada pero con la entrega hecha: se corrige, se avisa y queda registrado.
    fixed = Order.objects.get(number="1002")
    assert fixed.status == "delivered"
    assert "la orden 1002 venía 'confirmed'" in capsys.readouterr().out
    event = audit.history(fixed.tenant_id, fixed.pk)[0]
    assert event["data"] == {"status": "delivered", "source_status": "confirmed"}


def test_load_is_repeatable_and_does_not_overwrite(db):
    call_command("load_data")
    Product.objects.filter(sku="LP14-A").update(stock=7)
    before = counts()
    call_command("load_data")
    assert counts() == before
    assert Product.objects.get(sku="LP14-A").stock == 7


def break_quantity(data):
    data["orders"][-1]["items"][0]["quantity"] = "dos"


def use_product_of_other_tenant(data):
    data["orders"][-1]["items"][0]["product_id"] = 1


def use_unknown_status(data):
    data["deliveries"][-1]["status"] = "perdida"


@pytest.mark.parametrize(
    "damage", [break_quantity, use_product_of_other_tenant, use_unknown_status]
)
def test_bad_data_loads_nothing(db, tmp_path, damage):
    data = json.loads(SOURCE.read_text(encoding="utf-8-sig"))
    damage(data)
    path = tmp_path / "data.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(CommandError):
        call_command("load_data", str(path))
    assert counts() == [0] * len(MODELS)
