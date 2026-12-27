#!/bin/bash
# Build the starter for flash block 0 and the cards that go with it, from our sources and the official update file (docs/sd-start.md). Writes to work/sdstart/ only.
# Needs work/card/ (card/build.sh) and the build for 6-daily: work/all-long/, or work/$BUILD/ (all/build.sh). Nothing here touches a camera.
set -euo pipefail
unset LONG_FILE                                # the programs are short files
root=$(cd "$(dirname "$0")/.." && pwd)
out=$root/work/sdstart
mkdir -p "$out/build"
podman build -q -t localhost/fuji-card "$root/card" >/dev/null
loaded=$(awk '$3 == "loaded" { print "0x" $1 }' "$root/work/card/starter.sym")
flags="-Os -mfloat-abi=soft -mgeneral-regs-only -mno-unaligned-access -ffreestanding -nostdlib -fno-tree-loop-distribute-patterns -fno-unwind-tables -Wall -Wextra -Werror"
compile() {
  podman run --rm --network none --security-opt label=disable -v "$root:/src:ro" -v "$out/build:/out" -e flags="$flags" -e loaded="$loaded" localhost/fuji-card bash -euc '
  finish() { arm-none-eabi-objcopy -O binary -j .text /out/$1.elf /out/$1.bin; arm-none-eabi-nm -n /out/$1.elf > /out/$1.sym; arm-none-eabi-objdump -d /out/$1.elf > /out/$1.asm; }
  '"$1"
}
python() { OPENBLAS_NUM_THREADS=1 "$root/work/venv/bin/python" -I "$@"; }
compile '
  arm-none-eabi-gcc -mcpu=cortex-a7 $flags -mthumb -fpie -c /src/sdstart/stub.c -o /tmp/stub.o
  arm-none-eabi-gcc -mcpu=cortex-a7 $flags -marm -Wl,-T,/src/sdstart/stub.ld,--build-id=none,--no-undefined /src/sdstart/stub.S /tmp/stub.o -o /out/stub.elf; finish stub'
python "$root/sdstart/cards.py" header
compile '
  flags="-mcpu=cortex-a9 -marm $flags"
  arm-none-eabi-gcc $flags -DLOCKED=0 -c /src/all/early.S -o /tmp/early.o
  arm-none-eabi-gcc $flags -c /src/all/patch.c -o /tmp/patch.o
  arm-none-eabi-gcc $flags -c /src/sdstart/program.S -o /tmp/hand.o
  arm-none-eabi-gcc $flags -Wl,-Ttext=0x24200,-e,on_ui,--build-id=none,--no-undefined /src/sdstart/mark.S -o /out/mark.elf; finish mark
  k=0
  for name in check install remove backup; do
    k=$((k + 1))
    arm-none-eabi-gcc $flags -I/out -DPROGRAM=$k -c /src/sdstart/program.c -o /tmp/program.o
    arm-none-eabi-gcc $flags -Wl,-T,/src/sdstart/program.ld,--build-id=none,--no-undefined,--defsym=loaded=$loaded /tmp/early.o /tmp/patch.o /tmp/hand.o /tmp/program.o -o /out/$name.elf; finish $name
  done'
python "$root/sdstart/cards.py" cards
python "$root/sdstart/rescue.py"
