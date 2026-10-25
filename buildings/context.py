"""داده‌های مشترک پوسته‌ی برنامه: منو بر اساس مجوز، ساختمان جاری، شمارنده‌ها، برند."""
from django.conf import settings

from .models import Notification
from .permissions import ROLE_LABELS, perms_in, roles_in
from .services.community import unread_notice_count

# (آدرس، عنوان، آیکون، مجوز لازم، گروه)
SIDEBAR = [
    ("/dashboard/", "داشبورد", "home", "dashboard", "اصلی"),
    ("/me/", "حساب من", "home", "self.finance", "اصلی"),
    ("/guard/", "نگهبانی", "door", "visit.manage", "اصلی"),
    ("/charges/", "صدور شارژ", "receipt", "finance.view", "مالی"),
    ("/payments/", "پرداخت‌ها", "wallet", "finance.view", "مالی"),
    ("/expenses/", "هزینه‌ها", "invoice", "finance.view", "مالی"),
    ("/reports/", "گزارش‌ها", "chart", "report.full", "مالی"),
    ("/reports/", "گزارش مالی ساختمان", "chart", "report.transparency", "مالی"),
    ("/units/", "واحدها", "building", "unit.view", "ساختمان"),
    ("/members/", "ساکنین و کاربران", "users", "member.view", "ساختمان"),
    ("/notices/", "تابلو اعلانات", "megaphone", "notice.view", "ساختمان"),
    ("/tickets/", "درخواست‌ها", "wrench", "ticket.manage", "ساختمان"),
    ("/tickets/", "درخواست‌های من", "wrench", "ticket.create", "ساختمان"),
    ("/guard/history/", "سابقه‌ی تردد", "clock", "visit.view", "ساختمان"),
    ("/building/", "اطلاعات و تنظیمات", "settings", "building.edit", "ساختمان"),
    ("/building/info/", "اطلاعات ساختمان", "info", "document.member", "ساختمان"),
    ("/audit/", "لاگ ممیزی", "shield", "audit.view", "ساختمان"),
]

BOTTOM = {
    "manager": [("/dashboard/", "خانه", "home"), ("/units/", "واحدها", "building"), ("/notices/", "اعلانات", "megaphone"),
                ("/tickets/", "درخواست‌ها", "wrench"), ("/more/", "بیشتر", "menu")],
    "accountant": [("/dashboard/", "خانه", "home"), ("/payments/", "پرداخت‌ها", "wallet"),
                   ("/expenses/", "هزینه‌ها", "invoice"), ("/reports/", "گزارش", "chart"), ("/more/", "بیشتر", "menu")],
    "resident": [("/me/", "خانه", "home"), ("/me/charges/", "حساب من", "wallet"), ("/notices/", "اعلانات", "megaphone"),
                 ("/tickets/", "درخواست‌ها", "wrench"), ("/more/", "بیشتر", "menu")],
    "guard": [("/guard/", "نگهبانی", "door"), ("/guard/history/", "سابقه", "clock"), ("/notices/", "اعلانات", "megaphone"),
              ("/more/", "بیشتر", "menu")],
}


def primary_role(roles):
    for r in ("manager", "accountant", "guard"):
        if r in roles:
            return r
    if roles & {"owner", "tenant"}:
        return "resident"
    return None


def app(request):
    ctx = {"BRAND_NAME": settings.BRAND_NAME, "BRAND_NAME_FA": settings.BRAND_NAME_FA,
           "BRAND_SHORT": settings.BRAND_SHORT, "DEBUG": settings.DEBUG}
    u = getattr(request, "user", None)
    if not (u and u.is_authenticated):
        return ctx
    b = getattr(request, "building", None)
    roles = roles_in(u, b) if b else set()
    perms = perms_in(u, b) if b else set()
    role = primary_role(roles)
    path = request.path

    def on(href):
        return path == href or (href not in ("/", "/me/") and path.startswith(href))

    unread_notices = unread_notice_count(u, b) if b and "notice.view" in perms else 0
    groups, seen = [], set()
    for href, label, ic, perm, group in SIDEBAR:
        if perm in perms and (href, group) not in seen:
            seen.add((href, group))
            item = {"href": href, "label": label, "icon": ic, "on": on(href),
                    "badge": unread_notices if href == "/notices/" else 0}
            if groups and groups[-1]["name"] == group:
                groups[-1]["items"].append(item)
            else:
                groups.append({"name": group, "items": [item]})
    bottom = [{"href": h, "label": l, "icon": i, "on": on(h), "badge": unread_notices if h == "/notices/" else 0}
              for h, l, i in BOTTOM.get(role, [])]
    ctx.update({
        "cur_b": b, "my_buildings": getattr(request, "buildings", []), "roles": roles, "perms": perms,
        "role": role, "role_labels": [ROLE_LABELS.get(r, "") for r in roles if r in ROLE_LABELS],
        "is_platform": u.is_superuser, "nav_groups": groups, "bottom_nav": bottom,
        "unread_notices": unread_notices,
        "unread_notifications": Notification.objects.filter(user=u, read_at__isnull=True).count(),
    })
    return ctx
