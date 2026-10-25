"""اعلانات (هدف‌گیری، خوانده‌شدن، انقضا) و گردش کار درخواست‌ها."""
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from ..models import Notice, NoticeRead, Ticket, TicketEvent
from ..notify import building_members, notify
from ..permissions import roles_in

AUDIENCE_ROLES = {
    "all": None,
    "residents": {"owner", "tenant"},
    "owners": {"owner"},
    "tenants": {"tenant"},
    "staff": {"manager", "accountant", "guard"},
}


def audiences_for(roles):
    if roles & {"manager", "platform"}:
        return [a for a, _ in Notice.AUDIENCE]  # مدیر همه را می‌بیند
    out = ["all"]
    if roles & {"owner", "tenant"}:
        out.append("residents")
    if "owner" in roles:
        out.append("owners")
    if "tenant" in roles:
        out.append("tenants")
    if roles & {"accountant", "guard"}:
        out.append("staff")
    return out


def visible_notices(user, building, archive=False, include_drafts=False):
    roles = roles_in(user, building)
    now = timezone.now()
    qs = Notice.objects.filter(building=building, audience__in=audiences_for(roles))
    if not (include_drafts and roles & {"manager", "platform"}):
        qs = qs.filter(status="published", publish_at__lte=now)
    if archive:
        qs = qs.filter(expires_at__lte=now)
    else:
        qs = qs.filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
    return qs


def unread_notice_count(user, building):
    if not building:
        return 0
    return visible_notices(user, building).exclude(reads__user=user).count()


def mark_read(user, notices):
    for n in notices:
        NoticeRead.objects.get_or_create(notice=n, user=user)


def announce(notice):
    """اعلان درون‌برنامه برای مخاطبان (فقط اعلان منتشرشده؛ یک‌بار برای هر کاربر)."""
    if notice.status != "published" or notice.publish_at > timezone.now():
        return 0
    roles = AUDIENCE_ROLES.get(notice.audience)
    users = building_members(notice.building, roles)
    return notify(users, "notice", notice.title, (notice.text or "")[:200], url="/notices/",
                  building=notice.building, dedupe=f"notice:{notice.pk}")


# ---------------------------------------------------------------- درخواست‌ها

ALLOWED_TRANSITIONS = {
    "new": {"review", "in_progress", "resolved", "closed"},
    "review": {"in_progress", "resolved", "closed"},
    "in_progress": {"resolved", "closed", "review"},
    "resolved": {"closed", "in_progress"},
    "closed": {"in_progress"},
}


class TicketError(ValueError):
    pass


@transaction.atomic
def change_status(ticket, actor, new, text="", resident=False):
    old = ticket.status
    if new == old:
        return ticket
    if resident:
        # ساکن فقط می‌تواند «رفع شد» را تأیید (بستن) کند یا درخواست را دوباره باز کند
        if not ((old == "resolved" and new in ("closed", "in_progress"))):
            raise TicketError("این تغییر وضعیت برای شما مجاز نیست.")
    elif new not in ALLOWED_TRANSITIONS.get(old, set()):
        raise TicketError("این تغییر وضعیت مجاز نیست.")
    ticket.status, ticket.updated = new, timezone.now()
    ticket.save(update_fields=["status", "updated"])
    TicketEvent.objects.create(ticket=ticket, actor=actor, kind="status", old_status=old, new_status=new, text=text[:2000])
    label = dict(Ticket.STATUS)[new]
    if ticket.created_by_id and ticket.created_by_id != actor.pk:
        notify([ticket.created_by], "ticket", f"درخواست «{ticket.title}»: {label}", text[:200],
               url=f"/tickets/{ticket.pk}/", building=ticket.building, dedupe=f"ticket:{ticket.pk}:{new}:{timezone.now():%Y%m%d%H%M}")
    return ticket


def comment(ticket, actor, text, internal=False):
    if not text.strip():
        raise TicketError("متن پیام خالی است.")
    ev = TicketEvent.objects.create(ticket=ticket, actor=actor, kind="note" if internal else "comment",
                                    text=text.strip()[:2000], internal=internal)
    Ticket.objects.filter(pk=ticket.pk).update(updated=timezone.now())
    if not internal and ticket.created_by_id and ticket.created_by_id != actor.pk:
        notify([ticket.created_by], "ticket", f"پاسخ جدید به «{ticket.title}»", text[:200],
               url=f"/tickets/{ticket.pk}/", building=ticket.building, dedupe=f"ticketmsg:{ev.pk}")
    return ev
