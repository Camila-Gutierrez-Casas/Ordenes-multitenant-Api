import pytest
from pymongo.errors import ServerSelectionTimeoutError

from orders import audit
from orders.models import Order


def broken():
    raise ServerSelectionTimeoutError("sin conexión")


def test_history_joins_order_with_events_and_survives_deletion(
    andina, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        order = andina.order().data["id"]
        andina.api.post(f"/api/v1/orders/{order}/cancel/")
    url = f"/api/v1/orders/{order}/history/"
    data = andina.api.get(url).data
    assert data["order"]["status"] == "cancelled"
    assert [event["type"] for event in data["events"]] == ["order.created", "order.cancelled"]
    assert data["events"][0]["user"] == "andina"

    with django_capture_on_commit_callbacks(execute=True):
        andina.api.delete(f"/api/v1/orders/{order}/")
    data = andina.api.get(url).data
    assert data["order"] is None
    assert data["events"][-1]["type"] == "order.deleted"


def test_unknown_order_history_is_404(andina):
    assert andina.api.get("/api/v1/orders/999999/history/").status_code == 404


@pytest.mark.django_db(transaction=True)
def test_failed_order_leaves_no_event(andina):
    assert andina.order(quantity=11).status_code == 409
    assert audit.events().count_documents({}) == 0


@pytest.mark.django_db(transaction=True)
def test_order_is_saved_when_mongo_is_down(andina, monkeypatch, caplog):
    monkeypatch.setattr(audit, "events", broken)
    response = andina.order()
    assert response.status_code == 201
    assert Order.objects.count() == 1
    assert "Evento de auditoría no guardado" in caplog.text
    assert andina.api.get(f"/api/v1/orders/{response.data['id']}/history/").status_code == 503


def test_health(client, db):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200
