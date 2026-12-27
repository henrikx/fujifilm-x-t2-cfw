#!/bin/bash
# LONG_FILE=1: files of 262,144 bytes instead of 200,704, in work/card-long/ (docs/room.md).
# Build work/card/ffboot.bin and ffsys.bin, and the same two in work/card/first/ that only stop the camera, from card/starter.S and the official update file. Writes nowhere else.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
long=${LONG_FILE:-0}; [ $long = 0 ] && out=$root/work/card || { long=1; out=$root/work/card-long; }
mkdir -p "$out"
podman build -q -t localhost/fuji-card "$root/card" >/dev/null
podman run --rm --network none --security-opt label=disable -v "$root/card:/src:ro" -v "$out:/out" localhost/fuji-card bash -euc '
  arm-none-eabi-gcc -mcpu=cortex-a7 -marm -nostdlib -Wl,-T,/src/starter.ld,--build-id=none -DLONG_FILE='$long' /src/starter.S -o /out/starter.elf
  arm-none-eabi-objcopy -O binary -j .text /out/starter.elf /out/starter.bin
  arm-none-eabi-objcopy -O binary -j .first /out/starter.elf /out/first.bin
  arm-none-eabi-nm -n /out/starter.elf > /out/starter.sym
  arm-none-eabi-objdump -d /out/starter.elf > /out/starter.asm'
LONG_FILE=$long OPENBLAS_NUM_THREADS=1 "$root/work/venv/bin/python" -I "$root/card/make.py"
