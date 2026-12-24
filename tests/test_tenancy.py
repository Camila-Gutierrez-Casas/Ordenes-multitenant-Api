import pytest
from rest_framework.test import APIClient

from tenants.models import User


@pytest.fixture
def foreign(caribe):
    """Orden confirmada y entrega de Caribe, que Andina no debe poder ver ni tocar."""
    order = caribe.order().data["id"]
    caribe.api.post(f"/api/v1/orders/{order}/confirm/")
    delivery = caribe.api.post(
        "/api/v1/deliveries/",
        {"order": order, "address": "Calle 1", "scheduled_date": "2027-01-15"},
    ).data["id"]
    return {
        "products": caribe.product.pk,
        "customers": caribe.customer.pk,
        "orders": order,
        "deliveries": delivery,
    }


@pytest.mark.parametrize("resource", ["products", "customers", "orders", "deliveries"])
def test_other_tenant_data_is_invisible(andina, foreign, resource):
    url = f"/api/v1/{resource}/{foreign[resource]}/"
    own = {"products": [andina.product.pk], "customers": [andina.customer.pk]}.get(resource, [])
    assert [row["id"] for row in andina.api.get(f"/api/v1/{resource}/").data["results"]] == own
    for method in ("get", "put", "patch", "delete"):
        assert getattr(andina.api, method)(url).status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "orders/{orders}/confirm/",
        "orders/{orders}/cancel/",
        "deliveries/{deliveries}/prepare/",
        "deliveries/{deliveries}/ship/",
        "deliveries/{deliveries}/complete/",
    ],
)
def test_other_tenant_actions_are_not_found(andina, foreign, path):
    assert andina.api.post(f"/api/v1/{path.format(**foreign)}").status_code == 404


def test_other_tenant_history_and_summary_are_hidden(
    andina, caribe, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        order = caribe.order().data["id"]
    assert caribe.api.get(f"/api/v1/orders/{order}/history/").status_code == 200
    assert andina.api.get(f"/api/v1/orders/{order}/history/").status_code == 404
    assert andina.api.get("/api/v1/orders/summary/").data == []


def test_cannot_reference_other_tenant_records(andina, caribe, foreign):
    items = [{"product": caribe.product.pk, "quantity": 1}]
    assert andina.order(items=items).status_code == 400
    assert andina.order(customer=caribe.customer.pk).status_code == 400
    delivery = {"order": foreign["orders"], "address": "X", "scheduled_date": "2027-01-15"}
    assert andina.api.post("/api/v1/deliveries/", delivery).status_code == 400
    assert caribe.stock() == 8


def test_movements_are_private_and_read_only(andina, caribe):
    caribe.order()
    url = "/api/v1/inventory-movements/"
    assert len(caribe.api.get(url).data["results"]) == 1
    assert andina.api.get(url).data["results"] == []
    assert caribe.api.post(url, {}).status_code == 405


def test_tenant_in_body_is_ignored(andina, caribe):
    body = {"sku": "N", "name": "N", "price": "1.00", "stock": 1, "tenant": caribe.tenant.pk}
    created = andina.api.post("/api/v1/products/", body).data["id"]
    assert andina.api.get(f"/api/v1/products/{created}/").status_code == 200
    assert caribe.api.get(f"/api/v1/products/{created}/").status_code == 404


def test_requires_login_and_tenant(db):
    api = APIClient()
    assert api.get("/api/v1/orders/").status_code == 401
    api.force_authenticate(User.objects.create_user("sin-empresa"))
    assert api.get("/api/v1/orders/").status_code == 403


def test_login_returns_working_token_and_limits_attempts(andina):
    api = APIClient()
    credentials = {"username": "andina", "password": "clave-de-prueba"}
    token = api.post("/api/v1/auth/token/", credentials).data["token"]
    headers = {"Authorization": f"Token {token}"}
    assert api.get("/api/v1/products/", headers=headers).status_code == 200

    wrong = credentials | {"password": "mala"}
    codes = [api.post("/api/v1/auth/token/", wrong).status_code for _ in range(10)]
    assert codes == [400] * 9 + [429]
