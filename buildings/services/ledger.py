"""دفتر حساب واحد و ساختمان — منبع واحد همه‌ی اعداد مالی.

قواعد:
  بدهی واحد = مانده‌ی اول دوره + Σ شارژهای معتبر − Σ دریافتی‌های معتبر + Σ بازپرداخت‌های معتبر
  (معتبر = باطل‌نشده). مثبت = بدهکار، منفی = بستانکار (پیش‌پرداخت).
  دریافتی ساختمان = Σ دریافتی معتبر − Σ بازپرداخت معتبر
  هزینه‌ی ساختمان = Σ هزینه‌های تأییدشده و باطل‌نشده
  موجودی صندوق = دریافتی − هزینه
  وضعیت هر شارژ با تخصیص FIFO اعتبارها (پرداخت‌ها و بستانکاری اول دوره) به شارژها به ترتیب سررسید محاسبه می‌شود؛
  این تخصیص ذخیره نمی‌شود (همیشه از روی دفتر قابل بازتولید و ممیزی است).
"""
from dataclasses import dataclass, field
from datetime import date

from django.db.models import BigIntegerField, Case, F, OuterRef, Q, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from ..models import Charge, Expense, Payment, Unit


def _sum(qs, f="amount"):
    return qs.aggregate(s=Sum(f))["s"] or 0


def active_charges(qs=None):
    return (qs if qs is not None else Charge.objects).filter(is_void=False)


def active_payments(qs=None):
    return (qs if qs is not None else Payment.objects).filter(is_void=False)


def counted_expenses(qs=None):
    return (qs if qs is not None else Expense.objects).filter(is_void=False, status="approved")


def unit_balance(unit):
    ch = _sum(active_charges(unit.charges.all()))
    paid = _sum(active_payments(unit.payments.filter(kind="payment")))
    refunded = _sum(active_payments(unit.payments.filter(kind="refund")))
    return unit.opening_balance + ch - paid + refunded


def _signed_payment_subquery():
    sub = (Payment.objects.filter(unit=OuterRef("pk"), is_void=False).order_by().values("unit")
           .annotate(s=Sum(Case(When(kind="refund", then=-F("amount")), default=F("amount"),
                                output_field=BigIntegerField()))).values("s"))
    return Coalesce(Subquery(sub, output_field=BigIntegerField()), Value(0))


def _charge_subquery():
    sub = (Charge.objects.filter(unit=OuterRef("pk"), is_void=False).order_by().values("unit")
           .annotate(s=Sum("amount")).values("s"))
    return Coalesce(Subquery(sub, output_field=BigIntegerField()), Value(0))


def units_with_balance(building, qs=None):
    """همه‌ی واحدها با تراز در یک کوئری (بدون N+1)."""
    qs = qs if qs is not None else building.units.all()
    return (qs.annotate(ch_sum=_charge_subquery(), net_paid=_signed_payment_subquery())
            .annotate(bal=F("opening_balance") + F("ch_sum") - F("net_paid")))


def building_totals(building, start=None, end=None):
    pays = active_payments(Payment.objects.filter(unit__building=building))
    exps = counted_expenses(Expense.objects.filter(building=building))
    if start:
        pays, exps = pays.filter(date__gte=start), exps.filter(date__gte=start)
    if end:
        pays, exps = pays.filter(date__lte=end), exps.filter(date__lte=end)
    income = _sum(pays.filter(kind="payment")) - _sum(pays.filter(kind="refund"))
    spent = _sum(exps)
    return {"income": income, "spent": spent, "cash": income - spent}


def receivables(building):
    """جمع بدهی‌ها، جمع پیش‌پرداخت‌ها (بستانکاری)، تعداد بدهکاران."""
    debt = credit = debtors = 0
    for u in units_with_balance(building).only("id", "opening_balance"):
        if u.bal > 0:
            debt += u.bal
            debtors += 1
        elif u.bal < 0:
            credit += -u.bal
    return {"debt": debt, "credit": credit, "debtors": debtors}


