@echo off
chcp 65001 >nul
cd /d "%~dp0"
call venv\Scripts\activate
set B=1
set /p B=شماره ساختمان (اگر فقط یک ساختمان دارید Enter بزنید):
set /p P=دوره را بنویسید (مثلا 1405/07):
python manage.py issue_charges %B% %P%
pause
