"""ساخت فایل‌های برند از روی لوگوی رسمی (brand/logo-source.png).

لوگو بازطراحی نمی‌شود؛ فقط:
  - پس‌زمینه‌ی سفیدِ متصل به لبه‌ها شفاف می‌شود (با روش color-to-alpha برای لبه‌های نرم)،
  - برای زمینه‌ی تیره و آیکون لانچر، همان لوگو روی صفحه‌ی سفید گرد قرار می‌گیرد،
    چون سفیدیِ داخل خانه‌ی لوگو به پس‌زمینه وصل است و بدون صفحه‌ی سفید روی زمینه‌ی تیره دیده نمی‌شود.
هیچ تصویری کشیده یا تغییر نسبت داده نمی‌شود.

اجرا:  python scripts/build_brand_assets.py
"""
from collections import deque
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "brand" / "logo-source.png"
OUT_STATIC = ROOT / "buildings" / "static" / "brand"
OUT_ANDROID = ROOT / "android" / "res"
BG = (245, 249, 246)          # --bg روشن
BG_DARK = (14, 26, 22)        # --bg تیره
WHITE_T = 236                 # آستانه‌ی «سفید» برای پیدا کردن پس‌زمینه


def transparent_logo():
    im = Image.open(SRC).convert("RGB")
    w, h = im.size
    px = im.load()
    bg = bytearray(w * h)
    q = deque([(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)])
    while q:
        x, y = q.popleft()
        i = y * w + x
        if bg[i] or min(px[x, y]) < WHITE_T:
            continue
        bg[i] = 1
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and not bg[ny * w + nx]:
                q.append((nx, ny))
    # نوار ۳ پیکسلی دور پس‌زمینه برای لبه‌های نرم (anti-alias)
    band = bytearray(bg)
    for _ in range(3):
        nb = bytearray(band)
        for y in range(1, h - 1):
            row = y * w
            for x in range(1, w - 1):
                if not band[row + x] and (band[row + x - 1] or band[row + x + 1] or band[row - w + x] or band[row + w + x]):
                    nb[row + x] = 2
        band = nb
    out = Image.new("RGBA", (w, h))
    op = out.load()
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            k = band[y * w + x]
            if k == 0:
                op[x, y] = (r, g, b, 255)
                continue
            # color-to-alpha نسبت به سفید
            a = max(255 - r, 255 - g, 255 - b) / 255
            if k == 1 and a < 0.06:
                op[x, y] = (255, 255, 255, 0)
                continue
            a = max(a, 0.001)
            c = [min(255, max(0, round((v - 255 * (1 - a)) / a))) for v in (r, g, b)]
            op[x, y] = (*c, round(a * 255))
    bbox = out.getbbox()
    out = out.crop(bbox)
    side = max(out.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(out, ((side - out.width) // 2, (side - out.height) // 2))
    return sq


def on_plate(logo, size, plate_ratio=0.94, logo_ratio=0.78, bg=None, plate=(255, 255, 255, 255), round_square=False):
    """لوگو روی صفحه‌ی سفید (دایره یا مربع گرد) — نسبت لوگو حفظ می‌شود."""
    canvas = Image.new("RGBA", (size, size), bg or (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    p = round(size * plate_ratio)
    o = (size - p) // 2
    if round_square:
        d.rounded_rectangle((o, o, o + p - 1, o + p - 1), radius=round(p * 0.22), fill=plate)
    else:
        d.ellipse((o, o, o + p - 1, o + p - 1), fill=plate)
    ls = round(size * logo_ratio)
    l = logo.resize((ls, ls), Image.LANCZOS)
    canvas.alpha_composite(l, ((size - ls) // 2, (size - ls) // 2))
    return canvas


def main():
    OUT_STATIC.mkdir(parents=True, exist_ok=True)
    logo = transparent_logo()
    logo.resize((1024, 1024), Image.LANCZOS).save(OUT_STATIC / "logo.png", optimize=True)
    logo.resize((512, 512), Image.LANCZOS).save(OUT_STATIC / "logo-512.png", optimize=True)
    logo.resize((160, 160), Image.LANCZOS).save(OUT_STATIC / "logo-160.png", optimize=True)
    # نسخه‌ی زمینه‌ی تیره: روی صفحه‌ی سفید گرد
    on_plate(logo, 512, plate_ratio=1.0, logo_ratio=0.80).save(OUT_STATIC / "logo-on-dark-512.png", optimize=True)
    on_plate(logo, 160, plate_ratio=1.0, logo_ratio=0.80).save(OUT_STATIC / "logo-on-dark-160.png", optimize=True)

    # آیکون‌های PWA
    for n in (192, 512):
        # any: صفحه‌ی سفید گرد روی زمینه‌ی شفاف
        on_plate(logo, n, plate_ratio=0.96, logo_ratio=0.80, round_square=True).save(OUT_STATIC / f"icon-{n}.png", optimize=True)
        # maskable: تمام‌قاب سفید، لوگو داخل دایره‌ی امن ۸۰٪
        on_plate(logo, n, plate_ratio=1.0, logo_ratio=0.62, bg=(255, 255, 255, 255), round_square=True).save(
            OUT_STATIC / f"icon-maskable-{n}.png", optimize=True)
    apple = on_plate(logo, 180, plate_ratio=1.0, logo_ratio=0.76, bg=(255, 255, 255, 255), round_square=True)
    apple.convert("RGB").save(OUT_STATIC / "apple-touch-icon.png", optimize=True)
    fav = on_plate(logo, 256, plate_ratio=1.0, logo_ratio=0.92)
    fav.save(OUT_STATIC / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    fav.resize((32, 32), Image.LANCZOS).save(OUT_STATIC / "favicon-32.png")

    # صفحه‌ی آغاز (splash) — روشن و تیره
    for name, bg, dark in (("splash", BG, False), ("splash-dark", BG_DARK, True)):
        w, h = 1242, 2688
        s = Image.new("RGBA", (w, h), (*bg, 255))
        mark = on_plate(logo, 520, plate_ratio=1.0, logo_ratio=0.80) if dark else logo.resize((520, 520), Image.LANCZOS)
        s.alpha_composite(mark, ((w - 520) // 2, (h - 520) // 2 - 120))
        s.convert("RGB").save(OUT_STATIC / f"{name}.png", optimize=True)

    # آیکون‌های لانچر اندروید (Bubblewrap این‌ها را از manifest هم می‌سازد؛ این‌ها برای پروژه‌ی دستی است)
    dens = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    for d, n in dens.items():
        folder = OUT_ANDROID / f"mipmap-{d}"
        folder.mkdir(parents=True, exist_ok=True)
        on_plate(logo, n, plate_ratio=0.92, logo_ratio=0.76, round_square=True).save(folder / "ic_launcher.png", optimize=True)
        on_plate(logo, n, plate_ratio=0.92, logo_ratio=0.76).save(folder / "ic_launcher_round.png", optimize=True)
        fg = Image.new("RGBA", (round(n * 2.25), round(n * 2.25)), (0, 0, 0, 0))  # 108dp foreground
        ls = round(fg.width * 0.5)
        fg.alpha_composite(logo.resize((ls, ls), Image.LANCZOS), ((fg.width - ls) // 2, (fg.height - ls) // 2))
        fg.save(folder / "ic_launcher_foreground.png", optimize=True)
    print("brand assets ->", OUT_STATIC, "and", OUT_ANDROID)


if __name__ == "__main__":
    main()
