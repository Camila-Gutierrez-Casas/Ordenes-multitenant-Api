import django_filters as filters

from orders.models import Delivery, Order, Product


class ProductFilter(filters.FilterSet):
    name = filters.CharFilter(lookup_expr="icontains")
    max_stock = filters.NumberFilter(field_name="stock", lookup_expr="lte")

    class Meta:
        model = Product
        fields = ["sku"]


class OrderFilter(filters.FilterSet):
    customer = filters.CharFilter(field_name="customer_name", lookup_expr="icontains")
    created_from = filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    created_to = filters.DateFilter(field_name="created_at", lookup_expr="date__lte")
    min_total = filters.NumberFilter(field_name="total", lookup_expr="gte")
    max_total = filters.NumberFilter(field_name="total", lookup_expr="lte")
    sku = filters.CharFilter(field_name="items__product__sku")

    class Meta:
        model = Order
        fields = ["status", "number"]


class DeliveryFilter(filters.FilterSet):
    class Meta:
        model = Delivery
        fields = ["status", "order", "scheduled_date"]
