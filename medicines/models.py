
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from core.models import TimeStampedModel

class Category(TimeStampedModel):
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"
        constraints = [models.UniqueConstraint(Lower("name"), name="uniq_category_name_ci")]

    def __str__(self):
        return self.name

class Medicine(TimeStampedModel):
    class Unit(models.TextChoices):
        TABLET = "TABLET", "Tablet"
        CAPSULE = "CAPSULE", "Capsule"
        BOTTLE = "BOTTLE", "Bottle"
        STRIP = "STRIP", "Strip"
        VIAL = "VIAL", "Vial"
        TUBE = "TUBE", "Tube"
        PIECE = "PIECE", "Piece"

    name = models.CharField(max_length=200)
    generic_name = models.CharField(max_length=200, blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="medicines")
    manufacturer = models.CharField(max_length=200, blank=True)
    unit = models.CharField(max_length=20, choices=Unit.choices, default=Unit.TABLET)
    description = models.TextField(blank=True)
    requires_prescription = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, help_text="Inactive medicines cannot be sold or restocked.")

    class Meta:
        ordering = ["name"]
        constraints = [
                                                                                
            models.UniqueConstraint(Lower("name"), Lower("manufacturer"), name="uniq_medicine_name_manufacturer_ci"),
        ]
        indexes = [models.Index(fields=["category", "is_active"])]

    def __str__(self):
        return self.name

class Batch(TimeStampedModel):
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name="batches")
    batch_number = models.CharField(max_length=50)
    manufacture_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(db_index=True)
    cost_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    selling_price = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["expiry_date", "id"]
        verbose_name_plural = "batches"
        constraints = [
            models.UniqueConstraint(fields=["medicine", "batch_number"], name="uniq_batch_per_medicine"),
            models.CheckConstraint(condition=Q(selling_price__gte=0), name="batch_selling_price_non_negative"),
            models.CheckConstraint(condition=Q(cost_price__gte=0), name="batch_cost_price_non_negative"),
            models.CheckConstraint(
                condition=Q(manufacture_date__isnull=True) | Q(expiry_date__gt=F("manufacture_date")),
                name="batch_expiry_after_manufacture",
            ),
        ]

    def __str__(self):
        return f"{self.medicine.name} / {self.batch_number}"
