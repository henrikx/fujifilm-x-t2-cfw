#!/bin/bash
# Build work/fast/count.so, with which ultratrack/sim/fast.py counts instructions; without it, or when it is of another count.c, they are counted in Python, with the same result and several times as slow.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd); out=$root/work/fast; mkdir -p "$out"
gcc -O2 -Wall -Wextra -Werror -shared -fPIC "$root/ultratrack/sim/count.c" -o "$out/count.so.$$"; mv "$out/count.so.$$" "$out/count.so"
sha256sum < "$root/ultratrack/sim/count.c" | cut -d' ' -f1 > "$out/count.sha256"
