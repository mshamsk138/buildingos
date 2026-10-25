"""دامنه‌ی ساختمان: سازمان، ساختمان، واحد، سکونت، عضویت، پروفایل."""
import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


def _token():
    return uuid.uuid4().hex


class Organization(models.Model):
    """شرکت/مجموعه‌ی مدیریت که چند ساختمان را نظارت می‌کند (اختیاری)."""
    name = models.CharField("نام", max_length=150)
    phone = models.CharField("تلفن", max_length=20, blank=True)
    is_active = models.BooleanField("فعال", default=True)
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "سازمان مدیریت"
        verbose_name_plural = "سازمان‌های مدیریت"

    def __str__(self):
        return self.name


class OrganizationMember(models.Model):
    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="members", verbose_name="سازمان")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="org_memberships")
    role = models.CharField("نقش", max_length=10, default="admin", choices=[("admin", "مدیر سازمان")])
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ("org", "user")
        verbose_name = "عضو سازمان"
        verbose_name_plural = "اعضای سازمان"


class Building(models.Model):
    PLANS = [("free", "رایگان"), ("basic", "پایه"), ("pro", "حرفه‌ای")]
    TRANSPARENCY = [("full", "کامل: ساکنین ریز هزینه‌ها و فاکتورها را می‌بینند"),
                    ("summary", "خلاصه: فقط جمع‌ها"),
                    ("none", "بدون گزارش مالی برای ساکنین")]
    name = models.CharField("نام ساختمان", max_length=100)
    charge_per_m2 = models.PositiveBigIntegerField("شارژ هر متر (تومان)", default=0)
    fixed_charge = models.PositiveBigIntegerField("شارژ ثابت هر واحد (تومان)", default=0)
    organization = models.ForeignKey(Organization, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="buildings", verbose_name="سازمان مدیریت")
    city = models.CharField("شهر", max_length=60, blank=True)
    address = models.TextField("نشانی", blank=True)
    postal_code = models.CharField("کد پستی", max_length=10, blank=True)
    is_active = models.BooleanField("فعال", default=True, help_text="ساختمان تعلیق‌شده فقط برای پلتفرم قابل دسترسی است")
    plan = models.CharField("طرح اشتراک", max_length=10, choices=PLANS, default="free")
    subscription_until = models.DateField("اعتبار اشتراک تا", null=True, blank=True)
    due_day = models.PositiveSmallIntegerField("روز سررسید شارژ در ماه", default=10)
    transparency = models.CharField("شفافیت مالی برای ساکنین", max_length=10, choices=TRANSPARENCY, default="full")
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "ساختمان"
        verbose_name_plural = "ساختمان‌ها"
        ordering = ["name"]

    def __str__(self):
        return self.name

    # سازگاری با کد قبلی؛ محاسبه‌ی اصلی در services/ledger.py است
    @property
    def income(self):
        from ..services.ledger import building_totals
        return building_totals(self)["income"]

    @property
    def spent(self):
        from ..services.ledger import building_totals
        return building_totals(self)["spent"]

    @property
    def cash(self):
        from ..services.ledger import building_totals
        return building_totals(self)["cash"]


