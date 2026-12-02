 
from django.conf import settings
from django.db import models
from django.db.models import Q

from core.models import TimeStampedModel

class Stock(TimeStampedModel):
    branch = models.ForeignKey("branches.Branch", on_delete=models.PROTECT, related_name="stocks")
    batch = models.ForeignKey("medicines.Batch", on_delete=models.PROTECT, related_name="stocks")
    quantity = models.PositiveIntegerField(default=0)
    reorder_level = models.PositiveIntegerField(default=0, help_text="Alert threshold for low stock.")

    class Meta:
        ordering = ["branch_id", "batch__expiry_date"]
        constraints = [
            models.UniqueConstraint(fields=["branch", "batch"], name="uniq_stock_branch_batch"),
            models.CheckConstraint(condition=Q(quantity__gte=0), name="stock_quantity_non_negative"),
        ]

    def __str__(self):
        return f"{self.branch.code} | {self.batch} = {self.quantity}"

class StockMovement(models.Model):
    class Type(models.TextChoices):
        PURCHASE = "PURCHASE", "Purchase / Stock in"
        ADJUSTMENT = "ADJUSTMENT", "Manual adjustment"
        SALE = "SALE", "Sale"
        SALE_REVERSAL = "SALE_REVERSAL", "Sale cancelled (stock restored)"

    branch = models.ForeignKey("branches.Branch", on_delete=models.PROTECT, related_name="stock_movements")
    batch = models.ForeignKey("medicines.Batch", on_delete=models.PROTECT, related_name="stock_movements")
    movement_type = models.CharField(max_length=20, choices=Type.choices, db_index=True)
    quantity_change = models.IntegerField(help_text="Positive = stock in, negative = stock out.")
    balance_after = models.PositiveIntegerField()
    invoice = models.ForeignKey(
        "sales.Invoice", on_delete=models.PROTECT, null=True, blank=True, related_name="stock_movements"
    )
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="stock_movements")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=~Q(quantity_change=0), name="movement_change_non_zero"),
                                                                       
            models.CheckConstraint(
                condition=~Q(movement_type="SALE") | (Q(quantity_change__lt=0) & Q(invoice__isnull=False)),
                name="sale_movement_is_outflow_with_invoice",
            ),
            models.CheckConstraint(
                condition=~Q(movement_type="PURCHASE") | Q(quantity_change__gt=0),
                name="purchase_movement_is_inflow",
            ),
        ]
        indexes = [models.Index(fields=["branch", "batch", "created_at"])]

    def __str__(self):
        return f"{self.movement_type} {self.quantity_change:+d} ({self.branch_id}/{self.batch_id})"
