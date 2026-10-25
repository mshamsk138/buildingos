"""ممیزی و اعلان‌های درون‌برنامه."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from .core import Building


class AuditLog(models.Model):
    """ثبت عملیات حساس (مالی، دسترسی، عضویت). هرگز رمز، OTP یا داده‌ی کامل درگاه ذخیره نمی‌شود."""
    building = models.ForeignKey(Building, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_logs")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=40, db_index=True)
    target_type = models.CharField(max_length=40, blank=True)
    target_id = models.CharField(max_length=40, blank=True)
    summary = models.CharField(max_length=250, blank=True)
    data = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "رویداد ممیزی"
        verbose_name_plural = "لاگ ممیزی"
        ordering = ["-created", "-id"]
        indexes = [models.Index(fields=["building", "created"])]

    def __str__(self):
        return f"{self.created:%Y-%m-%d %H:%M} {self.action} {self.summary}"


class Notification(models.Model):
    KIND = [("charge", "شارژ جدید"), ("due", "سررسید نزدیک"), ("overdue", "بدهی سررسیدگذشته"),
            ("payment", "پرداخت موفق"), ("notice", "اعلان جدید"), ("ticket", "به‌روزرسانی درخواست"),
            ("package", "بسته‌ی رسیده"), ("admin", "هشدار مدیریتی")]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    building = models.ForeignKey(Building, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=8, choices=KIND)
    title = models.CharField(max_length=150)
    body = models.CharField(max_length=300, blank=True)
    url = models.CharField(max_length=200, blank=True)
    created = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True, blank=True)
    dedupe_key = models.CharField(max_length=120, null=True, blank=True, unique=True)

    class Meta:
        ordering = ["-created", "-id"]
        indexes = [models.Index(fields=["user", "read_at"])]
