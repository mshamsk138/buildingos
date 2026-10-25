"""آداپتور زرین‌پال (REST نسخه‌ی ۴).

⚠️ در این محیط به اینترنت دسترسی نبود؛ این آداپتور با تست واحدِ شبیه‌سازی پاسخ آزموده شده، نه با درگاه واقعی.
پیش از راه‌اندازی، آدرس‌ها و کدهای پاسخ را با مستندات رسمی زرین‌پال تطبیق دهید و ابتدا در حالت sandbox
(ZARINPAL_SANDBOX=1) تست کنید.

تنظیمات (env):
  ZARINPAL_MERCHANT_ID   شناسه‌ی پذیرنده (محرمانه؛ هرگز سمت کاربر ارسال نمی‌شود)
  ZARINPAL_SANDBOX       1 = sandbox
  ZARINPAL_BASE_URL      (اختیاری) بازنویسی آدرس پایه
"""
import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

from .base import GatewayError, PaymentGateway, StartResult, VerifyResult, toman_to_rial

log = logging.getLogger("buildingos.payments")

PROD = "https://payment.zarinpal.com"
SANDBOX = "https://sandbox.zarinpal.com"


class ZarinpalGateway(PaymentGateway):
    name = "zarinpal"
    label = "زرین‌پال"

    def __init__(self, transport=None):
        self.merchant = getattr(settings, "ZARINPAL_MERCHANT_ID", "")
        self.base = getattr(settings, "ZARINPAL_BASE_URL", "") or (
            SANDBOX if getattr(settings, "ZARINPAL_SANDBOX", False) else PROD)
        self._transport = transport or self._post

    def _post(self, path, payload):
        req = urllib.request.Request(self.base + path, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read().decode())
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            raise GatewayError(f"ارتباط با درگاه برقرار نشد: {e.__class__.__name__}")

    def start(self, intent, callback_url):
        if not self.merchant:
            return StartResult(ok=False, message="شناسه‌ی پذیرنده‌ی زرین‌پال تنظیم نشده است.")
        payload = {"merchant_id": self.merchant, "amount": toman_to_rial(intent.amount), "currency": "IRR",
                   "callback_url": callback_url,
                   "description": f"شارژ ساختمان {intent.unit.building.name} - واحد {intent.unit.number}"[:250]}
        data = self._transport("/pg/v4/payment/request.json", payload)
        d = data.get("data") or {}
        if d.get("code") == 100 and d.get("authority"):
            return StartResult(ok=True, authority=d["authority"],
                               redirect_url=f"{self.base}/pg/StartPay/{d['authority']}")
        log.warning("zarinpal request failed code=%s", d.get("code") or (data.get("errors") or {}).get("code"))
        return StartResult(ok=False, message="درگاه درخواست پرداخت را نپذیرفت.")

    def callback_authority(self, request):
        return request.GET.get("Authority", "")

    def verify(self, intent):
        payload = {"merchant_id": self.merchant, "amount": toman_to_rial(intent.amount), "authority": intent.authority}
        data = self._transport("/pg/v4/payment/verify.json", payload)
        d = data.get("data") or {}
        code = d.get("code")
        if code in (100, 101):
            return VerifyResult(ok=True, ref_id=str(d.get("ref_id", "")), card_mask=str(d.get("card_pan", ""))[:24],
                                already_verified=(code == 101))
        return VerifyResult(ok=False, message="پرداخت توسط بانک تأیید نشد.")
