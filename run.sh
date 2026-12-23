#!/usr/bin/env bash
# Siphon — скрипт запуска
# Использование: ./run.sh [аргументы app.py, например /minimized]
set -euo pipefail

cd "$(dirname "$0")"
exec "$(dirname "$0")/.venv/bin/python" app.py "$@"