@dataclass
class ChargeState:
    charge: Charge
    paid: int = 0
    status: str = "unpaid"     # paid / partial / unpaid / overdue / credit(منفی)
    remaining: int = 0
    overdue_days: int = 0


@dataclass
class UnitStatement:
    unit: Unit
    opening: int
    charges: list = field(default_factory=list)
    credit_left: int = 0         # اعتبار تخصیص‌نیافته (پیش‌پرداخت)
    balance: int = 0
    overdue: int = 0
    next_due: ChargeState = None


def unit_statement(unit, today=None):
    """وضعیت تک‌تک شارژها با تخصیص FIFO."""
    today = today or timezone.localdate()
    charges = list(active_charges(unit.charges.all()).order_by(F("due_date").asc(nulls_last=True), "created", "id"))
    paid = _sum(active_payments(unit.payments.filter(kind="payment")))
    refunded = _sum(active_payments(unit.payments.filter(kind="refund")))
    pool = paid - refunded
    # مانده‌ی اول دوره: مثبت مثل یک شارژ قدیمی اول صف، منفی یعنی اعتبار اضافه
    if unit.opening_balance < 0:
        pool += -unit.opening_balance
    elif unit.opening_balance > 0:
        pool -= unit.opening_balance  # پرداخت‌ها اول بدهی قدیمی را تسویه می‌کنند؛ منفی = بدهی قدیمی باقی است
    st = UnitStatement(unit=unit, opening=unit.opening_balance)
    # شارژهای منفی (تخفیف) به اعتبار اضافه می‌شوند
    for c in charges:
        if c.amount < 0:
            pool += -c.amount
    for c in charges:
        cs = ChargeState(charge=c)
        if c.amount < 0:
            cs.status, cs.paid, cs.remaining = "credit", c.amount, 0
            st.charges.append(cs)
            continue
        if pool >= c.amount:
            cs.paid, cs.status = c.amount, "paid"
            pool -= c.amount
        elif pool > 0:
            cs.paid, cs.status = pool, "partial"
            pool = 0
        else:
            cs.paid = 0
        cs.remaining = c.amount - cs.paid
        if cs.remaining > 0 and c.due_date and c.due_date < today:
            cs.overdue_days = (today - c.due_date).days
            if cs.status == "unpaid":
                cs.status = "overdue"
            st.overdue += cs.remaining
        if cs.remaining > 0 and st.next_due is None:
            st.next_due = cs
        st.charges.append(cs)
    st.credit_left = max(pool, 0)
    st.balance = unit_balance(unit)
    return st


def debt_aging(building, today=None):
    """بدهی سررسیدگذشته به تفکیک سن: ۰–۳۰، ۳۱–۶۰، ۶۱–۹۰، بیش از ۹۰ روز."""
    today = today or timezone.localdate()
    buckets = {"0-30": 0, "31-60": 0, "61-90": 0, "90+": 0, "not_due": 0}
    for u in building.units.all():
        for cs in unit_statement(u, today).charges:
            if cs.remaining <= 0:
                continue
            d = cs.overdue_days
            if not d:
                buckets["not_due"] += cs.remaining
            elif d <= 30:
                buckets["0-30"] += cs.remaining
            elif d <= 60:
                buckets["31-60"] += cs.remaining
            elif d <= 90:
                buckets["61-90"] += cs.remaining
            else:
                buckets["90+"] += cs.remaining
    return buckets


def period_collection(building, period):
    """شارژ صادرشده‌ی یک دوره و مقدار وصول‌شده‌ی آن (بر اساس تخصیص FIFO)."""
    charged = collected = 0
    for u in building.units.all():
        for cs in unit_statement(u).charges:
            if cs.charge.period == period and cs.charge.amount > 0:
                charged += cs.charge.amount
                collected += cs.paid
    return charged, collected
