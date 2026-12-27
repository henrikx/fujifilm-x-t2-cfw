"""Finished runs, the pictures they were made from, frozen copies of the code, and the places in the queue, for sim/versus.py.

Everything lies in work/cache (FUJI_CACHE in the environment: elsewhere) and can be deleted at any time.
  code/ID/      sim and scene as they were (ID: hash of all their files); runs use these, so editing a file never mixes two versions
  frames/KEY.npy, runs.db    pictures; and per scene its truth and readings, per run what the version reported
  slots/N       lock files: a worker holds one while it works, whoever started it, so the project never runs more than SLOTS at once
A key is a hash of all that a result depends on. When in doubt it differs: running again costs seconds, a wrong hit a wrong decision.
"""
import ast, contextlib, fcntl, hashlib, io, json, os, pickle, platform, shutil, sqlite3, subprocess, tarfile, tempfile, time, zlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.environ.get('FUJI_PROJECT') or os.path.dirname(os.path.dirname(HERE))       # set when this runs from a frozen copy
CODE = os.path.join(PROJECT, 'ultratrack')     # sim/ and scene/ are below it, and names of files are from here
ROOT = os.environ.get('FUJI_CACHE') or os.path.join(PROJECT, 'work', 'cache')
SLOTS = 8
LIMIT, SPARE = 30e9, 60e9       # bytes of pictures kept; and none while the disk has less than this left
FOLDERS = 'sim', 'sim/rebuild', 'scene'
FIRMWARE = 'seg_060000.bin', 'seg_230000.bin', 'seg_440000.bin', 'seg_820000.bin', 'full_inv.bin'
DATA_IN = 'sim/', 'scene/', 'work/', 'firmware/'       # where DATA_FILES may lie: a frozen copy has the first two and links to the others
FORMAT = 1                      # of what is stored here

def digest(*parts):
    """Hash of values: the same only for the same values in the same order."""
    h = hashlib.sha256()
    for p in parts:
        b = p if isinstance(p, (bytes, memoryview)) else json.dumps(p, sort_keys=True).encode()
        h.update(b'%s%d:' % (b'b' if isinstance(p, (bytes, memoryview)) else b'j', len(b)))
        h.update(b)
    return h.hexdigest()[:40]

_files = {}
def file_hash(path):
    st = os.stat(path)
    k = os.path.realpath(path), st.st_mtime_ns, st.st_ctime_ns, st.st_size, st.st_ino
    if k not in _files:
        with open(path, 'rb') as f:
            _files[k] = hashlib.file_digest(f, 'sha256').hexdigest()
    return _files[k]

def engine(work=None):
    """What every result depends on besides the code: the firmware's files, Unicorn, numpy, Python and the processor."""
    import unicorn
    work = work or os.path.join(PROJECT, 'work')
    lib = [os.path.join(d, f) for d, _, fs in os.walk(os.path.dirname(unicorn.__file__)) for f in fs if '.so' in f]
    with open('/proc/cpuinfo') as f:
        cpu = next((l.split(':')[1].strip() for l in f if l.startswith('model name')), '')
    return digest(FORMAT, [file_hash(os.path.join(work, f)) for f in FIRMWARE], unicorn.__version__, sorted(map(file_hash, lib)),
                  np.__version__, platform.python_version(), cpu)

# --- code ------------------------------------------------------------------------------------------

def declared(tree, files):
    """Data files that these Python files say they read, below `tree`: DATA_FILES = 'sim/limits.json', 'work/table.npy' at the top of a module."""
    out = set()
    for path in files:
        with open(path) as f:
            text = f.read()
        for n in ast.parse(text).body if 'DATA_FILES' in text else ():
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'DATA_FILES' for t in n.targets):
                try:
                    names = ast.literal_eval(n.value)
                except ValueError:
                    names = None
                if not isinstance(names, (tuple, list)) or not all(isinstance(x, str) and os.path.normpath(x) == x and x.startswith(DATA_IN) for x in names):
                    raise ValueError(f'{path}: DATA_FILES must be a tuple of plain names below {", ".join(DATA_IN)}')
                out.update(names)
    return sorted(out)

def _python_files(folder):
    return [os.path.join(d, f) for d in FOLDERS if os.path.isdir(os.path.join(folder, d))
            for f in sorted(os.listdir(os.path.join(folder, d))) if f.endswith(('.py', '.json'))]

