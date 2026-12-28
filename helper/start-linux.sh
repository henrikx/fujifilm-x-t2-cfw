#!/bin/sh
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then exec python3 -I -B -X utf8 helper.py "$@"; fi
echo "Python 3 mangler. Installer pakken python3 med programvarebehandleren, og start denne filen igjen."
echo "Python 3 is missing. Install the package python3 with your software manager, and start this file again."
[ -t 0 ] && { printf '\n[Enter] '; read -r _; }
exit 1
