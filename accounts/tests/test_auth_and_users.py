from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from accounts.models import Role, User
from core.tests.helpers import PASSWORD, PharmacyFixtureMixin, client_for


class AuthenticationTests(PharmacyFixtureMixin, APITestCase):
    def test_login_returns_jwt_pair(self):
        res = APIClient().post("/api/auth/login/", {"username": "ktm_staff", "password": PASSWORD})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("access", res.data)
        self.assertIn("refresh", res.data)

    def test_login_with_wrong_password_is_rejected(self):
        res = APIClient().post("/api/auth/login/", {"username": "ktm_staff", "password": "nope"})
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_inactive_user_cannot_login(self):
        self.ktm_staff.is_active = False
        self.ktm_staff.save()
        res = APIClient().post("/api/auth/login/", {"username": "ktm_staff", "password": PASSWORD})
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_protected_endpoint_requires_token(self):
        res = APIClient().get("/api/medicines/")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("error", res.data)

    def test_bearer_token_grants_access_and_me_returns_role(self):
        client = APIClient()
        token = client.post("/api/auth/login/", {"username": "ktm_admin", "password": PASSWORD}).data["access"]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        res = client.get("/api/auth/me/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["role"], Role.BRANCH_ADMIN)
        self.assertEqual([b["code"] for b in res.data["branches"]], ["KTM-01"])


class UserManagementTests(PharmacyFixtureMixin, APITestCase):
    def payload(self, **overrides):
        data = {"username": "newstaff", "password": PASSWORD, "role": Role.STAFF, "branches": [self.ktm.pk]}
        data.update(overrides)
        return data

    def test_staff_cannot_list_users(self):
        res = client_for(self.ktm_staff).get("/api/users/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_super_admin_can_create_branch_admin(self):
        res = client_for(self.super_admin).post("/api/users/", self.payload(role=Role.BRANCH_ADMIN), format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(username="newstaff")
        self.assertTrue(user.check_password(PASSWORD))                            
        self.assertNotIn("password", res.data)

    def test_branch_admin_can_create_staff_in_own_branch(self):
        res = client_for(self.ktm_admin).post("/api/users/", self.payload(), format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    def test_branch_admin_cannot_create_admins(self):
        res = client_for(self.ktm_admin).post("/api/users/", self.payload(role=Role.BRANCH_ADMIN), format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("role", res.data["error"]["details"])

    def test_branch_admin_cannot_assign_foreign_branch(self):
        res = client_for(self.ktm_admin).post("/api/users/", self.payload(branches=[self.pkr.pk]), format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_staff_must_have_a_branch(self):
        res = client_for(self.super_admin).post("/api/users/", self.payload(branches=[]), format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_weak_password_rejected(self):
        res = client_for(self.super_admin).post("/api/users/", self.payload(password="123"), format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_branch_admin_sees_only_users_of_own_branch(self):
        res = client_for(self.ktm_admin).get("/api/users/")
        usernames = {u["username"] for u in res.data["results"]}
        self.assertEqual(usernames, {"ktm_admin", "ktm_staff"})

    def test_branch_admin_cannot_edit_another_branch_admin(self):
        peer = User.objects.create_user("ktm_admin2", password=PASSWORD, role=Role.BRANCH_ADMIN)
        peer.branches.set([self.ktm])
        res = client_for(self.ktm_admin).patch(f"/api/users/{peer.pk}/", {"first_name": "X"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_branch_admin_cannot_touch_other_branch_staff(self):
        res = client_for(self.ktm_admin).patch(f"/api/users/{self.pkr_staff.pk}/", {"first_name": "X"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_deactivates_instead_of_removing(self):
        res = client_for(self.ktm_admin).delete(f"/api/users/{self.ktm_staff.pk}/")
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        self.ktm_staff.refresh_from_db()
        self.assertFalse(self.ktm_staff.is_active)
