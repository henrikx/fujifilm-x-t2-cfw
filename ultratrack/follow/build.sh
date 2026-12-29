#!/bin/bash
# Build ultratrack/follow/ in a container, for the tests: work/follow/plain.*, neon.*, and neon-0.*, neon-1.* with one entry left to Fuji's, measure.* with ../../measure/ and without the improved Wide/Tracking, near*.* with BOTH_SIDES=0, AFTER_BLUR=1 and without the improved Wide/Tracking, straight.* with STRAIGHT=1 and without the improved Wide/Tracking (see link.sh) (.bin goes to CODE, see follow.ld). all/build.sh makes the one for the card.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$root/work/follow"
podman build -q -t localhost/fuji-arm "$root/arm" >/dev/null
podman run --rm --network none --security-opt label=disable -v "$root:/src:ro" -v "$root/work/follow:/out" localhost/fuji-arm bash -euc '
  for name in plain neon neon-0 neon-1 measure near near-plain near-measure straight; do
    export BOTH_SIDES=1 AFTER_BLUR=0 FLOCK=0 STRAIGHT=0; case $name in near*) BOTH_SIDES=0 AFTER_BLUR=1 FLOCK=1;; straight) STRAIGHT=1;; esac
    cd /src/ultratrack/follow; case $name in straight) ./link.sh neon /out/$name 0;; near) ./link.sh neon /out/$name 0;; near-plain) ./link.sh plain /out/$name 0;; measure|near-measure) ./link.sh neon /out/$name 0 1;; *-?) ./link.sh ${name%-*} /out/$name ${name#*-};; *) ./link.sh $name /out/$name;; esac
    arm-none-eabi-size -A /out/$name.elf | grep -E "text|state"
  done'
(cd "$root/work/follow" && sha256sum {plain,neon,neon-0,neon-1,measure,near,near-plain,near-measure,straight}.{bin,sym} && cd "$root/ultratrack/follow" && sha256sum * && cd "$root/measure" && sha256sum *.c) > "$root/work/follow/follow.sha256"    # ultratrack/sim/follow_arm.py checks it
