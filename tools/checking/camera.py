"""The scenes of ultratrack/emulator/guide.sh in tools/check: which ones a change can touch, and all of them on a build for a camera (docs/checking.md).

Nothing is guessed: tools/checking/scenes.json says which functions of ours each scene entered and which files it opened (parts.py), and what every file was like then. A scene that
entered nothing of a changed file does what it did. What can't be tied to scenes this way counts for all of them.
"""
import collections, contextlib, fcntl, hashlib, json, os, re, shutil, sys, time
BUILT_WITH = 'emu-target/release-emulator/lib_native.so.patches'          # written by emulator/build-python.sh when all is built: the sum of the patches in it
FACTS = 'tools/checking/scenes.json'
# where the code of each part of a build comes from; the follower's is linked from several folders
PARTS = {'follower': ['ultratrack/follow/', 'arm/', 'ultratrack/square/', 'pixels/', 'measure/'], 'square': ['ultratrack/square/'], 'menu': ['menu/'], 'af_mode': ['afmode/'], 'pixels': ['pixels/'], 'early': ['all/', 'card/']}
EMULATOR = 'emulator/patches/', 'emulator/Containerfile', 'emulator/python.sh', 'emulator/source.sh', 'emulator/build-python.sh', 'ultratrack/emulator/guide.sh'
FOLDERS = 'emulator/', 'ultratrack/emulator/'          # with the scripts of the scenes
SCRIPTS = {'from_side': 'ours_short_search.py', 'between_scans': 'ours_short_search.py'}

def sha(data): return hashlib.sha256(data).hexdigest()
def read(path):
    with open(path, 'rb') as f: return f.read()
def scenes(root):
    """The names, as ultratrack/emulator/guide.sh itself lists them for a build with the long file."""
    guide = read(os.path.join(root, 'ultratrack/emulator/guide.sh')).decode(); names = re.search(r'\$\{SCENES:-([^$}]*)', guide)[1].split()
    return names + re.findall(r'^def (af_s_[a-z_]*)', read(os.path.join(root, 'ultratrack/emulator/single.py')).decode(), re.M)

def defined(name, text, assembler):
    """Whether the function is written out in this text; what the compiler adds to a name is off."""
    name = re.escape(name.split('.')[0])
    if assembler: return re.search(rf'^\s*{name}:', text, re.M) is not None
    return re.search(rf'^(?![ \t#/*]).*\b{name}\s*\((?:[^;{{]|\n)*\{{', text, re.M) is not None

def places(all_functions, shared, sources):
    """{file: [its functions]} for the files whose part in a scene is seen by the functions entered. Not: a header or included file, one that has no function left of its own (it is
    inside of others), and one with data that other files use. sources: {path: text}; shared: the names of such data."""
    where = collections.defaultdict(set)
    for full in all_functions:
        part, name = full.split(':', 1); folders = PARTS.get(part) or [f'mods/{part[4:]}/']
        for f, text in sources.items():
            if f.endswith(('.c', '.S')) and any(f.startswith(p) for p in folders) and defined(name, text, f.endswith('.S')): where[f].add(full)
    included = {os.path.basename(m) for f, t in sources.items() if f.endswith(('.c', '.S', '.h')) for m in re.findall(r'^\s*#\s*include\s*"([^"]+)"', t, re.M)}
    data = re.compile(r'^(?!extern|static|[ \t#/*]).*\b(?:' + '|'.join(map(re.escape, sorted(shared) or ['-'])) + r')\s*(?:\[|=|;|,)', re.M)
    return {f: sorted(n) for f, n in sorted(where.items()) if os.path.basename(f) not in included and not (f.endswith('.c') and data.search(sources[f]))}

class Facts:
    """For each file: which scenes a change in it can touch, by what they ran when it was recorded."""
    def __init__(s, data): s.data, s.scenes, s.where = data, data['scenes'], data['where']
    def touched(s, f):
        """The scenes for a changed file, and why."""
        every = sorted(s.scenes)
        by_file = sorted(n for n, d in s.scenes.items() if f in d['files'])
        if f in s.where:
            by_code = {n for n, d in s.scenes.items() if set(s.where[f]) & set(d['entered'])}
            return sorted(by_code | set(by_file)), 'its code'
        if by_file and f.startswith(FOLDERS): return by_file, 'their script'
        if f.startswith(FOLDERS) and f.endswith('.py') and f in s.data['files'] : return [], 'a script of no scene'
        return every, 'can\'t be tied to scenes'

