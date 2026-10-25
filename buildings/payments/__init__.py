from django.conf import settings

from .base import GatewayError, PaymentGateway  # noqa: F401
from .sandbox import SandboxGateway
from .zarinpal import ZarinpalGateway

GATEWAYS = {"sandbox": SandboxGateway, "zarinpal": ZarinpalGateway}


def online_enabled():
    name = getattr(settings, "PAYMENT_PROVIDER", "")
    if name == "sandbox":
        return settings.DEBUG or getattr(settings, "PAYMENT_SANDBOX_ALLOWED", False)
    return name in GATEWAYS


def get_gateway(name=None):
    name = name or getattr(settings, "PAYMENT_PROVIDER", "")
    if name not in GATEWAYS:
        raise LookupError("درگاه پرداخت تنظیم نشده است.")
    if name == "sandbox" and not (settings.DEBUG or getattr(settings, "PAYMENT_SANDBOX_ALLOWED", False)):
        raise LookupError("درگاه آزمایشی در محیط اصلی غیرفعال است.")
    return GATEWAYS[name]()
