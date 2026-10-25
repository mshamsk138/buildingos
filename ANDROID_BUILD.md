# ساخت اپ اندروید (Trusted Web Activity)

> **APK در این محیط ساخته نشده است**: Android SDK، Bubblewrap و دسترسی به npm در محیط ساخت وجود نداشت. پیکربندی، آیکون‌ها و اسکریپت آماده‌اند و باید روی کامپیوتر خودتان اجرا شوند.

## چرا TWA
همان PWA داخل اپ واقعی اندروید: یک کد، به‌روزرسانی فوری بدون انتشار نسخه‌ی جدید اپ، بدون نوار آدرس پس از تأیید Digital Asset Links. روی گوشی‌های بدون کروم، `fallbackType: webview` اپ را در WebView اجرا می‌کند.

## پیش‌نیاز
1. سایت روی `https://DOMAIN` مستقر و در دسترس (DEPLOYMENT.md).
2. Node.js 18+ و `keytool` (همراه JDK). Bubblewrap بار اول JDK 17 و Android SDK را خودش دانلود می‌کند.

## ساخت
```bash
DOMAIN=app.example.ir PACKAGE_ID=ir.example.buildingos VERSION_NAME=1.0.0 VERSION_CODE=1 ./android/build.sh
```
اسکریپت: بررسی manifest → ساخت کلید امضا (بار اول) → `twa-manifest.json` از الگو → `bubblewrap init/update` → `bubblewrap build`.

خروجی‌ها در `android/build/`:
- `app-release-signed.apk` — نصب مستقیم، کافه‌بازار، مایکت
- `app-release-bundle.aab` — برای مارکت‌هایی که bundle می‌پذیرند

## Digital Asset Links (حذف نوار آدرس)
اسکریپت اثر انگشت SHA-256 کلید را چاپ می‌کند. در `.env` سرور:
```
ANDROID_PACKAGE=ir.example.buildingos
ANDROID_CERT_SHA256=AB:CD:…
```
سپس `docker compose up -d` و بررسی: `curl https://DOMAIN/.well-known/assetlinks.json`.
اگر اپ نوار آدرس نشان داد، اثر انگشت یا نام بسته هم‌خوان نیست. اگر مارکتی اپ را دوباره امضا کند، اثر انگشت آن کلید را هم به فهرست (با کاما) اضافه کنید.

## امضا و نسخه
- `android/build/android.keystore` + رمزها را در دو جای امن نگه دارید. **گم شدنش یعنی هرگز نمی‌توانید به‌روزرسانی منتشر کنید.** هرگز داخل مخزن قرار ندهید (در `.gitignore` است).
- هر انتشار: `VERSION_CODE` یکی بیشتر (عدد صحیح)، `VERSION_NAME` مثل `1.0.1`. چون محتوا از وب می‌آید، نسخه‌ی جدید اپ فقط برای تغییر آیکون/نام/تنظیمات TWA لازم است.

## آیکون و Splash
از `static/brand/` (manifest) خوانده می‌شود؛ نسخه‌ی دستی mipmapها در `android/res/` برای پروژه‌ی Android Studio. رنگ splash: `#F5F9F6`؛ نوار وضعیت `#087B56`.

## چک‌لیست انتشار در مارکت‌های ایرانی (کافه‌بازار / مایکت)
- [ ] حساب توسعه‌دهنده با احراز هویت
- [ ] نام بسته‌ی نهایی (بعداً قابل تغییر نیست)
- [ ] آیکون ۵۱۲×۵۱۲ (`static/brand/icon-512.png`)
- [ ] حداقل ۳ اسکرین‌شات گوشی (از صفحات خانه‌ی ساکن، تابلو اعلانات، پرداخت)
- [ ] توضیح کوتاه و کامل فارسی
- [ ] لینک صفحه‌ی حریم خصوصی (روی همان دامنه منتشر کنید)
- [ ] تست روی حداقل یک گوشی ضعیف/قدیمی (Android 7+) و یک گوشی بدون کروم
- [ ] درگاه پرداخت واقعی فعال و تست‌شده (پرداخت آزمایشی در production خاموش است)
- [ ] `assetlinks.json` درست (اپ بدون نوار آدرس باز شود)
