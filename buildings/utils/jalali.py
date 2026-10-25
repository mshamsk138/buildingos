"""تبدیل و قالب‌بندی تاریخ شمسی — تنها نقطه‌ی تبدیل در کل پروژه.

قاعده: در دیتابیس همیشه تاریخ میلادی (DateField/DateTimeField با منطقه‌ی زمانی) ذخیره می‌شود.
رشته‌ی «دوره» (مثل 1405/07) فقط برای برچسب صدور شارژ استفاده می‌شود، نه به‌عنوان تاریخ.
"""
import datetime
import re

from django.utils import timezone

MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
          "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]  # بر اساس date.weekday()
FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
PERIOD_RE = re.compile(r"^(\d{4})/(0[1-9]|1[0-2])$")


def to_jalali(d):
    gy, gm, gd = d.year, d.month, d.day
    gdm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 + gd + gdm[gm - 1]
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm, jd = 1 + days // 31, 1 + days % 31
    else:
        jm, jd = 7 + (days - 186) // 30, 1 + (days - 186) % 30
    return jy, jm, jd


def from_jalali(jy, jm, jd):
    """تاریخ شمسی → datetime.date میلادی. ValueError برای تاریخ نامعتبر."""
    if not (1 <= jm <= 12) or not (1 <= jd <= month_length(jy, jm)):
        raise ValueError("تاریخ شمسی نامعتبر است")
    return _j2g(jy, jm, jd)


def _j2g(jy, jm, jd):
    jy += 1595
    days = -355668 + 365 * jy + (jy // 33) * 8 + ((jy % 33) + 3) // 4 + jd
    days += (jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    sal_a = [0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 1
    while gm < 13 and gd > sal_a[gm]:
        gd -= sal_a[gm]
        gm += 1
    return datetime.date(gy, gm, gd)


def is_leap(jy):
    """سال کبیسه‌ی شمسی (سازگار با الگوریتم تبدیل بالا)."""
    return to_jalali(_j2g(jy, 12, 30)) == (jy, 12, 30)


def month_length(jy, jm):
    if jm <= 6:
        return 31
    if jm <= 11:
        return 30
    return 30 if is_leap(jy) else 29


def _local(d):
    if isinstance(d, datetime.datetime):
        return timezone.localtime(d) if timezone.is_aware(d) else d
    return d


def jdate(d, sep="/"):
    """۱۴۰۵/۰۷/۳۰"""
    if not d:
        return ""
    jy, jm, jd = to_jalali(_local(d))
    return f"{jy}{sep}{jm:02d}{sep}{jd:02d}".translate(FA)


def jlong(d, weekday=False):
    """۳۰ مهر ۱۴۰۵"""
    if not d:
        return ""
    d = _local(d)
    jy, jm, jd = to_jalali(d)
    s = f"{jd} {MONTHS[jm - 1]} {jy}".translate(FA)
    if weekday:
        s = f"{WEEKDAYS[d.weekday()]} {s}"
    return s


def jdatetime(dt):
    if not dt:
        return ""
    dt = _local(dt)
    return f"{jlong(dt)}، ساعت {dt:%H:%M}".translate(FA)


def period_of(d):
    jy, jm, _ = to_jalali(_local(d))
    return f"{jy}/{jm:02d}"


def period_label(period):
    m = PERIOD_RE.match(period or "")
    if not m:
        return period or ""
    return f"{MONTHS[int(m.group(2)) - 1]} {m.group(1)}".translate(FA)


def valid_period(period):
    return bool(PERIOD_RE.match(period or ""))


def period_range(period):
    """بازه‌ی میلادی [شروع، پایان] یک ماه شمسی."""
    m = PERIOD_RE.match(period)
    jy, jm = int(m.group(1)), int(m.group(2))
    start = from_jalali(jy, jm, 1)
    end = from_jalali(jy, jm, month_length(jy, jm))
    return start, end


def shift_period(period, months):
    m = PERIOD_RE.match(period)
    jy, jm = int(m.group(1)), int(m.group(2)) - 1 + months
    jy += jm // 12
    jm = jm % 12 + 1
    return f"{jy}/{jm:02d}"


def today_period():
    return period_of(timezone.localdate())


def due_date_for(period, day):
    m = PERIOD_RE.match(period)
    jy, jm = int(m.group(1)), int(m.group(2))
    return from_jalali(jy, jm, max(1, min(day, month_length(jy, jm))))


def parse_jalali(s):
    """«1405/07/30» یا «۱۴۰۵-۷-۳۰» → date ؛ None در صورت نامعتبر بودن."""
    from .text import en_digits
    m = re.match(r"^\s*(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})\s*$", en_digits(s or ""))
    if not m:
        return None
    try:
        return from_jalali(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
