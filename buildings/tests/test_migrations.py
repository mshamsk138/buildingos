"""انتقال داده‌ی نسخه‌ی قبل (0002) به مدل چندساختمانی (0004) بدون از دست رفتن داده."""
from decimal import Decimal

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone


class LegacyMigrationTests(TransactionTestCase):
    start = [("buildings", "0002_notice_board")]
    end = [("buildings", "0004_migrate_legacy_data")]

    def test_legacy_data_is_preserved_and_mapped(self):
        ex = MigrationExecutor(connection)
        ex.migrate(self.start)
        old = ex.loader.project_state(self.start).apps
        User = old.get_model("auth", "User")
        B, U = old.get_model("buildings", "Building"), old.get_model("buildings", "Unit")
        P, Ch = old.get_model("buildings", "Profile"), old.get_model("buildings", "Charge")
        Pay, T = old.get_model("buildings", "Payment"), old.get_model("buildings", "Ticket")
        b = B.objects.create(name="قدیمی", fixed_charge=1, charge_per_m2=1)
        u = U.objects.create(building=b, number="1", area=Decimal("90"), occupancy="tenant", owner_name="مالک",
                             tenant_name="مستأجر", tenant_phone="09121112222")
        res = User.objects.create(username="09121112222")
        P.objects.create(user=res, role="resident", unit=u, building=b)
        guard = User.objects.create(username="guard")
        P.objects.create(user=guard, role="guard", building=b)
        staff = User.objects.create(username="oldmanager", is_staff=True)
        Ch.objects.create(unit=u, period="1405/06", title="شارژ ماهانه", amount=1000)
        Ch.objects.create(unit=u, period="1405/06", title="آسانسور", amount=500)
        Pay.objects.create(unit=u, amount=700, date=timezone.localdate())
        T.objects.create(building=b, unit=u, title="x", status="doing")

        ex = MigrationExecutor(connection)
        ex.loader.build_graph()
        ex.migrate(self.end)
        new = ex.loader.project_state(self.end).apps
        M = new.get_model("buildings", "Membership")
        self.assertTrue(M.objects.filter(user_id=res.pk, role="tenant", unit_id=u.pk).exists())
        self.assertTrue(M.objects.filter(user_id=guard.pk, role="guard").exists())
        self.assertTrue(M.objects.filter(user_id=staff.pk, role="manager", building_id=b.pk).exists())
        self.assertEqual(new.get_model("buildings", "Occupancy").objects.filter(unit_id=u.pk).count(), 2)
        Charge = new.get_model("buildings", "Charge")
        self.assertEqual(Charge.objects.filter(batch__isnull=True).count(), 0)
        self.assertEqual(new.get_model("buildings", "ChargeBatch").objects.filter(legacy=True).count(), 2)
        self.assertEqual(sum(Charge.objects.values_list("amount", flat=True)), 1500)  # مبلغ‌ها دست‌نخورده
        self.assertEqual(new.get_model("buildings", "Ticket").objects.get().status, "in_progress")
        self.assertTrue(new.get_model("buildings", "Payment").objects.get().receipt_no.startswith("R"))
        # بازگشت‌پذیری
        ex = MigrationExecutor(connection)
        ex.loader.build_graph()
        ex.migrate(self.start)
        ex = MigrationExecutor(connection)
        ex.loader.build_graph()
        ex.migrate(ex.loader.graph.leaf_nodes())
