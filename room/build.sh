#!/bin/bash
# Build room/test.S in the container of arm/ and work/room/ffboot-test.bin from the ffboot.bin of card/. For the emulator only.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$root/work/room"
loaded=$(awk '$3 == "loaded" { print "0x" $1 }' "$root/work/card/starter.sym")
podman run --rm --network none --security-opt label=disable -v "$root/room:/src:ro" -v "$root/work/room:/out" localhost/fuji-arm bash -euc '
  cd /src
  arm-none-eabi-gcc -mcpu=cortex-a9 -marm -nostdlib -Wl,-T,test.ld,--build-id=none,--defsym=loaded='"$loaded"' test.S -o /out/test.elf
  arm-none-eabi-objcopy -O binary -j .text /out/test.elf /out/test.bin
  arm-none-eabi-nm -n /out/test.elf > /out/test.sym'
"$root/work/venv/bin/python" -I "$root/room/image.py"
