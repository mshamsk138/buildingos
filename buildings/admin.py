"""پنل ادمین جنگو = ابزار پشتیبانی پلتفرم (فقط superuser).

مدیران ساختمان از رابط کاربری برنامه کار می‌کنند. رکوردهای مالی اینجا فقط‌خواندنی‌اند و حذف نمی‌شوند
(اصلاح فقط با ابطال/اصلاحیه از داخل برنامه تا در لاگ ممیزی ثبت شود).
"""
from django.conf import settings
from django.contrib import admin

from .models import (AuditLog, Building, BuildingContact, BuildingDocument, Charge, ChargeBatch, Expense, Facility,
                     Invitation, Membership, Notice, Notification, Occupancy, Organization, OrganizationMember,
                     Payment, PaymentIntent, Profile, Ticket, TicketEvent, Unit, Visit)

admin.site.site_header = f"پشتیبانی پلتفرم — {settings.BRAND_NAME_FA}"
admin.site.site_title = settings.BRAND_NAME_FA
admin.site.index_title = "ابزار پشتیبانی (فقط مدیر پلتفرم)"
admin.site.has_permission = lambda request: request.user.is_active and request.user.is_superuser


class ReadOnlyFinance(admin.ModelAdmin):
    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "organization", "plan", "subscription_until", "is_active")
    list_filter = ("is_active", "plan")
    search_fields = ("name", "city")

    def has_delete_permission(self, request, obj=None):
        return False  # ساختمان دارای سابقه‌ی مالی حذف نمی‌شود؛ تعلیق کنید


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):
    list_display = ("number", "building", "floor", "area", "occupancy", "owner_name", "is_active")
    list_filter = ("building", "occupancy", "kind", "is_active")
    search_fields = ("number", "owner_name", "tenant_name")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "building", "role", "unit", "is_active", "start_date", "end_date")
    list_filter = ("role", "is_active", "building")
    search_fields = ("user__username", "user__first_name", "user__last_name")
    raw_id_fields = ("user", "unit")


for m in (ChargeBatch, Charge, Payment, PaymentIntent, AuditLog):
    admin.site.register(m, ReadOnlyFinance)


@admin.register(Expense)
class ExpenseAdmin(ReadOnlyFinance):
    list_display = ("building", "category", "amount", "date", "status", "is_void")
    list_filter = ("building", "category", "status", "is_void")


for m, cols in ((Organization, ("name", "is_active")), (OrganizationMember, ("org", "user")),
                (Profile, ("user", "phone", "locked", "must_change")), (Occupancy, ("unit", "kind", "name", "start_date", "end_date")),
                (Invitation, ("building", "role", "unit", "created", "accepted_at", "revoked")),
                (Notice, ("title", "building", "status", "audience", "pinned", "publish_at")),
                (Ticket, ("title", "building", "unit", "status", "priority")), (TicketEvent, ("ticket", "kind", "created")),
                (Visit, ("name", "building", "unit", "kind", "arrived", "left")), (Notification, ("user", "kind", "title", "created")),
                (Facility, ("name", "building")), (BuildingContact, ("title", "building", "phone")),
                (BuildingDocument, ("title", "building", "visibility"))):
    admin.site.register(m, type(f"{m.__name__}Admin", (admin.ModelAdmin,), {"list_display": cols}))
