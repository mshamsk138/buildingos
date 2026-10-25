"""تست‌های امنیتی: جداسازی ساختمان‌ها، IDOR، افزایش سطح دسترسی، نقش‌ها."""
from django.test import override_settings
from django.utils import timezone

from buildings.models import (AuditLog, Building, Charge, ChargeBatch, Expense, Invitation, Membership, Notice, Payment,
                              Ticket, Visit)
from buildings.utils.jalali import today_period

from .base import Fixture, make_user


class TenantIsolationTests(Fixture):
    def setUp(self):
        self.pay_a = Payment.objects.create(unit=self.a1, amount=1000, date=timezone.localdate(), receipt_no="R1")
        self.exp_a = Expense.objects.create(building=self.a, amount=500, date=timezone.localdate())
        self.t_a = Ticket.objects.create(building=self.a, unit=self.a1, title="x", created_by=self.owner_a1)
        self.n_a = Notice.objects.create(building=self.a, title="محرمانه‌ی الف")
        self.batch_a = ChargeBatch.objects.create(building=self.a, period=today_period(), title="t")
        self.v_a = Visit.objects.create(building=self.a, unit=self.a1, name="مهمان")

    def test_manager_b_cannot_reach_building_a_objects_by_id(self):
        c = self.client_for(self.mgr_b, self.b)
        for url in (f"/units/{self.a1.pk}/", f"/units/{self.a1.pk}/edit/", f"/receipt/{self.pay_a.pk}/",
                    f"/expenses/{self.exp_a.pk}/", f"/tickets/{self.t_a.pk}/", f"/notices/{self.n_a.pk}/edit/",
                    f"/charges/{self.batch_a.pk}/", f"/units/{self.a1.pk}/statement.pdf"):
            self.assertEqual(c.get(url).status_code, 404, url)
        for url, data in ((f"/payments/{self.pay_a.pk}/void/", {"reason": "x"}), (f"/guard/out/{self.v_a.pk}/", {}),
                          (f"/units/{self.a1.pk}/adjust/", {"amount": "999"}),
                          (f"/notices/{self.n_a.pk}/edit/", {"a": "delete"})):
            self.assertIn(c.post(url, data).status_code, (403, 404), url)
        self.pay_a.refresh_from_db()
        self.assertFalse(self.pay_a.is_void)
        self.assertTrue(Notice.objects.filter(pk=self.n_a.pk).exists())

    def test_hidden_field_unit_from_other_building_rejected(self):
        c = self.client_for(self.mgr_b, self.b)
        c.post("/payments/new/", {"unit": self.a1.pk, "amount": "5000", "method": "cash"})
        self.assertFalse(Payment.objects.filter(unit=self.a1, amount=5000).exists())

    def test_building_switch_to_unauthorized_is_ignored(self):
        c = self.client_for(self.mgr_b, self.b)
        r = c.get(f"/dashboard/?b={self.a.pk}")
        self.assertContains(r, "ب")
        self.assertNotContains(r, "الف")
        r = c.post("/switch/", {"b": self.a.pk})
        self.assertEqual(c.session["building_id"], self.b.pk)

    def test_notices_isolated(self):
        r = self.client_for(self.owner_b1, self.b).get("/notices/")
        self.assertNotContains(r, "محرمانه‌ی الف")

    def test_suspended_building_blocks_members(self):
        Building.objects.filter(pk=self.a.pk).update(is_active=False)
        r = self.client_for(self.mgr_a).get("/dashboard/")
        self.assertIn(r.status_code, (302, 403))
        self.assertEqual(self.client_for(self.platform, self.a).get("/dashboard/").status_code, 200)