def relevant(f, of_all):
    """Whether a file can play a part in a scene: what a build reads, and the emulator's."""
    if f.endswith('.md') or os.path.basename(f) == '.gitignore': return False
    return any(f == p or p.endswith('/') and f.startswith(p) for p in [*of_all, *FOLDERS])

def choose(root, files, of_all):
    """({scene: why}, {left out}, lines to say). files: all of the project's."""
    names, path = scenes(root), os.path.join(root, FACTS)
    try:
        with open(path) as f: data = json.load(f)
    except FileNotFoundError: return {n: 'nothing is recorded' for n in names}, [], [f'{FACTS} is missing: every scene (tools/check --record)']
    now = {f: sha(read(os.path.join(root, f))) for f in files if relevant(f, of_all)}; then = data['files']
    changed = sorted(f for f in set(now) | set(then) if now.get(f) != then.get(f))
    if not changed: return {}, names, [f'camera scenes: nothing of theirs has changed since they were recorded']
    facts, why, said = Facts(data), collections.defaultdict(list), []
    for f in changed:
        if f not in now or f not in then: hit, how = (sorted(facts.scenes), 'new or gone') if not (f.startswith(FOLDERS) and f.endswith('.py') and f not in then) else ([], 'a new script of the emulator')
        else: hit, how = facts.touched(f)
        said.append(f'  {f}: {"every scene" if len(hit) == len(facts.scenes) else ", ".join(hit) or "no scene"} ({how})')
        for n in hit: why[n].append(f)
    for n in names:
        if n not in facts.scenes: why[n].append('not recorded')
    left = [n for n in names if n not in why]
    return {n: ', '.join(why[n][:3]) + (' ...' if len(why[n]) > 3 else '') for n in names if n in why}, left, ['camera scenes, by what has changed since they were recorded:'] + said

def judge(check, folder, name, out):
    """One scene by ultratrack/emulator/guide.sh itself, Fujifilm's firmware alone included. (good, the lines it says)"""
    env = {'SCENES': name, 'GUIDE': out, 'JOBS': '1'} | ({'EMULATOR': os.path.abspath(os.environ['EMULATOR'])} if os.environ.get('EMULATOR') else {})
    code, text = check.program(['ultratrack/emulator/guide.sh', folder], env); lines = [l for l in text.splitlines() if l and not l.startswith('THE GUIDE') and not re.match('[0-9a-f]{64} ', l)]
    good = code == 0 and 'THE GUIDE: all good' in text and any(re.match(rf'\S+ {re.escape(name)}: (good|presses stop working)', l) for l in lines)
    return good, lines or [f'no answer, exit {code}: ' + text[-300:]]

def missing(check):
    """What no scene can do without and tools/check can't make: one line, or None."""
    emulator = os.environ.get('EMULATOR') or check.shared; patches = os.path.join(check.tree, 'emulator', 'patches'); summed = os.path.join(emulator, BUILT_WITH)
    if not os.path.isfile(os.path.join(check.tree, 'firmware/4.41/FWUP0010.DAT')): return "Fujifilm's update file firmware/4.41/FWUP0010.DAT is not there"
    if not os.path.isfile(os.path.join(emulator, 'emu-target/release-emulator/lib_native.so')): return f'no emulator in {emulator}: emulator/build-python.sh'
    now = sha(b''.join(read(os.path.join(patches, f)) for f in sorted(os.listdir(patches)) if f.endswith('.patch')))
    if not os.path.isfile(summed) or read(summed).decode().split()[:1] != [now]: return f'the emulator in {emulator} is not built with the patches of this tree: emulator/build-python.sh, or EMULATOR=FOLDER with one that is'
    image = os.environ.get('EMULATOR_IMAGE') or 'localhost/fuji-emulator'
    if not any(i.startswith(image + ' ') for i in check.images): return f'no image {image}: emulator/build-python.sh'

