"""What is on a card, and putting our files there. Never formats. Deletes only files whose names and contents are the helper's own."""
import os, shutil
from .recipe import sha

class Gone(Exception):
    """The card was taken out, or does not take or give what it should."""
class Foreign(Exception):
    """Files that are not ours are in the way: args[0] lists them."""
class Full(Exception):
    """args: bytes needed, bytes free."""

SYSTEM = {'SYSTEM VOLUME INFORMATION', '.SPOTLIGHT-V100', '.FSEVENTSD', '.TRASHES', '.TEMPORARYITEMS', '.DS_STORE', '$RECYCLE.BIN', '.METADATA_NEVER_INDEX', 'INDEXERVOLUMEGUID', 'WPSETTINGS.DAT'}
ORDER = ('ffsys.bin', 'SHA256SUMS', 'ffboot.bin', 'FFAUTO.BIN')         # the program itself comes last, and behind it only the leave to start it without the buttons
ROOM = 4 << 20

def junk(name):
    return name.upper() in SYSTEM or name.startswith('._') or name.startswith('.Trash')

def listing(root):
    """{path from the root with /: bytes} of all files, without what computers leave on cards. Empty folders do not count."""
    out = {}
    def fail(error): raise Gone(str(error))
    if not os.path.isdir(root): raise Gone('not mounted')
    for folder, folders, files in os.walk(root, onerror=fail):
        folders[:] = [f for f in folders if not junk(f)]
        for name in files:
            if not junk(name):
                path = os.path.join(folder, name)
                try: out[os.path.relpath(path, root).replace(os.sep, '/')] = os.lstat(path).st_size
                except OSError as e: raise Gone(str(e))
    return out

def read(root, name, most=-1):
    try:
        with open(os.path.join(root, *name.split('/')), 'rb') as f: return f.read(most)
    except OSError as e: raise Gone(str(e))

def fresh(root, name):
    """The same, past the computer's own memory of the file where the system allows it."""
    try:
        with open(os.path.join(root, name), 'rb', buffering=0) as f:
            if hasattr(os, 'posix_fadvise'): os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            else:
                try: import fcntl; fcntl.fcntl(f.fileno(), 48, 1)               # macOS: F_NOCACHE
                except ImportError: pass
            return b''.join(iter(lambda: f.read(1 << 20), b''))
    except OSError as e: raise Gone(str(e))

def sort(root, builds):
    """(names of ours, by content; the camera's own pictures and films; everything else)."""
    ours, pictures, foreign = [], [], []
    for name, size in listing(root).items():
        if name.upper().startswith('DCIM/'): pictures.append(name)
        elif '/' not in name and size <= builds.largest(name) and builds.ours(name, read(root, name)): ours.append(name)
        else: foreign.append(name)
    return ours, pictures, foreign

def flush(path):
    if os.name == 'nt': return
    fd = os.open(path, os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)

def write(root, builds, files, room=0):
    """The files on the card, and none of ours besides. Pictures stay; anything else that is not ours stops it before a byte is changed. room: bytes that the camera will need."""
    if not builds.whole(files): raise ValueError('only the files of one of our cards go on a card')
    ours, _, foreign = sort(root, builds)
    if foreign: raise Foreign(foreign)
    try: free = shutil.disk_usage(root).free + sum(listing(root)[n] for n in ours)
    except OSError as e: raise Gone(str(e))
    need = sum(map(len, files.values())) + room + ROOM
    if free < need: raise Full(need, free)
    try:
        for name in ours: os.remove(os.path.join(root, name))
        flush(root)
        for name in sorted(files, key=lambda n: (ORDER.index(n) if n in ORDER else -1, n)):
            with open(os.path.join(root, name), 'wb') as f:
                f.write(files[name]); f.flush(); os.fsync(f.fileno())
        flush(root)
    except OSError as e: raise Gone(str(e))
    check(root, builds, files)

def check(root, builds, files):
    """Reads everything back. Gone if one byte is wrong, or if something is there that should not be."""
    for name, data in files.items():
        if fresh(root, name) != data: raise Gone(f'{name} was not read back as it was written')
    ours, _, foreign = sort(root, builds)
    if foreign or sorted(n.upper() for n in ours) != sorted(n.upper() for n in files): raise Gone('the card holds something else than what was written')
