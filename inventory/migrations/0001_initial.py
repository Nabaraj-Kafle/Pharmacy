                                                

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("branches", "0001_initial"),
        ("medicines", "0001_initial"),
        ("sales", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Stock",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("quantity", models.PositiveIntegerField(default=0)),
                (
                    "reorder_level",
                    models.PositiveIntegerField(
                        default=0, help_text="Alert threshold for low stock."
                    ),
                ),
                (
                    "batch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="stocks",
                        to="medicines.batch",
                    ),
                ),
                (
                    "branch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="stocks",
                        to="branches.branch",
                    ),
                ),
            ],
            options={
                "ordering": ["branch_id", "batch__expiry_date"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("branch", "batch"), name="uniq_stock_branch_batch"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__gte", 0)),
                        name="stock_quantity_non_negative",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="StockMovement",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "movement_type",
                    models.CharField(
                        choices=[
                            ("PURCHASE", "Purchase / Stock in"),
                            ("ADJUSTMENT", "Manual adjustment"),
                            ("SALE", "Sale"),
                            ("SALE_REVERSAL", "Sale cancelled (stock restored)"),
                        ],
                        db_index=True,
                        max_length=20,
                    ),
                ),
                (
                    "quantity_change",
                    models.IntegerField(
                        help_text="Positive = stock in, negative = stock out."
                    ),
                ),
                ("balance_after", models.PositiveIntegerField()),
                ("note", models.CharField(blank=True, max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                (
                    "batch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="stock_movements",
                        to="medicines.batch",
                    ),
                ),
                (
                    "branch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="stock_movements",
                        to="branches.branch",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="stock_movements",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "invoice",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="stock_movements",
                        to="sales.invoice",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [
                    models.Index(
                        fields=["branch", "batch", "created_at"],
                        name="inventory_s_branch__4c9fa0_idx",
                    )
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("quantity_change", 0), _negated=True),
                        name="movement_change_non_zero",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("movement_type", "SALE"), _negated=True),
                            models.Q(
                                ("quantity_change__lt", 0), ("invoice__isnull", False)
                            ),
                            _connector="OR",
                        ),
                        name="sale_movement_is_outflow_with_invoice",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("movement_type", "PURCHASE"), _negated=True),
                            ("quantity_change__gt", 0),
                            _connector="OR",
                        ),
                        name="purchase_movement_is_inflow",
                    ),
                ],
            },
        ),
    ]
