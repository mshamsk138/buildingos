"""سفر کامل کاربر (طبق بخش ۱۶ پرامپت): از ساخت ساختمان تا بستن تردد نگهبان."""
import re

from django.core.management import call_command
from django.test import override_settings
from io import StringIO

from buildings.models import (Building, Charge, ChargeBatch, Invitation, Membership, Notification, Payment,
                              PaymentIntent, Ticket, Unit, Visit)
from buildings.services.ledger import unit_balance
from buildings.utils.jalali import today_period

from .base import Fixture, make_user


@override_settings(PAYMENT_PROVIDER="sandbox", DEBUG=True)
class FullJourneyTests(Fixture):
    def test_end_to_end(self):
        root = self.client_for(self.platform)
        # ۱) ثبت ساختمان (پلتفرم) و تعیین مدیر
        mgr = make_user("09127770000")
        root.post("/platform/buildings/", {"a": "create", "name": "ساختمان سفر", "manager": "09127770000"})
        b = Building.objects.get(name="ساختمان سفر")
        self.assertTrue(Membership.objects.filter(user=mgr, building=b, role="manager").exists())
        m = self.client_for(mgr, b)
        m.post("/building/", {"a": "info", "name": "ساختمان سفر", "fixed_charge": "100٬000", "charge_per_m2": "10000",
                              "due_day": "10", "transparency": "full"})
        # ۲) ساخت واحدها
        m.post("/units/bulk/", {"start": 1, "floors": 2, "per": 2, "area": 100})
        self.assertEqual(Unit.objects.filter(building=b).count(), 4)
        u = Unit.objects.get(building=b, number="101")
        # ۳) دعوت ساکن
        m.post("/members/invite/", {"role": "owner", "unit": u.pk})
        inv = Invitation.objects.get(building=b)
        r = self.client_class().post(f"/invite/{inv.token}/", {"name": "رضا", "phone": "09127770001",
                                                              "password": "Res1dent!1405"})
        # ۴) صدور شارژ ماهانه با پیش‌نمایش
        r = m.post("/charges/new/", {"period": today_period(), "category": "monthly", "method": "formula", "due_day": 10})
        batch = ChargeBatch.objects.get(building=b)
        self.assertEqual(batch.status, "draft")
        self.assertEqual(Charge.objects.filter(unit__building=b).count(), 0)
        m.post(f"/charges/{batch.pk}/", {"a": "issue"})
        self.assertEqual(Charge.objects.filter(unit__building=b).count(), 4)
        self.assertEqual(unit_balance(u), 1100000)
        # ۵–۶) ساکن وارد می‌شود و شارژ را می‌بیند + اعلان دریافت کرده
        res = self.client_class()
        self.assertTrue(res.login(username="09127770001", password="Res1dent!1405"))
        r = res.get("/me/")
        self.assertContains(r, "۱٬۱۰۰٬۰۰۰")
        resident = Membership.objects.get(building=b, role="owner").user
        self.assertTrue(Notification.objects.filter(user=resident, kind="charge").exists())
        # ۷–۸) پرداخت آزمایشی + تأیید سمت سرور
        res.post("/pay/online/", {"amount": "1100000"})
        it = PaymentIntent.objects.get(unit=u)
        r = res.post(f"/pay/sandbox/{it.authority}/", {"r": "ok"})
        res.get(r["Location"])
        it.refresh_from_db()
        self.assertEqual(it.status, "paid")
        # ۹) مدیر وضعیت به‌روز را می‌بیند
        self.assertEqual(unit_balance(u), 0)
        self.assertContains(m.get(f"/units/{u.pk}/"), "تسویه")
        # ۱۰) درخواست تعمیر
        res.post("/tickets/new/", {"title": "نشتی آب", "category": "repair", "priority": "high"})
        t = Ticket.objects.get(building=b)
        # ۱۱) مدیر رسیدگی و حل می‌کند، ساکن تأیید و می‌بندد
        m.post(f"/tickets/{t.pk}/", {"a": "status", "s": "in_progress", "text": "لوله‌کش اعزام شد"})
        m.post(f"/tickets/{t.pk}/", {"a": "status", "s": "resolved"})
        res.post(f"/tickets/{t.pk}/", {"a": "status", "s": "closed"})
        t.refresh_from_db()
        self.assertEqual(t.status, "closed")
        self.assertEqual(t.events.filter(kind="status").count(), 3)
        # ۱۲) نگهبان تردد ثبت و می‌بندد؛ ساکن برای بسته اعلان می‌گیرد
        guard = make_user("09127770002")
        Membership.objects.create(user=guard, building=b, role="guard")
        g = self.client_for(guard, b)
        g.post("/guard/visit/", {"unit": u.pk, "kind": "package", "name": "پست"})
        v = Visit.objects.get(building=b)
        self.assertTrue(Notification.objects.filter(user=resident, kind="package").exists())
        g.post(f"/guard/out/{v.pk}/")
        v.refresh_from_db()
        self.assertIsNotNone(v.left)


class CommandsTests(Fixture):
    def test_issue_charges_command_and_reminders_dedupe(self):
        out = StringIO()
        call_command("issue_charges", str(self.a.pk), today_period(), stdout=out)
        self.assertIn("3 شارژ صادر شد", out.getvalue())
        with self.assertRaises(Exception):
            call_command("issue_charges", str(self.a.pk), today_period(), stdout=StringIO())
        self.assertEqual(ChargeBatch.objects.filter(status="draft").count(), 0)
        Charge.objects.update(due_date=self.days_ago(10))
        call_command("send_reminders", stdout=StringIO())
        n1 = Notification.objects.filter(kind="overdue").count()
        call_command("send_reminders", stdout=StringIO())
        self.assertEqual(Notification.objects.filter(kind="overdue").count(), n1)
        self.assertGreater(n1, 0)

    def test_purge_keeps_financial_data(self):
        Payment.objects.create(unit=self.a1, amount=1, date=self.days_ago(4000))
        call_command("purge_data", stdout=StringIO())
        self.assertEqual(Payment.objects.count(), 1)


class ExportTests(Fixture):
    def test_exports(self):
        Payment.objects.create(unit=self.a1, amount=1234, date=self.days_ago(0), receipt_no="R1")
        c = self.client_for(self.mgr_a, self.a)
        r = c.get(f"/reports/export/payments.csv?p={today_period()}")
        self.assertTrue(r.content.startswith("﻿".encode()))
        r = c.get(f"/reports/export/balances.xlsx?p={today_period()}")
        self.assertTrue(r.content.startswith(b"PK"))
        from buildings.services.exports import pdf_supported
        if pdf_supported():
            r = c.get(f"/reports/export/balances.pdf?p={today_period()}")
            self.assertTrue(r.content.startswith(b"%PDF"))
