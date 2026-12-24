import json
import os
from collections import Counter
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from orders import audit
from orders.models import Customer, Delivery, InventoryMovement, Order, OrderItem, Product
from tenants.models import Tenant, User


class Command(BaseCommand):
    help = "Carga data.json. Todo o nada, y se puede repetir sin duplicar ni pisar datos."

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", default=settings.BASE_DIR / "data" / "data.json")

    def handle(self, *args, path, **options):
        self.created = Counter()
        self.warnings = []
        try:
            # utf-8-sig acepta el archivo con o sin la marca BOM que agrega Windows.
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            with transaction.atomic():
                self.load(data)
        except KeyError as exc:
            raise CommandError(f"Falta un campo o una referencia, no se cargó nada: {exc}") from exc
        except (OSError, ValueError, TypeError, ArithmeticError, ValidationError) as exc:
            raise CommandError(f"Datos inválidos, no se cargó nada: {exc}") from exc
        for warning in self.warnings:
            self.stdout.write(self.style.WARNING(f"Aviso: {warning}"))
        summary = ", ".join(f"{count} {kind}" for kind, count in self.created.items())
        self.stdout.write(self.style.SUCCESS(f"Creados: {summary or 'nada nuevo'}."))

    def load(self, data):
        """Las claves son (empresa, id): una referencia a datos de otra empresa falla."""
        tenants, products, customers, orders = {}, {}, {}, {}
        for row in data["tenants"]:
            tenants[row["id"]] = self.get_or_create(
                "empresas", Tenant, {"slug": row["id"]}, name=row["name"]
            )
            self.create_demo_user(tenants[row["id"]])
        for row in data["products"]:
            products[row["tenant_id"], row["id"]] = self.get_or_create(
                "productos",
                Product,
                {"tenant": tenants[row["tenant_id"]], "sku": row["sku"]},
                name=row["name"],
                price=row["price"],
                stock=row["stock"],
            )
        for row in data["customers"]:
            customers[row["tenant_id"], row["id"]] = self.get_or_create(
                "clientes",
                Customer,
                {"tenant": tenants[row["tenant_id"]], "email": row["email"]},
                name=row["name"],
            )

        delivery_status = {(r["tenant_id"], r["order_id"]): r["status"] for r in data["deliveries"]}
        for row in data["orders"]:
            key = (row["tenant_id"], row["id"])
            orders[key] = self.load_order(
                row, tenants[key[0]], customers, products, delivery_status.get(key)
            )
        for row in data["deliveries"]:
            self.get_or_create(
                "entregas",
                Delivery,
                {"order": orders[row["tenant_id"], row["order_id"]]},
                tenant=tenants[row["tenant_id"]],
                address=row["address"],
                scheduled_date=row["scheduled_date"],
                status=row["status"],
                delivered_at=row["delivered_at"],
            )
        for row in data["inventory_movements"]:
            self.get_or_create(
                "movimientos",
                InventoryMovement,
                {"tenant": tenants[row["tenant_id"]], "reference": f"import-{row['id']}"},
                product=products[row["tenant_id"], row["product_id"]],
                type=row["type"],
                quantity=row["quantity"],
                created_at=row["created_at"],
            )

    def get_or_create(self, kind, model, lookup, **values):
        """Como el de Django, pero valida antes de guardar."""
        instance = model.objects.filter(**lookup).first()
        if instance is None:
            instance = model(**lookup, **values)
            instance.full_clean()
            instance.save()
            self.created[kind] += 1
        return instance

    def create_demo_user(self, tenant):
        """data.json no trae usuarios: crea uno por empresa solo si hay DEMO_PASSWORD."""
        password = os.getenv("DEMO_PASSWORD")
        if password and not User.objects.filter(username=tenant.slug).exists():
            User.objects.create_user(tenant.slug, password=password, tenant=tenant)
            self.created["usuarios"] += 1

    def load_order(self, row, tenant, customers, products, delivery_status):
        """Guarda la orden como ya ocurrió: con su fecha y precios, y sin descontar stock."""
        number = str(row["id"])
        existing = Order.objects.filter(tenant=tenant, number=number).first()
        if existing:
            return existing
        if not row["items"]:
            raise ValueError(f"La orden {number} no tiene productos.")

        status = row["status"]
        if delivery_status in {"shipped", "delivered"} and status != delivery_status:
            self.warnings.append(
                f"la orden {number} venía '{status}', pero su entrega está '{delivery_status}'; "
                f"se guarda como '{delivery_status}'."
            )
            status = delivery_status

        order = self.get_or_create(
            "órdenes",
            Order,
            {"tenant": tenant, "number": number},
            customer=customers[row["tenant_id"], row["customer_id"]],
            status=status,
            created_at=row["created_at"],
            total=sum(Decimal(str(i["unit_price"])) * i["quantity"] for i in row["items"]),
        )
        for item in row["items"]:
            line = OrderItem(
                order=order,
                product=products[row["tenant_id"], item["product_id"]],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
            )
            line.full_clean()
            line.save()
        audit.record(order, "order.imported", status=status, source_status=row["status"])
        return order
