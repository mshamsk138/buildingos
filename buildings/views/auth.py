"""ورود، خروج، تغییر/بازیابی رمز، دعوت‌نامه، حساب کاربری، نشست‌ها، اعلان‌ها."""
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.views import PasswordChangeView
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from ..audit import audit
from ..models import Invitation, Membership, Notification, Occupancy, PasswordResetCode, Profile, UserSession
from ..notify import sms_backend
from ..permissions import allowed_buildings, home_url
from ..utils.text import en_digits, normalize_mobile

User = get_user_model()


def _ip(request):
    return request.META.get("REMOTE_ADDR", "")


@login_required
def home(request):
    b = request.building
    to = home_url(request.user, b) if b else None
    if to:
        return redirect(to)
    if request.user.is_superuser:
        return redirect("/platform/")
    return render(request, "app/no_access.html", {"suspended": False}, status=403)


@never_cache
def login_view(request):
    if request.method == "GET":
        if request.user.is_authenticated:
            return redirect("/")
        return render(request, "app/login.html", {"next": request.GET.get("next", "")})
    ip_key = f"loginfail:{_ip(request)}"
    if cache.get(ip_key, 0) >= settings.LOGIN_IP_LIMIT:
        messages.error(request, "تلاش‌های ناموفق زیادی از این دستگاه انجام شده. ۱۵ دقیقه بعد دوباره امتحان کنید.")
        return redirect("/login/")
    raw = request.POST.get("username", "").strip()
    un = normalize_mobile(raw) or en_digits(raw)
    x = User.objects.filter(username=un).first()
    p = getattr(x, "profile", None) if x else None
    if p and p.locked:
        messages.error(request, "حساب شما قفل شده است. برای دریافت رمز جدید با مدیر ساختمان تماس بگیرید یا «فراموشی رمز» را بزنید.")
        return redirect("/login/")
    user = authenticate(request, username=un, password=request.POST.get("password", ""))
    if user:
        if p and p.fails:
            p.fails = 0
            p.save(update_fields=["fails"])
        login(request, user)
        audit(request, "auth.login", user, f"ورود {user.username}", building=None)
        nxt = request.POST.get("next", "")
        return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else "/")
    cache.set(ip_key, cache.get(ip_key, 0) + 1, 15 * 60)
    if p:
        p.fails += 1
        p.locked = p.fails >= settings.LOGIN_MAX_FAILS
        p.save(update_fields=["fails", "locked"])
        if p.locked:
            audit(request, "auth.locked", x, f"قفل حساب {x.username} پس از تلاش‌های ناموفق", building=None)
    messages.error(request, "نام کاربری یا رمز درست نیست.")
    return redirect("/login/")


class PwChange(PasswordChangeView):
    template_name = "app/password.html"
    success_url = "/"

    def form_valid(self, form):
        r = super().form_valid(form)
        p, _ = Profile.objects.get_or_create(user=self.request.user)
        p.must_change, p.locked, p.fails = False, False, 0
        p.save()
        audit(self.request, "auth.password_change", self.request.user, "تغییر رمز", building=None)
        messages.success(self.request, "رمز عبور شما تغییر کرد.")
        return r


# ---------------------------------------------------------------- بازیابی رمز با کد پیامکی

