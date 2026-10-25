"""یادآوری سررسید و بدهی — برای اجرای روزانه با cron/systemd timer.
اجرای چندباره در یک روز اعلان تکراری نمی‌سازد (dedupe_key) و سقف روزانه‌ی هر کاربر رعایت می‌شود."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from buildings.models import Building
from buildings.notify import notify, unit_members
from buildings.services.ledger import unit_statement
from buildings.utils.jalali import jlong
from buildings.utils.text import money


class Command(BaseCommand):
    help = "ارسال یادآوری سررسید (۳ روز مانده) و بدهی سررسیدگذشته (هفتگی)"

    def handle(self, *args, **opts):
        today = timezone.localdate()
        week = today.isocalendar()[1]
        sent = 0
        for b in Building.objects.filter(is_active=True):
            for u in b.units.filter(is_active=True):
                st = unit_statement(u, today)
                users = None
                for cs in st.charges:
                    if cs.remaining <= 0 or not cs.charge.due_date:
                        continue
                    users = users if users is not None else unit_members(u)
                    if not users:
                        break
                    days_left = (cs.charge.due_date - today).days
                    if 0 <= days_left <= 3:
                        sent += notify(users, "due", f"سررسید {cs.charge.title}",
                                       f"{money(cs.remaining)} تا {jlong(cs.charge.due_date)}", url="/me/charges/",
                                       building=b, dedupe=f"due:{cs.charge.pk}")
                    elif cs.overdue_days:
                        sent += notify(users, "overdue", "یادآوری بدهی",
                                       f"{cs.charge.title}: {money(cs.remaining)} از سررسید گذشته است",
                                       url="/me/charges/", building=b, dedupe=f"overdue:{cs.charge.pk}:{today.year}-w{week}")
        self.stdout.write(f"{sent} یادآوری ارسال شد")
