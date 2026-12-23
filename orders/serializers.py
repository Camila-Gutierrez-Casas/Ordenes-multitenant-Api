from rest_framework import serializers

from orders import services
from orders.models import Delivery, Order, OrderItem, Product
from tenants.api import TenantRelatedField


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "sku", "name", "price", "stock"]


class OrderItemSerializer(serializers.ModelSerializer):
    product = TenantRelatedField(queryset=Product.objects.all())
    sku = serializers.CharField(source="product.sku", read_only=True)
    quantity = serializers.IntegerField(min_value=1, max_value=1_000_000)

    class Meta:
        model = OrderItem
        fields = ["product", "sku", "quantity", "unit_price"]
        read_only_fields = ["unit_price"]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, required=False, max_length=100)

    class Meta:
        model = Order
        fields = [
            "id",
            "number",
            "customer_name",
            "customer_email",
            "status",
            "total",
            "created_at",
            "items",
        ]
        read_only_fields = ["status", "total", "created_at"]

    def validate(self, attrs):
        if self.instance:
            for name in ("items", "number"):
                if name in attrs:
                    raise serializers.ValidationError(
                        {name: "No se puede cambiar; cancela la orden y crea otra."}
                    )
        elif not attrs.get("items"):
            raise serializers.ValidationError({"items": "La orden necesita al menos un producto."})
        else:
            products = [item["product"].pk for item in attrs["items"]]
            if len(products) != len(set(products)):
                raise serializers.ValidationError({"items": "Hay productos repetidos."})
        return attrs

    def create(self, validated_data):
        return services.create_order(user=self.context["request"].user, **validated_data)

    def update(self, instance, validated_data):
        return services.update_order(instance, self.context["request"].user, **validated_data)


class DeliverySerializer(serializers.ModelSerializer):
    order = TenantRelatedField(queryset=Order.objects.all())

    class Meta:
        model = Delivery
        fields = ["id", "order", "address", "scheduled_date", "status", "delivered_at"]
        read_only_fields = ["status", "delivered_at"]

    def validate_order(self, order):
        if self.instance:
            if order != self.instance.order:
                raise serializers.ValidationError("No se puede mover la entrega a otra orden.")
        elif Delivery.objects.filter(order=order).exists():
            raise serializers.ValidationError("La orden ya tiene una entrega.")
        return order

    def create(self, validated_data):
        return services.create_delivery(user=self.context["request"].user, **validated_data)

    def update(self, instance, validated_data):
        validated_data.pop("order", None)
        return services.update_delivery(instance, self.context["request"].user, **validated_data)
