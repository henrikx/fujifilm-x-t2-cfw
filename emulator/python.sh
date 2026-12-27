#!/bin/bash
# Run a Python script with the emulator's module in the container: emulator/python.sh SCRIPT [args], paths from the project root.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$root/work/emu-out"
# work, firmware and ref, or folders in work, may be links: they need to be there inside, too
links=()
for d in work firmware ref $([ -L "$root/work" ] || cd "$root" && find work -maxdepth 1 -type l); do [ -L "$root/$d" ] && links+=(-v "$(readlink -f "$root/$d"):$(readlink "$root/$d"):ro"); done
exec podman run --rm --timeout "${WALL_SECONDS:-1200}" --security-opt label=disable --network none --cpus 2 --memory 8g -v "$root:/proj:ro" "${links[@]}" \
  -v "$(readlink -f "$root/work/emu-out"):$([ -L "$root/work" ] && readlink "$root/work" || echo /proj/work)/emu-out" \
  -w /proj -e PYTHONUNBUFFERED=1 -e PYTHONDONTWRITEBYTECODE=1 \
  -e ALL_BUILT -e LENS_DEPTH -e FUJI_LENS_FOCUS -e FUJI_LENS_LOG -e FUJI_INSTRUCTIONS_PER_TICK -e FUJI_RENDERER_TICKS_PER_PIXEL localhost/fuji-emulator nice -n 15 python3 "$@"
