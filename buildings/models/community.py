"""دامنه‌ی ارتباطات و عملیات: اعلانات، درخواست‌ها، نگهبانی."""
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from .core import Building, Unit


def _random_name(prefix, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"{prefix}/{uuid.uuid4().hex}.{ext}"


def notice_upload(instance, filename):
    return _random_name(f"notices/{instance.building_id}", filename)


def ticket_upload(instance, filename):
    return _random_name(f"tickets/{instance.ticket.building_id}", filename)


class Notice(models.Model):
    STATUS = [("draft", "پیش‌نویس"), ("published", "منتشرشده")]
    AUDIENCE = [("all", "همه‌ی اعضا"), ("residents", "همه‌ی ساکنین (مالک و مستأجر)"), ("owners", "فقط مالکین"),
                ("tenants", "فقط مستأجرین"), ("staff", "مدیران و نگهبان")]
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="notices", verbose_name="ساختمان")
    title = models.CharField("عنوان", max_length=150)
    text = models.TextField("متن", blank=True)
    pinned = models.BooleanField("سنجاق‌شده", default=False, help_text="اعلان سنجاق‌شده همیشه بالای تابلو می‌ماند")
    status = models.CharField("وضعیت", max_length=9, choices=STATUS, default="published")
    audience = models.CharField("مخاطب", max_length=9, choices=AUDIENCE, default="all")
    publish_at = models.DateTimeField("زمان انتشار", default=timezone.now)
    expires_at = models.DateTimeField("انقضا", null=True, blank=True)
    attachment = models.FileField("پیوست", upload_to=notice_upload, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField("آخرین ویرایش", auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        verbose_name = "اعلان"
        verbose_name_plural = "تابلو اعلانات"
        ordering = ["-pinned", "-publish_at", "-id"]

    def __str__(self):
        return self.title


class NoticeRead(models.Model):
    notice = models.ForeignKey(Notice, on_delete=models.CASCADE, related_name="reads")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ("notice", "user")


class Ticket(models.Model):
    STATUS = [("new", "جدید"), ("review", "در حال بررسی"), ("in_progress", "در حال انجام"),
              ("resolved", "رفع شد"), ("closed", "بسته شد")]
    OPEN = ("new", "review", "in_progress")
    CATEGORY = [("maintenance", "نگهداری"), ("repair", "تعمیر"), ("cleaning", "نظافت"), ("noise", "شکایت سروصدا"),
                ("equipment", "تجهیزات ساختمان"), ("general", "درخواست عمومی"), ("other", "سایر")]
    PRIORITY = [("low", "کم"), ("normal", "عادی"), ("high", "زیاد"), ("urgent", "فوری")]
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="tickets", verbose_name="ساختمان")
    unit = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name="tickets", verbose_name="واحد")
    title = models.CharField("موضوع", max_length=150)
    text = models.TextField("توضیح", blank=True)
    category = models.CharField("نوع", max_length=12, choices=CATEGORY, default="repair")
    priority = models.CharField("اولویت", max_length=7, choices=PRIORITY, default="normal")
    status = models.CharField("وضعیت", max_length=12, choices=STATUS, default="new")
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="assigned_tickets", verbose_name="مسئول")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "درخواست تعمیر / شکایت"
        verbose_name_plural = "درخواست‌های تعمیر و شکایت"
        ordering = ["-created"]
        indexes = [models.Index(fields=["building", "status"])]

    def __str__(self):
        return f"{self.unit} - {self.title}"


class TicketEvent(models.Model):
    KIND = [("created", "ثبت"), ("status", "تغییر وضعیت"), ("comment", "پیام"), ("assign", "تعیین مسئول"),
            ("note", "یادداشت داخلی")]
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    kind = models.CharField(max_length=8, choices=KIND)
    old_status = models.CharField(max_length=12, blank=True)
    new_status = models.CharField(max_length=12, blank=True)
    text = models.TextField(blank=True)
    internal = models.BooleanField("داخلی (ساکن نمی‌بیند)", default=False)
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["created", "id"]


class TicketImage(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="images")
    file = models.FileField(upload_to=ticket_upload)
    created = models.DateTimeField(default=timezone.now)


class Visit(models.Model):
    KIND = [("guest", "مهمان"), ("package", "بسته"), ("courier", "پیک"), ("service", "تعمیرکار / خدمات"),
            ("other", "سایر")]
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="visits", verbose_name="ساختمان")
    unit = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name="visits", verbose_name="واحد")
    name = models.CharField("نام", max_length=100)
    kind = models.CharField("نوع", max_length=10, choices=KIND, default="guest")
    note = models.CharField("یادداشت", max_length=150, blank=True)
    arrived = models.DateTimeField("ورود", auto_now_add=True)
    left = models.DateTimeField("خروج/تحویل", null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")

    class Meta:
        verbose_name = "تردد"
        verbose_name_plural = "تردد و تحویل"
        ordering = ["-arrived"]
        indexes = [models.Index(fields=["building", "left"]), models.Index(fields=["building", "arrived"])]

    def __str__(self):
        return f"{self.name} - {self.unit} ({self.get_kind_display()})"
