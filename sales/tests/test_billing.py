from decimal import Decimal
from unittest import mock

from django.db import IntegrityError
from rest_framework import status
from rest_framework.test import APITestCase

from core.tests.helpers import PharmacyFixtureMixin, client_for, make_batch, stock_up
from inventory.models import Stock, StockMovement
from sales.models import Invoice, InvoiceItem


class BillingTestBase(PharmacyFixtureMixin, APITestCase):
    url = "/api/invoices/"

    def sell(self, user, items, branch=None, headers=None, **extra):
        payload = {"branch": (branch or self.ktm).pk, "items": items, **extra}
        return client_for(user).post(self.url, payload, format="json", headers=headers or {})

    def qty(self, stock):
        stock.refresh_from_db()
        return stock.quantity


class InvoiceCreationTests(BillingTestBase):
    def test_multi_item_invoice_totals_and_stock_deduction(self):
        res = self.sell(
            self.ktm_staff,
            [{"batch": self.batch_a.pk, "quantity": 3}, {"batch": self.batch_b.pk, "quantity": 2}],
            discount="5.00",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
                                                                     
        self.assertEqual(res.data["subtotal"], "81.00")
        self.assertEqual(res.data["discount"], "5.00")
        self.assertEqual(res.data["total"], "76.00")
        self.assertEqual(len(res.data["items"]), 2)
        self.assertTrue(res.data["invoice_number"].startswith("INV-KTM-01-"))

        self.assertEqual(self.qty(self.ktm_stock_a), 97)
        self.assertEqual(self.qty(self.ktm_stock_b), 48)
        self.assertEqual(StockMovement.objects.filter(invoice_id=res.data["id"], movement_type="SALE").count(), 2)

    def test_client_supplied_prices_and_totals_are_ignored(self):
        res = self.sell(self.ktm_staff, [{"batch": self.batch_a.pk, "quantity": 1, "unit_price": "0.01"}], total="0.01")
        self.assertEqual(res.data["total"], "10.00")

    def test_price_is_snapshotted(self):
        res = self.sell(self.ktm_staff, [{"batch": self.batch_a.pk, "quantity": 1}])
        self.batch_a.selling_price = Decimal("99.00")
        self.batch_a.save()
        item = InvoiceItem.objects.get(invoice_id=res.data["id"])
        self.assertEqual(item.unit_price, Decimal("10.00"))

    def test_duplicate_lines_are_merged(self):
        res = self.sell(self.ktm_staff, [{"batch": self.batch_a.pk, "quantity": 2}, {"batch": self.batch_a.pk, "quantity": 3}])
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["items"][0]["quantity"], 5)
        self.assertEqual(self.qty(self.ktm_stock_a), 95)

    def test_empty_items_rejected(self):
        res = self.sell(self.ktm_staff, [])
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_zero_quantity_rejected(self):
        res = self.sell(self.ktm_staff, [{"batch": self.batch_a.pk, "quantity": 0}])
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unknown_batch_rejected(self):
        res = self.sell(self.ktm_staff, [{"batch": 999999, "quantity": 1}])
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)


class BranchIsolationTests(BillingTestBase):
    def test_staff_cannot_sell_in_another_branch(self):
        res = self.sell(self.ktm_staff, [{"batch": self.batch_a.pk, "quantity": 1}], branch=self.pkr)
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.qty(self.pkr_stock_a), 30)

    def test_invoices_of_other_branches_are_invisible(self):
        inv = self.sell(self.pkr_staff, [{"batch": self.batch_a.pk, "quantity": 1}], branch=self.pkr).data
        self.assertEqual(client_for(self.ktm_staff).get(f"{self.url}{inv['id']}/").status_code, 404)
        self.assertEqual(client_for(self.ktm_staff).get(self.url).data["count"], 0)
        self.assertEqual(client_for(self.super_admin).get(self.url).data["count"], 1)

    def test_selling_batch_not_stocked_in_branch_fails(self):
                                             
        res = self.sell(self.pkr_staff, [{"batch": self.batch_b.pk, "quantity": 1}], branch=self.pkr)
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(res.data["error"]["details"]["items"][0]["error"], "not_stocked_in_branch")


