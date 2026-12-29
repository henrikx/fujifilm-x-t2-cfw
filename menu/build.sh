#!/bin/bash
# Assemble menu/ in the container of arm/ and write work/menu/patch.json for the emulator.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
out=$root/work/menu; [ "${SINGLE:-0}" = 0 ] || out=$out-single          # SINGLE=1: with ULTRATRACK in the list of AF-S too, and the page ULTRATRACK
out=${MENU_BUILT:-$out}
mkdir -p "$out"
podman run --rm --network none --security-opt label=disable -e SINGLE=${SINGLE:-0} -v "$root/menu:/src:ro" -v "$out:/out" localhost/fuji-arm bash -euc '
  cd /src
  rm -f /out/page.*; page=
  if [ $SINGLE = 1 ]; then
    arm-none-eabi-gcc -mcpu=cortex-a9 -marm -nostdlib -Wl,-T,page.ld,--build-id=none page.S -o /out/page.elf
    arm-none-eabi-objcopy -O binary -j .text /out/page.elf /out/page.bin; arm-none-eabi-nm -n /out/page.elf > /out/page.sym
    page=$(for n in choose current text; do sed -n "s/^\([0-9a-f]*\) . page_$n$/-Wl,--defsym=page_$n=0x\1/p" /out/page.sym; done)
  fi
  arm-none-eabi-gcc -mcpu=cortex-a9 -marm -nostdlib -DSINGLE=$SINGLE $page -Wl,-T,menu.ld,--build-id=none menu.S -o /out/menu.elf
  arm-none-eabi-objcopy -O binary -j .text /out/menu.elf /out/menu.bin
  arm-none-eabi-nm -n /out/menu.elf > /out/menu.sym
  arm-none-eabi-size -A /out/menu.elf | grep text'
MENU_BUILT=$out OPENBLAS_NUM_THREADS=1 "$root/work/venv/bin/python" -I "$root/menu/patches.py"
