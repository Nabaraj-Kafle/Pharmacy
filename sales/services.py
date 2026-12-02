import hashlib
import json
from collections import OrderedDict
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from core.exceptions import DomainError, IdempotencyConflict, InsufficientStock, InvalidStateTransition
from inventory.models import Stock, StockMovement
from inventory.services import apply_stock_change

from .models import Invoice, InvoiceItem

IDEMPOTENCY_CONSTRAINT = "uniq_invoice_idempotency_key_per_user"
TWO_PLACES = Decimal("0.01")

def _merge_items(items):
                                                                                            
    merged = OrderedDict()
    for item in items:
        batch = item["batch"]
        merged[batch.pk] = merged.get(batch.pk, 0) + item["quantity"]
    return merged

def compute_request_hash(*, branch, items, discount, customer_name="", customer_phone=""):
    payload = {
        "branch": branch.pk,
        "items": sorted(_merge_items(items).items()),
        "discount": str(Decimal(discount).quantize(TWO_PLACES)),
        "customer_name": customer_name,
        "customer_phone": customer_phone,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

def _find_replay(user, idempotency_key, request_hash):
    existing = Invoice.objects.filter(created_by=user, idempotency_key=idempotency_key).first()
    if existing and existing.request_hash != request_hash:
        raise IdempotencyConflict(details={"invoice": existing.pk})
    return existing

def create_invoice(*, user, branch, items, discount=Decimal("0"), customer_name="", customer_phone="", idempotency_key=None):
                                                                                                                     
    request_hash = compute_request_hash(
        branch=branch, items=items, discount=discount, customer_name=customer_name, customer_phone=customer_phone
    )

    if idempotency_key:
        existing = _find_replay(user, idempotency_key, request_hash)
        if existing:
            return existing, False

    try:
        invoice = _create_invoice_atomic(
            user=user, branch=branch, items=items, discount=Decimal(discount),
            customer_name=customer_name, customer_phone=customer_phone,
            idempotency_key=idempotency_key, request_hash=request_hash,
        )
        return invoice, True
    except IntegrityError as exc:
                                     
        constraint = getattr(getattr(exc.__cause__, "diag", None), "constraint_name", None)
        if idempotency_key and constraint == IDEMPOTENCY_CONSTRAINT:
            existing = _find_replay(user, idempotency_key, request_hash)
            if existing:
                return existing, False
        raise

@transaction.atomic
def _create_invoice_atomic(*, user, branch, items, discount, customer_name, customer_phone, idempotency_key, request_hash):
    quantities = _merge_items(items)
    if not quantities:
        raise DomainError("An invoice needs at least one item.", code="empty_invoice")
                                                                           
    invoice = Invoice.objects.create(
        branch=branch, created_by=user, customer_name=customer_name, customer_phone=customer_phone,
        idempotency_key=idempotency_key, request_hash=request_hash,
    )
                                                                   
    stocks = {
        s.batch_id: s
        for s in Stock.objects.select_for_update(of=("self",))
        .select_related("batch__medicine")
        .filter(branch=branch, batch_id__in=quantities.keys())
        .order_by("id")
    }
                                         
    today = timezone.localdate()
    problems = []
    for batch_id, qty in quantities.items():
        stock = stocks.get(batch_id)
        if stock is None:
            problems.append({"batch": batch_id, "error": "not_stocked_in_branch", "available": 0, "requested": qty})
            continue
        batch = stock.batch
        if not batch.medicine.is_active:
            problems.append({"batch": batch_id, "error": "inactive_medicine"})
        elif batch.expiry_date <= today:
            problems.append({"batch": batch_id, "error": "expired", "expiry_date": str(batch.expiry_date)})
        elif stock.quantity < qty:
            problems.append({"batch": batch_id, "error": "insufficient_stock", "available": stock.quantity, "requested": qty})
    if problems:
                                                                               
        raise InsufficientStock("One or more items cannot be fulfilled.", details={"items": problems})
                                                           
    subtotal = Decimal("0")
    for batch_id, qty in quantities.items():
        stock = stocks[batch_id]
        batch = stock.batch
        line_total = (batch.selling_price * qty).quantize(TWO_PLACES)
        InvoiceItem.objects.create(
            invoice=invoice, batch=batch, medicine_name=batch.medicine.name, batch_number=batch.batch_number,
            unit_price=batch.selling_price, quantity=qty, line_total=line_total,
        )
        apply_stock_change(
            stock=stock, change=-qty, movement_type=StockMovement.Type.SALE, user=user, invoice=invoice,
            note=f"Sale {batch.medicine.name} x{qty}",
        )
        subtotal += line_total
                            
    discount = discount.quantize(TWO_PLACES)
    if discount > subtotal:
        raise DomainError(
            "Discount cannot exceed the invoice subtotal.", code="invalid_discount",
            details={"subtotal": str(subtotal), "discount": str(discount)},
        )
    invoice.subtotal = subtotal
    invoice.discount = discount
    invoice.total = subtotal - discount
    invoice.invoice_number = f"INV-{branch.code}-{timezone.localdate():%Y%m%d}-{invoice.pk:06d}"
    invoice.save(update_fields=["subtotal", "discount", "total", "invoice_number", "updated_at"])
    return invoice

@transaction.atomic
def cancel_invoice(*, invoice_id, user, reason=""):
       
    invoice = Invoice.objects.select_for_update().get(pk=invoice_id)
    if invoice.status != Invoice.Status.COMPLETED:
        raise InvalidStateTransition("Only completed invoices can be cancelled.", details={"status": invoice.status})

    items = list(invoice.items.all())
    stocks = {
        s.batch_id: s
        for s in Stock.objects.select_for_update(of=("self",))
        .select_related("batch__medicine")
        .filter(branch_id=invoice.branch_id, batch_id__in=[i.batch_id for i in items])
        .order_by("id")
    }
    for item in items:
        apply_stock_change(
            stock=stocks[item.batch_id], change=item.quantity, movement_type=StockMovement.Type.SALE_REVERSAL,
            user=user, invoice=invoice, note=f"Cancelled {invoice.invoice_number}: {reason}"[:255],
        )

    invoice.status = Invoice.Status.CANCELLED
    invoice.cancelled_at = timezone.now()
    invoice.cancelled_by = user
    invoice.cancel_reason = reason
    invoice.save(update_fields=["status", "cancelled_at", "cancelled_by", "cancel_reason", "updated_at"])
    return invoice
