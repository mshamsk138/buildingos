"""سفر کامل کاربر در مرورگر واقعی (Playwright) روی داده‌ی نمایشی.
اجرا: ./run.sh (در ترمینال دیگر) سپس  pip install playwright && playwright install chromium
      BASE_URL=http://127.0.0.1:8000 python e2e/journey.py e2e-shots
پیش‌نیاز: seed_demo و PAYMENT_PROVIDER=sandbox (پیش‌فرض در DEBUG)."""
import sys, re
from playwright.sync_api import sync_playwright, expect
import os
B=os.environ.get("BASE_URL","http://127.0.0.1:8000"); OUT=sys.argv[1] if len(sys.argv)>1 else "e2e-shots"; os.makedirs(OUT, exist_ok=True); log=[]
def step(s): log.append(s); print("✓", s)
with sync_playwright() as pw:
    br=pw.chromium.launch()
    # --- مدیر روی دسکتاپ: صدور شارژ خاص با پیش‌نمایش
    p=br.new_page(viewport={"width":1366,"height":900}); errs=[]; p.on("pageerror",lambda e: errs.append(str(e)))
    p.goto(B+"/login/"); p.fill("#un","09121110000"); p.fill("#pw","Modir@1405"); p.click("button[type=submit]")
    expect(p).to_have_url(re.compile("/dashboard/")); step("manager login → dashboard")
    p.goto(B+"/charges/new/"); p.check("input[name=category][value=special]"); import time; T="رنگ‌آمیزی راه‌پله "+str(int(time.time())%10000); p.fill("#c-title",T)
    p.select_option("#c-method","equal"); p.fill("#c-total","۱۰۰۰۰۰۰۰"); p.click("button[type=submit]:has-text('پیش‌نمایش')")
    expect(p.locator("h1")).to_contain_text(T); expect(p.locator(".alert.info")).to_contain_text("پیش‌نمایش")
    p.screenshot(path=f"{OUT}/01-charge-preview.png", full_page=True); step("charge preview shown (draft, nothing issued)")
    p.click("button:has-text('تأیید و صدور')"); expect(p.locator(".toast.success")).to_contain_text("صادر شد"); step("charge issued")
    # ثبت پرداخت از برگه با مبلغ فارسی
    p.goto(B+"/payments/"); p.click("button:has-text('ثبت پرداخت')"); p.select_option("#ps-unit", index=2)
    p.fill("#ps-amount","۲۵۰۰۰۰"); expect(p.locator("[data-words-for=ps-amount]")).to_contain_text("تومان")
    p.click("#pay-sheet button[type=submit]"); expect(p.locator(".toast.success")).to_contain_text("ثبت شد"); step("manual payment via sheet (Persian digits)")
    p.go_back(); p.go_back()
    # --- ساکن روی موبایل: پرداخت آنلاین آزمایشی
    ctx=br.new_context(viewport={"width":390,"height":844},is_mobile=True,has_touch=True,device_scale_factor=2)
    m=ctx.new_page(); m.on("pageerror",lambda e: errs.append(str(e)))
    m.goto(B+"/login/"); m.fill("#un","۰۹۱۲۰۰۰۰۰۰۱"); m.fill("#pw","Sakin@1405"); m.click("button[type=submit]")
    expect(m).to_have_url(re.compile("/me/")); step("resident login with Persian digits → home")
    m.screenshot(path=f"{OUT}/02-resident-home.png")
    m.click("button:has-text('پرداخت آنلاین')"); expect(m.locator("#pay-online")).to_be_visible(); m.screenshot(path=f"{OUT}/03-pay-sheet.png")
    m.click("#pay-online button[type=submit]"); expect(m.locator(".alert.warn")).to_contain_text("آزمایشی"); m.screenshot(path=f"{OUT}/04-sandbox-bank.png")
    m.click("button:has-text('تأیید پرداخت')"); expect(m.locator(".badge")).to_contain_text("پرداخت موفق"); m.screenshot(path=f"{OUT}/05-pay-success.png")
    step("sandbox payment verified server-side")
    m.reload(); expect(m.locator(".badge")).to_contain_text("پرداخت موفق"); step("callback refresh idempotent")
    m.goto(B+"/me/"); expect(m.locator(".balance-card")).to_contain_text("تسویه"); m.screenshot(path=f"{OUT}/06-resident-settled.png"); step("resident balance settled")
    # درخواست تعمیر
    m.goto(B+"/tickets/new/"); m.fill("#tt","شیر آب آشپزخانه چکه می‌کند"); m.click("button:has-text('ارسال درخواست')")
    expect(m.locator("h1")).to_contain_text("شیر آب"); step("resident ticket created")
    tid=m.url.rstrip("/").split("/")[-1]
    # مدیر رسیدگی
    p.goto(B+f"/tickets/{tid}/"); p.fill("#st-t","لوله‌کش فردا ساعت ۱۰"); p.click("button[name=s][value=resolved]")
    expect(p.locator(".actions")).to_contain_text("رفع شد"); step("manager resolved ticket")
    m.goto(B+f"/tickets/{tid}/"); expect(m.locator("text=لوله‌کش فردا")).to_be_visible(); m.click("button:has-text('بله، بسته شود')")
    expect(m.locator(".actions")).to_contain_text("بسته شد"); m.screenshot(path=f"{OUT}/07-ticket-closed.png", full_page=True); step("resident confirmed & closed")
    # دکمه‌ی برگشت اندروید برگه را می‌بندد
    # --- نگهبان
    g=ctx.new_page(); ctx.clear_cookies()
    g.goto(B+"/login/"); g.fill("#un","09121110002"); g.fill("#pw","Negahban@1405"); g.click("button[type=submit]")
    g.check("input[name=kind][value=package]"); g.select_option("#g-unit", index=1); g.fill("#g-name","پست پیشتاز"); g.click("button:has-text('ثبت')")
    expect(g.locator(".toast.success")).to_contain_text("ثبت شد"); g.click("button:has-text('تحویل شد') >> nth=0")
    expect(g.locator(".toast.success")).to_contain_text("تحویل"); step("guard package register + deliver")
    # دسترسی کراس‌تننت از مرورگر
    ctx.clear_cookies(); g.goto(B+"/login/"); g.fill("#un","09123330000"); g.fill("#pw","Modir2@1405"); g.click("button[type=submit]")
    r=g.goto(B+"/units/1/"); assert r.status==404, r.status; step("manager of other building gets 404 on unit id of building A")
    br.close()
print("page errors:", errs); print(len(log),"steps passed")
