"""داده‌ی نمایشی با هویت‌های ساختگی. فقط در DEBUG (یا با --force روی سرور آزمایشی)؛ هرگز روی داده‌ی واقعی.
ساختمان‌های نمایشی با پیشوند «(نمونه)» نام‌گذاری می‌شوند و اگر وجود داشته باشند دوباره ساخته نمی‌شوند."""
import datetime
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from buildings.models import (Building, BuildingContact, Expense, Facility, Membership, Notice, Occupancy, Profile,
                              Ticket, TicketEvent, Unit, Visit)
from buildings.services import charges as charge_svc
from buildings.services.payments import record_payment
from buildings.utils.jalali import due_date_for, shift_period, today_period

User = get_user_model()
PREFIX = "(نمونه) "

ACCOUNTS = {
    "manager": ("09121110000", "Modir@1405", "مهرداد", "کاظمی"),
    "accountant": ("09121110001", "Hesab@1405", "لیلا", "فرهادی"),
    "guard": ("09121110002", "Negahban@1405", "قاسم", "رحیمی"),
    "owner": ("09120000001", "Sakin@1405", "علی", "رضایی"),
    "tenant": ("09120000002", "Mostajer@1405", "سارا", "محمدی"),
    "manager2": ("09123330000", "Modir2@1405", "نرگس", "اکبری"),
}

UNITS_A = [  # شماره، طبقه، متراژ، اشغال، مالک، موبایل، مستأجر، نفرات
    ("101", 1, 92, "owner", "علی رضایی", "09120000001", "", 3),
    ("102", 1, 110, "tenant", "حمید شریفی", "09120000010", "سارا محمدی", 2),
    ("201", 2, 92, "seasonal", "رضا کریمی", "09120000003", "", 1),
    ("202", 2, 128, "owner", "مریم احمدی", "09120000004", "", 4),
    ("301", 3, 110, "vacant", "حسین نوری", "09120000005", "", 0),
    ("302", 3, 150, "owner", "نگار صادقی", "09120000006", "", 3),
    ("401", 4, 92, "tenant", "کامران یزدانی", "09120000007", "پویا عباسی", 2),
    ("402", 4, 128, "owner", "فرزانه موسوی", "09120000008", "", 2),
    ("501", 5, 140, "owner", "بهزاد رستمی", "09120000009", "", 5),
    ("502", 5, 140, "owner", "شیرین قاسمی", "09120000011", "", 2),
]
UNITS_B = [
    ("1", 1, 85, "owner", "داوود پارسا", "09123330001", "", 2),
    ("2", 1, 85, "tenant", "زهره نیک‌نام", "09123330002", "امید صالحی", 3),
    ("3", 2, 95, "owner", "یاسمن کیانی", "09123330003", "", 1),
    ("4", 2, 95, "owner", "جواد حیدری", "09123330004", "", 4),
]


def _user(key):
    un, pw, fn, ln = ACCOUNTS[key]
    u = User.objects.filter(username=un).first()
    if not u:
        u = User.objects.create_user(un, password=pw, first_name=fn, last_name=ln)
    Profile.objects.update_or_create(user=u, defaults={"phone": un, "must_change": False})
    return u


