#!/bin/sh
# Linux i macOS. Przykład: ./start.sh --public
cd "$(dirname "$0")" && exec python3 start.py "$@"
