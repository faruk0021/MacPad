#!/bin/bash
# Geliştirme modunda çalıştır:  ./run.sh [dosya ...]
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
if [ ! -d "$DIR/.venv" ]; then
  python3 -m venv "$DIR/.venv"
  "$DIR/.venv/bin/pip" install -r "$DIR/requirements.txt"
fi
exec "$DIR/.venv/bin/python" "$DIR/main.py" "$@"