class TransactionRollbackTests(BillingTestBase):
    def assert_nothing_changed(self):
        self.assertEqual(Invoice.objects.count(), 0)
        self.assertEqual(InvoiceItem.objects.count(), 0)
        self.assertFalse(StockMovement.objects.filter(movement_type="SALE").exists())
        self.assertEqual(self.qty(self.ktm_stock_a), 100)
        self.assertEqual(self.qty(self.ktm_stock_b), 50)

    def test_insufficient_stock_on_one_line_rolls_back_everything(self):
        res = self.sell(
            self.ktm_staff,
            [{"batch": self.batch_a.pk, "quantity": 5}, {"batch": self.batch_b.pk, "quantity": 51}],
        )
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        problem = res.data["error"]["details"]["items"][0]
        self.assertEqual((problem["available"], problem["requested"]), (50, 51))
        self.assert_nothing_changed()

    def test_expired_batch_cannot_be_sold(self):
        expired = make_batch(self.medicine, "EXP-1", days_to_expiry=10)
        stock_up(self.ktm, expired, 10, self.super_admin)
        expired.expiry_date = expired.expiry_date.replace(year=expired.expiry_date.year - 2)
        expired.save()
        res = self.sell(self.ktm_staff, [{"batch": self.batch_a.pk, "quantity": 1}, {"batch": expired.pk, "quantity": 1}])
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(res.data["error"]["details"]["items"][0]["error"], "expired")
        self.assert_nothing_changed()

    def test_discount_above_subtotal_rolls_back(self):
        res = self.sell(self.ktm_staff, [{"batch": self.batch_a.pk, "quantity": 1}], discount="50.00")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assert_nothing_changed()

    def test_unexpected_db_failure_mid_sale_rolls_back(self):
                                                                            
        original = InvoiceItem.objects.create
        calls = {"n": 0}

        def flaky_create(**kwargs):
            calls["n"] += 1
            if calls["n"] == 2:
                raise IntegrityError("simulated failure")
            return original(**kwargs)

        with mock.patch.object(InvoiceItem.objects, "create", side_effect=flaky_create):
            with self.assertRaises(IntegrityError):
                from sales.services import create_invoice

                create_invoice(
                    user=self.ktm_staff, branch=self.ktm,
                    items=[{"batch": self.batch_a, "quantity": 1}, {"batch": self.batch_b, "quantity": 1}],
                )
        self.assert_nothing_changed()


class IdempotencyTests(BillingTestBase):
    def test_retry_with_same_key_does_not_deduct_twice(self):
        items = [{"batch": self.batch_a.pk, "quantity": 4}]
        first = self.sell(self.ktm_staff, items, headers={"Idempotency-Key": "checkout-123"})
        second = self.sell(self.ktm_staff, items, headers={"Idempotency-Key": "checkout-123"})
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(second["Idempotent-Replayed"], "true")
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(Invoice.objects.count(), 1)
        self.assertEqual(self.qty(self.ktm_stock_a), 96)

    def test_same_key_different_body_is_conflict(self):
        self.sell(self.ktm_staff, [{"batch": self.batch_a.pk, "quantity": 1}], headers={"Idempotency-Key": "k1"})
        res = self.sell(self.ktm_staff, [{"batch": self.batch_a.pk, "quantity": 2}], headers={"Idempotency-Key": "k1"})
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(self.qty(self.ktm_stock_a), 99)

    def test_without_key_each_request_is_a_new_sale(self):
        items = [{"batch": self.batch_a.pk, "quantity": 1}]
        self.sell(self.ktm_staff, items)
        self.sell(self.ktm_staff, items)
        self.assertEqual(Invoice.objects.count(), 2)


class CancellationTests(BillingTestBase):
    def setUp(self):
        super().setUp()
        self.invoice = self.sell(self.ktm_staff, [{"batch": self.batch_a.pk, "quantity": 10}]).data

    def cancel(self, user):
        return client_for(user).post(f"{self.url}{self.invoice['id']}/cancel/", {"reason": "Customer returned"})

    def test_cancel_restores_stock_and_logs_reversal(self):
        res = self.cancel(self.ktm_admin)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["status"], "CANCELLED")
        self.assertEqual(self.qty(self.ktm_stock_a), 100)
        self.assertTrue(StockMovement.objects.filter(invoice_id=self.invoice["id"], movement_type="SALE_REVERSAL").exists())

    def test_cannot_cancel_twice(self):
        self.cancel(self.ktm_admin)
        res = self.cancel(self.ktm_admin)
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(self.qty(self.ktm_stock_a), 100)                      

    def test_staff_cannot_cancel(self):
        self.assertEqual(self.cancel(self.ktm_staff).status_code, status.HTTP_403_FORBIDDEN)

    def test_other_branch_admin_cannot_cancel(self):
        self.assertEqual(self.cancel(self.pkr_admin).status_code, status.HTTP_404_NOT_FOUND)

    def test_invoices_cannot_be_edited_or_deleted(self):
        client = client_for(self.super_admin)
        self.assertEqual(client.delete(f"{self.url}{self.invoice['id']}/").status_code, 405)
        self.assertEqual(client.patch(f"{self.url}{self.invoice['id']}/", {"total": "1"}).status_code, 405)
