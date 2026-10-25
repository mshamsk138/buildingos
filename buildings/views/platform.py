"""پنل پلتفرم (فقط superuser): ساختمان‌ها، اشتراک، سازمان‌ها، کاربران، ممیزی، سلامت سیستم.
داده‌ی مالی تک‌تک ساختمان‌ها اینجا نمایش داده نمی‌شود — فقط آمار کلی."""
import datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.utils import timezone

from ..audit import audit
from ..models import AuditLog, Building, Membership, Organization, OrganizationMember, Profile, Unit
from ..permissions import platform_only
from ..utils.jalali import parse_jalali
from ..utils.text import normalize_fa, normalize_mobile, parse_int
from .common import paginate

User = get_user_model()


@platform_only
def platform_home(request):
    week = timezone.now() - datetime.timedelta(days=7)
    return render(request, "app/platform/home.html", {
        "stats": {"buildings": Building.objects.count(), "active": Building.objects.filter(is_active=True).count(),
                  "units": Unit.objects.count(), "users": User.objects.filter(is_active=True).count(),
                  "orgs": Organization.objects.count(),
                  "logins_week": AuditLog.objects.filter(action="auth.login", created__gte=week).count()},
        "expiring": Building.objects.filter(subscription_until__lte=timezone.localdate() + datetime.timedelta(days=14),
                                            subscription_until__isnull=False, is_active=True)[:10],
        "security": AuditLog.objects.filter(action__in=["auth.locked", "member.password_reset", "payment.void",
                                                        "charge.void_batch"]).select_related("actor", "building")[:10]})


@platform_only
def platform_buildings(request):
    if request.method == "POST":
        a = request.POST.get("a")
        if a == "create":
            name = request.POST.get("name", "").strip()[:100]
            if name:
                b = Building.objects.create(name=name, city=request.POST.get("city", "").strip()[:60],
                                            organization=Organization.objects.filter(
                                                pk=parse_int(request.POST.get("org"))).first())
                mphone = normalize_mobile(request.POST.get("manager", ""))
                if mphone:
                    u = User.objects.filter(username=mphone).first()
                    if u:
                        Membership.objects.get_or_create(user=u, building=b, role="manager")
                audit(request, "platform.building_create", b, f"ثبت ساختمان {name}", building=b)
                messages.success(request, "ساختمان ثبت شد." + ("" if mphone else " از بخش اعضا برای مدیرش دعوت‌نامه بسازید."))
                request.session["building_id"] = b.pk
        else:
            b = Building.objects.filter(pk=parse_int(request.POST.get("id"))).first()
            if b and a == "toggle":
                b.is_active = not b.is_active
                b.save(update_fields=["is_active"])
                audit(request, "platform.building_toggle", b, f"{'فعال‌سازی' if b.is_active else 'تعلیق'} {b.name}", building=b)
            elif b and a == "plan":
                if request.POST.get("plan") in dict(Building.PLANS):
                    b.plan = request.POST["plan"]
                b.subscription_until = parse_jalali(request.POST.get("until", ""))
                b.organization = Organization.objects.filter(pk=parse_int(request.POST.get("org"))).first()
                b.save(update_fields=["plan", "subscription_until", "organization"])
                audit(request, "platform.building_plan", b, f"اشتراک {b.name}: {b.get_plan_display()}", building=b)
            messages.success(request, "ذخیره شد.")
        return redirect("/platform/buildings/")
    q = normalize_fa(request.GET.get("q", ""))
    qs = Building.objects.annotate(nu=Count("units", distinct=True),
                                   nm=Count("memberships", filter=Q(memberships__is_active=True), distinct=True)
                                   ).select_related("organization").order_by("-is_active", "name")
    rows = [b for b in qs if not q or q in normalize_fa(f"{b.name} {b.city}")]
    return render(request, "app/platform/buildings.html", {"rows": rows, "q": request.GET.get("q", ""),
                                                           "orgs": Organization.objects.all(), "plans": Building.PLANS})


