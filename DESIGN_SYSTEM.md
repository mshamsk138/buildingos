# سیستم طراحی

منبع: `buildings/static/app/tokens.css` (توکن‌ها) و `app.css` (مؤلفه‌ها). هیچ رنگ خامی خارج از توکن‌ها استفاده نمی‌شود.

## لوگو
- منبع رسمی: `brand/logo-source.png` (PNG ۱۰۲۴، **وکتور اصلی در اختیار نبود**).
- `scripts/build_brand_assets.py` بدون بازطراحی: پس‌زمینه‌ی سفیدِ متصل به لبه‌ها را با color-to-alpha شفاف می‌کند، نسبت را حفظ می‌کند و هرگز نمی‌کشد.
- سفیدیِ داخل خانه‌ی لوگو به پس‌زمینه متصل است؛ پس روی زمینه‌ی تیره همان لوگو روی **صفحه‌ی سفید گرد** قرار می‌گیرد (`logo-on-dark-*`) تا شکل خانه دیده شود.

| فایل | کاربرد |
|---|---|
| `static/brand/logo.png`, `logo-512.png`, `logo-160.png` | شفاف، زمینه‌ی روشن |
| `logo-on-dark-*.png` | زمینه‌ی تیره |
| `icon-192/512.png` | PWA «any» |
| `icon-maskable-192/512.png` | PWA maskable (لوگو داخل دایره‌ی امن ۸۰٪) |
| `apple-touch-icon.png`, `favicon.ico`, `favicon-32.png` | مرورگر |
| `splash.png`, `splash-dark.png` | صفحه‌ی آغاز |
| `android/res/mipmap-*/` | آیکون لانچر و foreground تطبیقی |

## رنگ (کنتراست اندازه‌گیری‌شده با فرمول WCAG)

| توکن | روشن | تیره | کاربرد | کنتراست متن |
|---|---|---|---|---|
| `--primary` | `#087B56` | `#46C58A` | دکمه‌ی اصلی، فعال | ۵٫۲۸ / ۷٫۸۴ |
| `--brand-700` | `#075D45` | — | کارت موجودی | ۷٫۸۹ |
| `--brand-blue` | `#249FEA` | — | **فقط تزئین** (خطوط، نمودار) | ۲٫۹۱ ✗ برای متن |
| `--text` | `#183B32` | `#E4EFEA` | متن اصلی | ۱۲٫۲۸ / ۱۳٫۹۷ |
| `--text-2` | `#55665F` | `#A9BDB5` | متن ثانویه | ۶٫۰۸ / ۸٫۳۳ |
| `--ok` / `--ok-bg` | `#11734A` / `#E3F4EA` | | تسویه، پرداخت‌شده | ۵٫۱۵ |
| `--info` | `#1468A8` | `#8DC6F4` | بستانکار، پیوند | ۵٫۱۸ |
| `--warn` | `#8A5A00` | `#F2C66C` | ناقص، در انتظار | ۵٫۳۷ |
| `--danger` | `#B42318` | `#FF9E91` | بدهی، سررسیدگذشته | ۵٫۷۱ |

وضعیت‌های مالی هرگز فقط با رنگ نشان داده نمی‌شوند؛ نشان (`{% badge %}`) همیشه برچسب متنی دارد: بدهکار، تسویه، بستانکار، پرداخت ناقص، سررسیدگذشته، باطل‌شده.

حالت تیره **طراحی‌شده** است (سطوح سبزِ خیلی تیره، سبز روشن‌تر برای کنتراست)، نه وارونه‌سازی.

## تایپوگرافی
Vazirmatn (متغیر، OFL، داخل برنامه — بدون وابستگی به Google Fonts). اندازه‌ی پایه ۱۷px؛ کاربر می‌تواند ۱۹ یا ۲۱px انتخاب کند (`html[data-size]`). مبلغ‌ها با `tabular-nums`.

## فاصله، شعاع، ارتفاع
فاصله: ۴/۸/۱۲/۱۶/۲۰/۲۴/۳۲/۴۰/۴۸. شعاع: ۱۰/۱۴/۱۸/۲۴. ارتفاع کنترل: ۴۸px (کوچک ۴۰px) — حداقل هدف لمسی.

## پوسته
- **موبایل (<۱۰۲۴px)**: نوار بالا (لوگو، ساختمان، نقش، زنگ اعلان) + منوی پایین ۴–۵ مقصد بر اساس نقش + «بیشتر».
- **دسکتاپ**: نوار کناری **راست** جمع‌شونده، گروه‌بندی (اصلی/مالی/ساختمان/پلتفرم)، جستجوی سراسری واحد، انتخاب ساختمان.
- چیدمان با ویژگی‌های منطقی CSS (`inline-start/end`) — RTL بومی، نه وارونه‌سازی.

## مؤلفه‌ها (کلاس / قالب)
| مؤلفه | پیاده‌سازی |
|---|---|
| ApplicationShell, Sidebar, TopBar, MobileBottomNavigation, BuildingSwitcher | `templates/app/base.html` |
| DashboardMetricCard / FinancialSummaryCard | `.metric`, `.metric.hero` |
| BalanceCard | `.balance-card.{debt,settled,prepaid}` |
| TransactionList | `.list` |
| ResponsiveDataTable | `table.dt.stack` (در موبایل کارت می‌شود؛ `data-label`) |
| FinancialStatusBadge / ChargeStatusBadge | `{% badge status %}`, `{% balance_badge %}` |
| NotificationCenter | `/notifications/` + شمارنده‌ی زنگ |
| ActivityTimeline | `.timeline` |
| ChartCard | `.bars` (+ جدول اعداد برای صفحه‌خوان)، `.hbar` |
| EmptyState / Error / Permission | `.empty`, `app/error.html`, `app/no_access.html` |
| LoadingSkeleton / نوار پیشرفت | `.skeleton`, `.nav-progress` |
| SearchInput, FilterBar | `.search`, `.filters`, `.chips` |
| PersianCalendarPicker | `app/_jdate.html` (روز/ماه/سال شمسی؛ ساده و قابل‌استفاده برای سالمندان) |
| ConfirmationDialog | `data-confirm` روی فرم |
| BottomSheet | `dialog.sheet` (+ بسته شدن با «برگشت» اندروید) |
| Toast | `.toast` (`aria-live`؛ خطا تا بستن می‌ماند) |
| AmountInput | `input.money` (جداکننده‌ی زنده + «… تومان»؛ ارقام فارسی پذیرفته) |
| FileUploader | `input[type=file]` + اعتبارسنجی سرور |
| ReceiptViewer | `app/receipt.html` (قابل چاپ) |
| Pagination | `app/_pager.html` |
| PermissionGuard | `@require` سمت سرور + `perms` در قالب |

## حرکت
۱۲۰–۲۰۰ms با ease ملایم؛ با `prefers-reduced-motion` صفر می‌شود.
