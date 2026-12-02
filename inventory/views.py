from django.db.models import F
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.permissions import ADMIN_ROLES, ALL_ROLES, RolePermission
from core.scoping import BranchScopedQuerysetMixin, ensure_branch_access

from . import services
from .models import Stock, StockMovement
from .serializers import (
    ReorderLevelSerializer,
    StockAdjustSerializer,
    StockChangeResultSerializer,
    StockMovementSerializer,
    StockReceiveSerializer,
    StockSerializer,
)

BRANCH_PARAMS = [
    OpenApiParameter("branch", int, description="Filter by branch id"),
    OpenApiParameter("medicine", int, description="Filter by medicine id"),
    OpenApiParameter("batch", int, description="Filter by batch id"),
]


def apply_common_filters(qs, params):
    for key in ("branch", "batch"):
        if value := params.get(key):
            qs = qs.filter(**{f"{key}_id": value})
    if medicine := params.get("medicine"):
        qs = qs.filter(batch__medicine_id=medicine)
    return qs


@extend_schema(parameters=BRANCH_PARAMS + [
    OpenApiParameter("low_stock", bool, description="Only rows at or below reorder level"),
    OpenApiParameter("in_stock", bool, description="Only rows with quantity > 0"),
    OpenApiParameter("expired", bool, description="Only expired (true) / non-expired (false) batches"),
])
class StockViewSet(BranchScopedQuerysetMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):

    queryset = Stock.objects.select_related("branch", "batch__medicine")
    serializer_class = StockSerializer
    permission_classes = [RolePermission]
    read_roles = ALL_ROLES
    write_roles = ADMIN_ROLES

    def get_queryset(self):
        qs = apply_common_filters(super().get_queryset(), self.request.query_params)
        params = self.request.query_params
        if params.get("in_stock") in ("true", "1"):
            qs = qs.filter(quantity__gt=0)
        if params.get("expired") in ("true", "1"):
            qs = qs.filter(batch__expiry_date__lte=timezone.localdate())
        elif params.get("expired") in ("false", "0"):
            qs = qs.filter(batch__expiry_date__gt=timezone.localdate())
        if params.get("low_stock") in ("true", "1"):
            qs = qs.filter(quantity__lte=F("reorder_level"))
        return qs

    def _change_response(self, stock, movement, status_code):
        stock = Stock.objects.select_related("branch", "batch__medicine").get(pk=stock.pk)
        data = StockChangeResultSerializer({"stock": stock, "movement": movement}).data
        return Response(data, status=status_code)

    @extend_schema(request=StockReceiveSerializer, responses={201: StockChangeResultSerializer}, parameters=[])
    @action(detail=False, methods=["post"])
    def receive(self, request):
                                                                                           
        ser = StockReceiveSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ensure_branch_access(request.user, ser.validated_data["branch"])
        stock, movement = services.receive_stock(user=request.user, **ser.validated_data)
        return self._change_response(stock, movement, status.HTTP_201_CREATED)

    @extend_schema(request=StockAdjustSerializer, responses={200: StockChangeResultSerializer}, parameters=[])
    @action(detail=False, methods=["post"])
    def adjust(self, request):
                                                                                                               
        ser = StockAdjustSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ensure_branch_access(request.user, ser.validated_data["branch"])
        stock, movement = services.adjust_stock(user=request.user, **ser.validated_data)
        return self._change_response(stock, movement, status.HTTP_200_OK)

    @extend_schema(request=ReorderLevelSerializer, responses={200: StockSerializer}, parameters=[])
    @action(detail=True, methods=["patch"], url_path="reorder-level")
    def reorder_level(self, request, pk=None):
                                                                              
        stock = self.get_object()
        ser = ReorderLevelSerializer(stock, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(StockSerializer(stock).data)

@extend_schema(parameters=BRANCH_PARAMS + [OpenApiParameter("movement_type", str), OpenApiParameter("invoice", int)])
class StockMovementViewSet(BranchScopedQuerysetMixin, viewsets.ReadOnlyModelViewSet):
                                                                           
    queryset = StockMovement.objects.select_related("branch", "batch__medicine", "created_by")
    serializer_class = StockMovementSerializer
    permission_classes = [RolePermission]
    read_roles = ALL_ROLES

    def get_queryset(self):
        qs = apply_common_filters(super().get_queryset(), self.request.query_params)
        params = self.request.query_params
        if mt := params.get("movement_type"):
            qs = qs.filter(movement_type=mt.upper())
        if inv := params.get("invoice"):
            qs = qs.filter(invoice_id=inv)
        return qs