class Unit(models.Model):
    KIND = [("res", "مسکونی"), ("com", "تجاری")]
    OCC = [("owner", "ساکن (مالک)"), ("tenant", "مستأجر"), ("seasonal", "فصلی"), ("vacant", "خالی")]
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="units", verbose_name="ساختمان")
    number = models.CharField("شماره واحد", max_length=10)
    block = models.CharField("بلوک / ورودی", max_length=30, blank=True)
    floor = models.SmallIntegerField("طبقه", default=0)
    area = models.DecimalField("متراژ", max_digits=7, decimal_places=2)
    kind = models.CharField("نوع", max_length=3, choices=KIND, default="res")
    occupancy = models.CharField("وضعیت اشغال", max_length=10, choices=OCC, default="owner")
    # نام/تلفن «فعلی» برای نمایش سریع؛ تاریخچه‌ی کامل در Occupancy
    owner_name = models.CharField("مالک", max_length=100, blank=True)
    owner_phone = models.CharField("تلفن مالک", max_length=15, blank=True)
    tenant_name = models.CharField("مستأجر", max_length=100, blank=True)
    tenant_phone = models.CharField("تلفن مستأجر", max_length=15, blank=True)
    resident_count = models.PositiveSmallIntegerField("تعداد نفرات", default=1)
    parking = models.CharField("پارکینگ", max_length=40, blank=True)
    storage = models.CharField("انباری", max_length=40, blank=True)
    coefficient = models.DecimalField("ضریب شارژ", max_digits=4, decimal_places=2, default=1)
    charge_override = models.PositiveBigIntegerField("شارژ ثابت دستی (اختیاری)", null=True, blank=True,
                                                     help_text="اگر پر شود، به‌جای فرمول ساختمان استفاده می‌شود")
    opening_balance = models.BigIntegerField("مانده‌ی اول دوره", default=0, help_text="بدهی مثبت، بستانکاری منفی")
    is_active = models.BooleanField("فعال", default=True)
    note = models.CharField("یادداشت", max_length=200, blank=True)

    class Meta:
        verbose_name = "واحد"
        verbose_name_plural = "واحدها"
        unique_together = ("building", "number")
        ordering = ["building", "floor", "number"]

    def __str__(self):
        return f"{self.building} - واحد {self.number}"

    def default_charge(self):
        if self.charge_override is not None:
            return self.charge_override
        b = self.building
        total = (Decimal(b.fixed_charge) + self.area * b.charge_per_m2) * self.coefficient
        return int(total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    @property
    def balance(self):
        """مثبت = بدهکار، منفی = بستانکار (از دفتر حساب)."""
        from ..services.ledger import unit_balance
        return unit_balance(self)


class Occupancy(models.Model):
    """تاریخچه‌ی مالکیت و سکونت؛ با تغییر ساکن، سابقه‌ی مالی واحد حفظ می‌شود."""
    KIND = [("owner", "مالک"), ("tenant", "مستأجر")]
    unit = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name="occupancies", verbose_name="واحد")
    kind = models.CharField("نوع", max_length=6, choices=KIND)
    name = models.CharField("نام", max_length=100)
    phone = models.CharField("موبایل", max_length=15, blank=True)
    start_date = models.DateField("از تاریخ", default=timezone.localdate)
    end_date = models.DateField("تا تاریخ", null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="occupancies")
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "سابقه‌ی سکونت"
        verbose_name_plural = "سوابق سکونت"
        ordering = ["-start_date", "-id"]

    def __str__(self):
        return f"{self.unit} - {self.get_kind_display()}: {self.name}"


class Membership(models.Model):
    """عضویت کاربر در ساختمان با نقش مشخص. یک کاربر می‌تواند در چند ساختمان و با چند نقش عضو باشد."""
    ROLES = [("manager", "مدیر ساختمان"), ("accountant", "حسابدار"), ("guard", "نگهبان"),
             ("owner", "مالک"), ("tenant", "مستأجر")]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships",
                             verbose_name="کاربر")
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="memberships", verbose_name="ساختمان")
    role = models.CharField("نقش", max_length=10, choices=ROLES)
    unit = models.ForeignKey(Unit, null=True, blank=True, on_delete=models.CASCADE, related_name="memberships",
                             verbose_name="واحد")
    is_active = models.BooleanField("فعال", default=True)
    start_date = models.DateField("از تاریخ", default=timezone.localdate)
    end_date = models.DateField("تا تاریخ", null=True, blank=True)
    created = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        verbose_name = "عضویت"
        verbose_name_plural = "عضویت‌ها"
        indexes = [models.Index(fields=["user", "building", "is_active"])]

    def __str__(self):
        u = f" / واحد {self.unit.number}" if self.unit_id else ""
        return f"{self.user} @ {self.building} ({self.get_role_display()}{u})"


