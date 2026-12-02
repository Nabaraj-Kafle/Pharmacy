                                                                               
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Role, User
from branches.models import Branch
from inventory.services import receive_stock
from medicines.models import Batch, Category, Medicine

PASSWORD = "Str0ng!Passw0rd"


def make_branch(code="KTM-01", name=None):
    return Branch.objects.create(code=code, name=name or f"Branch {code}")


def make_user(username, role=Role.STAFF, branches=()):
    user = User.objects.create_user(username=username, password=PASSWORD, role=role)
    user.branches.set(branches)
    return user


def make_medicine(name="Paracetamol 500mg", manufacturer="Medipharm", category=None, **kwargs):
    category = category or Category.objects.get_or_create(name="Analgesic")[0]
    return Medicine.objects.create(name=name, manufacturer=manufacturer, category=category, **kwargs)


def make_batch(medicine, number="B-001", price="10.00", days_to_expiry=365):
    return Batch.objects.create(
        medicine=medicine,
        batch_number=number,
        expiry_date=timezone.localdate() + timedelta(days=days_to_expiry),
        selling_price=Decimal(price),
        cost_price=Decimal("1.00"),
    )


def stock_up(branch, batch, qty, user):
    stock, _ = receive_stock(branch=branch, batch=batch, quantity=qty, user=user, note="test")
    return stock


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


class PharmacyFixtureMixin:
       
                                                                              
                           
       

    def setUp(self):
        super().setUp()
        self.ktm = make_branch("KTM-01", "Kathmandu")
        self.pkr = make_branch("PKR-01", "Pokhara")

        self.super_admin = make_user("super", Role.SUPER_ADMIN)
        self.ktm_admin = make_user("ktm_admin", Role.BRANCH_ADMIN, [self.ktm])
        self.ktm_staff = make_user("ktm_staff", Role.STAFF, [self.ktm])
        self.pkr_admin = make_user("pkr_admin", Role.BRANCH_ADMIN, [self.pkr])
        self.pkr_staff = make_user("pkr_staff", Role.STAFF, [self.pkr])

        self.medicine = make_medicine()
        self.batch_a = make_batch(self.medicine, "PCM-A", price="10.00")
        self.batch_b = make_batch(make_medicine("Amoxicillin 250mg", "Lomus"), "AMX-1", price="25.50")

        self.ktm_stock_a = stock_up(self.ktm, self.batch_a, 100, self.super_admin)
        self.ktm_stock_b = stock_up(self.ktm, self.batch_b, 50, self.super_admin)
        self.pkr_stock_a = stock_up(self.pkr, self.batch_a, 30, self.super_admin)
