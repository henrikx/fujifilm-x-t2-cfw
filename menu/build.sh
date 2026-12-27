#!/bin/bash
# Assemble menu/ in the container of arm/ and write work/menu/patch.json for the emulator.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$root/work/menu"
podman run --rm --network none --security-opt label=disable -v "$root/menu:/src:ro" -v "$root/work/menu:/out" localhost/fuji-arm bash -euc '
  cd /src
  arm-none-eabi-gcc -mcpu=cortex-a9 -marm -nostdlib -Wl,-T,menu.ld,--build-id=none menu.S -o /out/menu.elf
  arm-none-eabi-objcopy -O binary -j .text /out/menu.elf /out/menu.bin
  arm-none-eabi-nm -n /out/menu.elf > /out/menu.sym
  arm-none-eabi-size -A /out/menu.elf | grep text'
OPENBLAS_NUM_THREADS=1 "$root/work/venv/bin/python" -I "$root/menu/patches.py"
