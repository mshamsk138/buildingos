"""صدور شارژ، پرداخت‌ها، رسید، هزینه‌ها، گزارش‌ها و خروجی‌ها."""
import uuid

from django.contrib import messages
from django.db.models import Q, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..audit import audit
from ..models import Charge, ChargeBatch, Expense, Payment, Unit
from ..notify import notify, unit_members
from ..permissions import can_view_unit_finance, has_perm, perms_in, require, require_any, resident_units
from ..services import charges as charge_svc
from ..services import exports
from ..services.ledger import (building_totals, counted_expenses, debt_aging, period_collection, unit_statement,
                               units_with_balance)
from ..services.payments import PaymentError, record_payment, void_payment
from ..utils.jalali import (MONTHS, jdate, period_label, period_range, shift_period, today_period, valid_period)
from ..utils.text import en_digits, money, normalize_fa, parse_amount, parse_int
from ..utils.uploads import UploadError, validate_upload
from .common import get_scoped, jalali_from_post, jalali_parts, paginate
from .manager import pay_sheet_ctx

# ---------------------------------------------------------------- صدور شارژ


@require("finance.view")
def charges(request):
    b = request.building
    qs = b.charge_batches.annotate(n=Sum("charges__amount", filter=Q(charges__is_void=False)))
    return render(request, "app/charges.html", {"page": paginate(request, qs, 20),
                                                "can_issue": has_perm(request.user, b, "charge.issue")})


def _batch_from_post(request, batch=None):
    p = request.POST
    period = en_digits(p.get("period", "")).strip()
    method = p.get("method", "formula")
    total = parse_amount(p.get("total", "")) if p.get("total", "").strip() else None
    params = {"kind": p.get("kind", ""), "skip_vacant": p.get("skip_vacant") == "1"}
    return charge_svc.save_draft(
        request.building, request.user, period=period, category=p.get("category", "monthly"),
        title=p.get("title", "").strip(), method=method, total=total, params=params,
        due_day=parse_int(p.get("due_day")), note=p.get("note", "").strip(), batch=batch)


@require("charge.issue")
def charge_new(request):
    b = request.building
    if request.method == "POST":
        try:
            batch = _batch_from_post(request)
        except charge_svc.ChargeError as e:
            messages.error(request, str(e))
            return render(request, "app/charge_form.html", {"form": request.POST, "b": b})
        audit(request, "charge.draft", batch, f"پیش‌نویس {batch.title} {batch.period}")
        return redirect(f"/charges/{batch.pk}/")
    return render(request, "app/charge_form.html", {
        "b": b, "form": {"period": today_period(), "category": "monthly", "method": "formula", "due_day": b.due_day}})


