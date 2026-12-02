                                                           
from django.conf import settings
from django.db import models
from django.db.models import F, Q

from core.models import TimeStampedModel

class Invoice(TimeStampedModel):
    class Status(models.TextChoices):
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    invoice_number = models.CharField(max_length=40, unique=True, null=True, blank=True)
    branch = models.ForeignKey("branches.Branch", on_delete=models.PROTECT, related_name="invoices")
    customer_name = models.CharField(max_length=150, blank=True)
    customer_phone = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.COMPLETED, db_index=True)

    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="invoices")

                                                                      
    idempotency_key = models.CharField(max_length=100, null=True, blank=True)
    request_hash = models.CharField(max_length=64, blank=True)

    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="cancelled_invoices"
    )
    cancel_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["created_by", "idempotency_key"],
                condition=Q(idempotency_key__isnull=False),
                name="uniq_invoice_idempotency_key_per_user",
            ),
            models.CheckConstraint(condition=Q(subtotal__gte=0), name="invoice_subtotal_non_negative"),
            models.CheckConstraint(condition=Q(discount__gte=0), name="invoice_discount_non_negative"),
            models.CheckConstraint(condition=Q(discount__lte=F("subtotal")), name="invoice_discount_lte_subtotal"),
            models.CheckConstraint(condition=Q(total=F("subtotal") - F("discount")), name="invoice_total_consistent"),
            models.CheckConstraint(
                condition=(Q(status="CANCELLED") & Q(cancelled_at__isnull=False))
                | (Q(status="COMPLETED") & Q(cancelled_at__isnull=True)),
                name="invoice_cancel_fields_consistent",
            ),
        ]
        indexes = [models.Index(fields=["branch", "created_at"])]

    def __str__(self):
        return self.invoice_number or f"Invoice #{self.pk}"

class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    batch = models.ForeignKey("medicines.Batch", on_delete=models.PROTECT, related_name="invoice_items")
                                  
    medicine_name = models.CharField(max_length=200)
    batch_number = models.CharField(max_length=50)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField()
    line_total = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["invoice", "batch"], name="uniq_invoice_item_batch"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="invoice_item_quantity_positive"),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name="invoice_item_price_non_negative"),
            models.CheckConstraint(
                condition=Q(line_total=F("unit_price") * F("quantity")), name="invoice_item_line_total_consistent"
            ),
        ]

    def __str__(self):
        return f"{self.medicine_name} x{self.quantity}"
