#!/usr/bin/env bash
# پشتیبان‌گیری روزانه: دیتابیس (pg_dump) + فایل‌های آپلودی. نگهداری ۱۴ نسخه‌ی آخر.
# اجرا روی سرور (کنار docker-compose.yml):  ./scripts/backup.sh /srv/backups
# پیشنهاد cron:  30 3 * * * cd /srv/buildingos && ./scripts/backup.sh /srv/backups >> /var/log/buildingos-backup.log 2>&1
set -euo pipefail
DEST="${1:-./backups}"
KEEP="${KEEP:-14}"
STAMP="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$DEST"
umask 077

set -a; [ -f .env ] && . ./.env; set +a
docker compose exec -T db pg_dump -U "${POSTGRES_USER:-buildingos}" -d "${POSTGRES_DB:-buildingos}" -Fc > "$DEST/db-$STAMP.dump"
docker compose exec -T web tar -C /data -czf - media > "$DEST/media-$STAMP.tar.gz"

# بررسی سلامت فایل پشتیبان (خالی نباشد و قابل خواندن باشد)
test -s "$DEST/db-$STAMP.dump"
docker compose exec -T db pg_restore --list < "$DEST/db-$STAMP.dump" > /dev/null

ls -1t "$DEST"/db-*.dump 2>/dev/null | tail -n +$((KEEP + 1)) | xargs -r rm --
ls -1t "$DEST"/media-*.tar.gz 2>/dev/null | tail -n +$((KEEP + 1)) | xargs -r rm --
echo "backup ok: $DEST/db-$STAMP.dump"
# توصیه: یک نسخه را خارج از همین سرور هم نگه دارید (rsync/rclone به فضای دیگر).
