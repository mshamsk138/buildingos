"""مدل مجوز مرکزی. همه‌ی بررسی‌ها سمت سرور و بر اساس عضویت فعال کاربر در همان ساختمان.

سطوح:
  پلتفرم       — superuser: همه‌ی ساختمان‌ها (حتی تعلیق‌شده) + پنل پلتفرم
  سازمان       — OrganizationMember: نقش «مدیر» در همه‌ی ساختمان‌های فعال سازمان
  ساختمان      — Membership.role: manager / accountant / guard
  واحد         — Membership.role: owner / tenant (به یک واحد مشخص گره خورده)
  شیء          — توابع can_* (مثلاً ساکن فقط درخواست‌های واحد خودش)

انتخاب ساختمان در session فقط «ترجیح نمایش» است، نه مجوز: هر درخواست دوباره عضویت را بررسی می‌کند.
"""
from functools import wraps

from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import redirect
from django.utils import timezone

from .models import Building, Membership, Unit

# مجوزهای هر نقش
ROLE_PERMS = {
    "manager": {
        "dashboard", "finance.view", "finance.edit", "finance.void", "charge.issue", "expense.approve",
        "unit.view", "unit.edit", "member.view", "member.edit", "notice.view", "notice.manage",
        "ticket.manage", "visit.view", "visit.manage", "report.full", "building.edit", "audit.view",
        "contact.view", "document.view", "document.manage",
    },
    "accountant": {
        "dashboard", "finance.view", "finance.edit", "unit.view", "member.view", "notice.view",
        "report.full", "contact.view", "document.view",
    },
    "guard": {"visit.view", "visit.manage", "notice.view", "contact.view", "unit.directory"},
    "owner": {"self.finance", "self.pay", "notice.view", "ticket.create", "report.transparency", "contact.view",
              "document.member"},
    "tenant": {"self.finance", "self.pay", "notice.view", "ticket.create", "report.transparency", "contact.view",
               "document.member"},
}
STAFF_ROLES = ("manager", "accountant", "guard")
RESIDENT_ROLES = ("owner", "tenant")
ROLE_LABELS = dict(Membership.ROLES)


def _active_memberships(user):
    today = timezone.localdate()
    return (Membership.objects.filter(user=user, is_active=True, building__is_active=True)
            .filter(Q(end_date__isnull=True) | Q(end_date__gte=today)))


def allowed_buildings(user):
    """ساختمان‌هایی که کاربر اجازه‌ی دیدنشان را دارد (QuerySet)."""
    if not user.is_authenticated:
        return Building.objects.none()
    if user.is_superuser:
        return Building.objects.all()
    ids = set(_active_memberships(user).values_list("building_id", flat=True))
    ids |= set(Building.objects.filter(is_active=True, organization__is_active=True,
                                       organization__members__user=user).values_list("id", flat=True))
    return Building.objects.filter(pk__in=ids)


def roles_in(user, building):
    """مجموعه‌ی نقش‌های کاربر در این ساختمان (برای superuser و مدیر سازمان: manager)."""
    if not (user.is_authenticated and building):
        return set()
    cache = getattr(user, "_roles_cache", None)
    if cache is None:
        cache = user._roles_cache = {}
    if building.pk in cache:
        return cache[building.pk]
    roles = set()
    if user.is_superuser:
        roles.add("manager")
        roles.add("platform")
    elif building.is_active:
        roles |= set(_active_memberships(user).filter(building=building).values_list("role", flat=True))
        if building.organization_id and building.organization.is_active and \
                building.organization.members.filter(user=user).exists():
            roles.add("manager")
    cache[building.pk] = roles
    return roles


def perms_in(user, building):
    perms = set()
    for r in roles_in(user, building):
        perms |= ROLE_PERMS.get(r, set())
    return perms


def has_perm(user, building, perm):
    return perm in perms_in(user, building)


def resident_units(user, building):
    """واحدهایی که کاربر مالک یا مستأجر آن‌هاست (در این ساختمان)."""
    if not building:
        return Unit.objects.none()
    ids = _active_memberships(user).filter(building=building, role__in=RESIDENT_ROLES,
                                           unit__isnull=False).values_list("unit_id", flat=True)
    return Unit.objects.filter(pk__in=list(ids), building=building)


def unit_role(user, unit):
    """«owner» یا «tenant» یا None — برای تفکیک اطلاعات مالک از مستأجر."""
    r = _active_memberships(user).filter(unit=unit, role__in=RESIDENT_ROLES).values_list("role", flat=True)
    r = set(r)
    return "owner" if "owner" in r else ("tenant" if "tenant" in r else None)


def can_view_unit_finance(user, unit):
    b = unit.building
    if has_perm(user, b, "finance.view"):
        return True
    return has_perm(user, b, "self.finance") and resident_units(user, b).filter(pk=unit.pk).exists()


def home_url(user, building):
    """صفحه‌ی آغاز مناسب نقش."""
    roles = roles_in(user, building)
    if roles & {"manager", "accountant"}:
        return "/dashboard/"
    if roles & set(RESIDENT_ROLES):
        return "/me/"
    if "guard" in roles:
        return "/guard/"
    return None


def require(perm):
    """دکوراتور: کاربر وارد شده + ساختمان جاری + مجوز. ساختمان جاری در request.building قرار دارد."""
    def deco(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f"/login/?next={request.path}")
            b = getattr(request, "building", None)
            if b is None:
                return redirect("/")
            if not has_perm(request.user, b, perm):
                raise PermissionDenied("دسترسی به این بخش برای نقش شما تعریف نشده است.")
            return view(request, *args, **kwargs)
        wrapper.required_perm = perm
        return wrapper
    return deco


def require_any(*perms):
    def deco(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f"/login/?next={request.path}")
            b = getattr(request, "building", None)
            if b is None:
                return redirect("/")
            if not (perms_in(request.user, b) & set(perms)):
                raise PermissionDenied("دسترسی به این بخش برای نقش شما تعریف نشده است.")
            return view(request, *args, **kwargs)
        return wrapper
    return deco


def platform_only(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"/login/?next={request.path}")
        if not request.user.is_superuser:
            raise PermissionDenied("این بخش فقط برای مدیر پلتفرم است.")
        return view(request, *args, **kwargs)
    return wrapper


def scoped(qs, building, field="building"):
    """همه‌ی کوئری‌های اشیای ساختمان باید از این مسیر بگذرند: جلوگیری از IDOR با شناسه‌ی دستکاری‌شده."""
    return qs.filter(**{field: building})
