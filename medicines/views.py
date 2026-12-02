from django.db.models import Min, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import filters, viewsets

from accounts.models import Role
from core.permissions import ADMIN_ROLES, ALL_ROLES, RolePermission

from .models import Batch, Category, Medicine
from .serializers import BatchSerializer, CategorySerializer, MedicineDetailSerializer, MedicineSerializer


def stock_filter(user, prefix):                                                                                                                         
    if user.is_super_admin:
        return Q()
    return Q(**{f"{prefix}__branch__in": user.branch_ids})

class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [RolePermission]
    read_roles = ALL_ROLES
    write_roles = ADMIN_ROLES
    action_roles = {"destroy": {Role.SUPER_ADMIN}}
    filter_backends = [filters.SearchFilter]
    search_fields = ["name"]

class MedicineViewSet(viewsets.ModelViewSet):
                                                                                                                                                                                                                            
    queryset = Medicine.objects.all()                                            
    permission_classes = [RolePermission]
    read_roles = ALL_ROLES
    write_roles = ADMIN_ROLES
    action_roles = {"destroy": {Role.SUPER_ADMIN}}
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "generic_name", "manufacturer", "category__name"]
    ordering_fields = ["name", "created_at"]

    def get_serializer_class(self):
        return MedicineDetailSerializer if self.action == "retrieve" else MedicineSerializer

    def get_queryset(self):
        user = self.request.user
        in_scope = stock_filter(user, "batches__stocks")
        today = timezone.localdate()
        qs = (
            Medicine.objects.select_related("category")
            .annotate(
                total_quantity=Coalesce(Sum("batches__stocks__quantity", filter=in_scope), Value(0)),
                nearest_expiry=Min(
                    "batches__expiry_date",
                    filter=in_scope & Q(batches__stocks__quantity__gt=0, batches__expiry_date__gt=today),
                ),
            )
            .order_by("name")
        )
        params = self.request.query_params
        if category := params.get("category"):
            qs = qs.filter(category_id=category)
        if (active := params.get("is_active")) is not None:
            qs = qs.filter(is_active=active.lower() in ("1", "true", "yes"))
        return qs

    def scoped_batches(self, medicine):
        in_scope = stock_filter(self.request.user, "stocks")
        return medicine.batches.annotate(
            quantity_available=Coalesce(Sum("stocks__quantity", filter=in_scope), Value(0))
        ).order_by("expiry_date")

class BatchViewSet(viewsets.ModelViewSet):
    queryset = Batch.objects.all()                                            
    serializer_class = BatchSerializer
    permission_classes = [RolePermission]
    read_roles = ALL_ROLES
    write_roles = ADMIN_ROLES
    action_roles = {"destroy": {Role.SUPER_ADMIN}}
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["batch_number", "medicine__name"]
    ordering_fields = ["expiry_date", "created_at"]

    def get_queryset(self):
        user = self.request.user
        qs = Batch.objects.select_related("medicine").annotate(
            quantity_available=Coalesce(Sum("stocks__quantity", filter=stock_filter(user, "stocks")), Value(0))
        )
        params = self.request.query_params
        if medicine := params.get("medicine"):
            qs = qs.filter(medicine_id=medicine)
        if params.get("expired") in ("true", "1"):
            qs = qs.filter(expiry_date__lte=timezone.localdate())
        elif params.get("expired") in ("false", "0"):
            qs = qs.filter(expiry_date__gt=timezone.localdate())
        return qs
