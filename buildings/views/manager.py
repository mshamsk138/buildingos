"""داشبورد مدیر، واحدها، سکونت، اعضا و دعوت، تنظیمات ساختمان، ممیزی."""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..audit import audit
from ..models import (AuditLog, BuildingContact, BuildingDocument, ChargeBatch, Expense, Facility, Invitation,
                      Membership, Notice, Occupancy, Payment, Profile, Ticket, Unit, Visit)
from ..permissions import ROLE_LABELS, has_perm, perms_in, require, require_any, roles_in
from ..services import charges as charge_svc
from ..services.ledger import building_totals, period_collection, receivables, unit_statement, units_with_balance
from ..utils.jalali import MONTHS, period_label, period_of, period_range, shift_period, today_period
from ..utils.text import normalize_fa, normalize_mobile, parse_amount, parse_int
from ..utils.uploads import UploadError, validate_upload
from .common import get_scoped, jalali_parts, paginate


def pay_sheet_ctx(b, unit=None):
    import uuid
    ctx = {"idem": uuid.uuid4().hex, "today_parts": jalali_parts(timezone.localdate())}
    if unit is None:
        ctx["pay_units"] = units_with_balance(b).filter(is_active=True).order_by("floor", "number")
    else:
        ctx["pay_unit"] = unit
    return ctx

User = get_user_model()


def _monthly_series(b, months=6):
    """درآمد و هزینه‌ی ماه‌های اخیر (شمسی) برای نمودار — از داده‌ی واقعی دفتر."""
    cur = today_period()
    rows = []
    for k in range(months - 1, -1, -1):
        p = shift_period(cur, -k)
        start, end = period_range(p)
        t = building_totals(b, start, end)
        rows.append({"p": p, "label": MONTHS[int(p[5:]) - 1], "income": t["income"], "spent": t["spent"]})
    top = max([max(r["income"], r["spent"]) for r in rows] + [1])
    for r in rows:
        r["hi"] = round(r["income"] * 100 / top)
        r["hs"] = round(r["spent"] * 100 / top)
    return rows


@require("dashboard")
def dashboard(request):
    b = request.building
    t = building_totals(b)
    rec = receivables(b)
    per = today_period()
    charged, collected = period_collection(b, per)
    units = list(units_with_balance(b).filter(is_active=True).order_by("-bal")[:6])
    attention = []
    if rec["debtors"]:
        attention.append({"tone": "danger", "icon": "alert", "text": f"{rec['debtors']} واحد بدهکار است",
                          "href": "/units/?f=debt"})
    pending_exp = b.expenses.filter(status="pending", is_void=False).count()
    if pending_exp and has_perm(request.user, b, "expense.approve"):
        attention.append({"tone": "warn", "icon": "invoice", "text": f"{pending_exp} هزینه در انتظار تأیید",
                          "href": "/expenses/?s=pending"})
    open_t = b.tickets.filter(status__in=Ticket.OPEN).count()
    if open_t:
        attention.append({"tone": "info", "icon": "wrench", "text": f"{open_t} درخواست باز", "href": "/tickets/"})
    drafts = b.charge_batches.filter(status="draft").count()
    if drafts:
        attention.append({"tone": "info", "icon": "receipt", "text": f"{drafts} صدور شارژ پیش‌نویس", "href": "/charges/"})
    if not b.charge_batches.filter(period=per, category="monthly", status="issued").exists() and b.units.exists():
        attention.append({"tone": "warn", "icon": "receipt", "text": f"شارژ ماهانه‌ی {period_label(per)} هنوز صادر نشده",
                          "href": "/charges/new/"})
    return render(request, "app/dashboard.html", {
        "t": t, "rec": rec, "period": per, "charged": charged, "collected": collected,
        "rate": round(collected * 100 / charged) if charged else None,
        "series": _monthly_series(b), "top_debtors": [u for u in units if u.bal > 0],
        "attention": attention,
        "payments": Payment.objects.filter(unit__building=b, is_void=False).select_related("unit")[:6],
        "expenses": b.expenses.filter(is_void=False).order_by("-date", "-id")[:5],
        "unit_count": b.units.filter(is_active=True).count(),
        "visits_today": Visit.objects.filter(building=b, arrived__date=timezone.localdate()).count(),
        **pay_sheet_ctx(b),
    })


