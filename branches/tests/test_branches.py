from rest_framework import status
from rest_framework.test import APITestCase

from branches.models import Branch
from core.tests.helpers import PharmacyFixtureMixin, client_for


class BranchAccessTests(PharmacyFixtureMixin, APITestCase):
    def test_super_admin_sees_all_branches(self):
        res = client_for(self.super_admin).get("/api/branches/")
        self.assertEqual(res.data["count"], 2)

    def test_branch_users_see_only_their_branches(self):
        for user in (self.ktm_admin, self.ktm_staff):
            res = client_for(user).get("/api/branches/")
            self.assertEqual([b["code"] for b in res.data["results"]], ["KTM-01"])

    def test_foreign_branch_detail_is_404(self):
        res = client_for(self.ktm_admin).get(f"/api/branches/{self.pkr.pk}/")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_only_super_admin_can_create_branch(self):
        payload = {"name": "Biratnagar", "code": "brt-01"}
        self.assertEqual(client_for(self.ktm_admin).post("/api/branches/", payload).status_code, status.HTTP_403_FORBIDDEN)
        res = client_for(self.super_admin).post("/api/branches/", payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["code"], "BRT-01")              

    def test_duplicate_branch_code_rejected_case_insensitively(self):
        res = client_for(self.super_admin).post("/api/branches/", {"name": "Other", "code": "ktm-01"})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_branch_with_history_cannot_be_deleted(self):
        res = client_for(self.super_admin).delete(f"/api/branches/{self.ktm.pk}/")
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(Branch.objects.filter(pk=self.ktm.pk).exists())
