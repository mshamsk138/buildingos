"""PWA، Digital Asset Links، سلامت، فایل‌های محافظت‌شده."""
from django.conf import settings
from django.db import connection
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import cache_control
from django.views.static import serve

from ..models import Expense
from ..permissions import has_perm

SW_VERSION = "bos-1"


def manifest(request):
    s = "/static/brand/"
    icons = [{"src": f"{s}icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
             {"src": f"{s}icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
             {"src": f"{s}icon-maskable-192.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
             {"src": f"{s}icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]
    sc = lambda n, u: {"name": n, "short_name": n, "url": u, "icons": [{"src": f"{s}icon-192.png", "sizes": "192x192"}]}
    return JsonResponse({
        "id": "/", "name": settings.BRAND_NAME_FA, "short_name": settings.BRAND_SHORT, "start_url": "/?source=pwa",
        "scope": "/", "display": "standalone", "orientation": "portrait", "lang": "fa", "dir": "rtl",
        "background_color": "#F5F9F6", "theme_color": "#087B56",
        "description": "شارژ، پرداخت، اعلانات، درخواست‌ها و نگهبانی ساختمان",
        "categories": ["finance", "productivity", "utilities"], "icons": icons,
        "shortcuts": [sc("تابلو اعلانات", "/notices/"), sc("درخواست‌ها", "/tickets/"), sc("گزارش مالی", "/reports/")],
    }, content_type="application/manifest+json", json_dumps_params={"ensure_ascii": False})


@cache_control(no_cache=True)
def service_worker(request):
    r = render(request, "app/sw.js", {"v": SW_VERSION}, content_type="application/javascript")
    r["Service-Worker-Allowed"] = "/"
    return r


def offline(request):
    return render(request, "app/offline.html")


def assetlinks(request):
    """برای Trusted Web Activity: ANDROID_PACKAGE و ANDROID_CERT_SHA256 در env."""
    if not (settings.ANDROID_PACKAGE and settings.ANDROID_CERT_SHA256):
        return JsonResponse([], safe=False)
    return JsonResponse([{
        "relation": ["delegate_permission/common.handle_all_urls"],
        "target": {"namespace": "android_app", "package_name": settings.ANDROID_PACKAGE,
                   "sha256_cert_fingerprints": settings.ANDROID_CERT_SHA256}}], safe=False)


def healthz(request):
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        return JsonResponse({"status": "ok"})
    except Exception:
        return JsonResponse({"status": "db_error"}, status=503)


def media(request, path):
    """فاکتورها و فایل‌ها فقط از مسیر مجاز. عکس فاکتور: کاربر مالی، یا ساکن وقتی شفافیت «کامل» است."""
    if not request.user.is_authenticated:
        raise Http404
    if path.startswith("invoices/"):
        e = Expense.objects.filter(invoice=path).select_related("building").first()
        b = request.building
        if not e or e.building_id != getattr(b, "pk", None):
            raise Http404
        ok = has_perm(request.user, b, "finance.view") or (
            has_perm(request.user, b, "report.transparency") and b.transparency == "full")
        if not ok:
            raise Http404
        return serve(request, path, document_root=settings.MEDIA_ROOT)
    raise Http404  # سایر فایل‌ها (اسناد، پیوست، تصویر درخواست) از viewهای اختصاصی با بررسی مجوز سرو می‌شوند


def error_403(request, exception=None):
    return render(request, "app/error.html", {"code": 403, "title": "دسترسی ندارید",
                                              "text": str(exception) if exception and str(exception) else
                                              "این بخش برای نقش شما در این ساختمان فعال نیست."}, status=403)


def error_404(request, exception=None):
    return render(request, "app/error.html", {"code": 404, "title": "پیدا نشد",
                                              "text": "صفحه یا موردی که دنبالش هستید وجود ندارد یا به آن دسترسی ندارید."},
                  status=404)


def error_500(request):
    return render(request, "app/error.html", {"code": 500, "title": "خطای غیرمنتظره",
                                              "text": "مشکلی پیش آمد. دوباره امتحان کنید؛ اگر تکرار شد به پشتیبانی خبر دهید."},
                  status=500)
