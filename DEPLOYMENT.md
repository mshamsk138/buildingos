# استقرار در production

> وضعیت: فایل‌ها نوشته و تا حدی که این محیط اجازه می‌داد بررسی شده‌اند (`docker compose config` معتبر، `manage.py check --deploy` بدون خطا، اسکریپت‌ها از نظر نحوی سالم). **build تصویر Docker، اجرای روی PostgreSQL و گرفتن گواهی HTTPS اینجا انجام نشده** چون Docker daemon، درایور Postgres و سرور واقعی در دسترس نبود. اولین استقرار را روی سرور آزمایشی انجام دهید.

## پیش‌نیاز
- VPS لینوکس (۲ هسته، ۲ گیگ رم کافی است)، Docker + Compose plugin
- دامنه‌ای که رکورد A آن به IP سرور اشاره کند؛ پورت‌های ۸۰ و ۴۴۳ باز

## روش ۱: Docker Compose (توصیه‌شده)
```bash
git clone <repo> /srv/buildingos && cd /srv/buildingos      # یا کپی فایل‌ها
cp .env.example .env && nano .env                            # DOMAIN، SECRET_KEY، POSTGRES_PASSWORD …
docker compose up -d --build
docker compose logs -f web                                   # migrate و check --deploy خودکار
docker compose exec web python manage.py createsuperuser     # مدیر پلتفرم (رمز قوی)
curl -fsS https://$DOMAIN/healthz                            # {"status": "ok"}
```
سرویس‌ها: `db` (Postgres 16)، `web` (gunicorn، کاربر غیر root)، `caddy` (HTTPS خودکار Let's Encrypt)، `cron` (یادآوری و پاک‌سازی روزانه).

بعد از ورود: «پنل پلتفرم ← ساختمان‌ها ← ثبت ساختمان» ← در ساختمان «ساکنین و کاربران ← دعوت» با نقش «مدیر ساختمان».

## روش ۲: بدون Docker (Ubuntu)
```bash
sudo apt install python3-venv postgresql nginx certbot python3-certbot-nginx libfribidi0 libraqm0
sudo -u postgres createuser buildingos -P && sudo -u postgres createdb -O buildingos buildingos
sudo useradd -r -d /srv/buildingos buildingos && sudo mkdir -p /srv/buildingos && sudo chown buildingos: /srv/buildingos
# کپی پروژه به /srv/buildingos سپس:
python3 -m venv venv && venv/bin/pip install -r requirements-prod.txt
cp .env.example .env   # و DATABASE_URL=postgres://buildingos:PASS@localhost:5432/buildingos  و DJANGO_BEHIND_PROXY=1
set -a; . ./.env; set +a; venv/bin/python manage.py migrate && venv/bin/python manage.py collectstatic --noinput
sudo cp deploy/systemd/* /etc/systemd/system/ && sudo systemctl daemon-reload
sudo systemctl enable --now buildingos buildingos-daily.timer
sudo cp deploy/nginx.conf /etc/nginx/sites-available/buildingos   # دامنه را عوض کنید
sudo ln -s /etc/nginx/sites-available/buildingos /etc/nginx/sites-enabled/ && sudo certbot --nginx -d app.example.ir
```

## متغیرهای محیطی مهم
همه در `.env.example` با توضیح. حیاتی: `DJANGO_SECRET_KEY`، `DJANGO_ALLOWED_HOSTS`، `DJANGO_TRUSTED_ORIGINS`، `SITE_URL` (آدرس بازگشت درگاه از این ساخته می‌شود)، `DJANGO_BEHIND_PROXY=1` پشت Caddy/nginx.

## پشتیبان‌گیری و بازیابی
```bash
./scripts/backup.sh /srv/backups          # pg_dump (فرمت custom) + media؛ ۱۴ نسخه؛ صحت فایل بررسی می‌شود
crontab -e   →   30 3 * * * cd /srv/buildingos && ./scripts/backup.sh /srv/backups >> /var/log/buildingos-backup.log 2>&1
./scripts/restore.sh /srv/backups/db-….dump /srv/backups/media-….tar.gz
```
یک نسخه را خارج از همان سرور نگه دارید. **بازیابی را هر ماه روی سرور آزمایشی تمرین کنید** — پشتیبانِ تست‌نشده پشتیبان نیست.

## به‌روزرسانی و بازگشت (Rollback)
```bash
./scripts/backup.sh /srv/backups                 # همیشه قبل از به‌روزرسانی
git pull && docker compose up -d --build          # migrate خودکار
# بازگشت: نسخه‌ی قبلی کد را checkout کنید؛ اگر migration جدید اجرا شده بود:
docker compose exec web python manage.py migrate buildings <آخرین migration نسخه‌ی قبل>
# در صورت مشکل داده: restore.sh از پشتیبان همان روز
```

## پایش
- `GET /healthz` (بدون احراز هویت؛ ۲۰۰ یا ۵۰۳) برای UptimeRobot یا مشابه.
- «پنل پلتفرم ← سلامت سیستم»: دیتابیس، migrationهای معوق، DEBUG، درگاه، پیامک، کوکی امن، PDF.
- لاگ‌ها: `docker compose logs web` (فرمت ساده؛ قابل ارسال به Loki/ELK).

## بازیابی اضطراری
| رخداد | اقدام |
|---|---|
| لو رفتن SECRET_KEY | کلید جدید در `.env` → `docker compose up -d` (همه خارج می‌شوند) |
| لو رفتن رمز مدیر | از پنل پلتفرم کاربر را غیرفعال یا از shell رمز را عوض کنید: `manage.py changepassword` |
| خرابی دیتابیس | `restore.sh` از آخرین پشتیبان سالم |
| خرابی کامل سرور | سرور جدید ← استقرار ← `restore.sh` ← تغییر DNS |

## چک‌لیست انتشار (Definition of Done)
- [ ] `DJANGO_DEBUG=0`، کلیدها و رمزها تصادفی و بلند
- [ ] `docker compose exec web python manage.py check --deploy` بدون خطا
- [ ] HTTPS برقرار و HSTS فعال
- [ ] `python manage.py test buildings` روی همان نسخه پاس
- [ ] پشتیبان‌گیری روزانه + یک بازیابی آزمایشی موفق
- [ ] `/healthz` در پایش
- [ ] درگاه: ابتدا sandbox زرین‌پال، سپس merchant واقعی
- [ ] `seed_demo` اجرا **نشده** باشد
