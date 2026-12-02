from django.utils import timezone
from rest_framework import serializers

from branches.models import Branch
from medicines.models import Batch

from .models import Stock, StockMovement

class StockSerializer(serializers.ModelSerializer):
    branch_code = serializers.CharField(source="branch.code", read_only=True)
    medicine = serializers.IntegerField(source="batch.medicine_id", read_only=True)
    medicine_name = serializers.CharField(source="batch.medicine.name", read_only=True)
    batch_number = serializers.CharField(source="batch.batch_number", read_only=True)
    expiry_date = serializers.DateField(source="batch.expiry_date", read_only=True)
    selling_price = serializers.DecimalField(source="batch.selling_price", max_digits=12, decimal_places=2, read_only=True)
    is_expired = serializers.SerializerMethodField()
    is_low_stock = serializers.SerializerMethodField()

    class Meta:
        model = Stock
        fields = [
            "id", "branch", "branch_code", "batch", "batch_number", "medicine", "medicine_name",
            "expiry_date", "selling_price", "quantity", "reorder_level", "is_expired", "is_low_stock", "updated_at",
        ]
                                                                                             
        read_only_fields = fields

    def get_is_expired(self, obj) -> bool:
        return obj.batch.expiry_date <= timezone.localdate()

    def get_is_low_stock(self, obj) -> bool:
        return obj.quantity <= obj.reorder_level

class StockReceiveSerializer(serializers.Serializer):
    branch = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.filter(is_active=True))
    batch = serializers.PrimaryKeyRelatedField(queryset=Batch.objects.select_related("medicine"))
    quantity = serializers.IntegerField(min_value=1, max_value=1_000_000)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")

class StockAdjustSerializer(serializers.Serializer):
    branch = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.filter(is_active=True))
    batch = serializers.PrimaryKeyRelatedField(queryset=Batch.objects.select_related("medicine"))
    quantity_change = serializers.IntegerField(
        min_value=-1_000_000, max_value=1_000_000, help_text="Signed: positive adds stock, negative removes it."
    )
    reason = serializers.CharField(max_length=255)

    def validate_quantity_change(self, value):
        if value == 0:
            raise serializers.ValidationError("Quantity change cannot be zero.")
        return value

class ReorderLevelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Stock
        fields = ["reorder_level"]

class StockMovementSerializer(serializers.ModelSerializer):
    branch_code = serializers.CharField(source="branch.code", read_only=True)
    batch_number = serializers.CharField(source="batch.batch_number", read_only=True)
    medicine_name = serializers.CharField(source="batch.medicine.name", read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = StockMovement
        fields = [
            "id", "branch", "branch_code", "batch", "batch_number", "medicine_name", "movement_type",
            "quantity_change", "balance_after", "invoice", "note", "created_by", "created_by_username", "created_at",
        ]
        read_only_fields = fields

class StockChangeResultSerializer(serializers.Serializer):
                                                                          

    stock = StockSerializer()
    movement = StockMovementSerializer()
