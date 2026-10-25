"""ثبت پرداخت دستی، بازپرداخت، ابطال، و پرداخت آنلاین (idempotent)."""
import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from ..models import Payment, PaymentIntent
from ..notify import notify, unit_members
from ..payments import get_gateway
from ..utils.text import MAX_AMOUNT, money

log = logging.getLogger("buildingos.payments")


class PaymentError(ValueError):
    pass


def _receipt(p):
    if not p.receipt_no:
        p.receipt_no = f"R{p.pk:07d}"
        p.save(update_fields=["receipt_no"])
    return p


def record_payment(unit, user, amount, method="cash", date=None, note="", reference="", idem_key=None, kind="payment"):
    if not amount or amount <= 0 or amount > MAX_AMOUNT:
        raise PaymentError("مبلغ درست وارد نشده است.")
    if method not in dict(Payment.METHOD):
        raise PaymentError("روش پرداخت نامعتبر است.")
    if kind not in dict(Payment.KIND):
        raise PaymentError("نوع تراکنش نامعتبر است.")
    if idem_key:
        existing = Payment.objects.filter(idem_key=idem_key).first()
        if existing:
            return existing, False  # ارسال دوباره‌ی همان فرم: رکورد جدیدی ساخته نمی‌شود
    try:
        with transaction.atomic():
            p = Payment.objects.create(unit=unit, kind=kind, amount=amount, method=method,
                                       date=date or timezone.localdate(), note=note[:200], reference=reference[:64],
                                       idem_key=idem_key or None, created_by=user)
            _receipt(p)
    except IntegrityError:
        return Payment.objects.get(idem_key=idem_key), False
    if kind == "payment":
        notify(unit_members(unit), "payment", f"پرداخت {money(amount)} ثبت شد",
               f"واحد {unit.number} · رسید {p.receipt_no}", url=f"/receipt/{p.pk}/", building=unit.building,
               dedupe=f"pay:{p.pk}")
    return p, True


@transaction.atomic
def void_payment(payment, user, reason):
    if not reason.strip():
        raise PaymentError("دلیل ابطال را بنویسید.")
    p = Payment.objects.select_for_update().get(pk=payment.pk)
    if p.is_void:
        raise PaymentError("این پرداخت قبلاً باطل شده است.")
    if hasattr(p, "intent") and p.intent and p.intent.provider != "sandbox":
        # پرداخت آنلاینِ تأییدشده‌ی بانکی را نمی‌توان بی‌صدا باطل کرد؛ باید بازپرداخت ثبت شود
        raise PaymentError("پرداخت آنلاین تأییدشده را نمی‌توان باطل کرد؛ در صورت نیاز «بازپرداخت» ثبت کنید.")
    p.is_void, p.void_reason, p.voided_at, p.voided_by = True, reason[:200], timezone.now(), user
    p.save()
    return p


# ---------------------------------------------------------------- آنلاین

def start_online(unit, user, amount, callback_url):
    if not amount or amount <= 0 or amount > MAX_AMOUNT:
        raise PaymentError("مبلغ درست وارد نشده است.")
    gw = get_gateway()
    intent = PaymentIntent.objects.create(unit=unit, user=user, amount=amount, provider=gw.name)
    res = gw.start(intent, callback_url)
    if not res.ok:
        intent.status, intent.message = "failed", res.message[:200]
        intent.save()
        raise PaymentError(res.message or "اتصال به درگاه ممکن نشد.")
    intent.authority, intent.status = res.authority, "redirected"
    intent.save()
    return intent, res.redirect_url


def complete_online(provider, authority):
    """پردازش بازگشت از درگاه. چند بار فراخوانی (رفرش، دوبار کلیک، callback تکراری) فقط یک Payment می‌سازد."""
    gw = get_gateway(provider)
    with transaction.atomic():
        intent = (PaymentIntent.objects.select_for_update().select_related("unit__building")
                  .filter(provider=provider, authority=authority).first())
        if not intent:
            raise PaymentError("تراکنش پیدا نشد.")
        if intent.status == "paid":
            return intent, False
        if intent.status not in ("redirected", "created"):
            return intent, False
        res = gw.verify(intent)  # تأیید سمت سرور؛ پارامترهای مرورگر اینجا نقشی ندارند
        if not res.ok:
            intent.status, intent.message = "failed", res.message[:200]
            intent.save()
            log.info("online payment failed intent=%s", intent.pk)
            return intent, False
        p = Payment.objects.create(unit=intent.unit, amount=intent.amount, method="online",
                                   date=timezone.localdate(), reference=res.ref_id[:64],
                                   note=("درگاه آزمایشی" if provider == "sandbox" else "پرداخت آنلاین"),
                                   created_by=intent.user)
        _receipt(p)
        intent.status, intent.ref_id, intent.card_mask = "paid", res.ref_id[:64], res.card_mask[:24]
        intent.payment, intent.verified_at = p, timezone.now()
        intent.save()
    notify(unit_members(intent.unit), "payment", f"پرداخت آنلاین {money(intent.amount)} موفق بود",
           f"کد رهگیری {intent.ref_id}", url=f"/receipt/{p.pk}/", building=intent.unit.building,
           dedupe=f"pay:{p.pk}")
    return intent, True
