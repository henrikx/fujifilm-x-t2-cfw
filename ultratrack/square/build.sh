#!/bin/bash
# Assemble ultratrack/square/ in the container of arm/: work/square/square.bin, or in the folder given (then SQUARE_BIN for the tests).
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
out=$(realpath -m "${1:-$root/work/square}")
mkdir -p "$out"
podman run --rm --network none --security-opt label=disable -v "$root/ultratrack/square:/src:ro" -v "$out:/out" localhost/fuji-arm bash -euc '
  cd /src
  arm-none-eabi-gcc -mcpu=cortex-a9 -marm -nostdlib -Wl,-T,square.ld,--build-id=none square.S -o /out/square.elf
  arm-none-eabi-objcopy -O binary -j .text /out/square.elf /out/square.bin
  arm-none-eabi-size -A /out/square.elf | grep text'
