"""دامنه‌ی مالی. واحد پولی پایه در کل سیستم: «تومان» به‌صورت عدد صحیح (BigInteger).
تبدیل به ریال فقط در مرز درگاه پرداخت انجام می‌شود (payments/base.py: toman_to_rial).

قاعده‌ی یکپارچگی: رکورد مالیِ ثبت‌شده حذف یا ویرایش نمی‌شود؛ اصلاح با «باطل‌سازی» (is_void + دلیل + کاربر + زمان)
یا با شارژ/پرداخت اصلاحی انجام می‌شود. on_delete=PROTECT جلوی حذف واحد دارای سابقه را می‌گیرد.
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .core import Building, Unit


def _token():
    return uuid.uuid4().hex


class VoidableMixin(models.Model):
    is_void = models.BooleanField("باطل‌شده", default=False)
    void_reason = models.CharField("دلیل ابطال", max_length=200, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")

    class Meta:
        abstract = True


class ChargeBatch(models.Model):
    """یک «صدور» شارژ برای ساختمان: پارامترها، پیش‌نمایش، پیش‌نویس، صدور، ابطال."""
    CATEGORY = [("monthly", "شارژ ماهانه"), ("special", "شارژ خاص"), ("adjustment", "اصلاحیه / تعدیل"),
                ("other", "سایر")]
    METHOD = [("formula", "فرمول ساختمان (ثابت + متراژ × نرخ) × ضریب"),
              ("fixed", "مبلغ یکسان برای هر واحد"),
              ("area", "تقسیم مبلغ کل به نسبت متراژ × ضریب"),
              ("equal", "تقسیم مساوی مبلغ کل"),
              ("residents", "تقسیم مبلغ کل به نسبت تعداد نفرات"),
              ("custom", "مبلغ دلخواه برای هر واحد")]
    STATUS = [("draft", "پیش‌نویس"), ("issued", "صادرشده"), ("void", "باطل‌شده")]
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="charge_batches")
    period = models.CharField("دوره", max_length=7, help_text="سال/ماه شمسی، مثلاً 1405/07")
    category = models.CharField("نوع", max_length=10, choices=CATEGORY, default="monthly")
    title = models.CharField("عنوان", max_length=100)
    method = models.CharField("روش محاسبه", max_length=10, choices=METHOD, default="formula")
    params = models.JSONField("پارامترها", default=dict, blank=True)
    total = models.BigIntegerField("مبلغ کل (تومان)", null=True, blank=True)
    due_date = models.DateField("سررسید", null=True, blank=True)
    status = models.CharField("وضعیت", max_length=6, choices=STATUS, default="draft")
    override_reason = models.CharField("دلیل صدور تکراری", max_length=200, blank=True)
    note = models.CharField("توضیح برای ساکنین", max_length=200, blank=True)
    created = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    issued_at = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    void_reason = models.CharField(max_length=200, blank=True)
    legacy = models.BooleanField("انتقال‌یافته از نسخه‌ی قبل", default=False)

    class Meta:
        verbose_name = "صدور شارژ"
        verbose_name_plural = "صدورهای شارژ"
        ordering = ["-period", "-created"]
        indexes = [models.Index(fields=["building", "period", "category", "status"])]

    def __str__(self):
        return f"{self.building} - {self.period} - {self.title}"


class Charge(VoidableMixin):
    CATEGORY = ChargeBatch.CATEGORY
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="charges", verbose_name="واحد")
    batch = models.ForeignKey(ChargeBatch, null=True, blank=True, on_delete=models.PROTECT, related_name="charges")
    period = models.CharField("دوره", max_length=7, help_text="مثلاً 1405/07")
    title = models.CharField("عنوان", max_length=100, default="شارژ ماهانه")
    category = models.CharField("نوع", max_length=10, choices=CATEGORY, default="monthly")
    # BigIntegerField (نه Positive): شارژ اصلاحی/تخفیف می‌تواند منفی باشد
    amount = models.BigIntegerField("مبلغ (تومان)")
    due_date = models.DateField("سررسید", null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        verbose_name = "شارژ"
        verbose_name_plural = "شارژها"
        ordering = ["due_date", "created"]
        constraints = [models.UniqueConstraint(fields=["unit", "batch"], condition=Q(batch__isnull=False),
                                               name="charge_unique_unit_batch")]
        indexes = [models.Index(fields=["unit", "is_void"]), models.Index(fields=["period"])]

    def __str__(self):
        return f"{self.unit} - {self.period} - {self.title}"


class Payment(VoidableMixin):
    METHOD = [("cash", "نقدی"), ("card", "کارت‌به‌کارت"), ("online", "آنلاین"), ("transfer", "انتقال بانکی"),
              ("credit", "تهاتر/بستانکاری")]
    KIND = [("payment", "دریافت"), ("refund", "بازپرداخت به ساکن")]
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="payments", verbose_name="واحد")
    kind = models.CharField("نوع", max_length=7, choices=KIND, default="payment")
    amount = models.PositiveBigIntegerField("مبلغ (تومان)")
    date = models.DateField("تاریخ")
    method = models.CharField("روش", max_length=10, choices=METHOD, default="cash")
    note = models.CharField("توضیح", max_length=200, blank=True)
    reference = models.CharField("شماره پیگیری", max_length=64, blank=True)
    receipt_no = models.CharField("شماره رسید", max_length=24, blank=True, db_index=True)
    idem_key = models.CharField(max_length=64, null=True, blank=True, unique=True,
                                help_text="کلید یکتایی فرم؛ مانع ثبت دوباره با دو بار لمس")
    created = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        verbose_name = "پرداخت"
        verbose_name_plural = "پرداخت‌ها"
        ordering = ["-date", "-id"]
        indexes = [models.Index(fields=["unit", "is_void", "kind"]), models.Index(fields=["date"])]

    def __str__(self):
        return f"{self.unit} - {self.amount:,}"


class PaymentIntent(models.Model):
    """تلاش برای پرداخت آنلاین. فقط پس از verify سمت سرور به Payment تبدیل می‌شود (یک‌بار، idempotent)."""
    STATUS = [("created", "ایجاد شد"), ("redirected", "ارسال به درگاه"), ("paid", "پرداخت تأییدشده"),
              ("failed", "ناموفق"), ("cancelled", "لغو توسط کاربر"), ("expired", "منقضی")]
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="payment_intents")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    amount = models.PositiveBigIntegerField("مبلغ (تومان)")
    provider = models.CharField(max_length=20)
    status = models.CharField(max_length=10, choices=STATUS, default="created")
    token = models.CharField(max_length=32, default=_token, unique=True)
    authority = models.CharField(max_length=64, blank=True, db_index=True)
    ref_id = models.CharField("کد رهگیری بانک", max_length=64, blank=True)
    card_mask = models.CharField(max_length=24, blank=True)
    message = models.CharField(max_length=200, blank=True)
    sandbox_approved = models.BooleanField(default=False)
    payment = models.OneToOneField(Payment, null=True, blank=True, on_delete=models.PROTECT, related_name="intent")
    created = models.DateTimeField(default=timezone.now)
    updated = models.DateTimeField(auto_now=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "تراکنش آنلاین"
        verbose_name_plural = "تراکنش‌های آنلاین"
        ordering = ["-created"]
        constraints = [models.UniqueConstraint(fields=["provider", "authority"], condition=~Q(authority=""),
                                               name="intent_unique_provider_authority")]


class PendingPayment(models.Model):
    """قدیمی (درگاه آزمایشی نسخه‌ی قبل) — فقط برای حفظ داده؛ استفاده نمی‌شود."""
    unit = models.ForeignKey(Unit, on_delete=models.CASCADE)
    amount = models.PositiveBigIntegerField()
    token = models.CharField(max_length=32, default=_token, unique=True)
    status = models.CharField(max_length=7, default="pending")
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.unit} - {self.amount:,} ({self.status})"


def invoice_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"invoices/{instance.building_id}/{uuid.uuid4().hex}.{ext}"


class Expense(VoidableMixin):
    CAT = [("elevator", "آسانسور"), ("power", "برق مشاعات"), ("water", "آب"), ("gas", "گاز"), ("clean", "نظافت"),
           ("guard", "نگهبانی"), ("garden", "فضای سبز"), ("pool", "استخر"), ("engine", "موتورخانه"),
           ("generator", "ژنراتور"), ("equipment", "تجهیزات"), ("repair", "تعمیرات"), ("capital", "عمرانی"),
           ("other", "سایر")]
    STATUS = [("approved", "تأییدشده"), ("pending", "در انتظار تأیید"), ("rejected", "ردشده")]
    building = models.ForeignKey(Building, on_delete=models.PROTECT, related_name="expenses", verbose_name="ساختمان")
    category = models.CharField("دسته", max_length=10, choices=CAT, default="other")
    amount = models.PositiveBigIntegerField("مبلغ (تومان)")
    date = models.DateField("تاریخ")
    description = models.CharField("شرح", max_length=200, blank=True)
    vendor = models.CharField("فروشنده / پیمانکار", max_length=100, blank=True)
    invoice = models.FileField("عکس فاکتور", upload_to=invoice_path, blank=True)
    status = models.CharField("وضعیت", max_length=8, choices=STATUS, default="approved")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    created = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        verbose_name = "هزینه"
        verbose_name_plural = "هزینه‌ها"
        ordering = ["-date", "-id"]
        indexes = [models.Index(fields=["building", "is_void", "status", "date"])]

    def __str__(self):
        return f"{self.get_category_display()} - {self.amount:,}"