@never_cache
def reset_request(request):
    if request.method == "POST":
        phone = normalize_mobile(request.POST.get("phone", ""))
        key = f"reset:{_ip(request)}"
        if cache.get(key, 0) >= 5:
            messages.error(request, "درخواست‌های زیادی ثبت شده. کمی بعد دوباره امتحان کنید.")
            return redirect("/reset/")
        cache.set(key, cache.get(key, 0) + 1, 3600)
        user = User.objects.filter(username=phone, is_active=True).first() if phone else None
        sent = False
        dev_code = None
        if user:
            code = f"{secrets.randbelow(900000) + 100000}"
            PasswordResetCode.objects.filter(user=user, used_at__isnull=True).update(used_at=timezone.now())
            PasswordResetCode.objects.create(user=user, code_hash=make_password(code),
                                             expires_at=timezone.now() + timedelta(minutes=10))
            sent = sms_backend().send(phone, f"کد بازیابی رمز {settings.BRAND_NAME_FA}: {code}")
            if settings.DEBUG and settings.SMS_BACKEND == "console":
                dev_code = code  # فقط محیط توسعه؛ هرگز در لاگ نوشته نمی‌شود
            audit(request, "auth.reset_requested", user, "درخواست بازیابی رمز", building=None)
        if not sent and not settings.DEBUG:
            messages.warning(request, "ارسال پیامک فعال نیست. برای دریافت رمز جدید با مدیر ساختمان تماس بگیرید.")
            return redirect("/login/")
        request.session["reset_phone"] = phone or ""
        if dev_code:
            messages.info(request, f"محیط توسعه — کد: {dev_code}")
        # پاسخ یکسان چه شماره وجود داشته باشد چه نه (جلوگیری از شناسایی کاربران)
        messages.success(request, "اگر این شماره در سامانه ثبت شده باشد، کد بازیابی برایش پیامک شد.")
        return redirect("/reset/verify/")
    return render(request, "app/reset_request.html")


@never_cache
def reset_verify(request):
    phone = request.session.get("reset_phone", "")
    if request.method == "POST":
        code = en_digits(request.POST.get("code", "")).strip()
        pw = request.POST.get("password", "")
        user = User.objects.filter(username=phone).first() if phone else None
        rc = PasswordResetCode.objects.filter(user=user, used_at__isnull=True,
                                              expires_at__gt=timezone.now()).order_by("-created").first() if user else None
        if not rc or rc.attempts >= 5:
            messages.error(request, "کد منقضی شده یا نامعتبر است. دوباره درخواست کنید.")
            return redirect("/reset/")
        if not check_password(code, rc.code_hash):
            rc.attempts += 1
            rc.save(update_fields=["attempts"])
            messages.error(request, "کد درست نیست.")
            return redirect("/reset/verify/")
        try:
            validate_password(pw, user)
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
            return redirect("/reset/verify/")
        with transaction.atomic():
            user.set_password(pw)
            user.save()
            rc.used_at = timezone.now()
            rc.save(update_fields=["used_at"])
            p, _ = Profile.objects.get_or_create(user=user)
            p.locked, p.fails, p.must_change = False, 0, False
            p.save()
        audit(request, "auth.reset_done", user, "بازیابی رمز انجام شد", building=None)
        request.session.pop("reset_phone", None)
        messages.success(request, "رمز جدید ذخیره شد. وارد شوید.")
        return redirect("/login/")
    return render(request, "app/reset_verify.html", {"phone": phone})


# ---------------------------------------------------------------- دعوت‌نامه

@never_cache
def invite_accept(request, token):
    inv = Invitation.objects.select_related("building", "unit").filter(token=token).first()
    if not inv or not inv.usable:
        return render(request, "app/invite.html", {"invalid": True}, status=410)
    if request.method == "POST":
        if request.user.is_authenticated:
            user = request.user
        else:
            phone = normalize_mobile(request.POST.get("phone", "")) or normalize_mobile(inv.phone or "")
            pw = request.POST.get("password", "")
            name = request.POST.get("name", "").strip()[:150] or inv.name
            if not phone:
                messages.error(request, "شماره موبایل معتبر وارد کنید (مثلاً ۰۹۱۲۱۲۳۴۵۶۷).")
                return redirect(request.path)
            if User.objects.filter(username=phone).exists():
                messages.error(request, "برای این شماره قبلاً حساب ساخته شده. اول وارد شوید، بعد دوباره همین لینک را باز کنید.")
                return redirect(f"/login/?next={request.path}")
            try:
                validate_password(pw, User(username=phone, first_name=name))
            except ValidationError as e:
                messages.error(request, " ".join(e.messages))
                return redirect(request.path)
            user = User.objects.create_user(phone, password=pw, first_name=name)
            Profile.objects.create(user=user, phone=phone, must_change=False)
        with transaction.atomic():
            inv = Invitation.objects.select_for_update().get(pk=inv.pk)
            if not inv.usable:
                return render(request, "app/invite.html", {"invalid": True}, status=410)
            Membership.objects.get_or_create(user=user, building=inv.building, role=inv.role, unit=inv.unit,
                                             defaults={"created_by": inv.created_by})
            if inv.unit and inv.role in ("owner", "tenant"):
                Occupancy.objects.filter(unit=inv.unit, kind=inv.role, end_date__isnull=True, user__isnull=True,
                                         phone=user.username).update(user=user)
            inv.accepted_by, inv.accepted_at = user, timezone.now()
            inv.save()
        audit(request, "member.joined", inv, f"پذیرش دعوت ({inv.get_role_display()})", building=inv.building)
        if not request.user.is_authenticated:
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        request.session["building_id"] = inv.building_id
        messages.success(request, f"به «{inv.building.name}» خوش آمدید.")
        return redirect("/")
    return render(request, "app/invite.html", {"inv": inv})


