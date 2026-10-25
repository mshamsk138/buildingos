from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect

from ..utils.jalali import from_jalali, to_jalali
from ..utils.text import parse_int


def paginate(request, qs, per=25):
    p = Paginator(qs, per)
    return p.get_page(parse_int(request.GET.get("page"), 1))


def get_scoped(model, request, pk, field="building", **extra):
    """شیء فقط اگر متعلق به ساختمان جاری باشد؛ در غیر این صورت ۴۰۴ (نه ۴۰۳، تا وجودش هم لو نرود)."""
    obj = model.objects.filter(pk=pk, **{field: request.building}, **extra).first()
    if obj is None:
        raise Http404
    return obj


def jalali_from_post(post, prefix, required=False):
    """سه فیلد prefix_y / prefix_m / prefix_d → date. خطا: ValueError با پیام فارسی."""
    y, m, d = (parse_int(post.get(f"{prefix}_{k}")) for k in "ymd")
    if not (y and m and d):
        if required:
            raise ValueError("تاریخ را کامل انتخاب کنید.")
        return None
    try:
        return from_jalali(y, m, d)
    except ValueError:
        raise ValueError("تاریخ انتخاب‌شده معتبر نیست.")


def jalali_parts(d):
    if not d:
        return {"y": "", "m": "", "d": ""}
    y, m, dd = to_jalali(d)
    return {"y": y, "m": m, "d": dd}


def back(request, fallback="/"):
    nxt = request.POST.get("next") or request.GET.get("next") or ""
    if nxt.startswith("/") and not nxt.startswith("//"):
        return redirect(nxt)
    return redirect(fallback)


def form_error(request, msg, fallback):
    messages.error(request, msg)
    return back(request, fallback)
