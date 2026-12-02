#!/usr/bin/env sh
# Builds CryptoPad on macOS (dist/CryptoPad.app, dist/CryptoPad-macOS.zip) or Linux (dist/CryptoPad-Linux).
set -e
cd "$(dirname "$0")"
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements-dev.txt
python3 -m pytest -q
python3 scripts/fetch_helper.py  # controltogether-pad, for Play on the console
pyinstaller --noconfirm CryptoPad.spec
if [ "$(uname)" = "Darwin" ]; then
  ditto -c -k --keepParent dist/CryptoPad.app dist/CryptoPad-macOS.zip
  echo "Built dist/CryptoPad.app and dist/CryptoPad-macOS.zip"
else
  echo "Built dist/CryptoPad-Linux"
fi
