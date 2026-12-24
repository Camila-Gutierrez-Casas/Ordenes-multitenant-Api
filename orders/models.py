from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from tenants.models import Tenant


class Product(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    sku = models.CharField(max_length=40)
    name = models.CharField(max_length=160)
    price = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    stock = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "sku"], name="product_sku_per_tenant"),
            models.CheckConstraint(condition=models.Q(price__gt=0), name="product_price_positive"),
        ]

    def __str__(self):
        return self.sku


class Customer(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    name = models.CharField(max_length=160)
    email = models.EmailField()

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "email"], name="customer_email_per_tenant"),
        ]

    def __str__(self):
        return self.name


class Order(models.Model):
    class Status(models.TextChoices):
        CREATED = "created", "Creada"
        CONFIRMED = "confirmed", "Confirmada"
        SHIPPED = "shipped", "Enviada"
        DELIVERED = "delivered", "Entregada"
        CANCELLED = "cancelled", "Cancelada"

    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    number = models.CharField(max_length=40)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status, default=Status.CREATED)
    # Se puede guardar porque los ítems no cambian después de crear la orden.
    total = models.DecimalField(max_digits=18, decimal_places=2)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "number"], name="order_number_per_tenant"),
        ]
        indexes = [
            models.Index(fields=["tenant", "status", "-created_at"], name="order_status_date"),
            models.Index(fields=["tenant", "-created_at", "-id"], name="order_date"),
        ]

    def __str__(self):
        return self.number


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    # Copia del precio: si el producto cambia de precio, la orden vieja no cambia.
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "product"], name="product_once_per_order"),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="quantity_positive"),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.product_id}"


class Delivery(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pendiente"
        PROCESSING = "processing", "En preparación"
        SHIPPED = "shipped", "En camino"
        DELIVERED = "delivered", "Entregada"
        CANCELLED = "cancelled", "Cancelada"

    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="delivery")
    address = models.CharField(max_length=255)
    scheduled_date = models.DateField()
    status = models.CharField(max_length=12, choices=Status, default=Status.PENDING)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["scheduled_date", "id"]

    def __str__(self):
        return f"Entrega de {self.order_id}"


class InventoryMovement(models.Model):
    """Por qué cambió el stock: salidas por órdenes y entradas por cancelaciones."""

    class Type(models.TextChoices):
        IN = "in", "Entrada"
        OUT = "out", "Salida"

    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    type = models.CharField(max_length=3, choices=Type)
    quantity = models.PositiveIntegerField()
    # Número de la orden, o "import-<id>" si viene de data.json.
    reference = models.CharField(max_length=60)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="movement_quantity_positive"
            ),
        ]

    def __str__(self):
        return f"{self.type} {self.quantity} x {self.product_id}"
