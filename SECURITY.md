# امنیت و حریم خصوصی

## کنترل‌های پیاده‌شده (با تست)

| موضوع | پیاده‌سازی | تست |
|---|---|---|
| جداسازی ساختمان‌ها | `BuildingContext` + `allowed_buildings` + `get_scoped` (۴۰۴ برای شیء دیگران) | `TenantIsolationTests` (۸ آدرس GET و ۴ POST با شناسه‌ی ساختمان دیگر)؛ تست جهش: با حذف فیلتر ساختمان، تست شکست می‌خورد |
| IDOR / فیلد مخفی | واحد/شیء همیشه با فیلتر ساختمان جاری؛ مقدار hidden قابل اعتماد نیست | `test_hidden_field_unit_from_other_building_rejected`, `test_cannot_pay_for_other_unit` |
| سوئیچ ساختمان غیرمجاز | `?b=` و `/switch/` فقط از میان ساختمان‌های مجاز | `test_building_switch_to_unauthorized_is_ignored` |
| نقش‌ها | `@require(perm)` روی همه‌ی viewها، نقشه‌ی مرکزی | `RolePermissionTests` (ساکن، نگهبان، حسابدار، مستأجر/مالک) |
| یادداشت داخلی | فیلتر `internal=False` برای ساکن | `test_internal_ticket_notes_hidden_from_resident` |
| تصاحب حساب از ساختمان دیگر | مدیر فقط رمز کاربری را بازنشانی می‌کند که عضو جای دیگری نیست | `test_manager_cannot_reset_password_of_user_in_other_building` |
| پنل ادمین | فقط superuser؛ مالی فقط‌خواندنی و غیرقابل‌حذف | `test_django_admin_platform_only`, `test_finance_records_not_deletable_in_admin` |
| پرداخت | verify سمت سرور، callback idempotent با قفل ردیف، اعتبارسنجی مبلغ، sandbox در production خاموش | `SandboxFlowTests` (callback جعلی، تکرار ۳ باره) و `ZarinpalAdapterTests` |
| ارسال دوباره‌ی فرم | `idem_key` یکتا + غیرفعال شدن دکمه | `test_idempotent_manual_payment` |
| آپلود | پسوند مجاز + امضای واقعی محتوا + `Pillow.verify` + سقف حجم + نام تصادفی + سرو از مسیر مجاز | `UploadTests` |
| ورود | قفل بعد از ۵ تلاش (هر کاربر)، محدودیت ۲۰ تلاش/۱۵ دقیقه از هر IP، جلوگیری از open redirect | `AuthTests` |
| رمز | اعتبارسنج‌های جنگو (طول ۸، رایج، فقط عدد، شباهت)، هش PBKDF2 | |
| بازیابی رمز | کد ۶ رقمی هش‌شده، ۱۰ دقیقه، ۵ تلاش، پاسخ یکسان برای شماره‌ی موجود/ناموجود | `test_password_reset_with_code` |
| نشست | کوکی HttpOnly + SameSite=Lax + Secure (production)، خروج از دستگاه‌های دیگر | |
| CSRF / XSS / SQLi | میان‌افزار CSRF جنگو، autoescape قالب، `escapejs` در JSON داخل attribute، ORM | |
| هدرها | HSTS، nosniff، X-Frame DENY، Referrer-Policy، COOP، SSL redirect | `check --deploy` بدون خطا |
| ممیزی | `AuditLog` برای ورود، قفل، صدور/ابطال شارژ، پرداخت/ابطال، هزینه، اعضا، خروجی گزارش، پلتفرم | `test_audit_log_written_for_sensitive_actions` |
| لاگ | هرگز رمز، OTP، توکن، merchant_id یا پاسخ کامل درگاه (`audit._clean`) | |
| کش PWA | صفحه‌ها و داده‌ی شخصی کش نمی‌شوند | `test_service_worker_does_not_cache_pages` |

## حداقل‌سازی داده
- نگهبانی فقط «نام/فرستنده» و واحد را ثبت می‌کند؛ کد ملی یا پلاک گرفته نمی‌شود.
- مستأجر به صفحه‌ی مدیریتی واحد (تلفن مالک) دسترسی ندارد.
- سیاست نگهداری: تردد ۱۸۰ روز، اعلان ۱۸۰ روز، ممیزی ۳ سال (قابل تنظیم با env، `purge_data`). داده‌ی مالی پاک نمی‌شود.
- شفافیت مالی برای ساکنین با تنظیم ساختمان (`full` / `summary` / `none`).

## مدیریت اسرار
- همه از env (`.env.example`). `.env` در `.gitignore` و `.dockerignore`.
- **چرخش SECRET_KEY**: مقدار جدید → راه‌اندازی دوباره؛ همه‌ی نشست‌ها باطل می‌شوند (کاربران دوباره وارد می‌شوند).
- **چرخش رمز دیتابیس**: `ALTER USER … PASSWORD …` در Postgres → به‌روزرسانی `.env` → `docker compose up -d`.
- **چرخش merchant_id درگاه**: از پنل درگاه → `.env` → راه‌اندازی دوباره.
- کلید امضای اندروید (`android.keystore`) خارج از مخزن و با پشتیبان امن (گم شدنش یعنی عدم امکان به‌روزرسانی اپ).

## محدودیت‌های شناخته‌شده
- محدودیت نرخ ورود با LocMemCache هر پردازه جداست؛ با چند worker، `REDIS_URL` تنظیم کنید.
- ۲FA پیاده نشده (برای مدیر پلتفرم توصیه می‌شود — HANDOVER).
- آداپتور زرین‌پال با پاسخ شبیه‌سازی‌شده تست شده؛ با درگاه واقعی تست نشده.
- قفل حساب بعد از ۵ تلاش می‌تواند توسط کسی که شماره‌ی ساکن را می‌داند عمداً فعال شود (مدیر یا «فراموشی رمز» باز می‌کند) — trade-off آگاهانه.
- الزامات قانونی حریم خصوصی محل استقرار باید توسط بهره‌بردار بررسی شود.

## گزارش آسیب‌پذیری
آسیب‌پذیری را به‌صورت خصوصی به مدیر پلتفرم اطلاع دهید؛ در issue عمومی منتشر نکنید.
