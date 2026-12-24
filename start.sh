#!/bin/sh
# Linux and macOS. Example: ./start.sh --public
cd "$(dirname "$0")" && exec python3 start.py "$@"
