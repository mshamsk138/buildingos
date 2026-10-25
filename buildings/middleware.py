from django.shortcuts import redirect, render
from django.utils import timezone

from .models import Building, UserSession
from .permissions import allowed_buildings
from .utils.text import parse_int

OPEN_PATHS = ("/password/", "/logout/", "/login/", "/static/", "/sw.js", "/manifest.webmanifest", "/offline/",
              "/healthz", "/.well-known/", "/invite/", "/reset/")


class ForcePasswordChange:
    """کاربری که رمز موقت دارد اول به /password/ هدایت می‌شود."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated and not user.is_superuser:
            profile = getattr(user, "profile", None)
            if profile and profile.must_change and not request.path.startswith(OPEN_PATHS):
                return redirect("/password/")
        return self.get_response(request)


class BuildingContext:
    """request.building = ساختمان جاری *که کاربر مجاز به آن است*.

    ?b=<id> انتخاب را عوض می‌کند (فقط اگر مجاز باشد) و در session نگه داشته می‌شود.
    شناسه‌ی غیرمجاز نادیده گرفته می‌شود — مجوز همیشه از عضویت محاسبه می‌شود، نه از session.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.building = None
        request.buildings = []
        user = request.user
        if user.is_authenticated and not request.path.startswith(("/static/", "/sw.js", "/manifest.webmanifest")):
            allowed = list(allowed_buildings(user).order_by("name"))
            request.buildings = allowed
            by_id = {b.pk: b for b in allowed}
            want = parse_int(request.GET.get("b")) if request.method == "GET" else None
            chosen = by_id.get(want) if want else None
            if not chosen:
                chosen = by_id.get(request.session.get("building_id"))
            if not chosen and allowed:
                chosen = allowed[0]
            if chosen and request.session.get("building_id") != chosen.pk:
                request.session["building_id"] = chosen.pk
            request.building = chosen
            # ساختمانِ تعلیق‌شده برای کاربر غیرپلتفرم
            if not allowed and not user.is_superuser and not request.path.startswith(OPEN_PATHS) \
                    and request.path not in ("/", "/no-access/"):
                suspended = Building.objects.filter(memberships__user=user, is_active=False).exists()
                return render(request, "app/no_access.html", {"suspended": suspended}, status=403)
        return self.get_response(request)


class SessionTracker:
    """ثبت نشست‌های فعال برای صفحه‌ی «نشست‌ها» (حداکثر هر ۵ دقیقه یک‌بار به‌روزرسانی)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        user = getattr(request, "user", None)
        key = getattr(request.session, "session_key", None)
        if user and user.is_authenticated and key:
            now = timezone.now()
            last = request.session.get("_seen")
            if not last or now.timestamp() - last > 300:
                ip = request.META.get("REMOTE_ADDR")
                UserSession.objects.update_or_create(
                    session_key=key, defaults={"user": user, "ip": ip, "last_seen": now,
                                               "user_agent": request.META.get("HTTP_USER_AGENT", "")[:200]})
                request.session["_seen"] = now.timestamp()
        return response
