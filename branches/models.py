from django.db import models
from django.db.models.functions import Upper

from core.models import TimeStampedModel


class Branch(TimeStampedModel):
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=20, unique=True, help_text="Short unique code, e.g. KTM-01")
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
                                                                                
            models.UniqueConstraint(Upper("name"), name="uniq_branch_name_ci"),
        ]

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.code})"
