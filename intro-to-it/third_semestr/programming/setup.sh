#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
python3 -m venv .venv
# Собственная CPU-сборка: обновления общего Python не ломают модель проекта.
.venv/bin/python -m pip install --no-cache-dir 'torch==2.9.1+cpu' --index-url https://download.pytorch.org/whl/cpu
.venv/bin/python -m pip install --no-cache-dir -r requirements.txt
if [ ! -f .env ]; then
    cp .env.example .env
    chmod 600 .env
fi
printf '%s\n' 'Готово. Добавьте ключ в .env, подготовьте данные и запустите ./run.sh.'
