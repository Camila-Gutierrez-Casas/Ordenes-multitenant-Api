import json

import pytest
from django.core.management import CommandError, call_command

from orders.models import Delivery, Order, Product
from tenants.models import Tenant, User


def counts():
    return [model.objects.count() for model in (Tenant, User, Product, Order, Delivery)]


def test_load_is_repeatable_and_does_not_overwrite(db, monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "clave-de-prueba")
    call_command("load_data")
    assert counts() == [2, 2, 5, 3, 1]
    keyboard = Product.objects.get(tenant__slug="andina", sku="TEC-001")
    assert keyboard.stock == 23  # 25 menos las 2 de la orden OC-1001
    assert User.objects.get(username="ana").check_password("clave-de-prueba")

    Product.objects.filter(pk=keyboard.pk).update(stock=7)
    call_command("load_data")
    assert counts() == [2, 2, 5, 3, 1]
    keyboard.refresh_from_db()
    assert keyboard.stock == 7


@pytest.mark.parametrize("quantity", [99, "dos"])
def test_bad_data_loads_nothing(db, tmp_path, quantity):
    customer = {"customer_name": "C", "customer_email": "c@correo.example"}
    order = {"number": "1", **customer, "items": [{"sku": "A", "quantity": quantity}]}
    product = {"sku": "A", "name": "A", "price": "1.00", "stock": 1}
    tenant = {"slug": "x", "name": "X", "products": [product], "orders": [order]}
    path = tmp_path / "data.json"
    path.write_text(json.dumps({"tenants": [tenant]}))
    with pytest.raises(CommandError):
        call_command("load_data", str(path))
    assert counts() == [0, 0, 0, 0, 0]
