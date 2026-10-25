"""تابلو اعلانات و درخواست‌ها."""
import datetime

from django.contrib import messages
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.utils import timezone

from ..audit import audit
from ..models import Membership, Notice, Ticket, TicketEvent, TicketImage
from ..notify import building_members, notify
from ..permissions import has_perm, require, require_any, resident_units, roles_in
from ..services.community import TicketError, announce, change_status, comment, mark_read, visible_notices
from ..utils.jalali import from_jalali
from ..utils.text import normalize_fa, parse_int
from ..utils.uploads import UploadError, validate_upload
from .common import get_scoped, jalali_from_post, jalali_parts, paginate


def _notice_from_post(request, n):
    p = request.POST
    n.title = p.get("title", "").strip()[:150]
    n.text = p.get("text", "").strip()[:6000]
    n.pinned = p.get("pinned") == "1"
    n.status = "draft" if p.get("status") == "draft" else "published"
    n.audience = p.get("audience") if p.get("audience") in dict(Notice.AUDIENCE) else "all"
    exp = jalali_from_post(p, "exp")
    n.expires_at = timezone.make_aware(datetime.datetime.combine(exp, datetime.time(23, 59))) if exp else None
    if not n.title:
        raise ValueError("عنوان اعلان را بنویسید.")
    f = request.FILES.get("attachment")
    if f:
        validate_upload(f)
        n.attachment = f


@require("notice.view")
def notices(request):
    b = request.building
    manage = has_perm(request.user, b, "notice.manage")
    tab = request.GET.get("t", "")
    if tab == "archive":
        qs = visible_notices(request.user, b, archive=True)
    elif tab == "drafts" and manage:
        qs = b.notices.filter(status="draft")
    else:
        tab = ""
        qs = visible_notices(request.user, b, include_drafts=False)
    items = list(qs.annotate(nreads=Count("reads"))[:100])
    read_ids = set(Notice.objects.filter(reads__user=request.user, pk__in=[n.pk for n in items])
                   .values_list("pk", flat=True))
    for n in items:
        n.is_new = n.pk not in read_ids
    if not tab:
        mark_read(request.user, [n for n in items if n.is_new])
    return render(request, "app/notices.html", {
        "items": items, "manage": manage, "tab": tab,
        "drafts": b.notices.filter(status="draft").count() if manage else 0,
        "audiences": Notice.AUDIENCE, "exp": jalali_parts(None)})


@require("notice.manage")
def notice_edit(request, pk=None):
    b = request.building
    n = get_scoped(Notice, request, pk) if pk else Notice(building=b, created_by=request.user)
    if request.method == "POST":
        a = request.POST.get("a", "save")
        if pk and a == "delete":
            audit(request, "notice.delete", n, f"حذف اعلان «{n.title}»")
            n.delete()
            messages.success(request, "اعلان حذف شد.")
            return redirect("/notices/")
        if pk and a == "pin":
            n.pinned = not n.pinned
            n.save(update_fields=["pinned"])
            return redirect("/notices/")
        was_published = bool(pk) and n.status == "published"
        try:
            _notice_from_post(request, n)
        except (ValueError, UploadError) as e:
            messages.error(request, str(e))
            return render(request, "app/notice_form.html", {"n": n, "audiences": Notice.AUDIENCE,
                                                             "exp": jalali_parts(n.expires_at and timezone.localtime(n.expires_at).date())})
        if n.status == "published" and not was_published:
            n.publish_at = timezone.now()
        n.save()
        audit(request, "notice.save", n, f"{'ویرایش' if pk else 'ثبت'} اعلان «{n.title}»")
        sent = announce(n) if n.status == "published" and not was_published else 0
        messages.success(request, "اعلان منتشر شد." + (f" به {sent} نفر اطلاع داده شد." if sent else "")
                         if n.status == "published" else "پیش‌نویس ذخیره شد.")
        return redirect("/notices/" if n.status == "published" else "/notices/?t=drafts")
    return render(request, "app/notice_form.html", {
        "n": n, "audiences": Notice.AUDIENCE,
        "exp": jalali_parts(n.expires_at and timezone.localtime(n.expires_at).date())})


@require("notice.view")
def notice_attachment(request, pk):
    n = get_scoped(Notice, request, pk)
    if not n.attachment or not (visible_notices(request.user, request.building).filter(pk=n.pk).exists()
                                or visible_notices(request.user, request.building, archive=True).filter(pk=n.pk).exists()
                                or has_perm(request.user, request.building, "notice.manage")):
        raise Http404
    return FileResponse(n.attachment.open("rb"), filename=n.attachment.name.rsplit("/", 1)[-1])


# ---------------------------------------------------------------- درخواست‌ها

def _ticket_qs(request):
    b = request.building
    if has_perm(request.user, b, "ticket.manage"):
        return b.tickets.all(), True
    if has_perm(request.user, b, "ticket.create"):
        return b.tickets.filter(unit__in=resident_units(request.user, b)), False
    raise Http404