@require("finance.view")
def charge_detail(request, pk):
    b = request.building
    batch = get_scoped(ChargeBatch, request, pk)
    can_issue = has_perm(request.user, b, "charge.issue")
    if request.method == "POST":
        if not can_issue:
            raise Http404
        a = request.POST.get("a")
        try:
            if a == "custom" and batch.status == "draft":
                custom = {}
                for k, v in request.POST.items():
                    if k.startswith("u_"):
                        custom[k[2:]] = parse_amount(v) or 0
                batch.params = {**batch.params, "custom": custom}
                batch.method = "custom"
                batch.save()
                messages.success(request, "مبالغ ذخیره شد.")
            elif a == "issue":
                n = charge_svc.issue(batch, request.user, request.POST.get("override_reason", ""))
                batch.refresh_from_db()
                audit(request, "charge.issue", batch, f"صدور {batch.title} {batch.period} برای {n} واحد",
                      total=batch.total, override=batch.override_reason)
                for c in batch.charges.select_related("unit"):
                    notify(unit_members(c.unit), "charge", f"{batch.title} {period_label(batch.period)}",
                           f"مبلغ {money(c.amount)} · سررسید {jdate(batch.due_date)}", url="/me/charges/",
                           building=b, dedupe=f"charge:{c.pk}")
                messages.success(request, f"شارژ برای {n} واحد صادر شد و به ساکنین اطلاع داده شد.")
            elif a == "void":
                n = charge_svc.void_batch(batch, request.user, request.POST.get("reason", ""))
                audit(request, "charge.void_batch", batch, f"ابطال صدور {batch.title} ({n} شارژ)",
                      reason=request.POST.get("reason", "")[:200])
                messages.success(request, f"صدور باطل شد ({n} شارژ). سوابق حذف نمی‌شود.")
            elif a == "delete" and batch.status == "draft":
                audit(request, "charge.draft_delete", batch, f"حذف پیش‌نویس {batch.title}")
                batch.delete()
                messages.success(request, "پیش‌نویس حذف شد.")
                return redirect("/charges/")
            elif a == "edit" and batch.status == "draft":
                _batch_from_post(request, batch)
                messages.success(request, "پیش‌نمایش به‌روز شد.")
        except charge_svc.ChargeError as e:
            messages.error(request, str(e))
        return redirect(f"/charges/{batch.pk}/")
    if batch.status == "draft":
        try:
            rows, total = charge_svc.preview(batch)
        except charge_svc.ChargeError as e:
            rows, total = [], 0
            messages.error(request, str(e))
        dup = charge_svc.duplicates(b, batch.period, batch.category, exclude_pk=batch.pk)
        if batch.category != "monthly":
            dup = dup.filter(title=batch.title)
        charges_list = None
    else:
        rows, total, dup = [], batch.total, None
        charges_list = batch.charges.select_related("unit").order_by("unit__floor", "unit__number")
    return render(request, "app/charge_detail.html", {
        "batch": batch, "rows": rows, "total": total, "dup": dup.first() if dup else None,
        "charges": charges_list, "can_issue": can_issue, "form": {
            "period": batch.period, "category": batch.category, "title": batch.title, "method": batch.method,
            "total": batch.total or "", "due_day": batch.params.get("due_day", b.due_day), "note": batch.note,
            "kind": batch.params.get("kind", ""), "skip_vacant": batch.params.get("skip_vacant")}})


@require("finance.void")
@require_POST
def charge_void(request, pk):
    c = get_scoped(Charge, request, pk, field="unit__building")
    try:
        charge_svc.void_charge(c, request.user, request.POST.get("reason", ""))
    except charge_svc.ChargeError as e:
        messages.error(request, str(e))
        return redirect(f"/units/{c.unit_id}/")
    audit(request, "charge.void", c, f"ابطال شارژ «{c.title}» واحد {c.unit.number}", amount=c.amount,
          reason=request.POST.get("reason", "")[:200])
    messages.success(request, "شارژ باطل شد.")
    return redirect(f"/units/{c.unit_id}/")


# ---------------------------------------------------------------- پرداخت‌ها

@require("finance.view")
def payments(request):
    b = request.building
    qs = Payment.objects.filter(unit__building=b).select_related("unit", "created_by")
    m, k, q = request.GET.get("m", ""), request.GET.get("k", ""), normalize_fa(request.GET.get("q", ""))
    per = request.GET.get("p", "")
    if m in dict(Payment.METHOD):
        qs = qs.filter(method=m)
    if k == "refund":
        qs = qs.filter(kind="refund")
    elif k == "void":
        qs = qs.filter(is_void=True)
    if valid_period(per):
        s, e = period_range(per)
        qs = qs.filter(date__gte=s, date__lte=e)
    if q:
        qs = qs.filter(Q(unit__number=q) | Q(receipt_no__icontains=q) | Q(reference__icontains=q))
    agg = qs.filter(is_void=False, kind="payment").aggregate(s=Sum("amount"))["s"] or 0
    return render(request, "app/payments.html", {
        "page": paginate(request, qs, 30), "sum": agg, "m": m, "k": k, "p": per, "q": request.GET.get("q", ""),
        "methods": Payment.METHOD, **pay_sheet_ctx(b),
        "can_edit": has_perm(request.user, b, "finance.edit"),
        "periods": [shift_period(today_period(), -i) for i in range(12)]})


