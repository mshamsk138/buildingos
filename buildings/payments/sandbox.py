"""درگاه آزمایشی (sandbox) — فقط برای توسعه و تست.

برخلاف نسخه‌ی قبل، موفقیت از مرورگر پذیرفته نمی‌شود: صفحه‌ی بانکِ آزمایشی تأیید را در دیتابیس (sandbox_approved)
ثبت می‌کند و verify() سمت سرور همان را بررسی می‌کند. callback جعلی با Status=OK بدون تأیید، رد می‌شود.
در production فعال نمی‌شود مگر PAYMENT_SANDBOX_ALLOWED=1 (برای سرور تست/staging).
"""
import uuid

from .base import PaymentGateway, StartResult, VerifyResult


class SandboxGateway(PaymentGateway):
    name = "sandbox"
    label = "درگاه آزمایشی"

    def start(self, intent, callback_url):
        authority = "SBX" + uuid.uuid4().hex[:20].upper()
        return StartResult(ok=True, authority=authority, redirect_url=f"/pay/sandbox/{authority}/")

    def callback_authority(self, request):
        return request.GET.get("Authority", "")

    def verify(self, intent):
        if intent.status == "paid":
            return VerifyResult(ok=True, ref_id=intent.ref_id, already_verified=True)
        if not intent.sandbox_approved:
            return VerifyResult(ok=False, message="پرداخت در درگاه آزمایشی تأیید نشده است.")
        return VerifyResult(ok=True, ref_id="SBX-" + intent.authority[-8:], card_mask="6037-99**-****-0000")
