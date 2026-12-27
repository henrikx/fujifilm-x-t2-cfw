#!/bin/bash
# Build the emulator's Python module in the container; output work/emu-target/release-emulator/lib_native.so, used by emulator/camera.py.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
"$root/emulator/source.sh"
podman build -q -t localhost/fuji-emulator "$root/emulator" >/dev/null
exec podman run --rm --name fuji-emu-build --security-opt label=disable --cpus 4 --memory 8g \
  -v "$root/work/emu-src:/src" -v "$root/work/emu-target:/target" -v "$root/work/emu-cargo:/cargo" \
  -e CARGO_HOME=/cargo -e CARGO_TARGET_DIR=/target -e CARGO_PROFILE_RELEASE_EMULATOR_LTO=off \
  localhost/fuji-emulator nice -n 15 cargo build --locked --profile release-emulator --manifest-path bindings/python/module/Cargo.toml --lib -j 4
