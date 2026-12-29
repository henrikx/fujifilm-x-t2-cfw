#!/bin/bash
# Run a Python script with the emulator's module in the container: emulator/python.sh SCRIPT [args], paths from the project root. MEMORY=1500m: at most so much. EMULATOR=FOLDER: the one that emulator/source.sh and build-python.sh made there. EMU_OUT=FOLDER for what the script writes to work/emu-out.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
image=${EMULATOR_IMAGE:-localhost/fuji-emulator}
if ! command -v podman >/dev/null && command -v distrobox-host-exec >/dev/null; then       # in a distrobox: podman is on the host
  given=(); for v in WALL_SECONDS MEMORY EMULATOR EMULATOR_IMAGE EMU_OUT ALL_BUILT LENS_DEPTH FUJI_LENS_FOCUS FUJI_LENS_LOG FUJI_INSTRUCTIONS_PER_TICK FUJI_RENDERER_TICKS_PER_PIXEL; do [ -z "${!v+x}" ] || given+=("$v=${!v}"); done
  exec distrobox-host-exec env "${given[@]}" "$root/emulator/python.sh" "$@"
fi
out=${EMU_OUT:-$root/work/emu-out}
mkdir -p "$out" "$root/work/emu-out"          # the second one too: nothing can be made in /proj, and it is the place where the first one appears
# work, firmware and ref, or folders in work, may be links: they need to be there inside, too
to() { t=$(readlink "$root/$1"); [[ $t = /* ]] && echo "$t" || realpath -ms "/proj/$(dirname "$1")/$t"; }          # where the link leads, seen from inside
links=()
for d in work firmware ref $([ -L "$root/work" ] || cd "$root" && find work -maxdepth 1 -type l); do [ -L "$root/$d" ] && links+=(-v "$(readlink -f "$root/$d"):$(to "$d"):ro"); done
inside=$([ -L "$root/work" ] && to work || echo /proj/work)
if [ -n "${EMULATOR:-}" ]; then          # the folder, not the file: an empty lib_native.so left in work/ as the place for it would look like an emulator
  mkdir -p "$root/work/emu-target/release-emulator"; links+=(-v "$(dirname "$(readlink -f "$EMULATOR/emu-target/release-emulator/lib_native.so")"):$inside/emu-target/release-emulator:ro")
fi
exec podman run --rm --timeout "${WALL_SECONDS:-1200}" --security-opt label=disable --network none --cpus 2 --memory "${MEMORY:-8g}" -v "$root:/proj:ro" "${links[@]}" \
  -v "$(readlink -f "$out"):$inside/emu-out" \
  -w /proj -e PYTHONUNBUFFERED=1 -e PYTHONDONTWRITEBYTECODE=1 \
  -e ALL_BUILT -e LENS_DEPTH -e FUJI_LENS_FOCUS -e FUJI_LENS_LOG -e FUJI_INSTRUCTIONS_PER_TICK -e FUJI_RENDERER_TICKS_PER_PIXEL "$image" nice -n 15 python3 "$@"
