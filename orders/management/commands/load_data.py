import json
import os
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework.exceptions import APIException

from orders import services
from orders.models import Order, Product
from tenants.models import Tenant, User


class Command(BaseCommand):
    help = "Carga data.json. Todo o nada, y se puede repetir sin duplicar ni pisar datos."

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", default=settings.BASE_DIR / "data" / "data.json")

    def handle(self, *args, path, **options):
        self.created = {"empresas": 0, "usuarios": 0, "productos": 0, "órdenes": 0}
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            with transaction.atomic():
                for row in data["tenants"]:
                    self.load_tenant(row)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise CommandError(f"Archivo inválido, no se cargó nada: {exc!r}") from exc
        except (ValidationError, APIException, Product.DoesNotExist) as exc:
            raise CommandError(f"Datos inválidos, no se cargó nada: {exc}") from exc
        summary = ", ".join(f"{count} {name}" for name, count in self.created.items())
        self.stdout.write(self.style.SUCCESS(f"Creados: {summary}."))

    def load_tenant(self, row):
        tenant = Tenant.objects.filter(slug=row["slug"]).first()
        if tenant is None:
            tenant = self.save(Tenant(slug=row["slug"], name=row["name"]), "empresas")
        for username in row.get("users", []):
            if not User.objects.filter(username=username).exists():
                user = User(username=username, tenant=tenant)
                # Sin DEMO_PASSWORD el usuario se crea, pero no puede iniciar sesión.
                user.set_password(os.getenv("DEMO_PASSWORD") or None)
                self.save(user, "usuarios")
        for item in row.get("products", []):
            if not Product.objects.filter(tenant=tenant, sku=item["sku"]).exists():
                self.save(Product(tenant=tenant, **item), "productos")
        for item in row.get("orders", []):
            if not Order.objects.filter(tenant=tenant, number=item["number"]).exists():
                self.load_order(tenant, item)

    def save(self, instance, kind):
        instance.full_clean()
        instance.save()
        self.created[kind] += 1
        return instance

    def load_order(self, tenant, row):
        """Usa los mismos servicios que la API: aplica las reglas y genera el historial."""
        order = services.create_order(
            tenant=tenant,
            number=row["number"],
            customer_name=row["customer_name"],
            customer_email=row["customer_email"],
            items=[
                {
                    "product": Product.objects.get(tenant=tenant, sku=item["sku"]),
                    "quantity": item["quantity"],
                }
                for item in row["items"]
            ],
        )
        if row.get("confirmed") or row.get("delivery"):
            services.confirm_order(order)
        if delivery := row.get("delivery"):
            services.create_delivery(
                tenant=tenant,
                order=order,
                address=delivery["address"],
                scheduled_date=date.fromisoformat(delivery["scheduled_date"]),
            )
        self.created["órdenes"] += 1