# ---------------------------------------------------------------- حساب کاربری

@login_required
def account(request):
    u = request.user
    p, _ = Profile.objects.get_or_create(user=u, defaults={"must_change": False})
    if request.method == "POST":
        a = request.POST.get("a")
        if a == "profile":
            u.first_name = request.POST.get("first_name", "").strip()[:150]
            u.last_name = request.POST.get("last_name", "").strip()[:150]
            u.email = request.POST.get("email", "").strip()[:254]
            u.save()
            messages.success(request, "مشخصات ذخیره شد.")
        elif a == "prefs":
            p.notify_prefs = {k: (request.POST.get(f"n_{k}") == "1") for k, _ in Notification.KIND}
            p.save(update_fields=["notify_prefs"])
            messages.success(request, "تنظیمات اطلاع‌رسانی ذخیره شد.")
        elif a == "revoke":
            key = request.POST.get("key", "")
            if key and key != request.session.session_key:
                Session.objects.filter(session_key=key).delete()
                UserSession.objects.filter(user=u, session_key=key).delete()
                messages.success(request, "دستگاه از حساب خارج شد.")
        elif a == "revoke_all":
            keys = list(UserSession.objects.filter(user=u).exclude(session_key=request.session.session_key)
                        .values_list("session_key", flat=True))
            Session.objects.filter(session_key__in=keys).delete()
            UserSession.objects.filter(session_key__in=keys).delete()
            update_session_auth_hash(request, u)
            audit(request, "auth.sessions_revoked", u, "خروج از همه‌ی دستگاه‌های دیگر", building=None)
            messages.success(request, "از همه‌ی دستگاه‌های دیگر خارج شدید.")
        return redirect("/account/")
    live = set(Session.objects.filter(expire_date__gt=timezone.now()).values_list("session_key", flat=True))
    sessions = [s for s in UserSession.objects.filter(user=u).order_by("-last_seen") if s.session_key in live]
    prefs = p.notify_prefs or {}
    return render(request, "app/account.html", {
        "profile": p, "sessions": sessions, "current_key": request.session.session_key,
        "kinds": [(k, l, prefs.get(k, True)) for k, l in Notification.KIND],
        "memberships": Membership.objects.filter(user=u, is_active=True).select_related("building", "unit"),
    })


@login_required
def more(request):
    return render(request, "app/more.html", {"buildings": allowed_buildings(request.user)})


@login_required
def notifications(request):
    qs = Notification.objects.filter(user=request.user)
    if request.method == "POST":
        qs.filter(read_at__isnull=True).update(read_at=timezone.now())
        messages.success(request, "همه خوانده شد.")
        return redirect("/notifications/")
    from .common import paginate
    return render(request, "app/notifications.html", {"page": paginate(request, qs, 30)})


@login_required
def notification_go(request, pk):
    n = get_object_or_404(Notification, pk=pk, user=request.user)
    if not n.read_at:
        n.read_at = timezone.now()
        n.save(update_fields=["read_at"])
    if n.building_id and n.building_id in {b.pk for b in request.buildings}:
        request.session["building_id"] = n.building_id
    return redirect(n.url if n.url.startswith("/") else "/")


@login_required
@require_POST
def switch_building(request):
    from ..utils.text import parse_int
    bid = parse_int(request.POST.get("b"))
    if bid in {b.pk for b in request.buildings}:
        request.session["building_id"] = bid
    return redirect("/")
