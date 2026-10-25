"""متن فارسی: ارقام، نرمال‌سازی جستجو، شماره موبایل، مبلغ."""
import re

FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"
_TO_EN = str.maketrans(FA_DIGITS + AR_DIGITS, "0123456789" * 2)
_TO_FA = str.maketrans("0123456789", FA_DIGITS)
# یکسان‌سازی حروف عربی/فارسی و حذف اعراب و کشیده برای جستجو
_NORMALIZE = str.maketrans({"ي": "ی", "ى": "ی", "ئ": "ی", "ك": "ک", "ة": "ه", "ۀ": "ه", "أ": "ا", "إ": "ا",
                            "ٱ": "ا", "ؤ": "و", "ـ": None, "‌": " ", "ً": None, "ٌ": None,
                            "ٍ": None, "َ": None, "ُ": None, "ِ": None, "ّ": None,
                            "ْ": None})
MAX_AMOUNT = 10 ** 12  # سقف هر مبلغ: هزار میلیارد تومان


def en_digits(s):
    return str(s or "").translate(_TO_EN)


def fa_digits(s):
    return str(s if s is not None else "").translate(_TO_FA)


def normalize_fa(s):
    """برای جستجو: «علي» = «علی»، «۱۲» = «12»، بدون نیم‌فاصله/کشیده."""
    s = en_digits(s).translate(_NORMALIZE)
    return re.sub(r"\s+", " ", s).strip().lower()


def parse_amount(s):
    """«۱٬۲۰۰٬۰۰۰» یا «1,200,000» → 1200000 ؛ نامعتبر یا منفی → None."""
    s = re.sub(r"[\s,٬،]", "", en_digits(s))
    if not s.isdigit():
        return None
    v = int(s)
    return v if v <= MAX_AMOUNT else None


def parse_int(s, default=None):
    s = en_digits(s).strip()
    return int(s) if re.fullmatch(r"-?\d{1,9}", s) else default


MOBILE_RE = re.compile(r"^09\d{9}$")


def normalize_mobile(s):
    """«+98 912 000 0000» / «۰۹۱۲۰۰۰۰۰۰۰» → «09120000000» ؛ نامعتبر → None"""
    s = re.sub(r"[\s\-()]", "", en_digits(s))
    if s.startswith("+98"):
        s = "0" + s[3:]
    elif s.startswith("0098"):
        s = "0" + s[4:]
    elif s.startswith("98") and len(s) == 12:
        s = "0" + s[2:]
    elif s.startswith("9") and len(s) == 10:
        s = "0" + s
    return s if MOBILE_RE.match(s) else None


def money(n, unit=True):
    """۱٬۲۰۰٬۰۰۰ تومان — تنها قالب نمایش مبلغ در کل رابط کاربری."""
    if n is None:
        return ""
    n = int(n)
    s = fa_digits(f"{abs(n):,}").replace(",", "٬")
    if n < 0:
        s = "−" + s
    return f"{s} تومان" if unit else s


def mask_phone(p):
    p = en_digits(p)
    return fa_digits(p[:4] + "•••" + p[-4:]) if len(p) >= 8 else fa_digits(p)
