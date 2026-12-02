from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from branches.models import Branch

from .models import Role, User


class BranchMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ["id", "name", "code"]


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, style={"input_type": "password"})
    branches = serializers.PrimaryKeyRelatedField(many=True, queryset=Branch.objects.all(), required=False)
    branch_details = BranchMiniSerializer(source="branches", many=True, read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "first_name", "last_name", "role",
            "branches", "branch_details", "is_active", "password", "date_joined",
        ]
        read_only_fields = ["id", "date_joined"]

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate(self, attrs):
        request_user = self.context["request"].user
        is_create = self.instance is None

        if is_create and not attrs.get("password"):
            raise serializers.ValidationError({"password": "This field is required."})

        role = attrs.get("role", getattr(self.instance, "role", Role.STAFF))
        branches = attrs.get("branches")
        if branches is None and self.instance is not None:
            branches = list(self.instance.branches.all())
        branches = branches or []

        if role != Role.SUPER_ADMIN and not branches:
            raise serializers.ValidationError({"branches": "Branch Admin and Staff users must be assigned to at least one branch."})

        if not request_user.is_super_admin:
            if role != Role.STAFF:
                raise serializers.ValidationError({"role": "Branch Admins can only create or manage Staff users."})
            outside = [b.pk for b in branches if b.pk not in request_user.branch_ids]
            if outside:
                raise serializers.ValidationError({"branches": f"You cannot assign users to branches you do not manage: {outside}"})
        return attrs

    def create(self, validated_data):
        branches = validated_data.pop("branches", [])
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        user.branches.set(branches)
        return user

    def update(self, instance, validated_data):
        branches = validated_data.pop("branches", None)
        password = validated_data.pop("password", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        instance.save()
        if branches is not None:
            instance.branches.set(branches)
        return instance

class MeSerializer(serializers.ModelSerializer):
    branches = BranchMiniSerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "role", "branches"]
        read_only_fields = fields