class Profile(models.Model):
    """تنظیمات و وضعیت امنیتی کاربر (نقش‌ها در Membership هستند؛ role/unit/building قدیمی فقط برای سازگاری)."""
    ROLE = [("guard", "نگهبان"), ("resident", "ساکن"), ("", "—")]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile",
                                verbose_name="کاربر")
    role = models.CharField("نقش (قدیمی)", max_length=10, choices=ROLE, blank=True, default="")
    building = models.ForeignKey(Building, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="ساختمان (قدیمی)")
    unit = models.ForeignKey(Unit, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="واحد (قدیمی)")
    phone = models.CharField("موبایل", max_length=15, blank=True)
    fails = models.PositiveSmallIntegerField("تلاش ناموفق", default=0)
    locked = models.BooleanField("قفل شده", default=False)
    must_change = models.BooleanField("باید رمز را تغییر دهد", default=True)
    notices_seen_at = models.DateTimeField("آخرین بازدید تابلو اعلانات (قدیمی)", null=True, blank=True)
    notify_prefs = models.JSONField("تنظیمات اطلاع‌رسانی", default=dict, blank=True)

    class Meta:
        verbose_name = "پروفایل کاربر"
        verbose_name_plural = "پروفایل کاربران"

    def __str__(self):
        return str(self.user)


class Invitation(models.Model):
    """دعوت‌نامه برای عضویت (ساکن، نگهبان، حسابدار، مدیر) با لینک یک‌بارمصرف."""
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="invitations")
    role = models.CharField("نقش", max_length=10, choices=Membership.ROLES)
    unit = models.ForeignKey(Unit, null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField("نام", max_length=100, blank=True)
    phone = models.CharField("موبایل", max_length=15, blank=True)
    token = models.CharField(max_length=32, default=_token, unique=True)
    expires_at = models.DateTimeField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created = models.DateTimeField(default=timezone.now)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked = models.BooleanField(default=False)

    class Meta:
        verbose_name = "دعوت‌نامه"
        verbose_name_plural = "دعوت‌نامه‌ها"
        ordering = ["-created"]

    @property
    def usable(self):
        return not self.revoked and not self.accepted_at and self.expires_at > timezone.now()


class UserSession(models.Model):
    """برای نمایش و قطع نشست‌های فعال کاربر."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="app_sessions")
    session_key = models.CharField(max_length=64, unique=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=200, blank=True)
    created = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now)


class PasswordResetCode(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    used_at = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(default=timezone.now)


class Facility(models.Model):
    """امکانات مشاع (استخر، سالن، لابی...)."""
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="facilities")
    name = models.CharField("نام", max_length=80)
    note = models.CharField("توضیح", max_length=200, blank=True)

    class Meta:
        verbose_name = "امکانات مشاع"
        verbose_name_plural = "امکانات مشاع"

    def __str__(self):
        return self.name


class BuildingContact(models.Model):
    """تماس‌های مهم ساختمان (مدیر، تأسیسات، آسانسور...) قابل مشاهده برای ساکنین."""
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="contacts")
    title = models.CharField("عنوان", max_length=60)
    name = models.CharField("نام", max_length=80, blank=True)
    phone = models.CharField("تلفن", max_length=20)

    class Meta:
        verbose_name = "تماس مهم"
        verbose_name_plural = "تماس‌های مهم"

    def __str__(self):
        return f"{self.title}: {self.phone}"


class BuildingDocument(models.Model):
    VIS = [("managers", "فقط مدیران"), ("members", "همه‌ی اعضا")]
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField("عنوان", max_length=120)
    file = models.FileField("فایل", upload_to="documents/%Y/")
    visibility = models.CharField("دسترسی", max_length=10, choices=VIS, default="managers")
    created = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        verbose_name = "سند ساختمان"
        verbose_name_plural = "اسناد ساختمان"
        ordering = ["-created"]
