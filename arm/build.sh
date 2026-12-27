#!/bin/bash
# Build arm/ in a container: work/arm/movement.elf, .bin (what goes to CODE in ultratrack/sim/arm_movement.py) and .sym.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$root/work/arm"
podman build -q -t localhost/fuji-arm "$root/arm" >/dev/null
podman run --rm --network none --security-opt label=disable -v "$root/arm:/src:ro" -v "$root/work/arm:/out" localhost/fuji-arm bash -euc '
  cd /src
  arm-none-eabi-gcc -mcpu=cortex-a9 -marm -mfloat-abi=soft -mgeneral-regs-only -O2 -ffreestanding -nostdlib -fno-tree-loop-distribute-patterns \
    -fno-unwind-tables -Wall -Wextra -Werror -fstack-usage -dumpdir /out/ -Wl,-T,movement.ld,--build-id=none,-Map,/out/movement.map hooks.S movement.c -o /out/movement.elf
  arm-none-eabi-objcopy -O binary -j .text /out/movement.elf /out/movement.bin
  arm-none-eabi-nm -n /out/movement.elf > /out/movement.sym
  arm-none-eabi-objdump -d /out/movement.elf > /out/movement.asm
  arm-none-eabi-size -A /out/movement.elf | grep -E "text|state"; if [ -e /out/movement.su ]; then cut -d: -f4 /out/movement.su; fi'
(cd "$root/work/arm" && sha256sum movement.bin movement.sym && cd "$root/arm" && sha256sum *) > "$root/work/arm/movement.sha256"    # ultratrack/sim/arm_movement.py checks it
