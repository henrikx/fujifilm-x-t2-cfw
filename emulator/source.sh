#!/bin/bash
# A copy of the emulator's source with our patches in work/emu-src (or EMULATOR/emu-src: a folder of its own for the built emulator, for a checkout with other patches); ref/ stays as cloned. Made again only when a patch changes.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
at=${EMULATOR:-$root/work}; mkdir -p "$at"
new=$(cat "$root"/emulator/patches/*.patch | sha256sum)
if [ "$(cat "$at/emu-src.sum" 2>/dev/null)" = "$new" ]; then exit; fi
rm -rf "$at/emu-src" "$at/emu-src.sum"
cp -a "$root/ref/openfugaku_openfugaku-tools" "$at/emu-src"
for p in "$root"/emulator/patches/*.patch; do git -C "$at/emu-src" apply "$p"; done
echo "$new" > "$at/emu-src.sum"
