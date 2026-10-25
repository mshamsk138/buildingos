#!/usr/bin/env bash
# اجرای محلی روی لینوکس (Kali / Ubuntu / Debian) — فقط برای توسعه و نمایش، نه production.
#   ./run.sh        فقط روی همین کامپیوتر (http://127.0.0.1:8000)
#   ./run.sh lan    روی وای‌فای (برای امتحان با گوشی؛ نصب کامل PWA روی http ممکن نیست)
#   ./run.sh test   اجرای تست‌های خودکار
set -e
cd "$(dirname "$0")"
export DJANGO_DEBUG=1

if [ ! -d venv ]; then
  echo "First time setup, please wait..."
  python3 -m venv venv
fi
source venv/bin/activate
pip install -q -r requirements.txt

if [ "$1" = "test" ]; then
  exec python manage.py test buildings
fi

python manage.py migrate
DJANGO_SUPERUSER_USERNAME=admin DJANGO_SUPERUSER_PASSWORD=admin12345 \
  python manage.py createsuperuser --noinput --email admin@example.com 2>/dev/null || true
python manage.py seed_demo || true

echo
echo "Platform admin: admin / admin12345  (فقط محیط توسعه)"
echo "Manager: 09121110000 / Modir@1405   Resident: 09120000001 / Sakin@1405   Guard: 09121110002 / Negahban@1405"

if [ "$1" = "lan" ]; then
  IP=$(hostname -I 2>/dev/null | awk '{print $1}')
  export DJANGO_ALLOWED_HOSTS="${IP},127.0.0.1,localhost"
  export SITE_URL="http://${IP}:8000"
  echo "On phones (same Wi-Fi): http://${IP}:8000"
  echo "WARNING: demo passwords are public — do not use real data in this mode."
  python manage.py runserver 0.0.0.0:8000
else
  export SITE_URL="http://127.0.0.1:8000"
  echo "Open: http://127.0.0.1:8000     Ctrl+C to stop."
  python manage.py runserver 127.0.0.1:8000
fi
