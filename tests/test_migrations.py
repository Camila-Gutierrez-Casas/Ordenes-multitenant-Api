import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


@pytest.mark.django_db(transaction=True)
def test_existing_orders_keep_their_customer_and_status():
    latest = MigrationExecutor(connection).loader.graph.leaf_nodes()
    # Se vacía orders y se recrea en la versión anterior, con una orden como las de entonces.
    MigrationExecutor(connection).migrate([("orders", None)])
    try:
        executor = MigrationExecutor(connection)
        executor.migrate([("orders", "0002_initial")])
        old = executor.loader.project_state([("orders", "0002_initial")]).apps
        tenant = old.get_model("tenants", "Tenant").objects.create(slug="vieja", name="Vieja")
        order = old.get_model("orders", "Order").objects.create(
            tenant=tenant,
            number="1",
            customer_name="Cliente",
            customer_email="c@correo.example",
            total=1,
            status="pending",
        )
        MigrationExecutor(connection).migrate(latest)

        from orders.models import Order

        migrated = Order.objects.get(pk=order.pk)
        assert (migrated.customer.email, migrated.status) == ("c@correo.example", "created")
    finally:
        MigrationExecutor(connection).migrate(latest)
