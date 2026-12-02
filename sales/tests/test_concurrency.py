import threading

from django.db import connection
from django.test import TransactionTestCase

from accounts.models import Role
from core.exceptions import InsufficientStock
from core.tests.helpers import make_batch, make_branch, make_medicine, make_user, stock_up
from inventory.models import Stock, StockMovement
from sales.models import Invoice
from sales.services import create_invoice


def run_concurrently(n, target):
                                                                                   
    barrier = threading.Barrier(n)
    results, lock = [], threading.Lock()

    def worker(i):
        try:
            barrier.wait()
            outcome = target(i)
        except Exception as exc:                                                     
            outcome = exc
        finally:
            connection.close()                                      
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    return results


class ConcurrentSalesTests(TransactionTestCase):
    def setUp(self):
        self.branch = make_branch("KTM-01")
        self.admin = make_user("admin", Role.SUPER_ADMIN)
        self.cashiers = [make_user(f"cashier{i}", Role.STAFF, [self.branch]) for i in range(10)]
        self.batch = make_batch(make_medicine(), "PCM-1", price="10.00")
        self.other_batch = make_batch(make_medicine("Cetirizine", "X"), "CTZ-1", price="5.00")

    def stock(self, batch=None):
        return Stock.objects.get(branch=self.branch, batch=batch or self.batch).quantity

    def test_two_cashiers_racing_for_the_last_units(self):
        stock_up(self.branch, self.batch, 5, self.admin)

        results = run_concurrently(2, lambda i: create_invoice(
            user=self.cashiers[i], branch=self.branch, items=[{"batch": self.batch, "quantity": 5}]
        ))

        successes = [r for r in results if isinstance(r, tuple)]
        failures = [r for r in results if isinstance(r, InsufficientStock)]
        self.assertEqual((len(successes), len(failures)), (1, 1), results)
        self.assertEqual(self.stock(), 0)
        self.assertEqual(Invoice.objects.count(), 1)

    def test_many_cashiers_never_oversell(self):
        stock_up(self.branch, self.batch, 7, self.admin)

        results = run_concurrently(10, lambda i: create_invoice(
            user=self.cashiers[i], branch=self.branch, items=[{"batch": self.batch, "quantity": 1}]
        ))

        self.assertEqual(sum(isinstance(r, tuple) for r in results), 7, results)
        self.assertEqual(sum(isinstance(r, InsufficientStock) for r in results), 3)
        self.assertEqual(self.stock(), 0)
                                                                   
        self.assertEqual(StockMovement.objects.filter(movement_type="SALE").count(), 7)

    def test_opposite_item_order_does_not_deadlock(self):
        stock_up(self.branch, self.batch, 50, self.admin)
        stock_up(self.branch, self.other_batch, 50, self.admin)

        def sell(i):
            items = [{"batch": self.batch, "quantity": 1}, {"batch": self.other_batch, "quantity": 1}]
            if i % 2:
                items.reverse()
            return create_invoice(user=self.cashiers[i], branch=self.branch, items=items)

        results = run_concurrently(10, sell)
        self.assertTrue(all(isinstance(r, tuple) for r in results), results)
        self.assertEqual(self.stock(), 40)
        self.assertEqual(self.stock(self.other_batch), 40)

    def test_concurrent_retries_with_same_idempotency_key_deduct_once(self):
        stock_up(self.branch, self.batch, 20, self.admin)
        cashier = self.cashiers[0]

        results = run_concurrently(5, lambda i: create_invoice(
            user=cashier, branch=self.branch, items=[{"batch": self.batch, "quantity": 3}],
            idempotency_key="double-click-42",
        ))

        self.assertTrue(all(isinstance(r, tuple) for r in results), results)
        self.assertEqual(len({inv.pk for inv, _ in results}), 1)                                  
        self.assertEqual(sum(created for _, created in results), 1)                                   
        self.assertEqual(Invoice.objects.count(), 1)
        self.assertEqual(self.stock(), 17)
