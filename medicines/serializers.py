from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Batch, Category, Medicine

class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "description"]

    def validate_name(self, value):
        qs = Category.objects.filter(name__iexact=value.strip())
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A category with this name already exists.")
        return value.strip()

class BatchSerializer(serializers.ModelSerializer):
    medicine_name = serializers.CharField(source="medicine.name", read_only=True)
                                                                                 
    quantity_available = serializers.IntegerField(read_only=True, default=0)
    is_expired = serializers.SerializerMethodField()

    class Meta:
        model = Batch
        fields = [
            "id", "medicine", "medicine_name", "batch_number", "manufacture_date", "expiry_date",
            "cost_price", "selling_price", "quantity_available", "is_expired", "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_is_expired(self, obj) -> bool:
        return obj.expiry_date <= timezone.localdate()

    def validate_selling_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Selling price cannot be negative.")
        return value

    def validate_cost_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Cost price cannot be negative.")
        return value

    def validate(self, attrs):
        medicine = attrs.get("medicine", getattr(self.instance, "medicine", None))
        batch_number = attrs.get("batch_number", getattr(self.instance, "batch_number", None))
        mfg = attrs.get("manufacture_date", getattr(self.instance, "manufacture_date", None))
        exp = attrs.get("expiry_date", getattr(self.instance, "expiry_date", None))

        if mfg and exp and exp <= mfg:
            raise serializers.ValidationError({"expiry_date": "Expiry date must be after the manufacture date."})
        if self.instance is None and exp and exp <= timezone.localdate():
            raise serializers.ValidationError({"expiry_date": "Cannot register a batch that is already expired."})
        if self.instance is not None and "medicine" in attrs and attrs["medicine"] != self.instance.medicine:
            raise serializers.ValidationError({"medicine": "A batch cannot be moved to a different medicine."})

        dup = Batch.objects.filter(medicine=medicine, batch_number__iexact=batch_number)
        if self.instance:
            dup = dup.exclude(pk=self.instance.pk)
        if medicine and batch_number and dup.exists():
            raise serializers.ValidationError({"batch_number": "This batch number already exists for this medicine."})
        return attrs

class MedicineSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
                                                                         
    total_quantity = serializers.IntegerField(read_only=True, default=0)
    nearest_expiry = serializers.DateField(read_only=True, default=None)

    class Meta:
        model = Medicine
        fields = [
            "id", "name", "generic_name", "category", "category_name", "manufacturer", "unit",
            "description", "requires_prescription", "is_active", "total_quantity", "nearest_expiry",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        name = attrs.get("name", getattr(self.instance, "name", ""))
        manufacturer = attrs.get("manufacturer", getattr(self.instance, "manufacturer", ""))
        qs = Medicine.objects.filter(name__iexact=name, manufacturer__iexact=manufacturer)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError({"name": "This medicine already exists for this manufacturer."})
        return attrs

class MedicineDetailSerializer(MedicineSerializer):                                                                                   
    batches = serializers.SerializerMethodField()

    class Meta(MedicineSerializer.Meta):
        fields = MedicineSerializer.Meta.fields + ["batches"]

    @extend_schema_field(BatchSerializer(many=True))
    def get_batches(self, obj):
        batches = self.context["view"].scoped_batches(obj)
        return BatchSerializer(batches, many=True, context=self.context).data
