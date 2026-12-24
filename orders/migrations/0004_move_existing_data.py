from django.db import migrations


def forwards(apps, schema_editor):
    """Pasa los clientes escritos en cada orden a su tabla y adopta los estados de data.json."""
    Customer = apps.get_model("orders", "Customer")
    Order = apps.get_model("orders", "Order")
    Delivery = apps.get_model("orders", "Delivery")
    for order in Order.objects.filter(customer=None).iterator():
        order.customer, _ = Customer.objects.get_or_create(
            tenant_id=order.tenant_id,
            email=order.customer_email,
            defaults={"name": order.customer_name},
        )
        order.save(update_fields=["customer"])
    Order.objects.filter(status="pending").update(status="created")
    Delivery.objects.filter(status="scheduled").update(status="pending")
    Delivery.objects.filter(status="in_transit").update(status="shipped")


class Migration(migrations.Migration):
    dependencies = [("orders", "0003_customers_and_movements")]

    # Solo se puede revertir sin órdenes: con órdenes, PostgreSQL ya rechaza deshacer la 0005.
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
