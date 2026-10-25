from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from ..utils import jalali
from ..utils.text import fa_digits, mask_phone, money as _money

register = template.Library()

STATUS_TONES = {
    # مالی
    "paid": ("ok", "پرداخت‌شده"), "partial": ("warn", "پرداخت ناقص"), "unpaid": ("info", "پرداخت‌نشده"),
    "overdue": ("danger", "سررسیدگذشته"), "credit": ("info", "اعتبار"), "void": ("neutral", "باطل‌شده"),
    "debt": ("danger", "بدهکار"), "settled": ("ok", "تسویه"), "prepaid": ("info", "بستانکار"),
    # صدور
    "draft": ("neutral", "پیش‌نویس"), "issued": ("ok", "صادرشده"),
    # هزینه
    "approved": ("ok", "تأییدشده"), "pending": ("warn", "در انتظار تأیید"), "rejected": ("danger", "ردشده"),
    # درخواست
    "new": ("warn", "جدید"), "review": ("info", "در حال بررسی"), "in_progress": ("info", "در حال انجام"),
    "resolved": ("ok", "رفع شد"), "closed": ("neutral", "بسته شد"),
    # اولویت
    "low": ("neutral", "کم"), "normal": ("info", "عادی"), "high": ("warn", "زیاد"), "urgent": ("danger", "فوری"),
    # تراکنش آنلاین
    "redirected": ("warn", "در انتظار بانک"), "failed": ("danger", "ناموفق"), "cancelled": ("neutral", "لغوشده"),
    "created": ("neutral", "ایجاد شد"), "expired": ("neutral", "منقضی"),
    # اعلان
    "published": ("ok", "منتشرشده"),
}


@register.filter
def money(v):
    return _money(v)


@register.filter
def amount(v):
    """بدون واژه‌ی تومان"""
    return _money(v, unit=False)


@register.filter
def fa(v):
    return fa_digits(v)


@register.filter
def jdate(v):
    return jalali.jdate(v)


@register.filter
def jlong(v):
    return jalali.jlong(v)


@register.filter
def jdt(v):
    return jalali.jdatetime(v)


@register.filter
def period(v):
    return jalali.period_label(v)


@register.filter
def masked(v):
    return mask_phone(v)


@register.filter
def absval(v):
    try:
        return abs(v)
    except TypeError:
        return v


@register.simple_tag
def badge(status, label=None):
    tone, default = STATUS_TONES.get(status, ("neutral", status))
    return format_html('<span class="badge badge-{}">{}</span>', tone, label or default)


@register.simple_tag
def balance_badge(bal):
    if bal > 0:
        return format_html('<span class="badge badge-danger">بدهکار {}</span>', _money(bal))
    if bal < 0:
        return format_html('<span class="badge badge-info">بستانکار {}</span>', _money(-bal))
    return mark_safe('<span class="badge badge-ok">تسویه</span>')


@register.simple_tag
def icon(name, cls="i"):
    return format_html('<svg class="{}" aria-hidden="true" focusable="false"><use href="#i-{}"/></svg>', cls, name)


@register.simple_tag(takes_context=True)
def qs(context, **kwargs):
    """ساخت querystring با حفظ فیلترهای فعلی (برای صفحه‌بندی)."""
    q = context["request"].GET.copy()
    for k, v in kwargs.items():
        if v in (None, ""):
            q.pop(k, None)
        else:
            q[k] = v
    s = q.urlencode()
    return "?" + s if s else ""


@register.simple_tag
def jyears(back=3, ahead=1):
    from django.utils import timezone
    y = jalali.to_jalali(timezone.localdate())[0]
    return list(range(y + ahead, y - back - 1, -1))


@register.simple_tag
def jmonths():
    return list(enumerate(jalali.MONTHS, start=1))


@register.filter
def initials(user):
    n = (user.get_full_name() or user.username or "?").strip()
    return n[:1]


@register.filter
def get_item(d, key):
    try:
        return d.get(key)
    except AttributeError:
        return None


@register.filter
def who(user, empty="—"):
    """نام نمایشی امن (کاربر ممکن است None باشد)."""
    if not user:
        return empty
    return user.get_full_name() or user.username
