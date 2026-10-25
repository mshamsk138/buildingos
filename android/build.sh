#!/usr/bin/env bash
# ساخت APK و AAB با Bubblewrap (Trusted Web Activity). روی کامپیوتر خودتان (لینوکس/مک) اجرا کنید.
#   DOMAIN=app.example.ir PACKAGE_ID=ir.example.buildingos VERSION_NAME=1.0.0 VERSION_CODE=1 ./android/build.sh
# پیش‌نیاز: Node.js 18+ ، سایت روی https://$DOMAIN بالا باشد (manifest و آیکون‌ها در دسترس).
# بار اول Bubblewrap خودش JDK 17 و Android SDK را دانلود می‌کند (چند صد مگابایت) و سؤال‌هایی می‌پرسد.
set -euo pipefail
cd "$(dirname "$0")"
: "${DOMAIN:?DOMAIN را تنظیم کنید، مثلاً app.example.ir}"
: "${PACKAGE_ID:?PACKAGE_ID را تنظیم کنید، مثلاً ir.example.buildingos}"
VERSION_NAME="${VERSION_NAME:-1.0.0}"
VERSION_CODE="${VERSION_CODE:-1}"

command -v node >/dev/null || { echo "Node.js نصب نیست"; exit 1; }
echo "بررسی manifest روی https://$DOMAIN ..."
curl -fsS "https://$DOMAIN/manifest.webmanifest" >/dev/null || { echo "manifest در دسترس نیست؛ اول سایت را مستقر کنید"; exit 1; }

mkdir -p build
if [ ! -f build/android.keystore ]; then
  echo ">>> ساخت کلید امضا (فقط یک‌بار). رمزها را جای امن نگه دارید؛ بدون این کلید هرگز نمی‌توانید به‌روزرسانی منتشر کنید."
  keytool -genkeypair -v -keystore build/android.keystore -alias buildingos -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=$DOMAIN"
fi

sed -e "s/__DOMAIN__/$DOMAIN/g" -e "s/__PACKAGE_ID__/$PACKAGE_ID/g" -e "s/__VERSION_NAME__/$VERSION_NAME/g" \
    -e "s/__VERSION_CODE__/$VERSION_CODE/g" twa-manifest.template.json > build/twa-manifest.json

cd build
if [ ! -f build.gradle ]; then
  npx --yes @bubblewrap/cli init --manifest "https://$DOMAIN/manifest.webmanifest" --directory . || true
  # تنظیمات این پروژه را جایگزین پاسخ‌های init می‌کنیم
  sed -e "s/__DOMAIN__/$DOMAIN/g" -e "s/__PACKAGE_ID__/$PACKAGE_ID/g" -e "s/__VERSION_NAME__/$VERSION_NAME/g" \
      -e "s/__VERSION_CODE__/$VERSION_CODE/g" ../twa-manifest.template.json > twa-manifest.json
  npx --yes @bubblewrap/cli update --skipVersionUpgrade
fi
npx --yes @bubblewrap/cli build

echo
echo ">>> اثر انگشت SHA-256 کلید (در .env سرور: ANDROID_CERT_SHA256=...):"
keytool -list -v -keystore android.keystore -alias buildingos | grep -m1 "SHA256:" | sed 's/.*SHA256: //'
echo
ls -la app-release-signed.apk app-release-bundle.aab 2>/dev/null || true
echo "APK برای نصب مستقیم/کافه‌بازار/مایکت: build/app-release-signed.apk"
echo "AAB برای مارکت‌هایی که bundle می‌پذیرند: build/app-release-bundle.aab"