def freeze(folder=CODE):
    """Path of a frozen copy of the code in `folder`."""
    data = {}
    for f in _python_files(folder):
        with open(os.path.join(folder, f), 'rb') as h:
            data[f] = h.read()
    for f in declared(folder, [os.path.join(folder, f) for f in data if f.endswith('.py')]):
        if f.startswith(DATA_IN[:2]) and f not in data and os.path.exists(os.path.join(folder, f)):
            with open(os.path.join(folder, f), 'rb') as h:
                data[f] = h.read()
    out = os.path.join(ROOT, 'code', digest(*(x for f, b in data.items() for x in (f, b)))[:16])
    if not os.path.isdir(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        tmp = tempfile.mkdtemp(dir=os.path.dirname(out))
        for f, b in data.items():
            os.makedirs(os.path.dirname(os.path.join(tmp, 'ultratrack', f)), exist_ok=True)
            with open(os.path.join(tmp, 'ultratrack', f), 'wb') as h:
                h.write(b)
        for link in ('work', 'firmware'):
            os.symlink(os.path.join(PROJECT, link), os.path.join(tmp, link))             # for the code, which looks beside ultratrack/
            os.symlink(os.path.join(PROJECT, link), os.path.join(tmp, 'ultratrack', link))        # for DATA_FILES
        try:
            os.rename(tmp, out)
        except OSError:                 # someone else was first
            shutil.rmtree(tmp)
    os.utime(out)
    return os.path.join(out, 'ultratrack')

def checkout(commit):
    """Path of a frozen copy of the code at a git commit."""
    tar = subprocess.run(['git', '-C', PROJECT, 'archive', commit + ':ultratrack', 'sim', 'scene'], check=True, capture_output=True).stdout
    os.makedirs(ROOT, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp, tarfile.open(fileobj=io.BytesIO(tar)) as t:
        t.extractall(tmp, filter='data')
        return freeze(tmp)

def closure(tree, *entries, without=()):
    """{module: file} of all modules of the tree that these import, also inside functions."""
    out, todo = {}, list(entries)
    while todo:
        m = todo.pop()
        path = next((p for p in (os.path.join(tree, d, m + '.py') for d in ('sim/rebuild', 'sim', 'scene')) if os.path.exists(p)), None)
        if m in out or m in without or not path:
            continue
        out[m] = path
        with open(path) as f:
            for n in ast.walk(ast.parse(f.read())):
                todo += [a.name.split('.')[0] for a in n.names] if isinstance(n, ast.Import) else [n.module.split('.')[0]] if isinstance(n, ast.ImportFrom) and n.module else []
    return out

def code_hash(tree, *entries, without=()):
    """Of these modules, all they import, and the data files they declare (one that is not there counts as that)."""
    files = closure(tree, *entries, without=without)
    data = [(f, os.path.join(tree, f)) for f in declared(tree, files.values())]
    return digest(*sorted((m, file_hash(p)) for m, p in files.items()), *(['data', f, file_hash(p) if os.path.exists(p) else None] for f, p in data))

# --- the queue -------------------------------------------------------------------------------------

@contextlib.contextmanager
def slot(n=SLOTS):
    """One of the project's places to work. Waits until one is free; the system frees it when the process ends in any way."""
    folder = os.path.join(ROOT, 'slots')
    os.makedirs(folder, exist_ok=True)
    files = [open(os.path.join(folder, str(k)), 'a') for k in range(n)]
    try:
        for f in files:
            with contextlib.suppress(BlockingIOError):
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
        else:
            f = files[os.getpid() % n]
            fcntl.flock(f, fcntl.LOCK_EX)
        yield int(os.path.basename(f.name))
    finally:
        for f in files:
            f.close()

# --- results ---------------------------------------------------------------------------------------

class Store:
    """scenes: key -> (hash of everything a version gets to see, the parts of the scene). runs: key -> what the version reported."""
    def __init__(s, root=None):
        s.root = root or ROOT
        os.makedirs(os.path.join(s.root, 'frames'), exist_ok=True)
        s.db = sqlite3.connect(os.path.join(s.root, 'runs.db'), timeout=120, isolation_level=None, check_same_thread=False)
        s.db.execute('pragma journal_mode=wal')
        for t in ('scenes', 'runs'):
            s.db.execute(f'create table if not exists {t} (key text primary key, value blob, made real, used real)')

    def get(s, table, key):
        r = s.db.execute(f'select value from {table} where key = ?', (key,)).fetchone()
        return pickle.loads(zlib.decompress(r[0])) if r else None

    def put(s, table, key, value):
        now = time.time()
        s.db.execute(f'insert or replace into {table} values (?, ?, ?, ?)', (key, zlib.compress(pickle.dumps(value), 1), now, now))

    def file_hash(s, path):
        """file_hash() that is remembered for as long as the file is untouched: the renders are large."""
        st = os.stat(path)
        k = digest('file', os.path.realpath(path), st.st_mtime_ns, st.st_ctime_ns, st.st_size, st.st_ino)
        h = s.get('scenes', k)
        if h is None:
            h = file_hash(path)
            s.put('scenes', k, h)
        return h

    def frames(s, key):
        return os.path.join(s.root, 'frames', key + '.npy')

    def has_frames(s, key):
        try:
            os.utime(s.frames(key))     # used now
            return True
        except FileNotFoundError:
            return False

    def put_frames(s, key, images):
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(s.frames(key)), suffix='.part')
        with os.fdopen(fd, 'wb') as f:
            np.save(f, images)
        os.replace(tmp, s.frames(key))

    def clean(s, limit=LIMIT, spare=SPARE, keep=600):
        """Delete the pictures used longest ago until `limit` bytes are left, and more while the disk has less than `spare` free.
        What was used in the last `keep` seconds stays. Results stay too: they are small. Returns the number deleted."""
        now, files, gone = time.time(), [], 0
        for f in os.scandir(os.path.join(s.root, 'frames')):
            with contextlib.suppress(FileNotFoundError):
                files.append((f.stat().st_mtime, f.stat().st_size, f.path))
        total, free = sum(n for _, n, _ in files), shutil.disk_usage(s.root).free
        for used, n, path in sorted(files):
            if total <= limit and free >= spare or now - used < keep:
                break
            with contextlib.suppress(FileNotFoundError):
                os.unlink(path)
            total, free, gone = total - n, free + n, gone + 1
        code = os.path.join(s.root, 'code')
        for f in os.scandir(code) if os.path.isdir(code) else ():
            if now - f.stat().st_mtime > 14 * 86400:
                shutil.rmtree(f.path)
        return gone
