import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from buildings.models import Building, Membership, Profile, Unit

User = get_user_model()


def make_user(username, password="Test@Pass1405", **kw):
    u = User.objects.create_user(username, password=password, **kw)
    Profile.objects.create(user=u, must_change=False, phone=username)
    return u


class Fixture(TestCase):
    """دو ساختمان کاملاً جدا با همه‌ی نقش‌ها — پایه‌ی تست‌های جداسازی."""

    @classmethod
    def setUpTestData(cls):
        cls.a = Building.objects.create(name="الف", fixed_charge=500000, charge_per_m2=20000, due_day=10)
        cls.b = Building.objects.create(name="ب", fixed_charge=100000, charge_per_m2=10000)
        cls.a1 = Unit.objects.create(building=cls.a, number="1", floor=1, area=Decimal("100"), owner_name="مالک یک")
        cls.a2 = Unit.objects.create(building=cls.a, number="2", floor=1, area=Decimal("50"), occupancy="tenant",
                                     owner_name="مالک دو", tenant_name="مستأجر دو", resident_count=3)
        cls.a3 = Unit.objects.create(building=cls.a, number="3", floor=2, area=Decimal("150"), occupancy="vacant",
                                     resident_count=0)
        cls.b1 = Unit.objects.create(building=cls.b, number="1", floor=1, area=Decimal("80"))
        cls.platform = User.objects.create_superuser("root", password="Root@Pass1405")
        cls.mgr_a = make_user("09120000100")
        cls.acc_a = make_user("09120000101")
        cls.guard_a = make_user("09120000102")
        cls.owner_a1 = make_user("09120000103")
        cls.tenant_a2 = make_user("09120000104")
        cls.mgr_b = make_user("09120000200")
        cls.owner_b1 = make_user("09120000201")
        M = Membership.objects.create
        M(user=cls.mgr_a, building=cls.a, role="manager")
        M(user=cls.acc_a, building=cls.a, role="accountant")
        M(user=cls.guard_a, building=cls.a, role="guard")
        M(user=cls.owner_a1, building=cls.a, role="owner", unit=cls.a1)
        M(user=cls.tenant_a2, building=cls.a, role="tenant", unit=cls.a2)
        M(user=cls.mgr_b, building=cls.b, role="manager")
        M(user=cls.owner_b1, building=cls.b, role="owner", unit=cls.b1)

    def client_for(self, user, building=None):
        c = Client()
        c.force_login(user)
        if building is not None:
            s = c.session
            s["building_id"] = building.pk
            s.save()
        return c

    def days_ago(self, n):
        return timezone.localdate() - datetime.timedelta(days=n)
