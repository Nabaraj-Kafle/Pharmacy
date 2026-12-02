from django.db import IntegrityError, transaction
from django.db.models import Sum
from rest_framework import status
from rest_framework.test import APITestCase

from core.tests.helpers import PharmacyFixtureMixin, client_for, make_batch
from inventory.models import Stock, StockMovement


class StockReadTests(PharmacyFixtureMixin, APITestCase):
    def test_inventory_is_separate_per_branch(self):
        ktm = client_for(self.ktm_staff).get("/api/stock/").data["results"]
        pkr = client_for(self.pkr_staff).get("/api/stock/").data["results"]
        self.assertEqual({r["branch_code"] for r in ktm}, {"KTM-01"})
        self.assertEqual({r["branch_code"] for r in pkr}, {"PKR-01"})

    def test_foreign_stock_row_is_404(self):
        res = client_for(self.ktm_staff).get(f"/api/stock/{self.pkr_stock_a.pk}/")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_stock_cannot_be_written_directly(self):
        client = client_for(self.super_admin)
        res = client.patch(f"/api/stock/{self.ktm_stock_a.pk}/", {"quantity": 9999}, format="json")
        self.assertEqual(res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_movements_are_scoped_and_read_only(self):
        res = client_for(self.pkr_staff).get("/api/stock-movements/")
        self.assertTrue(all(m["branch"] == self.pkr.pk for m in res.data["results"]))
        res = client_for(self.super_admin).delete(f"/api/stock-movements/{res.data['results'][0]['id']}/")
        self.assertEqual(res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)


class StockReceiveTests(PharmacyFixtureMixin, APITestCase):
    url = "/api/stock/receive/"

    def test_branch_admin_receives_stock_and_ledger_is_written(self):
        res = client_for(self.ktm_admin).post(self.url, {"branch": self.ktm.pk, "batch": self.batch_a.pk, "quantity": 20})
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["stock"]["quantity"], 120)
        self.assertEqual(res.data["movement"]["movement_type"], "PURCHASE")
        self.assertEqual(res.data["movement"]["balance_after"], 120)

    def test_receive_creates_stock_row_for_new_branch_batch(self):
        res = client_for(self.pkr_admin).post(self.url, {"branch": self.pkr.pk, "batch": self.batch_b.pk, "quantity": 5})
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Stock.objects.get(branch=self.pkr, batch=self.batch_b).quantity, 5)

    def test_staff_cannot_modify_stock(self):
        res = client_for(self.ktm_staff).post(self.url, {"branch": self.ktm.pk, "batch": self.batch_a.pk, "quantity": 5})
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_branch_admin_cannot_modify_other_branch(self):
        res = client_for(self.ktm_admin).post(self.url, {"branch": self.pkr.pk, "batch": self.batch_a.pk, "quantity": 5})
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.pkr_stock_a.refresh_from_db()
        self.assertEqual(self.pkr_stock_a.quantity, 30)

    def test_zero_or_negative_quantity_rejected(self):
        for qty in (0, -5):
            res = client_for(self.ktm_admin).post(self.url, {"branch": self.ktm.pk, "batch": self.batch_a.pk, "quantity": qty})
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_receive_expired_batch(self):
        expired = make_batch(self.medicine, "OLD-1", days_to_expiry=-1)
        res = client_for(self.ktm_admin).post(self.url, {"branch": self.ktm.pk, "batch": expired.pk, "quantity": 5})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res.data["error"]["code"], "expired_batch")


class StockAdjustTests(PharmacyFixtureMixin, APITestCase):
    url = "/api/stock/adjust/"

    def test_negative_adjustment_within_stock(self):
        res = client_for(self.ktm_admin).post(
            self.url, {"branch": self.ktm.pk, "batch": self.batch_a.pk, "quantity_change": -10, "reason": "Damaged"}
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["stock"]["quantity"], 90)

    def test_adjustment_cannot_make_stock_negative(self):
        res = client_for(self.ktm_admin).post(
            self.url, {"branch": self.ktm.pk, "batch": self.batch_a.pk, "quantity_change": -101, "reason": "Count"}
        )
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(res.data["error"]["code"], "insufficient_stock")
        self.ktm_stock_a.refresh_from_db()
        self.assertEqual(self.ktm_stock_a.quantity, 100)

    def test_reason_is_required(self):
        res = client_for(self.ktm_admin).post(
            self.url, {"branch": self.ktm.pk, "batch": self.batch_a.pk, "quantity_change": -1}
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)


class DatabaseConstraintTests(PharmacyFixtureMixin, APITestCase):
                                                                

    def test_db_rejects_negative_stock(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stock.objects.filter(pk=self.ktm_stock_a.pk).update(quantity=-1)

    def test_db_rejects_duplicate_stock_row(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stock.objects.create(branch=self.ktm, batch=self.batch_a, quantity=1)

    def test_ledger_sum_matches_stock_balance(self):
        client_for(self.ktm_admin).post(
            "/api/stock/adjust/", {"branch": self.ktm.pk, "batch": self.batch_a.pk, "quantity_change": -7, "reason": "x"}
        )
        total = StockMovement.objects.filter(branch=self.ktm, batch=self.batch_a).aggregate(s=Sum("quantity_change"))["s"]
        self.ktm_stock_a.refresh_from_db()
        self.assertEqual(total, self.ktm_stock_a.quantity)