@require("finance.edit")
@require_POST
def payment_new(request):
    b = request.building
    unit = Unit.objects.filter(building=b, pk=parse_int(request.POST.get("unit"))).first()
    if not unit:
        messages.error(request, "واحد را انتخاب کنید.")
        return redirect(request.POST.get("next") or "/payments/")
    amt = parse_amount(request.POST.get("amount", ""))
    try:
        date = jalali_from_post(request.POST, "date") or timezone.localdate()
        if date > timezone.localdate():
            raise ValueError("تاریخ پرداخت نمی‌تواند در آینده باشد.")
        p, created = record_payment(unit, request.user, amt, method=request.POST.get("method", "cash"), date=date,
                                    note=request.POST.get("note", "").strip(),
                                    reference=en_digits(request.POST.get("reference", "")).strip(),
                                    idem_key=request.POST.get("idem") or None,
                                    kind="refund" if request.POST.get("kind") == "refund" else "payment")
    except (PaymentError, ValueError) as e:
        messages.error(request, str(e))
        return redirect(request.POST.get("next") or "/payments/")
    if created:
        audit(request, "payment.refund" if p.kind == "refund" else "payment.create", p,
              f"{'بازپرداخت' if p.kind == 'refund' else 'دریافت'} {p.amount:,} واحد {unit.number}", amount=p.amount)
        messages.success(request, f"{'بازپرداخت' if p.kind == 'refund' else 'پرداخت'} {money(p.amount)} برای واحد "
                                  f"{unit.number} ثبت شد. رسید: {p.receipt_no}")
    else:
        messages.info(request, "این پرداخت قبلاً ثبت شده بود (ارسال تکراری فرم).")
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else "/payments/")


@require("finance.void")
@require_POST
def payment_void(request, pk):
    p = get_scoped(Payment, request, pk, field="unit__building")
    try:
        void_payment(p, request.user, request.POST.get("reason", ""))
    except PaymentError as e:
        messages.error(request, str(e))
        return redirect(f"/receipt/{p.pk}/")
    audit(request, "payment.void", p, f"ابطال پرداخت {p.receipt_no}", amount=p.amount,
          reason=request.POST.get("reason", "")[:200])
    messages.success(request, "پرداخت باطل شد.")
    return redirect(f"/receipt/{p.pk}/")


def receipt(request, pk):
    if not request.user.is_authenticated:
        return redirect(f"/login/?next={request.path}")
    b = request.building
    p = Payment.objects.filter(pk=pk, unit__building=b).select_related("unit__building", "created_by").first()
    if not p or not can_view_unit_finance(request.user, p.unit):
        raise Http404
    return render(request, "app/receipt.html", {"p": p, "can_void": has_perm(request.user, b, "finance.void")
                                                and not p.is_void})


# ---------------------------------------------------------------- هزینه‌ها

@require("finance.view")
def expenses(request):
    b = request.building
    qs = Expense.objects.filter(building=b).select_related("created_by")
    s, c, per = request.GET.get("s", ""), request.GET.get("c", ""), request.GET.get("p", "")
    if s in dict(Expense.STATUS):
        qs = qs.filter(status=s, is_void=False)
    elif s == "void":
        qs = qs.filter(is_void=True)
    if c in dict(Expense.CAT):
        qs = qs.filter(category=c)
    if valid_period(per):
        st, en = period_range(per)
        qs = qs.filter(date__gte=st, date__lte=en)
    total = counted_expenses(qs).aggregate(t=Sum("amount"))["t"] or 0
    return render(request, "app/expenses.html", {
        "page": paginate(request, qs, 30), "s": s, "c": c, "p": per, "total": total, "cats": Expense.CAT,
        "can_edit": has_perm(request.user, b, "finance.edit"),
        "periods": [shift_period(today_period(), -i) for i in range(12)]})


