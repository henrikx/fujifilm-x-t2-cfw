#!/bin/bash
# Assemble menu/ in the container of arm/ and write work/menu/patch.json for the emulator.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
out=$root/work/menu; [ "${SINGLE:-0}" = 0 ] || out=$out-single          # SINGLE=1: with ULTRATRACK in the list of AF-S too
mkdir -p "$out"
podman run --rm --network none --security-opt label=disable -e SINGLE=${SINGLE:-0} -v "$root/menu:/src:ro" -v "$out:/out" localhost/fuji-arm bash -euc '
  cd /src
  arm-none-eabi-gcc -mcpu=cortex-a9 -marm -nostdlib -DSINGLE=$SINGLE -Wl,-T,menu.ld,--build-id=none menu.S -o /out/menu.elf
  arm-none-eabi-objcopy -O binary -j .text /out/menu.elf /out/menu.bin
  arm-none-eabi-nm -n /out/menu.elf > /out/menu.sym
  arm-none-eabi-size -A /out/menu.elf | grep text'
MENU_BUILT=$out OPENBLAS_NUM_THREADS=1 "$root/work/venv/bin/python" -I "$root/menu/patches.py"
