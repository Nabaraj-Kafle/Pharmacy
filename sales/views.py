from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from core.permissions import ADMIN_ROLES, ALL_ROLES, RolePermission
from core.scoping import BranchScopedQuerysetMixin, ensure_branch_access

from . import services
from .models import Invoice
from .serializers import InvoiceCancelSerializer, InvoiceCreateSerializer, InvoiceSerializer

IDEMPOTENCY_HEADER = OpenApiParameter(
    "Idempotency-Key",
    str,
    location=OpenApiParameter.HEADER,
    required=False,
    description=(
        "Unique key per checkout attempt (e.g. a UUID). Retrying with the same key returns the "
        "original invoice (200) instead of creating a duplicate sale. Reusing a key with a different "
        "body returns 409."
    ),
)

class InvoiceViewSet(
    BranchScopedQuerysetMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
   
    queryset = Invoice.objects.select_related("branch", "created_by").prefetch_related("items")
    serializer_class = InvoiceSerializer
    permission_classes = [RolePermission]
    read_roles = ALL_ROLES
    write_roles = ALL_ROLES
    action_roles = {"cancel": ADMIN_ROLES}

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if branch := params.get("branch"):
            qs = qs.filter(branch_id=branch)
        if st := params.get("status"):
            qs = qs.filter(status=st.upper())
        if date_from := params.get("date_from"):
            qs = qs.filter(created_at__date__gte=date_from)
        if date_to := params.get("date_to"):
            qs = qs.filter(created_at__date__lte=date_to)
        return qs

    @extend_schema(
        parameters=[
            OpenApiParameter("branch", int),
            OpenApiParameter("status", str, enum=["COMPLETED", "CANCELLED"]),
            OpenApiParameter("date_from", str, description="YYYY-MM-DD"),
            OpenApiParameter("date_to", str, description="YYYY-MM-DD"),
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(
        request=InvoiceCreateSerializer,
        responses={201: InvoiceSerializer, 200: InvoiceSerializer},
        parameters=[IDEMPOTENCY_HEADER],
    )
    def create(self, request, *args, **kwargs):
        ser = InvoiceCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        ensure_branch_access(request.user, data["branch"])

        key = request.headers.get("Idempotency-Key")
        if key is not None:
            key = key.strip()
            if not key or len(key) > 100:
                raise ValidationError({"Idempotency-Key": "Must be 1-100 characters."})

        invoice, created = services.create_invoice(user=request.user, idempotency_key=key, **data)
        invoice = Invoice.objects.select_related("branch", "created_by").prefetch_related("items").get(pk=invoice.pk)
        response = Response(
            InvoiceSerializer(invoice).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )
        if not created:
            response["Idempotent-Replayed"] = "true"
        return response

    @extend_schema(request=InvoiceCancelSerializer, responses={200: InvoiceSerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
                                                                                                          
        invoice = self.get_object()                                                    
        ser = InvoiceCancelSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.cancel_invoice(invoice_id=invoice.pk, user=request.user, reason=ser.validated_data["reason"])
        return Response(InvoiceSerializer(self.get_queryset().get(pk=invoice.pk)).data)
