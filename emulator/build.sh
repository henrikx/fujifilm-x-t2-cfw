#!/bin/bash
# Build the emulator CLI in a container; output in work/emu-target/release-emulator/.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
image=${EMULATOR_IMAGE:-localhost/fuji-emulator}
"$root/emulator/source.sh"
at=$(readlink -f "${EMULATOR:-$root/work}"); mkdir -p "$at/emu-target" "$at/emu-cargo"
podman build -t "$image" "$root/emulator"
exec podman run --rm --name fuji-emu-build --security-opt label=disable --cpus 5 --memory 8g \
  -v "$at/emu-src:/src" -v "$at/emu-target:/target" -v "$at/emu-cargo:/cargo" \
  -e CARGO_HOME=/cargo -e CARGO_TARGET_DIR=/target -e CARGO_PROFILE_RELEASE_EMULATOR_LTO=off \
  "$image" nice -n 15 cargo build --locked --profile release-emulator -p fujimod-emulator-cli -j 5