@platform_only
def platform_orgs(request):
    if request.method == "POST":
        a = request.POST.get("a")
        if a == "create" and request.POST.get("name", "").strip():
            o = Organization.objects.create(name=request.POST["name"].strip()[:150],
                                            phone=request.POST.get("phone", "").strip()[:20])
            audit(request, "platform.org_create", o, f"سازمان {o.name}", building=None)
        elif a == "member":
            o = Organization.objects.filter(pk=parse_int(request.POST.get("id"))).first()
            u = User.objects.filter(username=normalize_mobile(request.POST.get("user", "")) or
                                    request.POST.get("user", "").strip()).first()
            if o and u:
                OrganizationMember.objects.get_or_create(org=o, user=u)
                audit(request, "platform.org_member", o, f"افزودن {u.username} به {o.name}", building=None)
            else:
                messages.error(request, "کاربر پیدا نشد.")
        elif a == "toggle":
            o = Organization.objects.filter(pk=parse_int(request.POST.get("id"))).first()
            if o:
                o.is_active = not o.is_active
                o.save(update_fields=["is_active"])
        return redirect("/platform/orgs/")
    return render(request, "app/platform/orgs.html", {
        "rows": Organization.objects.annotate(nb=Count("buildings")).prefetch_related("members__user")})


@platform_only
def platform_users(request):
    if request.method == "POST":
        u = User.objects.filter(pk=parse_int(request.POST.get("id"))).first()
        a = request.POST.get("a")
        if u and u.pk != request.user.pk:
            if a == "toggle":
                u.is_active = not u.is_active
                u.save(update_fields=["is_active"])
                audit(request, "platform.user_toggle", u, f"{'فعال' if u.is_active else 'غیرفعال'}‌سازی {u.username}", building=None)
            elif a == "unlock":
                p, _ = Profile.objects.get_or_create(user=u)
                p.locked, p.fails = False, 0
                p.save()
                audit(request, "platform.user_unlock", u, f"رفع قفل {u.username}", building=None)
        return redirect(f"/platform/users/?q={request.POST.get('q', '')}")
    q = request.GET.get("q", "").strip()
    qs = User.objects.select_related("profile").annotate(nm=Count("memberships", filter=Q(memberships__is_active=True)))
    if q:
        qs = qs.filter(Q(username__icontains=normalize_mobile(q) or q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
    return render(request, "app/platform/users.html", {"page": paginate(request, qs.order_by("-date_joined"), 40), "q": q})


@platform_only
def platform_audit(request):
    qs = AuditLog.objects.select_related("actor", "building")
    a = request.GET.get("a", "").strip()
    if a:
        qs = qs.filter(action__startswith=a)
    bid = parse_int(request.GET.get("bid"))
    if bid:
        qs = qs.filter(building_id=bid)
    return render(request, "app/platform/audit.html", {"page": paginate(request, qs, 50), "a": a})


@platform_only
def platform_health(request):
    checks = []
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        checks.append(("دیتابیس", True, connection.vendor))
    except Exception as e:  # pragma: no cover
        checks.append(("دیتابیس", False, e.__class__.__name__))
    pending = MigrationExecutor(connection).migration_plan(MigrationExecutor(connection).loader.graph.leaf_nodes())
    checks.append(("Migrationهای اعمال‌نشده", not pending, f"{len(pending)} مورد"))
    media_ok = settings.MEDIA_ROOT.exists() or not settings.MEDIA_ROOT.parent.exists()
    checks.append(("پوشه‌ی فایل‌ها (media)", media_ok, str(settings.MEDIA_ROOT)))
    checks.append(("حالت DEBUG خاموش", not settings.DEBUG, "روشن" if settings.DEBUG else "خاموش"))
    checks.append(("درگاه پرداخت", bool(settings.PAYMENT_PROVIDER), settings.PAYMENT_PROVIDER or "تنظیم نشده"))
    checks.append(("پیامک", settings.SMS_BACKEND not in ("disabled",), settings.SMS_BACKEND))
    checks.append(("کوکی امن", getattr(settings, "SESSION_COOKIE_SECURE", False), ""))
    from ..services.exports import pdf_supported
    checks.append(("ساخت PDF فارسی", pdf_supported(), "Pillow + raqm"))
    return render(request, "app/platform/health.html", {"checks": checks})