def ready(check, *builds):
    """Makes what the scenes read besides the build they judge. False, with the reason said, if they can't run."""
    why = missing(check)
    if why: print('FAILED: no camera scene can run. ' + why); return False
    if check.build([*check.table['scenes'].get('needs', []), *builds]): print('FAILED: no camera scene can run without that build'); return False
    return True

def not_begun(folder):
    """The error of a scene that stopped before the camera did anything, from its log; None if it ran."""
    for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
        lines = [l for l in read(os.path.join(folder, f)).decode(errors='replace').splitlines() if l.strip()] if f.endswith('.txt') else []
        if lines and lines[0].startswith('Traceback '): return next((l for l in lines[1:] if l[0] != ' '), lines[-1])[:300]

def key(check, folder, name, data):
    """All that the outcome depends on: the build, the scene's scripts, the emulator, the firmware."""
    own = set(data['scenes'][name]['files']) if data and name in data['scenes'] else set()
    if not own or any(check.content.get(f) != data['files'].get(f, check.content.get(f)) for f in own): own |= {f for f in check.now if f.endswith('.py') and not f.startswith(('docs/', 'tests/', 'tools/', 'helper/', 'ultratrack/tests/'))}          # a changed script may use another one now
    files = sorted(own | {f for f in check.now if f in EMULATOR or f.startswith(EMULATOR[0])})
    module = os.path.join(os.environ.get('EMULATOR') or os.path.join(check.shared), 'emu-target/release-emulator/lib_native.so'); place = os.path.join(check.tree, folder)
    built = {f: sha(read(os.path.join(place, f))) for f in sorted(os.listdir(place)) if f.endswith(('.bin', '.sym'))}
    return sha(json.dumps([name, built, {f: check.content.get(f) for f in files}, sha(read(module)), sha(read(os.path.join(check.tree, 'firmware/4.41/FWUP0010.DAT'))), check.images]).encode())

def run(check, folder, names, fresh=False):
    """[scenes that are wrong]. fresh: nothing remembered is used."""
    kept = os.path.join(check.memory, 'camera scenes.json'); known = {}
    with contextlib.suppress(FileNotFoundError, ValueError): known = json.loads(read(kept))
    data = json.loads(read(os.path.join(check.tree, FACTS))) if os.path.exists(os.path.join(check.tree, FACTS)) else None
    keys = {n: key(check, folder, n, data) for n in names}; before = [] if fresh else [n for n in names if keys[n] in known]; wrong, shown, cannot, new = [], {}, [], {}
    if before: print(f'camera scenes good before on the same build: {len(before)}, not run again (--fresh runs them)', flush=True)
    base = f'work/emu-out/scenes-{os.getpid()}'; os.makedirs(os.path.join(check.tree, base))
    def one(name):
        if cannot: return
        began = time.time(); good, lines = judge(check, folder, name, f'{base}/{name}'); why = None if good else not_begun(os.path.join(check.tree, base, name))
        with check.lock:
            if why: cannot.append(f'{name} did not even begin: {why}'); return
            check.say('ok' if good else 'FAILED', time.time() - began, lines[-1]); shown[name] = lines
            if good: new[keys[name]] = name
            else: wrong.append(name)
    try: check.workers([(1, lambda n=n: one(n)) for n in names if n not in before])
    finally:
        logs = os.path.join(check.home, 'camera', check.name); shutil.rmtree(logs, ignore_errors=True); os.makedirs(logs)       # what each did, to look at
        for n in os.listdir(os.path.join(check.tree, base)):
            for f in os.listdir(os.path.join(check.tree, base, n)):
                if f.endswith('.txt'): shutil.copy(os.path.join(check.tree, base, n, f), logs)
        shutil.rmtree(os.path.join(check.tree, base), ignore_errors=True)
        os.makedirs(check.memory, exist_ok=True)
        with open(kept + '.lock', 'w') as turn:                                    # another worktree's check may have written since
            fcntl.flock(turn, fcntl.LOCK_EX); known = {}
            with contextlib.suppress(FileNotFoundError, ValueError): known = json.loads(read(kept))
            with open(kept + '.new', 'w') as f: json.dump(dict(list((known | new).items())[-2000:]), f)
            os.replace(kept + '.new', kept)
    check.not_judged = bool(cannot)
    if cannot: print('FAILED: the camera scenes were stopped, this says nothing about the build. ' + cannot[0]); return list(names)
    for n in wrong: print(f'\n---- camera scene {n}\n' + '\n'.join(l[:300] for l in shown[n]))
    return wrong

