#!/bin/bash
# Build work/afmode/af_mode.bin and .sym with the compiler image of arm/ (arm/build.sh makes it).
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$root/work/afmode"
podman run --rm --network none --security-opt label=disable -v "$root/afmode:/src:ro" -v "$root/work/afmode:/out" localhost/fuji-arm bash -euc '
  cd /src
  arm-none-eabi-gcc -mcpu=cortex-a9 -marm -mfloat-abi=soft -mgeneral-regs-only -Os -ffreestanding -nostdlib -fno-unwind-tables -Wall -Wextra -Werror \
    -Wl,-T,af_mode.ld,--build-id=none entries.S af_mode.c -o /out/af_mode.elf
  arm-none-eabi-objcopy -O binary -j .text /out/af_mode.elf /out/af_mode.bin
  arm-none-eabi-nm -n /out/af_mode.elf > /out/af_mode.sym
  arm-none-eabi-objdump -d /out/af_mode.elf > /out/af_mode.asm
  stat -c "%s bytes" /out/af_mode.bin'
