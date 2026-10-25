@echo off
chcp 65001 >nul
cd /d "%~dp0"
set DJANGO_DEBUG=1
set SITE_URL=http://127.0.0.1:8000
if not exist venv (
  echo First time setup, please wait a few minutes...
  python -m venv venv
)
call venv\Scripts\activate
pip install -q -r requirements.txt
python manage.py migrate
set DJANGO_SUPERUSER_USERNAME=admin
set DJANGO_SUPERUSER_PASSWORD=admin12345
python manage.py createsuperuser --noinput --email admin@example.com 2>nul
python manage.py seed_demo
echo.
echo Platform admin: admin / admin12345
echo Manager: 09121110000 / Modir@1405    Resident: 09120000001 / Sakin@1405
echo Do not close this window. Close it to stop the program.
start "" cmd /c "timeout /t 5 >nul & start http://127.0.0.1:8000"
python manage.py runserver
pause
