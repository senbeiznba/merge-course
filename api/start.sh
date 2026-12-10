#!/bin/sh
# Старт контейнера API (DEP-01): миграции -> демо-данные -> uvicorn в одном процессе.
set -e
python -c "import config" # без обязательных переменных - понятное сообщение и выход
alembic upgrade head
python seed.py
exec uvicorn main:app --host 0.0.0.0 --port 8000 --no-access-log --proxy-headers --forwarded-allow-ips="*" --ws-max-size 65536
