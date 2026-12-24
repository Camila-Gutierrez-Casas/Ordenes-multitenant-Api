"""Reglas de negocio. Se llaman dentro de una transacción y con la orden ya bloqueada."""

from django.db.models import F
from django.utils import timezone

from orders import audit
from orders.models import Delivery, InventoryMovement, Order, OrderItem, Product
from tenants.api import Conflict


def create_order(*, tenant, user=None, items, **fields):
    """items: lista de {"product": Product, "quantity": int}, sin productos repetidos."""
    quantities = {item["product"].pk: item["quantity"] for item in items}
    # Siempre en el mismo orden (pk), para que dos órdenes no se bloqueen entre sí.
    products = list(
        Product.objects.select_for_update().filter(tenant=tenant, pk__in=quantities).order_by("pk")
    )
    for product in products:
        if product.stock < quantities[product.pk]:
            raise Conflict(f"Stock insuficiente de {product.sku}: quedan {product.stock}.")

    total = sum(product.price * quantities[product.pk] for product in products)
    order = Order.objects.create(tenant=tenant, total=total, **fields)
    OrderItem.objects.bulk_create(
        OrderItem(
            order=order,
            product=product,
            quantity=quantities[product.pk],
            unit_price=product.price,
        )
        for product in products
    )
    for product in products:
        product.stock -= quantities[product.pk]
    Product.objects.bulk_update(products, ["stock"])
    InventoryMovement.objects.bulk_create(
        InventoryMovement(
            tenant=tenant,
            product=product,
            type=InventoryMovement.Type.OUT,
            quantity=quantities[product.pk],
            reference=order.number,
        )
        for product in products
    )

    audit.record(
        order,
        "order.created",
        user,
        total=str(total),
        items=[{"sku": p.sku, "quantity": quantities[p.pk]} for p in products],
    )
    return order


def _restore_stock(order):
    for item in order.items.order_by("product_id"):
        Product.objects.filter(pk=item.product_id).update(stock=F("stock") + item.quantity)
        InventoryMovement.objects.create(
            tenant_id=order.tenant_id,
            product_id=item.product_id,
            type=InventoryMovement.Type.IN,
            quantity=item.quantity,
            reference=order.number,
        )


def _set_status(order, status, user, allowed_from):
    if order.status not in allowed_from:
        raise Conflict(
            f"Una orden {order.get_status_display().lower()} no puede pasar a "
            f"{Order.Status(status).label.lower()}."
        )
    previous, order.status = order.status, status
    order.save(update_fields=["status"])
    audit.record(order, f"order.{status}", user, previous=str(previous))


def confirm_order(order, user=None):
    _set_status(order, Order.Status.CONFIRMED, user, {Order.Status.CREATED})


def cancel_order(order, user=None):
    _set_status(order, Order.Status.CANCELLED, user, {Order.Status.CREATED, Order.Status.CONFIRMED})
    Delivery.objects.filter(order=order).update(status=Delivery.Status.CANCELLED)
    _restore_stock(order)


def update_order(order, user=None, **fields):
    if order.status not in {Order.Status.CREATED, Order.Status.CONFIRMED}:
        raise Conflict("Solo se pueden editar órdenes creadas o confirmadas.")
    for name, value in fields.items():
        setattr(order, name, value)
    order.save(update_fields=list(fields))
    audit.record(order, "order.updated", user, fields=sorted(fields))
    return order


def delete_order(order, user=None):
    if order.status not in {Order.Status.CREATED, Order.Status.CANCELLED}:
        raise Conflict("Solo se pueden eliminar órdenes creadas o canceladas.")
    if order.status == Order.Status.CREATED:
        _restore_stock(order)
    audit.record(order, "order.deleted", user, previous=str(order.status))
    order.delete()


def create_delivery(*, tenant, user=None, order, **fields):
    order = Order.objects.select_for_update().get(pk=order.pk, tenant=tenant)
    if order.status not in {Order.Status.CREATED, Order.Status.CONFIRMED}:
        raise Conflict("Solo se puede programar la entrega de una orden creada o confirmada.")
    delivery = Delivery.objects.create(tenant=tenant, order=order, **fields)
    audit.record(order, "delivery.scheduled", user, date=delivery.scheduled_date.isoformat())
    return delivery


def _require_pending(delivery):
    if delivery.status != Delivery.Status.PENDING:
        raise Conflict("La entrega ya no está pendiente.")


def update_delivery(delivery, user=None, **fields):
    _require_pending(delivery)
    for name, value in fields.items():
        setattr(delivery, name, value)
    delivery.save(update_fields=list(fields))
    audit.record(delivery.order, "delivery.updated", user, fields=sorted(fields))
    return delivery


def delete_delivery(delivery, user=None):
    _require_pending(delivery)
    audit.record(delivery.order, "delivery.deleted", user)
    delivery.delete()


def prepare_delivery(delivery, user=None):
    _require_pending(delivery)
    if delivery.order.status != Order.Status.CONFIRMED:
        raise Conflict("Primero hay que confirmar la orden.")
    delivery.status = Delivery.Status.PROCESSING
    delivery.save(update_fields=["status"])
    audit.record(delivery.order, "delivery.processing", user)


def ship_delivery(delivery, user=None):
    if delivery.status not in {Delivery.Status.PENDING, Delivery.Status.PROCESSING}:
        raise Conflict("Solo se puede enviar una entrega pendiente o en preparación.")
    delivery.status = Delivery.Status.SHIPPED
    delivery.save(update_fields=["status"])
    _set_status(delivery.order, Order.Status.SHIPPED, user, {Order.Status.CONFIRMED})


def complete_delivery(delivery, user=None):
    if delivery.status != Delivery.Status.SHIPPED:
        raise Conflict("Solo se puede completar una entrega en camino.")
    delivery.status = Delivery.Status.DELIVERED
    delivery.delivered_at = timezone.now()
    delivery.save(update_fields=["status", "delivered_at"])
    _set_status(delivery.order, Order.Status.DELIVERED, user, {Order.Status.SHIPPED})
