from django.test import override_settings

from buildings.models import Charge, Payment, PaymentIntent
from buildings.payments.zarinpal import ZarinpalGateway
from buildings.services.payments import complete_online, start_online
from buildings.utils.jalali import today_period

from .base import Fixture


@override_settings(PAYMENT_PROVIDER="sandbox", DEBUG=True)
class SandboxFlowTests(Fixture):
    def setUp(self):
        Charge.objects.create(unit=self.a1, period=today_period(), title="t", amount=5000)

    def test_forged_success_callback_is_rejected(self):
        c = self.client_for(self.owner_a1, self.a)
        r = c.post("/pay/online/", {"amount": "5000", "u": self.a1.pk})
        self.assertEqual(r.status_code, 302)
        it = PaymentIntent.objects.get()
        # کاربر بدون تأیید در «بانک»، مستقیم آدرس بازگشت موفق را صدا می‌زند
        r = c.get(f"/pay/callback/sandbox/?Authority={it.authority}&Status=OK")
        it.refresh_from_db()
        self.assertEqual(it.status, "failed")
        self.assertEqual(Payment.objects.count(), 0)

    def test_full_flow_and_idempotent_callback(self):
        c = self.client_for(self.owner_a1, self.a)
        c.post("/pay/online/", {"amount": "5000", "u": self.a1.pk})
        it = PaymentIntent.objects.get()
        r = c.post(f"/pay/sandbox/{it.authority}/", {"r": "ok"})
        self.assertIn("/pay/callback/sandbox/", r["Location"])
        for _ in range(3):  # رفرش و callback تکراری
            r = c.get(r["Location"] if _ == 0 else f"/pay/callback/sandbox/?Authority={it.authority}&Status=OK")
            self.assertEqual(r.status_code, 200)
        self.assertEqual(Payment.objects.filter(method="online").count(), 1)
        it.refresh_from_db()
        self.assertEqual(it.status, "paid")
        self.assertEqual(self.a1.balance, 0)

    def test_cannot_pay_for_other_unit(self):
        c = self.client_for(self.owner_a1, self.a)
        c.post("/pay/online/", {"amount": "5000", "u": self.a2.pk})  # واحد دیگر — نادیده گرفته می‌شود
        self.assertEqual(PaymentIntent.objects.get().unit_id, self.a1.pk)

    @override_settings(DEBUG=False, PAYMENT_SANDBOX_ALLOWED=False, SECURE_SSL_REDIRECT=False)
    def test_sandbox_disabled_in_production(self):
        c = self.client_for(self.owner_a1, self.a)
        r = c.post("/pay/online/", {"amount": "5000"})
        self.assertEqual(PaymentIntent.objects.count(), 0)


class ZarinpalAdapterTests(Fixture):
    @override_settings(ZARINPAL_MERCHANT_ID="test-merchant")
    def test_request_and_verify_with_mocked_transport(self):
        calls = []

        def transport(path, payload):
            calls.append((path, payload))
            if path.endswith("request.json"):
                return {"data": {"code": 100, "authority": "A0000000000000000000000000000012345"}}
            return {"data": {"code": 100, "ref_id": 987654, "card_pan": "6037-99**-****-1234"}}

        gw = ZarinpalGateway(transport=transport)
        it = PaymentIntent.objects.create(unit=self.a1, user=self.owner_a1, amount=125000, provider="zarinpal")
        res = gw.start(it, "https://example.ir/pay/callback/zarinpal/")
        self.assertTrue(res.ok)
        self.assertEqual(calls[0][1]["amount"], 1250000)  # تومان → ریال صریح
        self.assertNotIn("merchant", res.redirect_url)
        it.authority, it.status = res.authority, "redirected"
        it.save()
        v = gw.verify(it)
        self.assertTrue(v.ok)
        self.assertEqual(v.ref_id, "987654")

    @override_settings(ZARINPAL_MERCHANT_ID="m")
    def test_verify_failure(self):
        gw = ZarinpalGateway(transport=lambda p, d: {"data": {"code": -51}})
        it = PaymentIntent.objects.create(unit=self.a1, amount=1, provider="zarinpal", authority="X", status="redirected")
        self.assertFalse(gw.verify(it).ok)

    def test_missing_merchant(self):
        it = PaymentIntent.objects.create(unit=self.a1, amount=1, provider="zarinpal")
        self.assertFalse(ZarinpalGateway(transport=lambda p, d: {}).start(it, "x").ok)
