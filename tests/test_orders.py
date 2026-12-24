from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import connection

from orders.models import Customer, Order, Product


def act(company, path):
    return company.api.post(f"/api/v1/{path}/")


def schedule(company, order):
    body = {"order": order, "address": "Calle 1", "scheduled_date": "2027-01-15"}
    return company.api.post("/api/v1/deliveries/", body)


def test_product_crud(andina):
    url = "/api/v1/products/"
    created = andina.api.post(url, {"sku": "B-2", "name": "Mouse", "price": "50.00", "stock": 3})
    assert created.status_code == 201
    detail = f"{url}{created.data['id']}/"
    assert andina.api.patch(detail, {"price": "60.00"}).data["price"] == "60.00"
    assert andina.api.delete(detail).status_code == 204
    assert andina.api.get(detail).status_code == 404


def test_product_validation(andina, caribe):
    url = "/api/v1/products/"
    assert andina.api.post(url, {"sku": "X", "name": "X", "price": "0"}).status_code == 400
    # El mismo SKU se repite entre empresas (fixtures), pero no dentro de una.
    assert andina.api.post(url, {"sku": "A-1", "name": "X", "price": "1"}).status_code == 409


def test_product_in_use_cannot_be_deleted(andina):
    andina.order()
    assert andina.api.delete(f"/api/v1/products/{andina.product.pk}/").status_code == 409


def test_create_order_takes_stock_and_freezes_price(andina):
    response = andina.order(quantity=2)
    assert response.status_code == 201
    assert response.data["total"] == "201.00"
    assert andina.stock() == 8

    Product.objects.filter(pk=andina.product.pk).update(price="999.00")
    order = andina.api.get(f"/api/v1/orders/{response.data['id']}/").data
    assert (order["total"], order["items"][0]["unit_price"]) == ("201.00", "100.50")


def test_order_without_stock_changes_nothing(andina):
    response = andina.order(quantity=11)
    assert response.status_code == 409
    assert "Stock insuficiente" in response.data["detail"]
    assert (andina.stock(), Order.objects.count()) == (10, 0)


def test_order_validation(andina):
    item = {"product": andina.product.pk, "quantity": 1}
    assert andina.order(items=[]).status_code == 400
    assert andina.order(items=[item, item]).status_code == 400
    assert andina.order(quantity=0).status_code == 400
    assert andina.order(customer=None).status_code == 400


def test_duplicate_number_does_not_take_stock_twice(andina):
    assert andina.order().status_code == 201
    assert andina.order().status_code == 409
    assert andina.stock() == 8


def test_edit_order(andina):
    url = f"/api/v1/orders/{andina.order().data['id']}/"
    other = andina.api.post(
        "/api/v1/customers/", {"name": "Otro", "email": "otro@correo.example"}
    ).data["id"]
    assert andina.api.patch(url, {"customer": other}).data["customer_name"] == "Otro"
    assert andina.api.patch(url, {"items": []}, format="json").status_code == 400
    assert andina.api.patch(url, {"status": "delivered"}).data["status"] == "created"


def test_cancel_returns_stock_only_once(andina):
    order = andina.order().data["id"]
    act(andina, f"orders/{order}/confirm")
    schedule(andina, order)
    assert act(andina, f"orders/{order}/cancel").data["status"] == "cancelled"
    assert act(andina, f"orders/{order}/cancel").status_code == 409
    assert andina.api.delete(f"/api/v1/orders/{order}/").status_code == 204
    assert andina.stock() == 10
    movements = andina.api.get("/api/v1/inventory-movements/?reference=OC-1").data["results"]
    assert [(m["type"], m["quantity"]) for m in movements] == [("in", 2), ("out", 2)]


def test_delete_order_rules(andina):
    pending = andina.order("OC-1").data["id"]
    confirmed = andina.order("OC-2").data["id"]
    act(andina, f"orders/{confirmed}/confirm")
    assert andina.api.delete(f"/api/v1/orders/{pending}/").status_code == 204
    assert andina.api.delete(f"/api/v1/orders/{confirmed}/").status_code == 409
    assert andina.stock() == 8


def test_full_delivery_flow(andina):
    order = andina.order().data["id"]
    delivery = schedule(andina, order).data["id"]
    assert act(andina, f"deliveries/{delivery}/prepare").status_code == 409  # Sin confirmar
    assert act(andina, f"deliveries/{delivery}/ship").status_code == 409
    act(andina, f"orders/{order}/confirm")
    assert schedule(andina, order).status_code == 400  # Ya tiene entrega

    url = f"/api/v1/deliveries/{delivery}/"
    assert andina.api.patch(url, {"address": "Calle 2"}).data["address"] == "Calle 2"
    assert act(andina, f"deliveries/{delivery}/complete").status_code == 409
    assert act(andina, f"deliveries/{delivery}/prepare").data["status"] == "processing"
    assert act(andina, f"deliveries/{delivery}/ship").data["status"] == "shipped"
    assert act(andina, f"orders/{order}/cancel").status_code == 409
    assert andina.api.delete(url).status_code == 409
    done = act(andina, f"deliveries/{delivery}/complete").data
    assert done["status"] == "delivered" and done["delivered_at"]
    assert andina.api.get(f"/api/v1/orders/{order}/").data["status"] == "delivered"


def test_filters_and_summary(andina):
    andina.order("OC-1", quantity=1)
    hotel = Customer.objects.create(
        tenant=andina.tenant, name="Hotel Brisa", email="hotel@correo.example"
    )
    second = andina.order("OC-2", quantity=3, customer=hotel.pk).data["id"]
    act(andina, f"orders/{second}/confirm")

    def numbers(query):
        results = andina.api.get(f"/api/v1/orders/?{query}").data["results"]
        return [order["number"] for order in results]

    assert numbers("") == ["OC-2", "OC-1"]
    assert numbers("status=confirmed") == ["OC-2"]
    assert numbers("customer=brisa&min_total=200&sku=A-1") == ["OC-2"]
    assert numbers("created_from=2999-01-01") == []
    assert andina.api.get("/api/v1/orders/?status=nada").status_code == 400
    assert andina.api.get("/api/v1/orders/summary/").data == [
        {"status": "confirmed", "orders": 1, "amount": "301.50"},
        {"status": "created", "orders": 1, "amount": "100.50"},
    ]


@pytest.mark.parametrize("count", [1, 5])
def test_order_list_uses_constant_queries(andina, count, django_assert_num_queries):
    for index in range(count):
        andina.order(f"OC-{index}", quantity=1)
    # Conteo, órdenes, ítems y productos, más abrir y cerrar la transacción.
    with django_assert_num_queries(6):
        assert len(andina.api.get("/api/v1/orders/").data["results"]) == count


@pytest.mark.django_db(transaction=True)
def test_two_buyers_cannot_take_the_last_unit(andina):
    Product.objects.filter(pk=andina.product.pk).update(stock=1)
    start = Barrier(2, timeout=10)

    def buy(number):
        try:
            start.wait()
            return andina.order(number, quantity=1).status_code
        finally:
            connection.close()

    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(buy, ["OC-1", "OC-2"]))
    assert codes == [201, 409]
    assert andina.stock() == 0
