"""اجرای سیاست نگهداری داده (روزانه). مقادیر در env: VISIT_RETENTION_DAYS، NOTIFICATION_RETENTION_DAYS، AUDIT_RETENTION_DAYS.
داده‌ی مالی هرگز پاک نمی‌شود."""
from datetime import timedelta

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand
from django.utils import timezone

from buildings.models import AuditLog, Notification, PasswordResetCode, PaymentIntent, UserSession, Visit


class Command(BaseCommand):
    help = "پاک‌سازی سوابق تردد، اعلان‌ها و نشست‌های قدیمی طبق سیاست نگهداری"

    def add_arguments(self, p):
        p.add_argument("--dry-run", action="store_true")

    def handle(self, *args, dry_run=False, **opts):
        now = timezone.now()
        plan = [
            ("تردد", Visit.objects.filter(arrived__lt=now - timedelta(days=settings.VISIT_RETENTION_DAYS))),
            ("اعلان", Notification.objects.filter(created__lt=now - timedelta(days=settings.NOTIFICATION_RETENTION_DAYS))),
            ("ممیزی", AuditLog.objects.filter(created__lt=now - timedelta(days=settings.AUDIT_RETENTION_DAYS))),
            ("کد بازیابی", PasswordResetCode.objects.filter(created__lt=now - timedelta(days=2))),
            ("نشست منقضی", UserSession.objects.exclude(session_key__in=Session.objects.filter(
                expire_date__gt=now).values("session_key"))),
            ("تراکنش ناتمام", PaymentIntent.objects.filter(status__in=["created", "redirected"],
                                                          created__lt=now - timedelta(hours=2))),
        ]
        for label, qs in plan:
            n = qs.count()
            if not dry_run and n:
                if label == "تراکنش ناتمام":
                    qs.update(status="expired")
                else:
                    qs.delete()
            self.stdout.write(f"{label}: {n}{' (پیش‌نمایش)' if dry_run else ''}")
        if not dry_run:
            Session.objects.filter(expire_date__lt=now).delete()
