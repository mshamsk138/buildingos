from django.conf import settings
from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import path, re_path
from django.views.generic import RedirectView

from buildings.views import auth, community, finance, guard, manager, platform, pwa, resident

R = lambda to: RedirectView.as_view(url=to, permanent=False)  # noqa: E731

urlpatterns = [
    path("", auth.home),
    # حساب و ورود
    path("login/", auth.login_view),
    path("logout/", LogoutView.as_view(next_page="/login/")),
    path("password/", auth.PwChange.as_view()),
    path("reset/", auth.reset_request),
    path("reset/verify/", auth.reset_verify),
    path("invite/<str:token>/", auth.invite_accept),
    path("account/", auth.account),
    path("more/", auth.more),
    path("notifications/", auth.notifications),
    path("notifications/<int:pk>/", auth.notification_go),
    path("switch/", auth.switch_building),
    # مدیر
    path("dashboard/", manager.dashboard),
    path("units/", manager.units),
    path("units/new/", manager.unit_edit),
    path("units/bulk/", manager.units_bulk),
    path("units/<int:pk>/", manager.unit_detail),
    path("units/<int:pk>/edit/", manager.unit_edit),
    path("units/<int:pk>/occupancy/", manager.unit_occupancy),
    path("units/<int:pk>/adjust/", manager.unit_adjust),
    path("units/<int:pk>/statement.<str:fmt>", finance.unit_statement_export),
    path("members/", manager.members),
    path("members/invite/", manager.invite_create),
    path("members/invite/<int:pk>/revoke/", manager.invite_revoke),
    path("members/<int:pk>/", manager.member_action),
    path("building/", manager.building_settings),
    path("building/info/", manager.building_info),
    path("documents/<int:pk>/", manager.document_download),
    path("audit/", manager.audit_log),
    # مالی
    path("charges/", finance.charges),
    path("charges/new/", finance.charge_new),
    path("charges/<int:pk>/", finance.charge_detail),
    path("charge/<int:pk>/void/", finance.charge_void),
    path("payments/", finance.payments),
    path("payments/new/", finance.payment_new),
    path("payments/<int:pk>/void/", finance.payment_void),
    path("receipt/<int:pk>/", finance.receipt),
    path("expenses/", finance.expenses),
    path("expenses/new/", finance.expense_new),
    path("expenses/<int:pk>/", finance.expense_detail),
    path("reports/", finance.reports),
    path("reports/print/", finance.report_print),
    path("reports/export/<str:kind>.<str:fmt>", finance.export),
    # ساکن
    path("me/", resident.me),
    path("me/charges/", resident.my_charges),
    path("pay/online/", resident.pay_online),
    path("pay/callback/<str:provider>/", resident.pay_callback),
    path("pay/sandbox/<str:authority>/", resident.sandbox_bank),
    # ارتباطات
    path("notices/", community.notices),
    path("notices/new/", community.notice_edit),
    path("notices/<int:pk>/edit/", community.notice_edit),
    path("notices/<int:pk>/file/", community.notice_attachment),
    path("tickets/", community.tickets),
    path("tickets/new/", community.ticket_new),
    path("tickets/<int:pk>/", community.ticket_detail),
    path("tickets/<int:pk>/img/<int:img>/", community.ticket_image),
    # نگهبانی
    path("guard/", guard.guard_home),
    path("guard/visit/", guard.visit_new),
    path("guard/out/<int:pk>/", guard.visit_out),
    path("guard/history/", guard.visit_history),
    # پلتفرم
    path("platform/", platform.platform_home),
    path("platform/buildings/", platform.platform_buildings),
    path("platform/orgs/", platform.platform_orgs),
    path("platform/users/", platform.platform_users),
    path("platform/audit/", platform.platform_audit),
    path("platform/health/", platform.platform_health),
    # PWA و سیستم
    path("manifest.webmanifest", pwa.manifest),
    path("sw.js", pwa.service_worker),
    path("offline/", pwa.offline),
    path(".well-known/assetlinks.json", pwa.assetlinks),
    path("healthz", pwa.healthz),
    re_path(r"^media/(?P<path>.*)$", pwa.media),
    path(settings.ADMIN_URL, admin.site.urls),
    # سازگاری با آدرس‌های نسخه‌ی قبل
    path("report/", R("/reports/")),
    path("users/", R("/members/")),
    path("request/new/", R("/tickets/new/")),
    path("notice/new/", R("/notices/new/")),
]

handler403 = "buildings.views.pwa.error_403"
handler404 = "buildings.views.pwa.error_404"
handler500 = "buildings.views.pwa.error_500"
