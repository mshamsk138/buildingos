"""نگهبانی: ثبت سریع تردد، بسته‌های تحویل‌نشده، سابقه."""
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..audit import audit
from ..models import Unit, Visit
from ..notify import notify, unit_members
from ..permissions import require
from ..utils.text import normalize_fa, parse_int
from .common import get_scoped, jalali_from_post, paginate


@require("visit.manage")
def guard_home(request):
    b = request.building
    today = timezone.localdate()
    active = b.visits.filter(left__isnull=True).select_related("unit")
    return render(request, "app/guard.html", {
        "units": b.units.filter(is_active=True).order_by("floor", "number"),
        "kinds": Visit.KIND,
        "inside": [v for v in active if v.kind != "package"],
        "packages": [v for v in active if v.kind == "package"],
        "today": b.visits.filter(arrived__date=today).count(),
        "today_out": b.visits.filter(left__date=today).count(),
        "last_kind": request.session.get("guard_kind", "guest")})


@require("visit.manage")
@require_POST
def visit_new(request):
    b = request.building
    unit = Unit.objects.filter(building=b, pk=parse_int(request.POST.get("unit"))).first()
    if not unit:
        messages.error(request, "واحد را انتخاب کنید.")
        return redirect("/guard/")
    kind = request.POST.get("kind") if request.POST.get("kind") in dict(Visit.KIND) else "other"
    request.session["guard_kind"] = kind
    v = Visit.objects.create(building=b, unit=unit, kind=kind, created_by=request.user,
                             name=request.POST.get("name", "").strip()[:100] or "—",
                             note=request.POST.get("note", "").strip()[:150])
    if kind == "package":
        notify(unit_members(unit), "package", "بسته‌ی شما در نگهبانی است",
               f"{v.name} · {timezone.localtime(v.arrived):%H:%M}", url="/me/", building=b, dedupe=f"pkg:{v.pk}")
    messages.success(request, f"{v.get_kind_display()} برای واحد {unit.number} ثبت شد.")
    return redirect("/guard/")


@require("visit.manage")
@require_POST
def visit_out(request, pk):
    v = get_scoped(Visit, request, pk)
    if not v.left:
        v.left, v.closed_by = timezone.now(), request.user
        v.save(update_fields=["left", "closed_by"])
        messages.success(request, f"{'تحویل' if v.kind == 'package' else 'خروج'} «{v.name}» ثبت شد.")
    return redirect(request.POST.get("next") or "/guard/")


@require("visit.view")
def visit_history(request):
    b = request.building
    qs = b.visits.select_related("unit")
    k = request.GET.get("k", "")
    if k in dict(Visit.KIND):
        qs = qs.filter(kind=k)
    try:
        d = jalali_from_post(request.GET, "d")
    except ValueError:
        d = None
    if d:
        qs = qs.filter(arrived__date=d)
    q = normalize_fa(request.GET.get("q", ""))
    if q:
        qs = qs.filter(unit__number=q) | qs.filter(name__icontains=request.GET.get("q", "").strip())
    return render(request, "app/visit_history.html", {
        "page": paginate(request, qs.order_by("-arrived"), 40), "kinds": Visit.KIND, "k": k,
        "q": request.GET.get("q", ""), "d": request.GET})
