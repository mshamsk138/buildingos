#!/usr/bin/env bash
# صدور شارژ ماهانه روی لینوکس - معادل issue-charges.bat
set -e
cd "$(dirname "$0")"
export DJANGO_DEBUG=1
source venv/bin/activate
read -rp "Building id [1]: " B
read -rp "Period (e.g. 1405/07): " P
python manage.py issue_charges "${B:-1}" "$P"
