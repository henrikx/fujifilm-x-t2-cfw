#!/bin/bash
# Build the emulator's Python module in the container; output work/emu-target/release-emulator/lib_native.so, used by emulator/camera.py. EMULATOR_IMAGE=NAME: another name for the container image.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
image=${EMULATOR_IMAGE:-localhost/fuji-emulator}
"$root/emulator/source.sh"
at=$(readlink -f "${EMULATOR:-$root/work}"); mkdir -p "$at/emu-target" "$at/emu-cargo"
podman build -q -t "$image" "$root/emulator" >/dev/null
built=$at/emu-target/release-emulator/lib_native.so.patches; rm -f "$built"          # who uses the module asks for this: which patches are in it
podman run --rm --name fuji-emu-build --security-opt label=disable --cpus 4 --memory 8g \
  -v "$at/emu-src:/src" -v "$at/emu-target:/target" -v "$at/emu-cargo:/cargo" \
  -e CARGO_HOME=/cargo -e CARGO_TARGET_DIR=/target -e CARGO_PROFILE_RELEASE_EMULATOR_LTO=off \
  "$image" nice -n 15 cargo build --locked --profile release-emulator --manifest-path bindings/python/module/Cargo.toml --lib -j 4
cp "$at/emu-src.sum" "$built"
