from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import Branch


class BranchSerializer(serializers.ModelSerializer):
    code = serializers.CharField(
        max_length=20,
        validators=[UniqueValidator(queryset=Branch.objects.all(), lookup="iexact", message="Branch code already exists.")],
    )

    class Meta:
        model = Branch
        fields = ["id", "name", "code", "address", "phone", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_name(self, value):
        qs = Branch.objects.filter(name__iexact=value.strip())
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A branch with this name already exists.")
        return value.strip()
