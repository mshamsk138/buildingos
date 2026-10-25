#!/usr/bin/env bash
# بازیابی از پشتیبان. ⚠️ داده‌ی فعلی دیتابیس جایگزین می‌شود.
#   ./scripts/restore.sh backups/db-20261024-033000.dump [backups/media-20261024-033000.tar.gz]
set -euo pipefail
DB_DUMP="$1"; MEDIA_TAR="${2:-}"
[ -s "$DB_DUMP" ] || { echo "فایل دیتابیس پیدا نشد"; exit 1; }
read -r -p "دیتابیس فعلی پاک و از $DB_DUMP بازیابی شود؟ بنویسید YES: " ok
[ "$ok" = "YES" ] || exit 1

set -a; [ -f .env ] && . ./.env; set +a
docker compose stop web cron
docker compose exec -T db pg_restore -U "${POSTGRES_USER:-buildingos}" -d "${POSTGRES_DB:-buildingos}" --clean --if-exists --no-owner < "$DB_DUMP"
if [ -n "$MEDIA_TAR" ]; then
  docker compose run --rm --no-deps -T --entrypoint sh web -c "tar -C /data -xzf -" < "$MEDIA_TAR"
fi
docker compose start web cron
docker compose exec -T web python manage.py migrate --noinput
echo "restore ok"