# ---------------------------------------------------------------- واحدها

@require("unit.view")
def units(request):
    b = request.building
    qs = units_with_balance(b).order_by("block", "floor", "number")
    f = request.GET.get("f", "")
    q = normalize_fa(request.GET.get("q", ""))
    if f == "debt":
        qs = qs.filter(bal__gt=0)
    elif f == "credit":
        qs = qs.filter(bal__lt=0)
    elif f == "settled":
        qs = qs.filter(bal=0)
    elif f == "inactive":
        qs = qs.filter(is_active=False)
    if f != "inactive":
        qs = qs.filter(is_active=True)
    rows = list(qs)
    if q:
        rows = [u for u in rows if q in normalize_fa(f"{u.number} {u.owner_name} {u.tenant_name} {u.block}")]
    floors = {}
    for u in rows:
        floors.setdefault(u.floor, []).append(u)
    return render(request, "app/units.html", {
        "floors": sorted(floors.items(), reverse=True), "count": len(rows), "f": f, "q": request.GET.get("q", ""),
        "can_edit": has_perm(request.user, b, "unit.edit"), "can_pay": has_perm(request.user, b, "finance.edit")})


def _unit_from_post(u, post):
    errors = []
    u.number = post.get("number", "").strip()[:10]
    u.block = post.get("block", "").strip()[:30]
    u.floor = parse_int(post.get("floor"), 0)
    try:
        u.area = Decimal(post.get("area", "0").replace("٫", ".").strip() or "0")
        u.coefficient = Decimal(post.get("coefficient", "1").replace("٫", ".").strip() or "1")
    except InvalidOperation:
        errors.append("متراژ و ضریب باید عدد باشند.")
    if u.area is not None and (u.area < 0 or u.area > 99999):
        errors.append("متراژ نامعتبر است.")
    u.kind = post.get("kind") if post.get("kind") in dict(Unit.KIND) else "res"
    u.occupancy = post.get("occupancy") if post.get("occupancy") in dict(Unit.OCC) else "owner"
    u.resident_count = max(0, min(parse_int(post.get("resident_count"), 1), 50))
    u.parking = post.get("parking", "").strip()[:40]
    u.storage = post.get("storage", "").strip()[:40]
    co = post.get("charge_override", "").strip()
    u.charge_override = parse_amount(co) if co else None
    u.note = post.get("note", "").strip()[:200]
    if not u.number:
        errors.append("شماره‌ی واحد را بنویسید.")
    return errors


@require("unit.view")
def unit_detail(request, pk):
    b = request.building
    u = get_scoped(Unit, request, pk)
    st = unit_statement(u)
    perms = perms_in(request.user, b)
    return render(request, "app/unit_detail.html", {
        "u": u, "st": st, "perms": perms,
        "payments": u.payments.select_related("created_by").order_by("-date", "-id")[:30],
        "occupancies": u.occupancies.all(),
        "members": Membership.objects.filter(unit=u).select_related("user"),
        "tickets": u.tickets.all()[:5], "period_now": today_period(),
        "pay_default": st.balance if st.balance > 0 else "", **pay_sheet_ctx(b, u),
    })


@require("unit.edit")
def unit_edit(request, pk=None):
    b = request.building
    u = get_scoped(Unit, request, pk) if pk else Unit(building=b, area=Decimal("100"))
    if request.method == "POST":
        if request.POST.get("a") == "toggle" and pk:
            u.is_active = not u.is_active
            u.save(update_fields=["is_active"])
            audit(request, "unit.toggle", u, f"واحد {u.number} {'فعال' if u.is_active else 'غیرفعال'} شد")
            return redirect(f"/units/{u.pk}/")
        errors = _unit_from_post(u, request.POST)
        if not errors and Unit.objects.filter(building=b, number=u.number).exclude(pk=u.pk).exists():
            errors.append("واحدی با این شماره وجود دارد.")
        if not pk:
            ob = parse_amount(request.POST.get("opening_balance", "0") or "0")
            u.opening_balance = (-ob if request.POST.get("opening_sign") == "credit" else ob) if ob else 0
        if errors:
            for e in errors:
                messages.error(request, e)
            return render(request, "app/unit_form.html", {"u": u})
        u.save()
        audit(request, "unit.save", u, f"{'ویرایش' if pk else 'ساخت'} واحد {u.number}")
        messages.success(request, "واحد ذخیره شد.")
        return redirect(f"/units/{u.pk}/")
    return render(request, "app/unit_form.html", {"u": u})


