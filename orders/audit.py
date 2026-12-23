"""Historial de eventos de las órdenes en MongoDB."""

import logging
from datetime import UTC, datetime
from functools import lru_cache, partial

from django.conf import settings
from django.db import transaction
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)
HISTORY_LIMIT = 200


@lru_cache
def _collection(uri, database):
    client = MongoClient(uri, serverSelectionTimeoutMS=2000, tz_aware=True)
    collection = client[database]["order_events"]
    collection.create_index([("tenant_id", ASCENDING), ("order_id", ASCENDING), ("at", DESCENDING)])
    return collection


def events():
    return _collection(settings.MONGO_URI, settings.MONGO_DB)


def _write(event):
    try:
        events().insert_one(event)
    except PyMongoError:
        # La orden ya está guardada; el evento queda en el log para poder recuperarlo.
        logger.exception("Evento de auditoría no guardado: %s", event)


def record(order, event_type, user=None, **data):
    """Registra el evento solo si la transacción de PostgreSQL termina bien."""
    event = {
        "tenant_id": order.tenant_id,
        "order_id": order.pk,
        "order_number": order.number,
        "type": event_type,
        "user": user.username if user else "system",
        "at": datetime.now(UTC),
        "data": data,
    }
    transaction.on_commit(partial(_write, event))


def history(tenant_id, order_id):
    """Los eventos más recientes de una orden, del más antiguo al más nuevo."""
    cursor = (
        events()
        .find({"tenant_id": tenant_id, "order_id": order_id}, {"_id": 0, "tenant_id": 0})
        .sort("at", DESCENDING)
        .limit(HISTORY_LIMIT)
    )
    return list(cursor)[::-1]
