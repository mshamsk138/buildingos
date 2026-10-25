"""بررسی بصری: اسکرین‌شات صفحه‌های اصلی در موبایل (۳۹۰px، روشن و تیره) و دسکتاپ (۱۳۶۶px) + کشف سرریز افقی و خطای JS.
اجرا: BASE_URL=http://127.0.0.1:8000 python e2e/visual_check.py visual-shots"""
import sys
from playwright.sync_api import sync_playwright
import os
OUT=sys.argv[1] if len(sys.argv)>1 else "visual-shots"; os.makedirs(OUT, exist_ok=True); B=os.environ.get("BASE_URL","http://127.0.0.1:8000"); only=sys.argv[2:]
def login(p,un,pw):
    p.goto(B+"/login/"); p.fill("#un",un); p.fill("#pw",pw); p.click("button[type=submit]"); p.wait_for_load_state("networkidle")
SETS=[("mobile",{"width":390,"height":844},True),("desktop",{"width":1366,"height":900},False)]
PLAN={"manager":("09121110000","Modir@1405",["/dashboard/","/units/","/units/{u}/","/charges/new/","/payments/","/reports/","/notices/","/tickets/","/members/","/more/"]),
      "resident":("09120000001","Sakin@1405",["/me/","/me/charges/","/notices/","/tickets/"]),
      "guard":("09121110002","Negahban@1405",["/guard/"]),
      "admin":("admin","admin12345",["/platform/","/platform/buildings/"])}
errs=[]
with sync_playwright() as pw:
    br=pw.chromium.launch()
    for sname,vp,mob in SETS:
        for scheme in (["light","dark"] if sname=="mobile" else ["light"]):
            ctx=br.new_context(viewport=vp,device_scale_factor=1.5 if mob else 1,is_mobile=mob,has_touch=mob,color_scheme=scheme,locale="fa-IR")
            p=ctx.new_page(); p.on("pageerror",lambda e: errs.append(str(e))); p.on("console",lambda m: errs.append(m.text) if m.type=="error" else None)
            p.goto(B+"/login/"); p.screenshot(path=f"{OUT}/{sname}-{scheme}-login.png")
            for role,(un,pwd,urls) in PLAN.items():
                if only and role not in only: continue
                if scheme=="dark" and role not in ("manager","resident"): continue
                ctx.clear_cookies(); login(p,un,pwd)
                for url in urls:
                    if "{u}" in url:
                        p.goto(B+"/units/"); href=p.locator(".unit-card").first.get_attribute("href"); url=href
                    p.goto(B+url); p.wait_for_load_state("networkidle")
                    w=p.evaluate("document.documentElement.scrollWidth")
                    if w>vp["width"]+1: errs.append(f"OVERFLOW {sname} {url} {w}")
                    name=url.strip("/").replace("/","_") or "home"
                    if scheme=="light" or url in ("/dashboard/","/me/"):
                        p.screenshot(path=f"{OUT}/{sname}-{scheme}-{role}-{name}.png", full_page=True)
            ctx.close()
    br.close()
print("errors:",errs)
