#!/usr/bin/env python3
"""What a camera scene really runs, written down (docs/checking.md): emulator/python.sh tools/checking/parts.py SCRIPT SCENE BUILD_FOLDER      SCRIPT: of ultratrack/emulator/

A stop at the entry of each of our functions, until it is reached the first time. They are answered here, below emulator/camera.py: the scene doesn't notice, and its lines are the same.
Behind them comes a line PARTS with the functions that were entered, the project's files that Python opened, and all functions there are.
"""
import atexit, json, os, runpy, sys, types
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
script, scene, build = sys.argv[1:]
opened = set()
def audit(event, args):
    if event == 'open' and isinstance(args[0], str): opened.add(os.path.abspath(args[0]))
sys.addaudithook(audit)

def symbols(folder, kinds):
    """{address: [module:name]}, by the linker's lists; no names that the assembler made."""
    found = {}
    for f in sorted(os.listdir(folder)):
        if f.endswith('.sym'):
            for line in open(os.path.join(folder, f)):
                at, kind, name = line.split()
                if kind in kinds and name[0] != '$': found.setdefault(int(at, 16) & ~1, []).append(f'{f[:-4]}:{name}')
    return found

class Board:
    """The emulator's board with stops of our own added to those asked for."""
    def __init__(s, board, waited):
        s._b, s._waited, s._asked, s._seen, s._event = board, waited, {0: [], 1: []}, set(), None
    def __getattr__(s, name): return getattr(s._b, name)
    def _place(s, core): s._b.instruction_points(core, list(set(s._asked[core]) | set(s._waited)))
    def instruction_points(s, core, addresses): s._asked[core] = list(addresses); s._place(core)
    def instruction_event(s): e, s._event = s._event, None; return e
    def run_window(s, end, quantum, pause_at_tick=None):
        while s._b.now < pause_at_tick:
            s._b.run_window(end, quantum, pause_at_tick=pause_at_tick); event = s._b.instruction_event()
            if not event: continue
            core, pc = event
            if pc in s._waited:
                s._seen.add(pc); s._waited.discard(pc)
                for k in (0, 1): s._place(k)
            if pc in s._asked[core]: s._event = event; return
            s._b.instruction_resume(core, pc)
    def run_until(s, tick, quantum):
        for k in (0, 1): s._place(k)
        s.run_window(sum(s._b.instructions) + 10 ** 12, quantum, pause_at_tick=tick)

if __name__ == '__main__':
    sys.path.insert(0, os.path.join(ROOT, 'emulator'))
    import camera
    real, known = camera.native().emulator.Board, symbols(build, 'Tt')
    class Boards:
        @staticmethod
        def open_camera(text): made.append(Board(real.open_camera(text), set(known))); return made[-1]
    made = []; camera.native = lambda: types.SimpleNamespace(emulator=types.SimpleNamespace(Board=Boards))
    def end():
        files = sorted({os.path.relpath(f, ROOT) for f in map(os.path.normpath, opened | {getattr(m, '__file__', None) or '/' for m in list(sys.modules.values())}) if f.startswith(ROOT + '/') and os.path.isfile(f)})
        names = lambda places: sorted(n for a in places for n in known[a])
        print('PARTS ' + json.dumps(dict(entered=names(set().union(*(b._seen for b in made))), files=[f for f in files if not f.startswith(('work/', 'firmware/', 'ref/'))], all=names(known), data=sorted({n.split(':')[1] for v in symbols(build, 'DRBV').values() for n in v}))), flush=True)
    atexit.register(end); sys.argv = [os.path.join(ROOT, 'ultratrack', 'emulator', script), scene, build]
    runpy.run_path(sys.argv[0], run_name='__main__')
