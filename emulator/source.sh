#!/bin/bash
# A copy of the emulator's source with our patches in work/emu-src; ref/ stays as cloned. Made again only when a patch changes.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
new=$(cat "$root"/emulator/patches/*.patch | sha256sum)
if [ "$(cat "$root/work/emu-src.sum" 2>/dev/null)" = "$new" ]; then exit; fi
rm -rf "$root/work/emu-src" "$root/work/emu-src.sum"
cp -a "$root/ref/openfugaku_openfugaku-tools" "$root/work/emu-src"
for p in "$root"/emulator/patches/*.patch; do git -C "$root/work/emu-src" apply "$p"; done
echo "$new" > "$root/work/emu-src.sum"
