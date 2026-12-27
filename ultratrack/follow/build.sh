#!/bin/bash
# Build ultratrack/follow/ in a container, for the tests: work/follow/plain.*, neon.*, and neon-0.*, neon-1.* with one entry left to Fuji's, near*.* with BOTH_SIDES=0 and without the improved Wide/Tracking (see link.sh) (.bin goes to CODE, see follow.ld). all/build.sh makes the one for the card.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$root/work/follow"
podman build -q -t localhost/fuji-arm "$root/arm" >/dev/null
podman run --rm --network none --security-opt label=disable -v "$root/ultratrack/follow:/src:ro" -v "$root/work/follow:/out" localhost/fuji-arm bash -euc '
  for name in plain neon neon-0 neon-1 near near-plain; do
    export BOTH_SIDES=1; case $name in near*) BOTH_SIDES=0;; esac
    case $name in near) /src/link.sh neon /out/$name 0;; near-plain) /src/link.sh plain /out/$name 0;; *-?) /src/link.sh ${name%-*} /out/$name ${name#*-};; *) /src/link.sh $name /out/$name;; esac
    arm-none-eabi-size -A /out/$name.elf | grep -E "text|state"
  done'
(cd "$root/work/follow" && sha256sum {plain,neon,neon-0,neon-1,near,near-plain}.{bin,sym} && cd "$root/ultratrack/follow" && sha256sum *) > "$root/work/follow/follow.sha256"    # ultratrack/sim/follow_arm.py checks it
