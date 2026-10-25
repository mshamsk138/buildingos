"""ثبت ممیزی. فقط خلاصه و شناسه‌ها؛ هرگز رمز، OTP، توکن یا پاسخ کامل درگاه."""
import logging

from .models import AuditLog

log = logging.getLogger("buildingos.audit")
SENSITIVE = {"password", "otp", "code", "token", "secret", "merchant_id", "authority", "card"}


def _clean(data):
    return {k: ("***" if any(s in k.lower() for s in SENSITIVE) else v) for k, v in (data or {}).items()}


def audit(request, action, target=None, summary="", building=None, **data):
    actor = getattr(request, "user", None) if request else None
    if actor is not None and not actor.is_authenticated:
        actor = None
    building = building or (getattr(target, "building", None) if target is not None else None) or \
        (getattr(request, "building", None) if request else None)
    entry = AuditLog.objects.create(
        building=building if getattr(building, "pk", None) else None,
        actor=actor, action=action,
        target_type=target.__class__.__name__ if target is not None else "",
        target_id=str(getattr(target, "pk", "") or "") if target is not None else "",
        summary=summary[:250], data=_clean(data),
        ip=(request.META.get("REMOTE_ADDR") if request else None))
    log.info("audit action=%s target=%s:%s actor=%s", action, entry.target_type, entry.target_id,
             getattr(actor, "pk", None))
    return entry
