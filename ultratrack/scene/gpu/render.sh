#!/bin/bash
# Renders a job list (the JSON that ultratrack/sim/scene3d.py hands to recompose.py) on the graphics card.
#   ultratrack/scene/gpu/render.sh JOBS.json
# Once before: podman build -t localhost/fuji-blender-gpu ultratrack/scene/gpu
# Uses the files of the installed Blender Flatpak, so the version is the same as on the processor. No network.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
jobs=$(realpath "$1")
blender=$(flatpak info -l org.blender.Blender)/files/blender
exec podman run --rm --network none --security-opt label=disable --device /dev/kfd --device /dev/dri \
    -v "$blender:/blender:ro" -v "$root:$root:ro" -v "$root/work/scene3d:$root/work/scene3d" -w /tmp \
    localhost/fuji-blender-gpu nice /blender/blender --background --factory-startup --disable-autoexec -t 4 \
    --python-exit-code 1 --python "$root/ultratrack/scene/gpu/on_gpu.py" -- "$jobs"