@require_any("ticket.manage", "ticket.create")
def tickets(request):
    qs, manage = _ticket_qs(request)
    f = request.GET.get("f", "open")
    counts = {k: qs.filter(status=k).count() for k, _ in Ticket.STATUS}
    if f == "open":
        qs = qs.filter(status__in=Ticket.OPEN)
    elif f in dict(Ticket.STATUS):
        qs = qs.filter(status=f)
    else:
        f = "all"
    pr = request.GET.get("pr", "")
    if pr in dict(Ticket.PRIORITY):
        qs = qs.filter(priority=pr)
    q = normalize_fa(request.GET.get("q", ""))
    rows = list(qs.select_related("unit", "assignee")[:200])
    if q:
        rows = [t for t in rows if q in normalize_fa(f"{t.title} {t.text} {t.unit.number}")]
    return render(request, "app/tickets.html", {
        "rows": rows, "manage": manage, "f": f, "pr": pr, "q": request.GET.get("q", ""),
        "counts": counts, "open_count": sum(counts[k] for k in Ticket.OPEN), "priorities": Ticket.PRIORITY,
        "units": resident_units(request.user, request.building), "cats": Ticket.CATEGORY})


@require("ticket.create")
def ticket_new(request):
    b = request.building
    units = list(resident_units(request.user, b))
    if request.method == "POST":
        unit = next((u for u in units if u.pk == parse_int(request.POST.get("unit"))), units[0] if units else None)
        title = request.POST.get("title", "").strip()[:150]
        files = request.FILES.getlist("images")[:3]
        try:
            if not unit:
                raise ValueError("واحدی برای شما ثبت نشده است.")
            if not title:
                raise ValueError("موضوع درخواست را بنویسید.")
            for f in files:
                validate_upload(f, allowed=("jpg", "jpeg", "png", "webp"))
        except (ValueError, UploadError) as e:
            messages.error(request, str(e))
            return redirect("/tickets/new/")
        cat = request.POST.get("category") if request.POST.get("category") in dict(Ticket.CATEGORY) else "repair"
        pr = request.POST.get("priority") if request.POST.get("priority") in ("normal", "high", "urgent") else "normal"
        t = Ticket.objects.create(building=b, unit=unit, title=title, text=request.POST.get("text", "").strip()[:3000],
                                  category=cat, priority=pr, created_by=request.user)
        TicketEvent.objects.create(ticket=t, actor=request.user, kind="created", new_status="new")
        for f in files:
            TicketImage.objects.create(ticket=t, file=f)
        notify(building_members(b, ["manager"]), "ticket", f"درخواست جدید: {t.title}", f"واحد {unit.number}",
               url=f"/tickets/{t.pk}/", building=b, dedupe=f"ticketnew:{t.pk}")
        audit(request, "ticket.create", t, f"درخواست «{t.title}» واحد {unit.number}")
        messages.success(request, "درخواست ثبت شد. وضعیتش را در همین بخش دنبال کنید.")
        return redirect(f"/tickets/{t.pk}/")
    return render(request, "app/ticket_form.html", {"units": units, "cats": Ticket.CATEGORY})


@require_any("ticket.manage", "ticket.create")
def ticket_detail(request, pk):
    qs, manage = _ticket_qs(request)
    t = qs.filter(pk=pk).select_related("unit", "assignee", "created_by").first()
    if not t:
        raise Http404
    if request.method == "POST":
        a = request.POST.get("a")
        try:
            if a == "status":
                change_status(t, request.user, request.POST.get("s", ""), request.POST.get("text", ""),
                              resident=not manage)
                audit(request, "ticket.status", t, f"وضعیت «{t.title}»: {t.get_status_display()}")
            elif a == "comment":
                comment(t, request.user, request.POST.get("text", ""), internal=False)
            elif a == "note" and manage:
                comment(t, request.user, request.POST.get("text", ""), internal=True)
            elif a == "meta" and manage:
                if request.POST.get("priority") in dict(Ticket.PRIORITY):
                    t.priority = request.POST["priority"]
                aid = parse_int(request.POST.get("assignee"))
                staff_ids = set(request.building.memberships.filter(role__in=["manager", "guard", "accountant"],
                                                                     is_active=True).values_list("user_id", flat=True))
                t.assignee_id = aid if aid in staff_ids else None
                t.save(update_fields=["priority", "assignee"])
                TicketEvent.objects.create(ticket=t, actor=request.user, kind="assign", internal=True,
                                           text=f"اولویت: {t.get_priority_display()} · مسئول: {t.assignee or '—'}")
        except TicketError as e:
            messages.error(request, str(e))
        return redirect(f"/tickets/{t.pk}/")
    events = t.events.select_related("actor")
    if not manage:
        events = events.filter(internal=False)
    staff = request.building.memberships.filter(role__in=["manager", "guard", "accountant"], is_active=True
                                                 ).select_related("user") if manage else []
    from ..services.community import ALLOWED_TRANSITIONS
    nexts = [(k, l) for k, l in Ticket.STATUS if k in ALLOWED_TRANSITIONS.get(t.status, set())] if manage else []
    return render(request, "app/ticket_detail.html", {
        "t": t, "events": events, "manage": manage, "nexts": nexts, "staff": staff,
        "priorities": Ticket.PRIORITY, "images": t.images.all()})


@require_any("ticket.manage", "ticket.create")
def ticket_image(request, pk, img):
    qs, _ = _ticket_qs(request)
    t = qs.filter(pk=pk).first()
    im = TicketImage.objects.filter(pk=img, ticket=t).first() if t else None
    if not im:
        raise Http404
    return FileResponse(im.file.open("rb"))
