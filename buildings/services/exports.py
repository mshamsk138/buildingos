"""خروجی گزارش: CSV (با BOM برای اکسل)، XLSX (راست‌به‌چپ)، PDF فارسی.

PDF با Pillow + libraqm رسم می‌شود تا شکل‌دهی حروف فارسی و راست‌به‌چپ درست باشد (reportlab بدون کتابخانه‌ی
reshaper حروف را جدا می‌کند). متن PDF به‌صورت تصویر است (قابل انتخاب نیست). اگر Pillow بدون raqm نصب شده باشد،
PDF ساخته نمی‌شود و نسخه‌ی قابل چاپ HTML پیشنهاد می‌شود.
"""
import csv
import io
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from ..utils.jalali import jlong
from ..utils.text import fa_digits

FONT = Path(__file__).resolve().parent.parent / "static" / "buildings" / "fonts" / "Vazirmatn.woff2"
LOGO = Path(__file__).resolve().parent.parent / "static" / "brand" / "logo-160.png"


def csv_bytes(columns, rows):
    buf = io.StringIO()
    buf.write("﻿")
    w = csv.writer(buf)
    w.writerow(columns)
    for r in rows:
        w.writerow([("" if v is None else v) for v in r])
    return buf.getvalue().encode("utf-8")


def xlsx_bytes(title, columns, rows, money_cols=()):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = title[:30]
    ws.sheet_view.rightToLeft = True
    ws.append(columns)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="087B56")
        c.alignment = Alignment(horizontal="center")
    for r in rows:
        ws.append(list(r))
    for i, col in enumerate(columns, start=1):
        letter = ws.cell(row=1, column=i).column_letter
        ws.column_dimensions[letter].width = max(12, min(40, len(str(col)) + 6))
        if i - 1 in money_cols:
            for cell in ws[letter][1:]:
                cell.number_format = "#,##0"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def pdf_supported():
    try:
        from PIL import features
        return features.check("raqm") and FONT.exists()
    except Exception:
        return False


def pdf_bytes(title, subtitle, columns, rows, summary=(), widths=None):
    """جدول ساده‌ی راست‌به‌چپ روی برگه‌ی A4 (۱۵۰ dpi)."""
    from PIL import Image, ImageDraw, ImageFont
    W, H, M = 1240, 1754, 70
    def font(size, bold=False):
        f = ImageFont.truetype(str(FONT), size, layout_engine=ImageFont.Layout.RAQM)
        try:
            f.set_variation_by_axes([700 if bold else 400])
        except Exception:
            pass
        return f
    f_title, f_sub, f_head, f_cell, f_small = font(34, True), font(22), font(20, True), font(20), font(16)
    green, text, muted, line, pale = (8, 123, 86), (24, 59, 50), (90, 110, 103), (226, 234, 230), (234, 247, 239)
    widths = widths or [1] * len(columns)
    total_w = W - 2 * M
    col_w = [total_w * w / sum(widths) for w in widths]

    def rtl(d, x_right, y, s, f, fill):
        s = fa_digits(s)
        d.text((x_right, y), s, font=f, fill=fill, anchor="ra", direction="rtl", language="fa")

    pages, row_h = [], 44
    def new_page(first):
        img = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(img)
        y = M
        if first:
            if LOGO.exists():
                lg = Image.open(LOGO).convert("RGBA").resize((90, 90))
                img.paste(lg, (M, y - 6), lg)
            rtl(d, W - M, y, title, f_title, text)
            rtl(d, W - M, y + 52, subtitle, f_sub, muted)
            y += 110
            for label, val in summary:
                rtl(d, W - M, y, f"{label}: {val}", f_sub, text)
                y += 36
            y += 10
        # سرستون
        d.rectangle((M, y, W - M, y + row_h), fill=green)
        x = W - M
        for c, cw in zip(columns, col_w):
            rtl(d, x - 10, y + 8, str(c), f_head, (255, 255, 255))
            x -= cw
        return img, d, y + row_h

    img, d, y = new_page(True)
    for i, r in enumerate(rows):
        if y + row_h > H - M - 40:
            pages.append((img, d))
            img, d, y = new_page(False)
        if i % 2:
            d.rectangle((M, y, W - M, y + row_h), fill=pale)
        x = W - M
        for v, cw in zip(r, col_w):
            s = "" if v is None else str(v)
            while s and d.textlength(fa_digits(s), font=f_cell, direction="rtl", language="fa") > cw - 16:
                s = s[:-2] + "…"
            rtl(d, x - 10, y + 9, s, f_cell, text)
            x -= cw
        d.line((M, y + row_h, W - M, y + row_h), fill=line)
        y += row_h
    pages.append((img, d))
    stamp = f"{settings.BRAND_NAME_FA} · تهیه‌شده در {jlong(timezone.now())}"
    for n, (pg, dd) in enumerate(pages, 1):
        rtl(dd, W - M, H - M, f"{stamp} · صفحه {n} از {len(pages)}", f_small, muted)
    out = io.BytesIO()
    first, rest = pages[0][0], [p[0] for p in pages[1:]]
    first.save(out, "PDF", resolution=150, save_all=True, append_images=rest)
    return out.getvalue()