@require("unit.edit")
def units_bulk(request):
    b = request.building
    if request.method == "POST":
        start = max(0, min(parse_int(request.POST.get("start"), 1), 99))
        n = max(1, min(parse_int(request.POST.get("floors"), 1), 60))
        per = max(1, min(parse_int(request.POST.get("per"), 1), 20))
        area = Decimal(min(parse_int(request.POST.get("area"), 100) or 100, 99999))
        block = request.POST.get("block", "").strip()[:30]
        made = 0
        with transaction.atomic():
            for fl in range(start, start + n):
                for i in range(1, per + 1):
                    num = f"{block}{fl}{i:02d}" if block else f"{fl}{i:02d}"
                    made += Unit.objects.get_or_create(building=b, number=num[:10],
                                                       defaults={"floor": fl, "area": area, "block": block})[1]
        audit(request, "unit.bulk", None, f"ساخت خودکار {made} واحد")
        messages.success(request, f"{made} واحد ساخته شد.")
        return redirect("/units/")
    return render(request, "app/units_bulk.html")


@require("unit.edit")
@require_POST
def unit_occupancy(request, pk):
    """ثبت جابه‌جایی مالک/مستأجر: سابقه‌ی قبلی بسته می‌شود؛ حساب مالی واحد دست نمی‌خورد."""
    u = get_scoped(Unit, request, pk)
    kind = request.POST.get("kind")
    if kind not in ("owner", "tenant"):
        raise Http404
    name = request.POST.get("name", "").strip()[:100]
    phone = normalize_mobile(request.POST.get("phone", "")) or ""
    end_prev = request.POST.get("end_previous") == "1"
    today = timezone.localdate()
    with transaction.atomic():
        if end_prev:
            prev = u.occupancies.filter(kind=kind, end_date__isnull=True)
            ended_users = list(prev.exclude(user=None).values_list("user_id", flat=True))
            prev.update(end_date=today)
            # عضویت ساکن قبلی پایان می‌یابد (دیگر حساب واحد را نمی‌بیند؛ سابقه می‌ماند)
            Membership.objects.filter(unit=u, role=kind, is_active=True).update(is_active=False, end_date=today)
        if name:
            Occupancy.objects.create(unit=u, kind=kind, name=name, phone=phone, start_date=today)
        if kind == "owner":
            u.owner_name, u.owner_phone = name, phone
        else:
            u.tenant_name, u.tenant_phone = name, phone
            u.occupancy = "tenant" if name else ("owner" if u.owner_name else "vacant")
        u.save()
    audit(request, "unit.occupancy", u, f"تغییر {'مالک' if kind == 'owner' else 'مستأجر'} واحد {u.number}",
          ended_previous=end_prev)
    messages.success(request, "تغییر ثبت شد. برای دسترسی ساکن جدید، از «ساکنین و کاربران» برایش دعوت‌نامه بفرستید.")
    return redirect(f"/units/{u.pk}/")


@require("finance.edit")
@require_POST
def unit_adjust(request, pk):
    u = get_scoped(Unit, request, pk)
    amt = parse_amount(request.POST.get("amount", ""))
    if not amt:
        messages.error(request, "مبلغ را وارد کنید.")
        return redirect(f"/units/{u.pk}/")
    if request.POST.get("sign") == "credit":
        amt = -amt
    try:
        c = charge_svc.adjust_unit(u, request.user, amt, request.POST.get("title", "").strip(), today_period())
    except charge_svc.ChargeError as e:
        messages.error(request, str(e))
        return redirect(f"/units/{u.pk}/")
    audit(request, "charge.adjust", c, f"اصلاحیه {amt:,} برای واحد {u.number}", amount=amt)
    messages.success(request, "اصلاحیه ثبت شد.")
    return redirect(f"/units/{u.pk}/")


# ---------------------------------------------------------------- اعضا و دعوت‌نامه

