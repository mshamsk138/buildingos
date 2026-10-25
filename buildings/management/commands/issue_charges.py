from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from buildings.audit import audit
from buildings.models import Building
from buildings.services import charges
from buildings.utils.text import en_digits


class Command(BaseCommand):
    help = "صدور شارژ از خط فرمان (همان موتور رابط کاربری: پیش‌نویس ← صدور). مثال: issue_charges 1 1405/07"

    def add_arguments(self, p):
        p.add_argument("building_id", type=int)
        p.add_argument("period", help="مثلاً 1405/07")
        p.add_argument("--title")
        p.add_argument("--total", type=int, help="مبلغ کل شارژ خاص (به نسبت متراژ × ضریب تقسیم می‌شود)")
        p.add_argument("--override", default="", help="دلیل صدور دوباره برای همان دوره")
        p.add_argument("--dry-run", action="store_true", help="فقط پیش‌نمایش؛ چیزی ثبت نمی‌شود")

    def handle(self, *args, building_id, period, title, total, override, dry_run, **opts):
        b = Building.objects.filter(pk=building_id).first()
        if not b:
            raise CommandError("ساختمان پیدا نشد")
        actor = get_user_model().objects.filter(is_superuser=True).order_by("pk").first()
        batch = None
        try:
            batch = charges.save_draft(b, actor, period=en_digits(period).strip(),
                                       category="special" if total else "monthly", title=title or "",
                                       method="area" if total else "formula", total=total, params={})
            rows, s = charges.preview(batch)
            for u, a in rows:
                self.stdout.write(f"  واحد {u.number}: {a:,}")
            self.stdout.write(f"جمع: {s:,} تومان برای {len(rows)} واحد")
            if dry_run:
                batch.delete()
                self.stdout.write("پیش‌نمایش (چیزی ثبت نشد).")
                return
            n = charges.issue(batch, actor, override)
        except charges.ChargeError as e:
            if batch is not None and batch.pk:
                batch.refresh_from_db()
                if batch.status == "draft":
                    batch.delete()  # پیش‌نویس ناموفقِ خط فرمان باقی نماند
            raise CommandError(str(e))
        audit(None, "charge.issue", batch, f"صدور از خط فرمان {batch.title} {batch.period} برای {n} واحد", building=b)
        self.stdout.write(self.style.SUCCESS(f"{n} شارژ صادر شد"))
