#!/bin/bash
# Boot the X-T2 4.41 update in the emulator and save the LCD as work/emu-out/NAME.png.
# Usage: emulator/run.sh NAME [emulator args, e.g. --actions FILE --patch FILE]
# The MENU screen: emulator/run.sh NAME --actions emulator/menu.json
# File arguments are paths relative to the project root (mounted read-only).
# Limits: GUEST_SECONDS (default 15), WALL_SECONDS (default 1200).
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
image=${EMULATOR_IMAGE:-localhost/fuji-emulator}
name=${1:?usage: emulator/run.sh NAME [emulator args]}
shift
mkdir -p "$root/work/emu-out"
camera='{"body":"xt2","firmware":"4.41","firmware_files":{"update":"firmware/4.41/FWUP0010.DAT"},"settings":{"language":"en","setup":"done"}}'
exec podman run --rm --security-opt label=disable --network none --cpus 4 --memory 8g \
  -v "$root:/proj:ro" -v "$root/work/emu-out:/proj/work/emu-out" -w /proj \
  "$image" nice -n 15 work/emu-target/release-emulator/fujimod-emulator boot \
  --camera "$camera" --seconds "${GUEST_SECONDS:-15}" --wall-seconds "${WALL_SECONDS:-1200}" \
  --output work/emu-out --screenshot "work/emu-out/$name.png" "$@"
