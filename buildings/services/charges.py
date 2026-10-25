"""موتور صدور شارژ: محاسبه، پیش‌نمایش، پیش‌نویس، صدور، ابطال.

- هر ساختمان روش محاسبه‌ی خودش را انتخاب می‌کند (ChargeBatch.METHOD).
- صدور تکراری برای همان دوره و نوع، بدون «دلیل» ثبت‌شده ممنوع است.
- تغییر تنظیمات ساختمان، شارژهای صادرشده‌ی قبلی را تغییر نمی‌دهد (مبلغ هر شارژ در خودش ذخیره است).
- ابطال: شارژها حذف نمی‌شوند؛ is_void + دلیل + کاربر + زمان.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from ..models import Charge, ChargeBatch
from ..utils.jalali import due_date_for, valid_period

MONTHLY_TITLE = "شارژ ماهانه"
SPECIAL_TITLE = "شارژ خاص"


class ChargeError(ValueError):
    pass


def _round(x):
    return int(Decimal(x).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def eligible_units(building, params):
    qs = building.units.filter(is_active=True)
    if params.get("kind") in ("res", "com"):
        qs = qs.filter(kind=params["kind"])
    if params.get("skip_vacant"):
        qs = qs.exclude(occupancy="vacant")
    return list(qs.order_by("floor", "number"))


def _split(total, weights):
    """تقسیم با گرد کردن؛ اختلاف گرد کردن به بزرگ‌ترین سهم اضافه می‌شود تا جمع دقیقاً برابر total باشد."""
    wsum = sum(weights)
    if wsum <= 0:
        weights = [Decimal(1)] * len(weights)
        wsum = Decimal(len(weights))
    amounts = [_round(Decimal(total) * w / wsum) for w in weights]
    diff = total - sum(amounts)
    if amounts and diff:
        i = max(range(len(amounts)), key=lambda k: weights[k])
        amounts[i] += diff
    return amounts


def compute(building, method, total=None, params=None, custom=None):
    """فهرست (واحد، مبلغ) بر اساس روش. هیچ چیزی ذخیره نمی‌شود."""
    params = params or {}
    units = eligible_units(building, params)
    if not units:
        return []
    if method == "formula":
        amounts = [u.default_charge() for u in units]
    elif method == "fixed":
        if not total or total <= 0:
            raise ChargeError("مبلغ هر واحد را وارد کنید.")
        amounts = [total] * len(units)
    elif method in ("area", "equal", "residents"):
        if not total or total <= 0:
            raise ChargeError("مبلغ کل را وارد کنید.")
        if method == "area":
            w = [u.area * u.coefficient for u in units]
        elif method == "equal":
            w = [Decimal(1)] * len(units)
        else:
            w = [Decimal(max(u.resident_count, 0)) for u in units]
        amounts = _split(total, w)
    elif method == "custom":
        custom = custom or {}
        amounts = [int(custom.get(str(u.pk), 0) or 0) for u in units]
    else:
        raise ChargeError("روش محاسبه نامعتبر است.")
    return list(zip(units, amounts))


def duplicates(building, period, category, exclude_pk=None):
    qs = ChargeBatch.objects.filter(building=building, period=period, category=category, status="issued")
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return qs


def save_draft(building, user, *, period, category, title, method, total, params, due_day=None, note="",
               custom=None, batch=None):
    if not valid_period(period):
        raise ChargeError("دوره را به شکل ۱۴۰۵/۰۷ وارد کنید.")
    if category not in dict(ChargeBatch.CATEGORY):
        raise ChargeError("نوع شارژ نامعتبر است.")
    if method not in dict(ChargeBatch.METHOD):
        raise ChargeError("روش محاسبه نامعتبر است.")
    title = (title or (MONTHLY_TITLE if category == "monthly" else SPECIAL_TITLE)).strip()[:100]
    due_day = due_day or building.due_day
    params = dict(params or {})
    params["due_day"] = due_day
    if custom:
        params["custom"] = {str(k): int(v) for k, v in custom.items()}
    batch = batch or ChargeBatch(building=building, created_by=user)
    if batch.status != "draft":
        raise ChargeError("فقط پیش‌نویس قابل ویرایش است.")
    batch.period, batch.category, batch.title, batch.method = period, category, title, method
    batch.total, batch.params, batch.note = total, params, note[:200]
    batch.due_date = due_date_for(period, due_day)
    batch.save()
    return batch


def preview(batch):
    rows = compute(batch.building, batch.method, batch.total, batch.params, batch.params.get("custom"))
    return rows, sum(a for _, a in rows)


@transaction.atomic
def issue(batch, user, override_reason=""):
    """صدور نهایی. شارژ صفر یا منفی (به‌جز اصلاحیه) صادر نمی‌شود."""
    batch = ChargeBatch.objects.select_for_update().get(pk=batch.pk)
    if batch.status != "draft":
        raise ChargeError("این صدور قبلاً انجام شده یا باطل شده است.")
    dup = duplicates(batch.building, batch.period, batch.category, exclude_pk=batch.pk)
    if batch.category != "monthly":  # چند شارژ خاص در یک ماه مجاز است، ولی نه با عنوان یکسان
        dup = dup.filter(title=batch.title)
    if dup.exists() and not override_reason.strip():
        raise ChargeError("برای این دوره قبلاً «%s» صادر شده است. اگر واقعاً صدور دوباره لازم است، دلیلش را بنویسید."
                          % dup.first().title)
    rows, _ = preview(batch)
    made = 0
    for unit, amount in rows:
        if amount == 0 or (amount < 0 and batch.category != "adjustment"):
            continue
        Charge.objects.create(unit=unit, batch=batch, period=batch.period, title=batch.title,
                              category=batch.category, amount=amount, due_date=batch.due_date, created_by=user)
        made += 1
    if not made:
        raise ChargeError("هیچ مبلغی برای صدور وجود ندارد.")
    batch.status, batch.issued_at, batch.issued_by = "issued", timezone.now(), user
    batch.override_reason = override_reason.strip()[:200]
    batch.total = sum(a for _, a in rows if a)
    batch.save()
    return made


@transaction.atomic
def void_batch(batch, user, reason):
    if not reason.strip():
        raise ChargeError("دلیل ابطال را بنویسید.")
    batch = ChargeBatch.objects.select_for_update().get(pk=batch.pk)
    if batch.status != "issued":
        raise ChargeError("فقط صدور نهایی‌شده قابل ابطال است.")
    now = timezone.now()
    n = batch.charges.filter(is_void=False).update(is_void=True, void_reason=reason[:200], voided_at=now, voided_by=user)
    batch.status, batch.voided_at, batch.voided_by, batch.void_reason = "void", now, user, reason[:200]
    batch.save()
    return n


@transaction.atomic
def void_charge(charge, user, reason):
    if not reason.strip():
        raise ChargeError("دلیل ابطال را بنویسید.")
    charge = Charge.objects.select_for_update().get(pk=charge.pk)
    if charge.is_void:
        raise ChargeError("این شارژ قبلاً باطل شده است.")
    charge.is_void, charge.void_reason, charge.voided_at, charge.voided_by = True, reason[:200], timezone.now(), user
    charge.save()
    return charge


@transaction.atomic
def adjust_unit(unit, user, amount, title, period, due_date=None):
    """شارژ اصلاحی تکی (مثبت = بدهکار کردن، منفی = تخفیف/بستانکار کردن)."""
    if not amount:
        raise ChargeError("مبلغ اصلاحیه نمی‌تواند صفر باشد.")
    if not valid_period(period):
        raise ChargeError("دوره نامعتبر است.")
    return Charge.objects.create(unit=unit, period=period, title=(title or "اصلاحیه")[:100], category="adjustment",
                                 amount=amount, due_date=due_date, created_by=user)