@require("finance.edit")
def expense_new(request):
    b = request.building
    if request.method == "POST":
        f = request.FILES.get("invoice")
        amt = parse_amount(request.POST.get("amount", ""))
        cat = request.POST.get("category")
        try:
            validate_upload(f)
            date = jalali_from_post(request.POST, "date", required=True)
            if not amt:
                raise ValueError("مبلغ را درست وارد کنید.")
            if cat not in dict(Expense.CAT):
                raise ValueError("دسته را انتخاب کنید.")
        except (UploadError, ValueError) as e:
            messages.error(request, str(e))
            return render(request, "app/expense_form.html", {"form": request.POST, "cats": Expense.CAT,
                                                              "date": jalali_parts(timezone.localdate())})
        approver = has_perm(request.user, b, "expense.approve")
        e = Expense.objects.create(building=b, category=cat, amount=amt, date=date, invoice=f or "",
                                   description=request.POST.get("description", "").strip()[:200],
                                   vendor=request.POST.get("vendor", "").strip()[:100],
                                   status="approved" if approver else "pending",
                                   approved_by=request.user if approver else None, created_by=request.user)
        audit(request, "expense.create", e, f"هزینه {e.get_category_display()} {amt:,}", amount=amt)
        messages.success(request, "هزینه ثبت شد." if approver else "هزینه ثبت شد و منتظر تأیید مدیر است.")
        return redirect("/expenses/")
    return render(request, "app/expense_form.html", {"form": {}, "cats": Expense.CAT,
                                                      "date": jalali_parts(timezone.localdate())})


@require("finance.view")
def expense_detail(request, pk):
    b = request.building
    e = get_scoped(Expense, request, pk)
    if request.method == "POST":
        a = request.POST.get("a")
        if a in ("approve", "reject") and has_perm(request.user, b, "expense.approve") and e.status == "pending":
            e.status = "approved" if a == "approve" else "rejected"
            e.approved_by = request.user
            e.save(update_fields=["status", "approved_by"])
            audit(request, f"expense.{a}", e, f"{'تأیید' if a == 'approve' else 'رد'} هزینه {e.amount:,}")
            messages.success(request, "وضعیت هزینه ثبت شد.")
        elif a == "void" and has_perm(request.user, b, "finance.void") and not e.is_void:
            reason = request.POST.get("reason", "").strip()
            if not reason:
                messages.error(request, "دلیل ابطال را بنویسید.")
            else:
                e.is_void, e.void_reason, e.voided_at, e.voided_by = True, reason[:200], timezone.now(), request.user
                e.save()
                audit(request, "expense.void", e, f"ابطال هزینه {e.amount:,}", reason=reason[:200])
                messages.success(request, "هزینه باطل شد.")
        return redirect(f"/expenses/{e.pk}/")
    return render(request, "app/expense_detail.html", {"e": e, "perms": perms_in(request.user, b)})


# ---------------------------------------------------------------- گزارش‌ها

def _report_scope(request):
    b = request.building
    full = has_perm(request.user, b, "report.full")
    if not full:
        if not has_perm(request.user, b, "report.transparency") or b.transparency == "none":
            raise Http404
    return b, full


