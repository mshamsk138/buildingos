#!/bin/sh
# اجرای migration پیش از شروع برنامه (idempotent). در صورت خطا container بالا نمی‌آید.
set -e
python manage.py migrate --noinput
python manage.py check --deploy --fail-level ERROR
exec "$@"
