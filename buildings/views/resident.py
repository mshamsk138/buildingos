"""خانه‌ی ساکن، حساب واحد، پرداخت آنلاین و بازگشت از درگاه."""
from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from ..audit import audit
from ..models import BuildingContact, PaymentIntent, Ticket, Unit
from ..payments import online_enabled
from ..permissions import require, resident_units, unit_role
from ..services.community import visible_notices
from ..services.ledger import unit_statement
from ..services.payments import PaymentError, complete_online, start_online
from ..utils.text import parse_amount, parse_int


def _my_unit(request):
    units = list(resident_units(request.user, request.building))
    if not units:
        return None, []
    want = parse_int(request.GET.get("u") or request.POST.get("u") or request.session.get("unit_id"))
    u = next((x for x in units if x.pk == want), units[0])
    request.session["unit_id"] = u.pk
    return u, units


@require("self.finance")
def me(request):
    u, units = _my_unit(request)
    if not u:
        return render(request, "app/no_access.html", {"suspended": False}, status=403)
    st = unit_statement(u)
    notices = list(visible_notices(request.user, request.building).exclude(reads__user=request.user)[:3]) or \
        list(visible_notices(request.user, request.building)[:2])
    return render(request, "app/me.html", {
        "u": u, "units": units, "st": st, "role": unit_role(request.user, u),
        "recent": list(u.payments.filter(is_void=False).order_by("-date", "-id")[:4]),
        "notices": notices, "tickets": u.tickets.filter(status__in=Ticket.OPEN)[:3],
        "online": online_enabled(), "contacts": BuildingContact.objects.filter(building=request.building)[:4]})


@require("self.finance")
def my_charges(request):
    u, units = _my_unit(request)
    if not u:
        raise Http404
    st = unit_statement(u)
    return render(request, "app/my_charges.html", {
        "u": u, "units": units, "st": st, "online": online_enabled(),
        "payments": u.payments.order_by("-date", "-id")[:50]})


@require("self.pay")
@require_POST
def pay_online(request):
    u, _ = _my_unit(request)
    if not u:
        raise Http404
    if not online_enabled():
        messages.error(request, "پرداخت آنلاین هنوز برای این ساختمان فعال نشده است.")
        return redirect("/me/")
    amt = parse_amount(request.POST.get("amount", ""))
    callback = f"{settings.SITE_URL}/pay/callback/{settings.PAYMENT_PROVIDER}/"
    try:
        intent, url = start_online(u, request.user, amt, callback)
    except (PaymentError, LookupError) as e:
        messages.error(request, str(e))
        return redirect("/me/")
    audit(request, "payment.online_start", intent, f"شروع پرداخت آنلاین {intent.amount:,} واحد {u.number}",
          building=u.building)
    return redirect(url)


def pay_callback(request, provider):
    """بازگشت از درگاه — idempotent؛ موفقیت فقط با verify سمت سرور."""
    from ..payments import get_gateway
    try:
        gw = get_gateway(provider)
    except LookupError:
        raise Http404
    authority = gw.callback_authority(request)
    try:
        intent, created = complete_online(provider, authority)
    except PaymentError:
        raise Http404
    if created:
        audit(request, "payment.online_paid", intent, f"پرداخت آنلاین تأییدشده {intent.amount:,}",
              building=intent.unit.building, ref=intent.ref_id)
    return render(request, "app/pay_result.html", {"intent": intent})


def sandbox_bank(request, authority):
    """صفحه‌ی «بانک» آزمایشی. فقط وقتی sandbox فعال است."""
    from ..payments import get_gateway
    try:
        get_gateway("sandbox")
    except LookupError:
        raise Http404
    intent = PaymentIntent.objects.filter(provider="sandbox", authority=authority).select_related("unit__building").first()
    if not intent:
        raise Http404
    if request.method == "POST":
        with transaction.atomic():
            it = PaymentIntent.objects.select_for_update().get(pk=intent.pk)
            if it.status == "redirected":
                if request.POST.get("r") == "ok":
                    it.sandbox_approved = True
                else:
                    it.status = "cancelled"
                it.save()
        status = "OK" if request.POST.get("r") == "ok" else "NOK"
        return redirect(f"/pay/callback/sandbox/?Authority={authority}&Status={status}")
    return render(request, "app/sandbox_bank.html", {"intent": intent})
