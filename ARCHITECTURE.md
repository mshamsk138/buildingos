# معماری

## تصمیم اصلی: مونولیت ماژولار جنگو
پروژه‌ی موجود جنگو بود و منطق کسب‌وکار درستی داشت؛ بازنویسی یا میکروسرویس سودی نداشت. مرزهای دامنه **داخل همان اپ `buildings`** با پکیج‌بندی جدا شده‌اند تا migrationها و داده‌های قبلی دست‌نخورده بمانند (تغییر نام اپ یعنی جابه‌جایی جدول‌ها).

| لایه | محل | مسئولیت |
|---|---|---|
| مدل | `buildings/models/{core,finance,community,system}.py` | داده و قیود |
| سرویس | `buildings/services/*.py` | منطق کسب‌وکار؛ همه‌ی محاسبات مالی فقط اینجا |
| آداپتور | `buildings/payments/*.py` | درگاه پرداخت (قابل جایگزینی) |
| مجوز | `buildings/permissions.py` + `middleware.py` | نقش‌ها، جداسازی ساختمان |
| نما | `buildings/views/*.py` | HTTP، اعتبارسنجی ورودی، پیام کاربر |
| قالب | `templates/app/` + `static/app/` | رابط کاربری رندر سمت سرور |

### چرا DRF، Celery، Redis، فریم‌ورک فرانت اضافه نشد
- **DRF**: هیچ کلاینت API‌ای وجود ندارد؛ PWA و TWA همان HTML را رندر می‌کنند. (در محیط ساخت هم نصب پکیج ممکن نبود.) اگر اپ نیتیو یا یکپارچه‌سازی بیرونی لازم شد، سرویس‌ها مستقل از view نوشته شده‌اند و افزودن API ساده است.
- **Celery**: کارهای پس‌زمینه (یادآور، پاک‌سازی) روزانه‌اند و با cron/systemd timer/سرویس `cron` در compose اجرا می‌شوند. اعلان‌ها هم‌زمان ساخته می‌شوند (حجم کم).
- **Redis**: اختیاری؛ با `REDIS_URL` کش مشترک فعال می‌شود (برای محدودیت نرخ ورود در چند پردازه‌ی gunicorn توصیه می‌شود).
- **React/TypeScript**: رندر سمت سرور + JS کوچک بدون کتابخانه (`static/app/app.js`، ~۱۰KB) برای این حجم تعامل کافی، سریع روی گوشی‌های ضعیف، و قابل‌نگهداری است. همه‌ی فرم‌ها بدون JS هم کار می‌کنند.

## چندساختمانی (Multi-tenancy)

```
Platform (superuser)
  └─ Organization (اختیاری)  ── OrganizationMember → مدیر همه‌ی ساختمان‌های فعال سازمان
       └─ Building (is_active, plan, subscription_until)
            ├─ Unit ── Occupancy (تاریخچه‌ی مالک/مستأجر)
            └─ Membership (user, role, unit?, is_active, start/end)
```

- **مرز جداسازی**: هر شیء دامنه یا مستقیم `building` دارد یا از طریق `unit.building`.
- **ساختمان جاری**: `BuildingContext` middleware فقط از میان `allowed_buildings(user)` انتخاب می‌کند. `?b=` یا session فقط *ترجیح نمایش* است؛ شناسه‌ی غیرمجاز نادیده گرفته می‌شود.
- **دسترسی به شیء**: `views/common.get_scoped(Model, request, pk)` همیشه با فیلتر ساختمان جاری؛ نبودن = ۴۰۴ (نه ۴۰۳، تا وجود شیء لو نرود).
- **مجوز**: `@require("perm")` روی هر view؛ نقشه‌ی نقش→مجوز در `permissions.ROLE_PERMS`.

## جریان مالی

```
ChargeBatch(draft) ──preview──> ChargeBatch(issued) ──> Charge × n ──(void)──> is_void
Payment(manual, idem_key) ─┐
PaymentIntent ─verify()───>┴─> Payment(online) ──> receipt_no
ledger.unit_balance = opening + Σcharges − Σpayments + Σrefunds   (همه با is_void=False)
ledger.unit_statement → وضعیت هر شارژ با FIFO (ذخیره نمی‌شود، همیشه بازتولیدپذیر)
```

### واحد پول
تنها واحد ذخیره‌سازی: **تومان، عدد صحیح** (همان قرارداد نسخه‌ی قبل). تبدیل به ریال فقط در `payments/base.toman_to_rial` و فقط در مرز درگاه. نمایش همیشه با `utils.text.money` («۱٬۲۰۰٬۰۰۰ تومان»).

### تاریخ
در دیتابیس همیشه `DateField` / `DateTimeField` میلادی با منطقه‌ی زمانی. تبدیل شمسی فقط در `utils/jalali.py` (رفت‌وبرگشت روی ۶۰ سال تست شده). «دوره» (`1405/07`) فقط برچسب صدور است.

## پرداخت آنلاین
```
start_online → PaymentIntent(created→redirected, authority) → درگاه
درگاه → /pay/callback/<provider>/?Authority=…  (پارامترهای مرورگر فقط برای پیدا کردن intent)
complete_online: select_for_update(intent) → اگر paid: همان نتیجه (idempotent)
                 → gateway.verify(intent) سمت سرور → Payment + intent.paid (اتمیک)
```

## اعلان و رویداد
`notify.notify(users, kind, …, dedupe=…)` — کلید یکتای `dedupe_key` جلوی اعلان تکراری از اجرای چندباره‌ی job را می‌گیرد. سقف روزانه‌ی یادآوری برای هر کاربر. آداپتور پیامک: `SmsBackend` (پیاده‌سازی سرویس واقعی باقی مانده — HANDOVER).

## PWA و اندروید
- `manifest.webmanifest` و `sw.js` از view (نام برند از تنظیمات).
- Service worker فقط فایل‌های ظاهری و صفحه‌ی آفلاین را کش می‌کند؛ صفحه‌ها و داده‌ی مالی/شخصی هرگز.
- اندروید: Trusted Web Activity با Bubblewrap؛ `/.well-known/assetlinks.json` از env.