class Command(BaseCommand):
    help = "ساخت داده‌ی نمایشی (فقط محیط توسعه/آزمایشی)"

    def add_arguments(self, p):
        p.add_argument("--force", action="store_true", help="اجرا با DEBUG خاموش (فقط سرور آزمایشی!)")

    def handle(self, *args, force=False, **opts):
        if not settings.DEBUG and not force:
            raise CommandError("داده‌ی نمایشی فقط در محیط توسعه ساخته می‌شود (DJANGO_DEBUG=1).")
        if Building.objects.filter(name__startswith=PREFIX).exists():
            self.stdout.write("داده‌ی نمایشی از قبل وجود دارد.")
            return
        with transaction.atomic():
            self.make()
        self.stdout.write(self.style.SUCCESS("داده‌ی نمایشی ساخته شد. حساب‌ها:"))
        for role, (un, pw, fn, ln) in ACCOUNTS.items():
            self.stdout.write(f"  {role:10} {un} / {pw}  ({fn} {ln})")

    def make(self):
        today = timezone.localdate()
        cur = today_period()
        mgr, acc, grd, own, ten, mgr2 = (_user(k) for k in ("manager", "accountant", "guard", "owner", "tenant", "manager2"))

        a = Building.objects.create(name=PREFIX + "برج سرو بابلسر", city="بابلسر", address="خیابان ساحلی، کوچه‌ی نسترن، پلاک ۱۲",
                                    fixed_charge=500000, charge_per_m2=20000, due_day=10)
        b = Building.objects.create(name=PREFIX + "مجتمع افرا", city="ساری", fixed_charge=800000, charge_per_m2=15000, due_day=5)
        units = {}
        for bld, rows in ((a, UNITS_A), (b, UNITS_B)):
            for num, fl, area, occ, owner, oph, tenant, rc in rows:
                u = Unit.objects.create(building=bld, number=num, floor=fl, area=Decimal(area), occupancy=occ,
                                        owner_name=owner, owner_phone=oph, tenant_name=tenant, resident_count=rc,
                                        coefficient=Decimal("1.00"))
                Occupancy.objects.create(unit=u, kind="owner", name=owner, phone=oph,
                                         start_date=today - datetime.timedelta(days=900))
                if tenant:
                    Occupancy.objects.create(unit=u, kind="tenant", name=tenant, start_date=today - datetime.timedelta(days=200))
                units[(bld.pk, num)] = u
        # یک مستأجر قبلی برای نمایش تاریخچه
        Occupancy.objects.create(unit=units[(a.pk, "102")], kind="tenant", name="مستأجر قبلی (نمونه)",
                                 start_date=today - datetime.timedelta(days=600), end_date=today - datetime.timedelta(days=201))
        units[(a.pk, "101")].opening_balance = 450000
        units[(a.pk, "101")].save()

        M = Membership.objects.create
        M(user=mgr, building=a, role="manager")
        M(user=acc, building=a, role="accountant")
        M(user=grd, building=a, role="guard")
        M(user=own, building=a, role="owner", unit=units[(a.pk, "101")])
        M(user=ten, building=a, role="tenant", unit=units[(a.pk, "102")])
        M(user=mgr2, building=b, role="manager")

        # سه ماه شارژ ماهانه + یک شارژ خاص
        for k in (2, 1, 0):
            for bld in (a, b):
                p = shift_period(cur, -k)
                batch = charge_svc.save_draft(bld, mgr if bld == a else mgr2, period=p, category="monthly", title="",
                                              method="formula", total=None, params={})
                charge_svc.issue(batch, mgr if bld == a else mgr2)
        sp = charge_svc.save_draft(a, mgr, period=shift_period(cur, -1), category="special", title="تعمیر اساسی آسانسور",
                                   method="area", total=36000000, params={"skip_vacant": False},
                                   note="طبق صورت‌جلسه‌ی مجمع")
        charge_svc.issue(sp, mgr)

        # پرداخت‌ها: کامل، ناقص، بدون پرداخت
        def pay(bld, num, amount, days_ago, method="card"):
            record_payment(units[(bld.pk, num)], acc if bld == a else mgr2, amount, method=method,
                           date=today - datetime.timedelta(days=days_ago), reference=f"{700000 + days_ago * 13}")
        for num in ("202", "302", "402", "502"):
            u = units[(a.pk, num)]
            pay(a, num, max(u.balance, 0), 4)
        pay(a, "101", 3500000, 35, "cash")       # ناقص
        pay(a, "102", 2700000, 60)
        pay(a, "401", 1000000, 20, "transfer")
        pay(a, "501", 9000000, 50)
        pay(b, "1", 3000000, 10)
        pay(b, "3", 5000000, 12)

        # هزینه‌ها
        E = Expense.objects.create
        for k, (cat, amt, desc, vendor) in enumerate([
            ("clean", 4500000, "نظافت ماهانه‌ی مشاعات", "شرکت پاکان"), ("elevator", 2800000, "سرویس دوره‌ای آسانسور", "آسانسور البرز"),
            ("power", 3100000, "قبض برق مشاعات", ""), ("water", 1900000, "قبض آب", ""),
            ("repair", 36000000, "تعمیر اساسی موتور آسانسور", "آسانسور البرز"), ("garden", 1200000, "نگهداری فضای سبز", "باغبان")]):
            E(building=a, category=cat, amount=amt, date=today - datetime.timedelta(days=5 + k * 9), description=desc,
              vendor=vendor, created_by=acc, approved_by=mgr)
        E(building=a, category="equipment", amount=2400000, date=today - datetime.timedelta(days=2),
          description="خرید لامپ LED راه‌پله", vendor="الکتریکی نور", status="pending", created_by=acc)
        E(building=b, category="clean", amount=2500000, date=today - datetime.timedelta(days=7), description="نظافت",
          created_by=mgr2, approved_by=mgr2)

        # اعلانات
        Notice.objects.create(building=a, pinned=True, title="قطعی آب پنجشنبه از ساعت ۹ تا ۱۳", created_by=mgr,
                              text="به دلیل تعویض پمپ موتورخانه، آب ساختمان پنجشنبه صبح قطع است. لطفاً از قبل آب ذخیره کنید.")
        Notice.objects.create(building=a, title="مجمع عمومی سالانه‌ی ساکنین", audience="owners", created_by=mgr,
                              text="جمعه ساعت ۱۸ در لابی. دستور جلسه: بودجه‌ی سال آینده و بازسازی نما. حضور مالکین الزامی است.")
        Notice.objects.create(building=a, title="یادآوری قوانین پارکینگ", audience="residents", created_by=mgr,
                              text="لطفاً خودروها فقط در جای پارک اختصاصی پارک شوند.",
                              publish_at=timezone.now() - datetime.timedelta(days=40),
                              expires_at=timezone.now() - datetime.timedelta(days=10))
        Notice.objects.create(building=a, title="برنامه‌ی سم‌پاشی (پیش‌نویس)", status="draft", created_by=mgr)
        Notice.objects.create(building=b, title="اعلان ساختمان افرا", text="این اعلان فقط برای مجتمع افراست.", created_by=mgr2)

        # درخواست‌ها
        def ticket(unit, by, title, cat, status, pr="normal", text="", steps=()):
            t = Ticket.objects.create(building=unit.building, unit=unit, title=title, category=cat, priority=pr,
                                      status=status, text=text, created_by=by)
            TicketEvent.objects.create(ticket=t, actor=by, kind="created", new_status="new")
            for actor, kind, txt, old, new, internal in steps:
                TicketEvent.objects.create(ticket=t, actor=actor, kind=kind, text=txt, old_status=old, new_status=new,
                                           internal=internal)
            return t
        ticket(units[(a.pk, "101")], own, "چراغ راه‌پله‌ی طبقه ۲ خاموش است", "repair", "in_progress",
               steps=[(mgr, "status", "برقکار فردا مراجعه می‌کند.", "new", "in_progress", False),
                      (mgr, "note", "هزینه از محل تنخواه", "", "", True)])
        ticket(units[(a.pk, "102")], ten, "صدای زیاد کولر واحد بالایی", "noise", "new", pr="normal",
               text="از ساعت ۱۱ شب به بعد صدای کولر آزاردهنده است.")
        ticket(units[(a.pk, "101")], own, "نشتی آب در پارکینگ", "maintenance", "resolved", pr="high",
               steps=[(mgr, "status", "لوله‌کش نشتی را برطرف کرد.", "new", "resolved", False)])

        # نگهبانی
        V = Visit.objects.create
        V(building=a, unit=units[(a.pk, "101")], name="پیک دیجی‌کالا", kind="package", created_by=grd)
        V(building=a, unit=units[(a.pk, "202")], name="آقای تقوی (مهمان)", kind="guest", created_by=grd)
        v = V(building=a, unit=units[(a.pk, "302")], name="تعمیرکار پکیج", kind="service", created_by=grd)
        v.left = timezone.now()
        v.save()

        BuildingContact.objects.create(building=a, title="مدیر ساختمان", name="مهرداد کاظمی", phone="09121110000")
        BuildingContact.objects.create(building=a, title="سرویس آسانسور (۲۴ ساعته)", name="آسانسور البرز", phone="01135550000")
        BuildingContact.objects.create(building=a, title="نگهبانی", phone="01135551111")
        Facility.objects.create(building=a, name="لابی و سالن اجتماعات", note="رزرو با هماهنگی مدیر")
        Facility.objects.create(building=a, name="پارکینگ مهمان", note="۲ جای پارک")