@require_any("report.full", "report.transparency")
def reports(request):
    b, full = _report_scope(request)
    cur = today_period()
    per = en_digits(request.GET.get("p", "")) or cur
    if not valid_period(per):
        per = cur
    start, end = period_range(per)
    t = building_totals(b, start, end)
    total = building_totals(b)
    charged, collected = period_collection(b, per)
    exp = counted_expenses(b.expenses.filter(date__gte=start, date__lte=end))
    cats = dict(Expense.CAT)
    by = list(exp.values("category").annotate(s=Sum("amount")).order_by("-s"))
    top = (by[0]["s"] if by else 0) or 1
    trend = []
    for k in range(11, -1, -1):
        p = shift_period(per, -k)
        s, e = period_range(p)
        tt = building_totals(b, s, e)
        trend.append({"label": MONTHS[int(p[5:]) - 1][:3], "p": p, **tt})
    tmax = max([max(x["income"], x["spent"]) for x in trend] + [1])
    for x in trend:
        x["hi"], x["hs"] = round(x["income"] * 100 / tmax), round(x["spent"] * 100 / tmax)
    ctx = {"per": per, "t": t, "total": total, "charged": charged, "collected": collected, "full": full,
           "rate": round(collected * 100 / charged) if charged else None, "trend": trend,
           "by": [{"n": cats.get(r["category"], r["category"]), "s": r["s"], "pct": max(3, round(r["s"] * 100 / top))}
                  for r in by],
           "periods": [shift_period(cur, -i) for i in range(18)],
           "show_details": full or b.transparency == "full",
           "exps": exp.order_by("-date")[:50] if (full or b.transparency == "full") else []}
    if full:
        ctx["aging"] = debt_aging(b)
        ctx["export_kinds"] = [("balances", "تراز واحدها"), ("payments", "پرداخت‌ها"), ("expenses", "هزینه‌ها")] + (
            [("audit", "لاگ ممیزی")] if has_perm(request.user, b, "audit.view") else [])
    return render(request, "app/reports.html", ctx)


def _export_rows(b, kind, per):
    start, end = period_range(per)
    if kind == "balances":
        cols = ["واحد", "طبقه", "مالک", "مستأجر", "تراز (تومان)", "وضعیت"]
        rows = [(u.number, u.floor, u.owner_name, u.tenant_name, u.bal,
                 "بدهکار" if u.bal > 0 else "بستانکار" if u.bal < 0 else "تسویه")
                for u in units_with_balance(b).order_by("floor", "number")]
        return "تراز واحدها", cols, rows, (4,)
    if kind == "payments":
        cols = ["رسید", "تاریخ", "واحد", "نوع", "روش", "مبلغ (تومان)", "پیگیری", "وضعیت"]
        qs = Payment.objects.filter(unit__building=b, date__gte=start, date__lte=end).select_related("unit")
        rows = [(p.receipt_no, jdate(p.date), p.unit.number, p.get_kind_display(), p.get_method_display(), p.amount,
                 p.reference, "باطل" if p.is_void else "معتبر") for p in qs.order_by("date", "id")]
        return f"پرداخت‌ها {period_label(per)}", cols, rows, (5,)
    if kind == "expenses":
        cols = ["تاریخ", "دسته", "شرح", "فروشنده", "مبلغ (تومان)", "وضعیت"]
        qs = b.expenses.filter(date__gte=start, date__lte=end)
        rows = [(jdate(e.date), e.get_category_display(), e.description, e.vendor, e.amount,
                 "باطل" if e.is_void else e.get_status_display()) for e in qs.order_by("date", "id")]
        return f"هزینه‌ها {period_label(per)}", cols, rows, (4,)
    if kind == "audit":
        cols = ["زمان", "کاربر", "عمل", "شرح"]
        from ..models import AuditLog
        qs = AuditLog.objects.filter(building=b, created__date__gte=start, created__date__lte=end).select_related("actor")
        rows = [(jdate(a.created), a.actor.username if a.actor else "-", a.action, a.summary) for a in qs]
        return f"ممیزی {period_label(per)}", cols, rows, ()
    raise Http404


