#!/bin/sh
cd "$(dirname "$0")" || exit 1
new() { [ -x "$1" ] && "$1" -I -c 'import sys; sys.exit(sys.version_info[:2] < (3, 8))' >/dev/null 2>&1; }
for p in /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if new "$p"; then exec "$p" -I -B -X utf8 helper.py "$@"; fi
done
# /usr/bin/python3 only asks to install Apple's tools when they are missing
if xcode-select -p >/dev/null 2>&1 && new /usr/bin/python3; then exec /usr/bin/python3 -I -B -X utf8 helper.py "$@"; fi
echo "Python 3.8 eller nyere mangler. Gjør dette:"
echo "  1. Åpne https://www.python.org/downloads/ og trykk den gule knappen. Åpne filen du får, og følg den."
echo "  2. Start denne filen igjen."
echo
echo "Python 3.8 or newer is missing. Do this:"
echo "  1. Open https://www.python.org/downloads/ and press the yellow button. Open the file you get, and follow it."
echo "  2. Start this file again."
exit 1