@require("member.view")
def members(request):
    b = request.building
    qs = (Membership.objects.filter(building=b).select_related("user", "unit")
          .order_by("-is_active", "role", "unit__number"))
    role = request.GET.get("r", "")
    if role in ROLE_LABELS:
        qs = qs.filter(role=role)
    q = normalize_fa(request.GET.get("q", ""))
    rows = list(qs)
    if q:
        rows = [m for m in rows if q in normalize_fa(f"{m.user.username} {m.user.get_full_name()} {m.unit.number if m.unit else ''}")]
    invites = b.invitations.filter(accepted_at__isnull=True, revoked=False, expires_at__gt=timezone.now())
    can_edit = has_perm(request.user, b, "member.edit")
    roles_allowed = [(k, v) for k, v in ROLE_LABELS.items() if k != "manager" or request.user.is_superuser
                     or "manager" in roles_in(request.user, b)]
    return render(request, "app/members.html", {
        "rows": rows, "invites": invites, "role": role, "q": request.GET.get("q", ""), "can_edit": can_edit,
        "roles": ROLE_LABELS.items(), "roles_allowed": roles_allowed,
        "units": b.units.filter(is_active=True).order_by("floor", "number"),
        "site": settings.SITE_URL})


@require("member.edit")
@require_POST
def invite_create(request):
    b = request.building
    role = request.POST.get("role")
    if role not in ROLE_LABELS:
        messages.error(request, "نقش را انتخاب کنید.")
        return redirect("/members/")
    unit = None
    if role in ("owner", "tenant"):
        unit = Unit.objects.filter(building=b, pk=parse_int(request.POST.get("unit"))).first()
        if not unit:
            messages.error(request, "برای مالک/مستأجر، واحد را انتخاب کنید.")
            return redirect("/members/")
    phone = request.POST.get("phone", "").strip()
    if phone and not normalize_mobile(phone):
        messages.error(request, "شماره موبایل معتبر نیست.")
        return redirect("/members/")
    inv = Invitation.objects.create(building=b, role=role, unit=unit, name=request.POST.get("name", "").strip()[:100],
                                    phone=normalize_mobile(phone) or "", created_by=request.user,
                                    expires_at=timezone.now() + timedelta(days=7))
    audit(request, "member.invite", inv, f"دعوت {inv.get_role_display()}" + (f" واحد {unit.number}" if unit else ""))
    messages.success(request, "دعوت‌نامه ساخته شد. لینک را برای فرد بفرستید (۷ روز اعتبار دارد).")
    return redirect(f"/members/?inv={inv.pk}")


@require("member.edit")
@require_POST
def invite_revoke(request, pk):
    inv = get_scoped(Invitation, request, pk)
    inv.revoked = True
    inv.save(update_fields=["revoked"])
    audit(request, "member.invite_revoke", inv, "لغو دعوت‌نامه")
    messages.success(request, "دعوت‌نامه لغو شد.")
    return redirect("/members/")


@require("member.edit")
@require_POST
def member_action(request, pk):
    b = request.building
    m = get_scoped(Membership, request, pk)
    a = request.POST.get("a")
    if m.user_id == request.user.pk and a in ("deactivate",):
        messages.error(request, "این کار روی عضویت خودتان ممکن نیست.")
        return redirect("/members/")
    if m.role == "manager" and not ("manager" in roles_in(request.user, b)):
        raise Http404
    if a == "deactivate":
        m.is_active, m.end_date = False, timezone.localdate()
        m.save(update_fields=["is_active", "end_date"])
        audit(request, "member.deactivate", m, f"پایان عضویت {m.user.username} ({m.get_role_display()})")
        messages.success(request, "عضویت پایان یافت؛ سوابق حفظ شد.")
    elif a == "activate":
        m.is_active, m.end_date = True, None
        m.save(update_fields=["is_active", "end_date"])
        audit(request, "member.activate", m, f"فعال‌سازی عضویت {m.user.username}")
        messages.success(request, "عضویت دوباره فعال شد.")
    elif a == "reset":
        # فقط کاربری که هیچ عضویت فعالی در ساختمانِ دیگری ندارد (جلوگیری از تصاحب حساب از ساختمان دیگر)
        other = Membership.objects.filter(user=m.user, is_active=True).exclude(building=b).exists()
        if other or m.user.is_superuser or m.user.is_staff:
            messages.error(request, "این کاربر در جای دیگری هم عضو است؛ رمزش را فقط خودش (فراموشی رمز) یا مدیر پلتفرم می‌تواند عوض کند.")
            return redirect("/members/")
        import secrets
        pw = f"{secrets.randbelow(90000000) + 10000000}"
        m.user.set_password(pw)
        m.user.save()
        p, _ = Profile.objects.get_or_create(user=m.user)
        p.must_change, p.locked, p.fails = True, False, 0
        p.save()
        audit(request, "member.password_reset", m, f"رمز موقت برای {m.user.username}")
        messages.success(request, f"رمز موقت {m.user.username}: {pw} — فقط همین یک بار نمایش داده می‌شود؛ کاربر بعد از ورود باید عوضش کند.")
    return redirect("/members/")


