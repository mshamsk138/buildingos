import datetime
import io

from django.test import SimpleTestCase, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile

from buildings.payments.base import toman_to_rial
from buildings.utils import jalali as J
from buildings.utils.text import money, normalize_fa, normalize_mobile, parse_amount
from buildings.utils.uploads import UploadError, validate_upload


class JalaliTests(SimpleTestCase):
    def test_known_dates(self):
        self.assertEqual(J.to_jalali(datetime.date(2026, 3, 21)), (1405, 1, 1))
        self.assertEqual(J.to_jalali(datetime.date(2025, 3, 20)), (1403, 12, 30))  # ۱۴۰۳ کبیسه
        self.assertEqual(J.from_jalali(1405, 7, 30), datetime.date(2026, 10, 22))

    def test_round_trip_sixty_years(self):
        d = datetime.date(1990, 1, 1)
        for i in range(0, 365 * 60, 3):
            g = d + datetime.timedelta(days=i)
            self.assertEqual(J.from_jalali(*J.to_jalali(g)), g)

    def test_leap_and_month_length(self):
        self.assertTrue(J.is_leap(1403))
        self.assertFalse(J.is_leap(1404))
        self.assertEqual(J.month_length(1404, 12), 29)
        self.assertEqual(J.month_length(1403, 12), 30)
        with self.assertRaises(ValueError):
            J.from_jalali(1404, 12, 30)

    def test_period_helpers(self):
        self.assertTrue(J.valid_period("1405/07"))
        for bad in ("1405/13", "1405/00", "1405-07", "405/07", ""):
            self.assertFalse(J.valid_period(bad))
        self.assertEqual(J.shift_period("1405/01", -1), "1404/12")
        self.assertEqual(J.shift_period("1405/12", 1), "1406/01")
        s, e = J.period_range("1405/07")
        self.assertEqual((s, e), (datetime.date(2026, 9, 23), datetime.date(2026, 10, 22)))
        self.assertEqual(J.due_date_for("1404/12", 30), J.from_jalali(1404, 12, 29))
        self.assertEqual(J.parse_jalali("۱۴۰۵/۰۷/۳۰"), datetime.date(2026, 10, 22))
        self.assertIsNone(J.parse_jalali("1405/02/32"))

    @override_settings(TIME_ZONE="Asia/Tehran")
    def test_datetime_uses_local_time(self):
        utc = datetime.datetime(2026, 10, 21, 22, 0, tzinfo=datetime.timezone.utc)  # ۰۱:۳۰ تهران
        self.assertEqual(J.jdate(utc), "۱۴۰۵/۰۷/۳۰")


class TextTests(SimpleTestCase):
    def test_parse_amount(self):
        self.assertEqual(parse_amount("۱٬۲۰۰٬۰۰۰"), 1200000)
        self.assertEqual(parse_amount("1,200,000"), 1200000)
        self.assertIsNone(parse_amount("-5"))
        self.assertIsNone(parse_amount("abc"))
        self.assertIsNone(parse_amount("1" + "0" * 13))

    def test_mobile(self):
        for raw in ("09121234567", "+989121234567", "۰۹۱۲۱۲۳۴۵۶۷", "0098 912 123 4567", "9121234567"):
            self.assertEqual(normalize_mobile(raw), "09121234567")
        self.assertIsNone(normalize_mobile("0212345678"))

    def test_normalize_fa(self):
        self.assertEqual(normalize_fa("علي كريمي"), normalize_fa("علی کریمی"))
        self.assertEqual(normalize_fa("واحد ۱۲"), "واحد 12")

    def test_money_and_rial(self):
        self.assertEqual(money(1234567), "۱٬۲۳۴٬۵۶۷ تومان")
        self.assertEqual(money(-5000, unit=False), "−۵٬۰۰۰")
        self.assertEqual(toman_to_rial(1500), 15000)


class UploadTests(SimpleTestCase):
    def png(self):
        from PIL import Image
        b = io.BytesIO()
        Image.new("RGB", (4, 4), "white").save(b, "PNG")
        return b.getvalue()

    def test_valid_png_and_pdf(self):
        validate_upload(SimpleUploadedFile("a.png", self.png()))
        validate_upload(SimpleUploadedFile("a.pdf", b"%PDF-1.4 test"))

    def test_rejects_disguised_file(self):
        with self.assertRaises(UploadError):
            validate_upload(SimpleUploadedFile("evil.jpg", b"<?php system($_GET['x']); ?>"))
        with self.assertRaises(UploadError):
            validate_upload(SimpleUploadedFile("a.html", b"<html>"))

    @override_settings(MAX_UPLOAD_MB=1)
    def test_rejects_large(self):
        with self.assertRaises(UploadError):
            validate_upload(SimpleUploadedFile("a.pdf", b"%PDF-" + b"0" * (1024 * 1024 + 10)))
