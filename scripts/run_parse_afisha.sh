#!/bin/bash
# Запуск парсера афиши на VPS (или в Linux).
# Использование: из корня проекта  ./scripts/run_parse_afisha.sh
# Или: cd /opt/myagkm-bot && ./scripts/run_parse_afisha.sh
cd "$(dirname "$0")/.." && .venv/bin/python scripts/run_parse_afisha.py