def other_tree(check, folder, given, names, others):
    """Why the scenes of this tree are not those for this build, or None. given: by --root; others: {worktree: its scenes}."""
    made = os.path.join(folder, 'mod-sources.sha256'); lines = [l.split() for l in read(made).decode().splitlines() if l.strip()] if os.path.isfile(made) else []
    strange = sorted({f for h, f in lines if check.content.get(f) != h})
    if strange: return f'the build has other mods than {check.root} ({", ".join(strange[:3])}): --root WORKTREE, the one it was built in, as it was then'
    more = {t: sorted(set(have) - set(names)) for t, have in others.items() if set(have) - set(names)}
    if more and not given: t = max(more, key=lambda t: len(more[t])); return f'{check.root} has not all scenes, {t} also has {" ".join(more[t])}: say with --root WORKTREE where the build is from'

def on_build(check, given, named=False, others={}):
    """tools/check --camera FOLDER: every scene on the very file that goes to the camera, nothing remembered."""
    began, place = time.time(), os.path.realpath(given); file = os.path.join(place, 'ffboot.bin')
    if not os.path.isfile(file): print(f'{given}: no ffboot.bin there'); return 1
    names = scenes(check.tree); why = other_tree(check, place, named, names, others)
    if why: print('FAILED: nothing was run. ' + why); return 1
    if not ready(check): return 1
    print(f'the {len(names)} scenes of {check.root}'); was = sha(read(file)); copy = f'work/emu-out/camera-{os.getpid()}/{os.path.basename(place)}'
    shutil.copytree(place, os.path.join(check.tree, copy)); print(f'{was}  {file}', flush=True)
    try:
        if len(read(file)) != 262144: names = [n for n in names if not n.startswith('af_s_')]; print('no long file: the scenes af_s_... are not for this build')
        wrong = run(check, copy, names, fresh=True)
    finally: shutil.rmtree(os.path.join(check.tree, os.path.dirname(copy)), ignore_errors=True)
    if sha(read(file)) != was: print('FAILED: the file was written meanwhile'); return 1
    if check.not_judged: return 1
    print(f'\n{"FAILED: " + str(len(wrong)) + " of " + str(len(names)) if wrong else "All good: " + str(len(names))} camera scenes on {was[:16]}, {time.time() - began:.0f} s'); return int(bool(wrong))

def record(check, folder, of_all, root):
    """tools/check --record: runs every scene once with stops at our functions and writes down what it ran."""
    names, found, bad = scenes(check.tree), {}, []; env = {'EMULATOR': os.path.abspath(os.environ['EMULATOR'])} if os.environ.get('EMULATOR') else {}
    def one(name):
        began = time.time(); code, text = check.program(['emulator/python.sh', 'tools/checking/parts.py', SCRIPTS.get(name, 'guide.py'), name, folder], env)
        line = next((l for l in text.splitlines() if l.startswith('PARTS ')), None); good = code == 0 and line
        with check.lock:
            check.say('ok' if good else 'FAILED', time.time() - began, 'recorded ' + name)
            if good: found[name] = json.loads(line[6:])
            else: bad.append(name); print(text[-500:])
    check.workers([(1, lambda n=n: one(n)) for n in names])
    if bad: print('nothing is written: ' + ', '.join(bad)); return 1
    first = next(iter(found.values())); texts = {f: read(os.path.join(check.tree, f)).decode(errors='replace') for f in check.content if relevant(f, of_all) and f.endswith(('.c', '.S', '.h'))}
    data = dict(where=places(first['all'], first['data'], texts), files={f: h for f, h in check.content.items() if relevant(f, of_all)}, scenes={n: dict(entered=found[n]['entered'], files=found[n]['files']) for n in names})
    with open(os.path.join(root, FACTS), 'w') as f: json.dump(data, f, indent=0, sort_keys=True); f.write('\n')
    print(f'{FACTS}: {len(names)} scenes, {len(first["all"])} functions in {len(data["where"])} files'); return 0
