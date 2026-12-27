#!/bin/bash
# Build the emulator CLI in a container; output in work/emu-target/release-emulator/.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
"$root/emulator/source.sh"
podman build -t localhost/fuji-emulator "$root/emulator"
exec podman run --rm --name fuji-emu-build --security-opt label=disable --cpus 5 --memory 8g \
  -v "$root/work/emu-src:/src" -v "$root/work/emu-target:/target" -v "$root/work/emu-cargo:/cargo" \
  -e CARGO_HOME=/cargo -e CARGO_TARGET_DIR=/target -e CARGO_PROFILE_RELEASE_EMULATOR_LTO=off \
  localhost/fuji-emulator nice -n 15 cargo build --locked --profile release-emulator -p fujimod-emulator-cli -j 5