@require("report.full")
def export(request, kind, fmt):
    b = request.building
    per = en_digits(request.GET.get("p", "")) or today_period()
    if not valid_period(per):
        raise Http404
    if kind == "audit" and not has_perm(request.user, b, "audit.view"):
        raise Http404
    title, cols, rows, money_cols = _export_rows(b, kind, per)
    audit(request, "report.export", None, f"خروجی {kind}.{fmt} {per}")
    name = f"{kind}-{per.replace('/', '-')}"
    if fmt == "csv":
        resp = HttpResponse(exports.csv_bytes(cols, rows), content_type="text/csv; charset=utf-8")
    elif fmt == "xlsx":
        resp = HttpResponse(exports.xlsx_bytes(title, cols, rows, money_cols),
                            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    elif fmt == "pdf":
        if not exports.pdf_supported():
            messages.error(request, "ساخت PDF روی این سرور پشتیبانی نمی‌شود؛ از «نسخه‌ی چاپی» استفاده کنید.")
            return redirect("/reports/")
        pdf_rows = [[money(v, unit=False) if i in money_cols and isinstance(v, int) else v for i, v in enumerate(r)]
                    for r in rows]
        resp = HttpResponse(exports.pdf_bytes(title, f"{b.name}", cols, pdf_rows), content_type="application/pdf")
    else:
        raise Http404
    resp["Content-Disposition"] = f'attachment; filename="{name}.{fmt}"'
    return resp


@require("report.full")
def report_print(request):
    b = request.building
    per = en_digits(request.GET.get("p", "")) or today_period()
    if not valid_period(per):
        per = today_period()
    start, end = period_range(per)
    t = building_totals(b, start, end)
    charged, collected = period_collection(b, per)
    return render(request, "app/report_print.html", {
        "per": per, "t": t, "charged": charged, "collected": collected,
        "units": units_with_balance(b).order_by("floor", "number"),
        "exps": counted_expenses(b.expenses.filter(date__gte=start, date__lte=end)).order_by("date"),
        "now": timezone.now()})


# ---------------------------------------------------------------- صورت‌حساب واحد (مدیر یا ساکن همان واحد)

def unit_statement_export(request, pk, fmt):
    if not request.user.is_authenticated:
        return redirect("/login/")
    u = Unit.objects.filter(pk=pk, building=request.building).first()
    if not u or not can_view_unit_finance(request.user, u):
        raise Http404
    st = unit_statement(u)
    cols = ["تاریخ/دوره", "شرح", "بدهکار", "بستانکار", "وضعیت"]
    rows = []
    if u.opening_balance:
        rows.append(("—", "مانده‌ی اول دوره", max(u.opening_balance, 0), max(-u.opening_balance, 0), ""))
    for cs in st.charges:
        c = cs.charge
        rows.append((period_label(c.period), c.title, max(c.amount, 0), max(-c.amount, 0),
                     {"paid": "پرداخت‌شده", "partial": "ناقص", "overdue": "سررسیدگذشته", "unpaid": "پرداخت‌نشده",
                      "credit": "اعتبار"}.get(cs.status, "")))
    for p in u.payments.filter(is_void=False).order_by("date"):
        if p.kind == "refund":
            rows.append((jdate(p.date), f"بازپرداخت {p.receipt_no}", p.amount, 0, ""))
        else:
            rows.append((jdate(p.date), f"پرداخت {p.get_method_display()} {p.receipt_no}", 0, p.amount, ""))
    title = f"صورت‌حساب واحد {u.number}"
    if fmt == "pdf" and exports.pdf_supported():
        pdf_rows = [[money(v, unit=False) if i in (2, 3) else v for i, v in enumerate(r)] for r in rows]
        bal = st.balance
        summary = [("مانده", f"{'بدهکار' if bal > 0 else 'بستانکار' if bal < 0 else 'تسویه'} {money(abs(bal))}")]
        data = exports.pdf_bytes(title, u.building.name, cols, pdf_rows, summary=summary, widths=[1.2, 2.6, 1.2, 1.2, 1.2])
        resp = HttpResponse(data, content_type="application/pdf")
    elif fmt == "xlsx":
        resp = HttpResponse(exports.xlsx_bytes(title, cols, rows, (2, 3)),
                            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    elif fmt == "csv":
        resp = HttpResponse(exports.csv_bytes(cols, rows), content_type="text/csv; charset=utf-8")
    else:
        raise Http404
    resp["Content-Disposition"] = f'attachment; filename="statement-{u.pk}.{fmt}"'
    return resp
