"""انتقال داده‌های نسخه‌ی قبل به مدل چندساختمانی — بدون حذف هیچ ستون یا رکوردی.

1. Profile(role=resident, unit) → Membership(owner یا tenant بر اساس وضعیت اشغال واحد)
   Profile(role=guard)          → Membership(guard)
2. کاربران is_staff غیر superuser (که در نسخه‌ی قبل مدیر همه‌ی ساختمان‌ها بودند) → Membership(manager) در همه‌ی ساختمان‌ها
   (رفتار قبلی حفظ می‌شود؛ مدیر پلتفرم می‌تواند بعداً محدودش کند).
3. فیلدهای مالک/مستأجر روی واحد → سابقه‌ی سکونت (Occupancy)
4. شارژهای قبلی بر اساس (ساختمان، دوره، عنوان) → ChargeBatch(legacy=True, status=issued)
5. وضعیت درخواست‌ها: open→new، doing→in_progress، done→resolved
6. شماره‌ی رسید برای پرداخت‌های قبلی
7. «آخرین بازدید تابلو اعلانات» → NoticeRead
"""
import re

from django.db import migrations

TICKET_MAP = {"open": "new", "doing": "in_progress", "done": "resolved"}
PHONE = re.compile(r"^09\d{9}$")


def forward(apps, schema_editor):
    User = apps.get_model("auth", "User")
    Building = apps.get_model("buildings", "Building")
    Unit = apps.get_model("buildings", "Unit")
    Profile = apps.get_model("buildings", "Profile")
    Membership = apps.get_model("buildings", "Membership")
    Occupancy = apps.get_model("buildings", "Occupancy")
    Charge = apps.get_model("buildings", "Charge")
    ChargeBatch = apps.get_model("buildings", "ChargeBatch")
    Ticket = apps.get_model("buildings", "Ticket")
    Payment = apps.get_model("buildings", "Payment")
    Notice = apps.get_model("buildings", "Notice")
    NoticeRead = apps.get_model("buildings", "NoticeRead")
    first_building = Building.objects.order_by("id").first()

    # 1) نقش‌های قبلی
    for p in Profile.objects.select_related("unit", "user"):
        if p.role == "resident" and p.unit_id:
            unit = Unit.objects.get(pk=p.unit_id)
            role = "tenant" if unit.occupancy == "tenant" else "owner"
            Membership.objects.get_or_create(user_id=p.user_id, building_id=unit.building_id, role=role, unit_id=unit.pk)
        elif p.role == "guard":
            b = p.building_id or (first_building.pk if first_building else None)
            if b:
                Membership.objects.get_or_create(user_id=p.user_id, building_id=b, role="guard", unit=None)
        if not p.phone and PHONE.match(p.user.username or ""):
            p.phone = p.user.username
            p.save(update_fields=["phone"])

    # 2) مدیران قبلی
    for u in User.objects.filter(is_staff=True, is_superuser=False):
        for b in Building.objects.all():
            Membership.objects.get_or_create(user_id=u.pk, building_id=b.pk, role="manager", unit=None)

    # 3) سابقه‌ی سکونت
    for unit in Unit.objects.all():
        if unit.owner_name and not Occupancy.objects.filter(unit=unit, kind="owner").exists():
            Occupancy.objects.create(unit=unit, kind="owner", name=unit.owner_name, phone=unit.owner_phone or "")
        if unit.tenant_name and not Occupancy.objects.filter(unit=unit, kind="tenant").exists():
            Occupancy.objects.create(unit=unit, kind="tenant", name=unit.tenant_name, phone=unit.tenant_phone or "")

    # 4) دسته‌ی صدور برای شارژهای قبلی
    groups = {}
    for c in Charge.objects.filter(batch__isnull=True).select_related("unit"):
        groups.setdefault((c.unit.building_id, c.period, c.title), []).append(c)
    for (bid, period, title), charges in groups.items():
        cat = "monthly" if title == "شارژ ماهانه" else "special"
        first = min(c.created for c in charges)
        batch = ChargeBatch.objects.create(building_id=bid, period=period, title=title, category=cat, method="custom",
                                           status="issued", legacy=True, issued_at=first, created=first,
                                           total=sum(c.amount for c in charges))
        for c in charges:
            c.batch_id = batch.pk
            c.category = cat
            c.save(update_fields=["batch", "category"])

    # 5) وضعیت درخواست‌ها
    for old, new in TICKET_MAP.items():
        Ticket.objects.filter(status=old).update(status=new)

    # 6) شماره‌ی رسید
    for pay in Payment.objects.filter(receipt_no=""):
        pay.receipt_no = f"R{pay.pk:07d}"
        pay.save(update_fields=["receipt_no"])

    # 7) خوانده‌شده‌ها
    for p in Profile.objects.exclude(notices_seen_at=None):
        for n in Notice.objects.filter(created__lte=p.notices_seen_at):
            NoticeRead.objects.get_or_create(notice_id=n.pk, user_id=p.user_id)


def backward(apps, schema_editor):
    """فقط وضعیت درخواست‌ها برگردانده می‌شود؛ رکوردهای جدید (عضویت، سابقه، batch) با برگشت migration ساختار حذف می‌شوند."""
    Ticket = apps.get_model("buildings", "Ticket")
    for old, new in TICKET_MAP.items():
        Ticket.objects.filter(status=new).update(status=old)
    Ticket.objects.filter(status__in=["review"]).update(status="open")
    Ticket.objects.filter(status__in=["closed"]).update(status="done")


class Migration(migrations.Migration):
    dependencies = [("buildings", "0003_platform_domain"), ("auth", "0012_alter_user_first_name_max_length")]
    operations = [migrations.RunPython(forward, backward)]