class RolePermissionTests(Fixture):
    def test_resident_cannot_access_management(self):
        c = self.client_for(self.owner_a1, self.a)
        for url in ("/dashboard/", "/payments/", "/expenses/", "/members/", "/charges/", "/units/", "/audit/",
                    "/building/", "/guard/", "/platform/"):
            self.assertIn(c.get(url).status_code, (302, 403), url)
        c.post("/payments/new/", {"unit": self.a1.pk, "amount": "99999999", "method": "cash"})
        self.assertFalse(Payment.objects.exists())

    def test_guard_has_no_financial_access(self):
        c = self.client_for(self.guard_a, self.a)
        self.assertEqual(c.get("/guard/").status_code, 200)
        for url in ("/payments/", "/reports/", "/me/", f"/units/{self.a1.pk}/", "/expenses/"):
            self.assertIn(c.get(url).status_code, (302, 403, 404), url)

    def test_accountant_scope(self):
        c = self.client_for(self.acc_a, self.a)
        self.assertEqual(c.get("/payments/").status_code, 200)
        self.assertEqual(c.get("/charges/new/").status_code, 403)
        self.assertEqual(c.post("/members/invite/", {"role": "manager"}).status_code, 403)
        self.assertFalse(Invitation.objects.exists())
        # هزینه‌ی ثبت‌شده توسط حسابدار منتظر تأیید می‌ماند
        c.post("/expenses/new/", {"category": "clean", "amount": "1000", "date_y": 1405, "date_m": 7, "date_d": 1})
        self.assertEqual(Expense.objects.get().status, "pending")

    def test_resident_sees_only_own_unit_receipts_and_tickets(self):
        p2 = Payment.objects.create(unit=self.a2, amount=1, date=timezone.localdate(), receipt_no="R2")
        t2 = Ticket.objects.create(building=self.a, unit=self.a2, title="مال واحد ۲", created_by=self.tenant_a2)
        c = self.client_for(self.owner_a1, self.a)
        self.assertEqual(c.get(f"/receipt/{p2.pk}/").status_code, 404)
        self.assertEqual(c.get(f"/tickets/{t2.pk}/").status_code, 404)
        self.assertEqual(c.get(f"/units/{self.a2.pk}/statement.csv").status_code, 404)

    def test_internal_ticket_notes_hidden_from_resident(self):
        t = Ticket.objects.create(building=self.a, unit=self.a1, title="x", created_by=self.owner_a1)
        m = self.client_for(self.mgr_a, self.a)
        m.post(f"/tickets/{t.pk}/", {"a": "note", "text": "هزینه از تنخواه — محرمانه"})
        m.post(f"/tickets/{t.pk}/", {"a": "comment", "text": "فردا می‌آییم"})
        r = self.client_for(self.owner_a1, self.a).get(f"/tickets/{t.pk}/")
        self.assertContains(r, "فردا می‌آییم")
        self.assertNotContains(r, "محرمانه")

    def test_resident_cannot_post_internal_note_or_change_status_freely(self):
        t = Ticket.objects.create(building=self.a, unit=self.a1, title="x", created_by=self.owner_a1)
        c = self.client_for(self.owner_a1, self.a)
        c.post(f"/tickets/{t.pk}/", {"a": "note", "text": "hack"})
        c.post(f"/tickets/{t.pk}/", {"a": "status", "s": "closed"})
        t.refresh_from_db()
        self.assertEqual(t.status, "new")
        self.assertFalse(t.events.filter(internal=True).exists())

    def test_notice_audience_owner_vs_tenant(self):
        Notice.objects.create(building=self.a, title="فقط مالکین", audience="owners")
        self.assertContains(self.client_for(self.owner_a1, self.a).get("/notices/"), "فقط مالکین")
        self.assertNotContains(self.client_for(self.tenant_a2, self.a).get("/notices/"), "فقط مالکین")

    def test_tenant_does_not_see_owner_phone_via_unit_page(self):
        self.assertIn(self.client_for(self.tenant_a2, self.a).get(f"/units/{self.a2.pk}/").status_code, (302, 403))

    def test_manager_cannot_reset_password_of_user_in_other_building(self):
        shared = make_user("09120000999")
        m1 = Membership.objects.create(user=shared, building=self.a, role="owner", unit=self.a1)
        Membership.objects.create(user=shared, building=self.b, role="manager")
        before = shared.password
        self.client_for(self.mgr_a, self.a).post(f"/members/{m1.pk}/", {"a": "reset"})
        shared.refresh_from_db()
        self.assertEqual(shared.password, before)

    def test_django_admin_platform_only(self):
        self.mgr_a.is_staff = True
        self.mgr_a.save()
        r = self.client_for(self.mgr_a).get("/django-admin/")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client_for(self.platform).get("/django-admin/").status_code, 200)

    def test_finance_records_not_deletable_in_admin(self):
        from django.contrib import admin
        from django.test import RequestFactory
        req = RequestFactory().get("/")
        req.user = self.platform
        for model in (Payment, Charge, Expense):
            self.assertFalse(admin.site._registry[model].has_delete_permission(req))

    def test_audit_log_written_for_sensitive_actions(self):
        c = self.client_for(self.mgr_a, self.a)
        c.post("/payments/new/", {"unit": self.a1.pk, "amount": "1000", "method": "cash", "idem": "z"})
        p = Payment.objects.get()
        c.post(f"/payments/{p.pk}/void/", {"reason": "اشتباه"})
        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertTrue({"payment.create", "payment.void"} <= actions)


