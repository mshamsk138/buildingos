import datetime
from decimal import Decimal

from django.test import override_settings
from django.utils import timezone

from buildings.models import Charge, ChargeBatch, Expense, Payment
from buildings.services import charges as C
from buildings.services.ledger import building_totals, receivables, unit_balance, unit_statement
from buildings.services.payments import PaymentError, record_payment, void_payment
from buildings.utils.jalali import shift_period, today_period

from .base import Fixture


class ChargeEngineTests(Fixture):
    def issue(self, **kw):
        defaults = dict(period=today_period(), category="monthly", title="", method="formula", total=None, params={})
        defaults.update(kw)
        b = C.save_draft(self.a, self.mgr_a, **defaults)
        return b, C.issue(b, self.mgr_a, kw.get("override", ""))

    def test_formula_rounding(self):
        self.a2.coefficient = Decimal("1.33")
        self.a2.save()
        rows = dict((u.number, amt) for u, amt in C.compute(self.a, "formula"))
        self.assertEqual(rows["1"], 2500000)
        self.assertEqual(rows["2"], round((500000 + 50 * 20000) * 1.33))  # ۱٬۹۹۵٬۰۰۰ — گرد، نه بریده

    def test_split_methods_sum_exactly(self):
        for method in ("area", "equal", "residents"):
            rows = C.compute(self.a, method, total=1000001, params={})
            self.assertEqual(sum(a for _, a in rows), 1000001, method)
        res = dict((u.number, a) for u, a in C.compute(self.a, "residents", total=900000))
        self.assertEqual(res["3"], 0)  # واحد بدون ساکن
        self.assertEqual(res["2"], 900000 * 3 // 4)

    def test_skip_vacant_and_kind(self):
        rows = C.compute(self.a, "fixed", total=100, params={"skip_vacant": True})
        self.assertEqual({u.number for u, _ in rows}, {"1", "2"})

    def test_draft_does_not_create_charges(self):
        b = C.save_draft(self.a, self.mgr_a, period=today_period(), category="monthly", title="", method="formula",
                         total=None, params={})
        self.assertEqual(Charge.objects.count(), 0)
        self.assertEqual(b.status, "draft")

    def test_duplicate_monthly_requires_reason(self):
        self.issue()
        b = C.save_draft(self.a, self.mgr_a, period=today_period(), category="monthly", title="", method="formula",
                         total=None, params={})
        with self.assertRaises(C.ChargeError):
            C.issue(b, self.mgr_a)
        n = C.issue(b, self.mgr_a, "اصلاح خطای صدور قبلی")
        self.assertEqual(n, 3)
        b.refresh_from_db()
        self.assertEqual(b.override_reason, "اصلاح خطای صدور قبلی")

    def test_two_special_charges_same_month_allowed_with_different_titles(self):
        self.issue(category="special", title="آسانسور", method="area", total=300000)
        _, n = self.issue(category="special", title="نما", method="area", total=300000)
        self.assertEqual(n, 3)

    def test_issued_amount_not_changed_by_rate_change(self):
        self.issue()
        before = list(Charge.objects.order_by("id").values_list("amount", flat=True))
        self.a.charge_per_m2 = 999999
        self.a.save()
        self.assertEqual(before, list(Charge.objects.order_by("id").values_list("amount", flat=True)))

    def test_void_batch_keeps_rows(self):
        b, _ = self.issue()
        with self.assertRaises(C.ChargeError):
            C.void_batch(b, self.mgr_a, "")
        C.void_batch(b, self.mgr_a, "اشتباه")
        self.assertEqual(Charge.objects.filter(batch=b).count(), 3)
        self.assertEqual(Charge.objects.filter(batch=b, is_void=False).count(), 0)
        self.assertEqual(unit_balance(self.a1), 0)

    def test_issue_twice_same_batch_fails(self):
        b, _ = self.issue()
        with self.assertRaises(C.ChargeError):
            C.issue(b, self.mgr_a)


class LedgerTests(Fixture):
    def charge(self, unit, amount, due, period=None):
        return Charge.objects.create(unit=unit, period=period or today_period(), title="t", amount=amount, due_date=due)

    def test_fifo_statuses(self):
        today = timezone.localdate()
        old = self.charge(self.a1, 1000, today - datetime.timedelta(days=40))
        mid = self.charge(self.a1, 1000, today - datetime.timedelta(days=5))
        new = self.charge(self.a1, 1000, today + datetime.timedelta(days=10))
        Payment.objects.create(unit=self.a1, amount=1500, date=today)
        st = {cs.charge.pk: cs for cs in unit_statement(self.a1).charges}
        self.assertEqual(st[old.pk].status, "paid")
        self.assertEqual(st[mid.pk].status, "partial")
        self.assertEqual(st[mid.pk].overdue_days, 5)
        self.assertEqual(st[new.pk].status, "unpaid")
        self.assertEqual(unit_balance(self.a1), 1500)

    def test_overdue_and_opening_balance(self):
        self.a1.opening_balance = 500
        self.a1.save()
        c = self.charge(self.a1, 1000, timezone.localdate() - datetime.timedelta(days=3))
        Payment.objects.create(unit=self.a1, amount=500, date=timezone.localdate())
        st = unit_statement(self.a1)
        self.assertEqual(st.charges[0].status, "overdue")  # پرداخت اول بدهی قدیمی را تسویه کرد
        self.assertEqual(st.overdue, 1000)
        self.assertEqual(st.balance, 1000)

    def test_prepaid_credit_and_refund(self):
        Payment.objects.create(unit=self.a1, amount=3000, date=timezone.localdate())
        self.charge(self.a1, 1000, None)
        self.assertEqual(unit_balance(self.a1), -2000)
        self.assertEqual(unit_statement(self.a1).credit_left, 2000)
        Payment.objects.create(unit=self.a1, kind="refund", amount=2000, date=timezone.localdate())
        self.assertEqual(unit_balance(self.a1), 0)
        self.assertEqual(building_totals(self.a)["income"], 1000)

    def test_void_and_pending_excluded(self):
        Payment.objects.create(unit=self.a1, amount=1000, date=timezone.localdate(), is_void=True)
        Expense.objects.create(building=self.a, amount=700, date=timezone.localdate(), status="pending")
        Expense.objects.create(building=self.a, amount=300, date=timezone.localdate())
        t = building_totals(self.a)
        self.assertEqual((t["income"], t["spent"], t["cash"]), (0, 300, -300))

    def test_negative_adjustment_is_credit(self):
        self.charge(self.a1, 1000, None)
        Charge.objects.create(unit=self.a1, period=today_period(), title="تخفیف", amount=-400, category="adjustment")
        self.assertEqual(unit_balance(self.a1), 600)
        rec = receivables(self.a)
        self.assertEqual((rec["debt"], rec["debtors"]), (600, 1))


class PaymentTests(Fixture):
    def test_idempotent_manual_payment(self):
        p1, c1 = record_payment(self.a1, self.mgr_a, 1000, idem_key="k1")
        p2, c2 = record_payment(self.a1, self.mgr_a, 1000, idem_key="k1")
        self.assertTrue(c1)
        self.assertFalse(c2)
        self.assertEqual(p1.pk, p2.pk)
        self.assertEqual(Payment.objects.count(), 1)
        self.assertTrue(p1.receipt_no.startswith("R"))

    def test_validation(self):
        for bad in (0, -1, None, 10 ** 13):
            with self.assertRaises(PaymentError):
                record_payment(self.a1, self.mgr_a, bad)
        with self.assertRaises(PaymentError):
            record_payment(self.a1, self.mgr_a, 100, method="bitcoin")

    def test_void_requires_reason(self):
        p, _ = record_payment(self.a1, self.mgr_a, 1000)
        with self.assertRaises(PaymentError):
            void_payment(p, self.mgr_a, "  ")
        void_payment(p, self.mgr_a, "ثبت اشتباه")
        self.assertEqual(unit_balance(self.a1), 0)
        with self.assertRaises(PaymentError):
            void_payment(p, self.mgr_a, "دوباره")
