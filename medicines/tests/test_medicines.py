from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from core.tests.helpers import PharmacyFixtureMixin, client_for, make_medicine
from medicines.models import Category, Medicine


class MedicineTests(PharmacyFixtureMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.category = Category.objects.get(name="Analgesic")

    def test_all_roles_can_view_medicines(self):
        res = client_for(self.ktm_staff).get("/api/medicines/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_staff_cannot_create_medicine(self):
        res = client_for(self.ktm_staff).post("/api/medicines/", {"name": "X", "category": self.category.pk})
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_branch_admin_can_create_and_edit_medicine(self):
        client = client_for(self.ktm_admin)
        res = client.post("/api/medicines/", {"name": "Ibuprofen 400mg", "category": self.category.pk, "manufacturer": "ABC"})
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        res = client.patch(f"/api/medicines/{res.data['id']}/", {"description": "NSAID"})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["description"], "NSAID")

    def test_duplicate_medicine_rejected(self):
        res = client_for(self.super_admin).post(
            "/api/medicines/", {"name": "paracetamol 500MG", "manufacturer": "medipharm", "category": self.category.pk}
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_only_super_admin_can_delete(self):
        med = make_medicine("Unused", "Nobody")
        self.assertEqual(client_for(self.ktm_admin).delete(f"/api/medicines/{med.pk}/").status_code, 403)
        self.assertEqual(client_for(self.super_admin).delete(f"/api/medicines/{med.pk}/").status_code, 204)

    def test_medicine_with_batches_cannot_be_deleted(self):
        res = client_for(self.super_admin).delete(f"/api/medicines/{self.medicine.pk}/")
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(Medicine.objects.filter(pk=self.medicine.pk).exists())

    def test_quantity_is_scoped_to_users_branches(self):
                                        
        get = lambda u: client_for(u).get(f"/api/medicines/{self.medicine.pk}/").data
        self.assertEqual(get(self.super_admin)["total_quantity"], 130)
        self.assertEqual(get(self.ktm_staff)["total_quantity"], 100)
        self.assertEqual(get(self.pkr_staff)["total_quantity"], 30)

    def test_detail_exposes_price_quantity_and_expiry_per_batch(self):
        data = client_for(self.ktm_staff).get(f"/api/medicines/{self.medicine.pk}/").data
        batch = data["batches"][0]
        self.assertEqual(batch["selling_price"], "10.00")
        self.assertEqual(batch["quantity_available"], 100)
        self.assertIn("expiry_date", batch)
        self.assertEqual(data["category_name"], "Analgesic")


class BatchTests(PharmacyFixtureMixin, APITestCase):
    def batch_payload(self, **kw):
        data = {
            "medicine": self.medicine.pk,
            "batch_number": "NEW-1",
            "expiry_date": str(timezone.localdate() + timedelta(days=200)),
            "selling_price": "12.00",
        }
        data.update(kw)
        return data

    def test_admin_creates_batch(self):
        res = client_for(self.ktm_admin).post("/api/batches/", self.batch_payload())
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    def test_expired_batch_rejected(self):
        res = client_for(self.ktm_admin).post(
            "/api/batches/", self.batch_payload(expiry_date=str(timezone.localdate() - timedelta(days=1)))
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_expiry_must_follow_manufacture(self):
        today = timezone.localdate()
        res = client_for(self.ktm_admin).post(
            "/api/batches/",
            self.batch_payload(manufacture_date=str(today + timedelta(days=300)), expiry_date=str(today + timedelta(days=200))),
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_negative_price_rejected(self):
        res = client_for(self.ktm_admin).post("/api/batches/", self.batch_payload(selling_price="-1"))
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_duplicate_batch_number_rejected(self):
        res = client_for(self.ktm_admin).post("/api/batches/", self.batch_payload(batch_number="pcm-a"))
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
