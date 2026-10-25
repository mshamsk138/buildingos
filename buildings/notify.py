"""اعلان‌های رویدادمحور. درون‌برنامه اول؛ پیامک/ایمیل از طریق آداپتور (پیش‌فرض: غیرفعال).

- dedupe_key یکتا: اجرای دوباره‌ی یک job (مثلاً یادآور بدهی) اعلان تکراری نمی‌سازد.
- محدودیت نرخ: حداکثر NOTIFY_DAILY_LIMIT اعلان «یادآوری» برای هر کاربر در روز.
- تنظیمات کاربر: Profile.notify_prefs = {"overdue": false, ...} آن نوع را خاموش می‌کند.
"""
import logging

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Membership, Notification
from .permissions import RESIDENT_ROLES

log = logging.getLogger("buildingos.notify")
REMINDER_KINDS = {"due", "overdue"}


class SmsBackend:
    """رابط آداپتور پیامک. پیاده‌سازی واقعی (کاوه‌نگار، ملی‌پیامک...) باید این را پیاده کند."""

    def send(self, phone, text):
        raise NotImplementedError


class DisabledSms(SmsBackend):
    def send(self, phone, text):
        return False


class ConsoleSms(SmsBackend):
    """فقط برای توسعه: متن در خروجی کنسول چاپ می‌شود (نه در فایل لاگ). در production استفاده نکنید."""

    def send(self, phone, text):
        if not settings.DEBUG:
            return False
        print(f"[DEV-SMS to {phone[:4]}***] {text}")
        return True


def sms_backend():
    name = getattr(settings, "SMS_BACKEND", "disabled")
    return {"console": ConsoleSms, "disabled": DisabledSms}.get(name, DisabledSms)()


def _wants(user, kind):
    p = getattr(user, "profile", None)
    prefs = (p.notify_prefs if p else None) or {}
    return prefs.get(kind, True)


def notify(users, kind, title, body="", url="", building=None, dedupe=None):
    """ساخت اعلان برای فهرست کاربران. dedupe: پیشوند کلید یکتایی (به آن شناسه‌ی کاربر افزوده می‌شود)."""
    made = 0
    today = timezone.localdate()
    limit = getattr(settings, "NOTIFY_DAILY_LIMIT", 3)
    for u in {u.pk: u for u in users}.values():
        if not _wants(u, kind):
            continue
        if kind in REMINDER_KINDS and Notification.objects.filter(
                user=u, kind__in=REMINDER_KINDS, created__date=today).count() >= limit:
            continue
        key = f"{dedupe}:{u.pk}" if dedupe else None
        try:
            with transaction.atomic():
                Notification.objects.create(user=u, building=building, kind=kind, title=title[:150],
                                            body=body[:300], url=url[:200], dedupe_key=key)
            made += 1
        except IntegrityError:
            continue  # قبلاً ارسال شده
    return made


def unit_members(unit):
    from django.contrib.auth import get_user_model
    today = timezone.localdate()
    ids = Membership.objects.filter(unit=unit, role__in=RESIDENT_ROLES, is_active=True).exclude(
        end_date__lt=today).values_list("user_id", flat=True)
    return list(get_user_model().objects.filter(pk__in=list(ids), is_active=True))


def building_members(building, roles=None):
    from django.contrib.auth import get_user_model
    today = timezone.localdate()
    qs = Membership.objects.filter(building=building, is_active=True).exclude(end_date__lt=today)
    if roles:
        qs = qs.filter(role__in=roles)
    return list(get_user_model().objects.filter(pk__in=list(qs.values_list("user_id", flat=True)), is_active=True))
