from decimal import Decimal

from rest_framework import serializers

from branches.models import Branch
from medicines.models import Batch

from .models import Invoice, InvoiceItem

class InvoiceItemInputSerializer(serializers.Serializer):
    batch = serializers.PrimaryKeyRelatedField(queryset=Batch.objects.all())
    quantity = serializers.IntegerField(min_value=1, max_value=10_000)

class InvoiceCreateSerializer(serializers.Serializer):
    branch = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.filter(is_active=True))
    customer_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    customer_phone = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")
    discount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0"), required=False, default=Decimal("0")
    )
    items = InvoiceItemInputSerializer(many=True, allow_empty=False, max_length=100)

class InvoiceItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceItem
        fields = ["id", "batch", "medicine_name", "batch_number", "unit_price", "quantity", "line_total"]
        read_only_fields = fields


class InvoiceSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True, read_only=True)
    branch_code = serializers.CharField(source="branch.code", read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = Invoice
        fields = [
            "id", "invoice_number", "branch", "branch_code", "customer_name", "customer_phone", "status",
            "subtotal", "discount", "total", "items", "created_by", "created_by_username", "created_at",
            "cancelled_at", "cancelled_by", "cancel_reason",
        ]
        read_only_fields = fields

class InvoiceCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)
