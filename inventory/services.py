
from django.db import transaction
from django.utils import timezone

from core.exceptions import DomainError, ExpiredBatch, InsufficientStock

from .models import Stock, StockMovement

def lock_stock(branch, batch, *, create=False):
                                                                                
    qs = Stock.objects.select_for_update(of=("self",)).select_related("batch__medicine")
    if create:
        stock, _ = qs.get_or_create(branch=branch, batch=batch)
        return stock
    return qs.filter(branch=branch, batch=batch).first()

def apply_stock_change(*, stock, change, movement_type, user, invoice=None, note=""):
                                                                                      
    assert transaction.get_connection().in_atomic_block, "apply_stock_change must run inside a transaction"
    if change == 0:
        raise DomainError("Quantity change cannot be zero.", code="zero_change")

    new_quantity = stock.quantity + change
    if new_quantity < 0:
        raise InsufficientStock(
            f"Insufficient stock for {stock.batch}. Available {stock.quantity}, requested {-change}.",
            details={"batch": stock.batch_id, "available": stock.quantity, "requested": -change},
        )

    stock.quantity = new_quantity
    stock.save(update_fields=["quantity", "updated_at"])
    return StockMovement.objects.create(
        branch_id=stock.branch_id,
        batch_id=stock.batch_id,
        movement_type=movement_type,
        quantity_change=change,
        balance_after=new_quantity,
        invoice=invoice,
        note=note,
        created_by=user,
    )

@transaction.atomic
def receive_stock(*, branch, batch, quantity, user, note=""):
                                              
    if quantity <= 0:
        raise DomainError("Quantity received must be positive.", code="invalid_quantity")
    if not batch.medicine.is_active:
        raise DomainError("Cannot restock an inactive medicine.", code="inactive_medicine")
    if batch.expiry_date <= timezone.localdate():
        raise ExpiredBatch("Cannot receive stock for an expired batch.")

    stock = lock_stock(branch, batch, create=True)
    movement = apply_stock_change(
        stock=stock, change=quantity, movement_type=StockMovement.Type.PURCHASE, user=user, note=note
    )
    return stock, movement

@transaction.atomic
def adjust_stock(*, branch, batch, quantity_change, user, reason):
                                                                                                
    if not reason or not reason.strip():
        raise DomainError("A reason is required for stock adjustments.", code="reason_required")
    stock = lock_stock(branch, batch, create=quantity_change > 0)
    if stock is None:
        raise InsufficientStock(
            "This branch holds no stock of that batch.",
            details={"batch": batch.pk, "available": 0, "requested": -quantity_change},
        )
    movement = apply_stock_change(
        stock=stock, change=quantity_change, movement_type=StockMovement.Type.ADJUSTMENT, user=user, note=reason
    )
    return stock, movement
