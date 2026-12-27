"""Runs ultratrack/scene/recompose.py inside Blender on the graphics card instead of the processor.

Kept apart from recompose.py on purpose: the store of results (ultratrack/sim/run_cache.py) takes that file's content into its keys.
"""
import os
import sys

import bpy

prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'HIP'
prefs.refresh_devices()
for d in prefs.devices:
    d.use = d.type == 'HIP' and 'Radeon RX' in d.name       # not the processor's own small graphics part
used = [d.name for d in prefs.devices if d.use]
if not used:
    raise SystemExit('no graphics card found, nothing rendered')
print('GPU', used, flush=True)

path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'recompose.py')
with open(path) as f:
    source = f.read()

def swap(old, new):
    global source
    if source.count(old) != 1:
        raise SystemExit(f'recompose.py has changed, expected once: {old!r}')
    source = source.replace(old, new)

def sequence(sc, out, n):
    """All pictures in one go. Rendered one by one, Blender hands all 8000 plants over anew for each, which takes longer than the picture."""
    sc.frame_start, sc.frame_end, sc.render.filepath = 1, n, os.path.join(out, 'part_####.png')
    bpy.ops.render.render(animation=True)
    for i in range(n):
        os.replace(os.path.join(out, f'part_{i + 1:04d}.png'), os.path.join(out, f'frame_{i:04d}.png'))

swap("sc.cycles.device = 'CPU'", "sc.cycles.device = 'GPU'")
loop = "    for i in range(len(rgb)):\n        path = os.path.join(out, f'frame_{i:04d}.png')\n"
swap(loop, "    sequence(sc, out, len(rgb))\n" + loop)
swap("        sc.render.filepath = path\n        bpy.ops.render.render(write_still=True)\n        img = ", "        img = ")
sys.path.insert(0, os.path.dirname(path))
exec(compile(source, path, 'exec'), {'__name__': '__main__', '__file__': path, 'sequence': sequence})