# ---------------------------------------------------------------- اطلاعات و تنظیمات ساختمان

@require("building.edit")
def building_settings(request):
    b = request.building
    if request.method == "POST":
        a = request.POST.get("a")
        if a == "info":
            b.name = request.POST.get("name", "").strip()[:100] or b.name
            b.city = request.POST.get("city", "").strip()[:60]
            b.address = request.POST.get("address", "").strip()[:500]
            b.postal_code = request.POST.get("postal_code", "").strip()[:10]
            b.fixed_charge = parse_amount(request.POST.get("fixed_charge", "0") or "0") or 0
            b.charge_per_m2 = parse_amount(request.POST.get("charge_per_m2", "0") or "0") or 0
            b.due_day = max(1, min(parse_int(request.POST.get("due_day"), 10), 29))
            if request.POST.get("transparency") in dict(b.TRANSPARENCY):
                b.transparency = request.POST["transparency"]
            b.save()
            audit(request, "building.edit", b, "ویرایش تنظیمات ساختمان")
            messages.success(request, "تنظیمات ذخیره شد. شارژهای صادرشده‌ی قبلی تغییر نمی‌کنند.")
        elif a == "contact":
            t, ph = request.POST.get("title", "").strip()[:60], request.POST.get("phone", "").strip()[:20]
            if t and ph:
                BuildingContact.objects.create(building=b, title=t, name=request.POST.get("name", "").strip()[:80], phone=ph)
        elif a == "contact_del":
            BuildingContact.objects.filter(building=b, pk=parse_int(request.POST.get("id"))).delete()
        elif a == "facility":
            n = request.POST.get("name", "").strip()[:80]
            if n:
                Facility.objects.create(building=b, name=n, note=request.POST.get("note", "").strip()[:200])
        elif a == "facility_del":
            Facility.objects.filter(building=b, pk=parse_int(request.POST.get("id"))).delete()
        elif a == "doc":
            f = request.FILES.get("file")
            try:
                validate_upload(f)
            except UploadError as e:
                messages.error(request, str(e))
                return redirect("/building/#docs")
            if f and request.POST.get("title", "").strip():
                d = BuildingDocument.objects.create(
                    building=b, title=request.POST["title"].strip()[:120], file=f, created_by=request.user,
                    visibility="members" if request.POST.get("visibility") == "members" else "managers")
                audit(request, "document.upload", d, f"بارگذاری سند «{d.title}»")
        elif a == "doc_del":
            d = BuildingDocument.objects.filter(building=b, pk=parse_int(request.POST.get("id"))).first()
            if d:
                audit(request, "document.delete", d, f"حذف سند «{d.title}»")
                d.file.delete(save=False)
                d.delete()
        return redirect("/building/")
    return render(request, "app/building.html", {"b": b})


@require_any("document.member", "contact.view")
def building_info(request):
    """اطلاعات ساختمان برای ساکنین: تماس‌ها، امکانات، اسناد عمومی."""
    b = request.building
    return render(request, "app/building_info.html", {
        "b": b, "docs": b.documents.filter(visibility="members")})


@require_any("document.view", "document.member")
def document_download(request, pk):
    d = get_scoped(BuildingDocument, request, pk)
    if d.visibility == "managers" and not has_perm(request.user, request.building, "document.view"):
        raise Http404
    return FileResponse(d.file.open("rb"), as_attachment=False, filename=d.file.name.rsplit("/", 1)[-1])


@require("audit.view")
def audit_log(request):
    qs = AuditLog.objects.filter(building=request.building).select_related("actor")
    a = request.GET.get("a", "").strip()
    if a:
        qs = qs.filter(action__startswith=a)
    return render(request, "app/audit.html", {"page": paginate(request, qs, 40), "a": a})
