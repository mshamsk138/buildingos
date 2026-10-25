"""رابط آداپتور درگاه پرداخت.

جریان:
  1. start(intent, callback_url)  → آدرس هدایت کاربر به درگاه (intent.authority ذخیره می‌شود)
  2. درگاه کاربر را به callback برمی‌گرداند (پارامترهای مرورگر **قابل اعتماد نیستند**)
  3. verify(intent)               → سمت سرور از درگاه می‌پرسد؛ فقط نتیجه‌ی همین مرحله پرداخت را ثبت می‌کند

واحد پول داخلی: تومان. تبدیل به ریال فقط اینجا و صریح (toman_to_rial).
"""
from dataclasses import dataclass


def toman_to_rial(toman):
    return int(toman) * 10


@dataclass
class StartResult:
    ok: bool
    redirect_url: str = ""
    authority: str = ""
    message: str = ""


@dataclass
class VerifyResult:
    ok: bool
    ref_id: str = ""
    card_mask: str = ""
    message: str = ""
    already_verified: bool = False


class GatewayError(Exception):
    pass


class PaymentGateway:
    name = "base"
    label = ""

    def start(self, intent, callback_url) -> StartResult:
        raise NotImplementedError

    def callback_authority(self, request) -> str:
        """شناسه‌ی تراکنش از پارامترهای بازگشت — فقط برای پیدا کردن intent؛ نه برای تأیید."""
        raise NotImplementedError

    def verify(self, intent) -> VerifyResult:
        raise NotImplementedError