class AuthTests(Fixture):
    def test_lockout_after_failed_logins(self):
        c = self.client_class()
        for _ in range(5):
            c.post("/login/", {"username": self.owner_a1.username, "password": "wrong"})
        self.owner_a1.profile.refresh_from_db()
        self.assertTrue(self.owner_a1.profile.locked)
        r = c.post("/login/", {"username": self.owner_a1.username, "password": "Test@Pass1405"}, follow=True)
        self.assertNotIn("_auth_user_id", c.session)

    def test_login_accepts_persian_digits(self):
        c = self.client_class()
        c.post("/login/", {"username": "۰۹۱۲۰۰۰۰۱۰۳", "password": "Test@Pass1405"})
        self.assertEqual(int(c.session["_auth_user_id"]), self.owner_a1.pk)

    def test_open_redirect_blocked(self):
        c = self.client_class()
        r = c.post("/login/", {"username": self.owner_a1.username, "password": "Test@Pass1405", "next": "//evil.com"})
        self.assertEqual(r["Location"], "/")

    def test_invite_flow_and_single_use(self):
        m = self.client_for(self.mgr_a, self.a)
        m.post("/members/invite/", {"role": "tenant", "unit": self.a1.pk, "name": "ساکن جدید"})
        inv = Invitation.objects.get()
        c = self.client_class()
        self.assertEqual(c.get(f"/invite/{inv.token}/").status_code, 200)
        c.post(f"/invite/{inv.token}/", {"name": "ساکن جدید", "phone": "09125550000", "password": "Kh@ne1405Safe"})
        self.assertTrue(Membership.objects.filter(user__username="09125550000", unit=self.a1, role="tenant").exists())
        self.assertEqual(self.client_class().get(f"/invite/{inv.token}/").status_code, 410)

    @override_settings(SMS_BACKEND="console", DEBUG=True)
    def test_password_reset_with_code(self):
        from buildings.models import PasswordResetCode
        from django.contrib.auth.hashers import make_password
        c = self.client_class()
        c.post("/reset/", {"phone": self.owner_a1.username})
        rc = PasswordResetCode.objects.get(user=self.owner_a1)
        rc.code_hash = make_password("123456")
        rc.save()
        c.post("/reset/verify/", {"code": "000000", "password": "New@Pass1405x"})
        c.post("/reset/verify/", {"code": "۱۲۳۴۵۶", "password": "New@Pass1405x"})
        self.owner_a1.refresh_from_db()
        self.assertTrue(self.owner_a1.check_password("New@Pass1405x"))
