"""Makes the card files on the user's own computer, from Fujifilm's official update file and the recipes in builds/. The helper itself holds none of Fujifilm's firmware."""
import hashlib, json, os, struct

UPDATE_NAME = 'FWUP0010.DAT'
UPDATE_SIZE = 53543964
UPDATE_SHA = 'dd02ec5a862cf0e6f03a519a600ed99435efa442848249945b13ca6d78fabb25'
UPDATE_URL = 'https://dl.fujifilm-x.com/support/firmware/x-t2-441-c11o28bm/FWUP0010.DAT'
UPDATE_PAGE = 'https://www.fujifilm-x.com/global/support/download/firmware/cameras/x-t2/'
HEADER = 0x25c                                  # of the update file; behind it the flash contents, every byte inverted
PACKED = {'main': 0x230000, 'second': 0x440000}  # where in flash the two packed parts begin
BUILDS = ('trial', 'everyday')                  # builds/<name>.json: the write-locked build, and the ordinary one
NAMES = ('SHA256SUMS', 'ffboot.bin', 'ffsys.bin')
FFSYS_SHA = 'b1e52216d083b43b430b2abcb880ebf72ca055c0ff9623d23bc03bddcb539351'

class Bad(Exception):
    """A file is not what it has to be: stop."""

def sha(data):
    return hashlib.sha256(data).hexdigest()

from . import proof                             # needs Bad

def unpack(data, at):
    """A packed part: 20 bytes header, then runs of bytes (token below 128) or copies from what is already out."""
    size, packed = struct.unpack_from('<2I', data, at)
    out, pos, end = bytearray(), at + 20, at + packed
    while pos < end:
        token = data[pos]; pos += 1
        if token < 128:
            out += data[pos:pos + token]; pos += token
        else:
            back, n = (token & 127) << 4 | data[pos] >> 4, data[pos] & 15; pos += 1
            start = len(out) - back
            if not 0 < back <= len(out):
                raise Bad('unpacking failed')
            piece = bytes(out[start:start + n])
            while len(piece) < n:
                piece += piece
            out += piece[:n]
    if len(out) != size:
        raise Bad('unpacking failed')
    return bytes(out)

class Sources:
    """The decoded flash contents of the official update, and its two unpacked parts (unpacked when first asked for: some seconds)."""
    def __init__(self, update):
        if sha(update) != UPDATE_SHA:
            raise Bad('not the official 4.41 update file for the X-T2')
        self.have = {'flash': update[HEADER:].translate(bytes(range(255, -1, -1)))}

    def __getitem__(self, name):
        if name not in self.have:
            self.have[name] = unpack(self.have['flash'], PACKED[name])
        return self.have[name]

def build(recipe, sources):
    """One file from its list of steps: ['c', source, offset, length] copy, ['f', byte, length] fill, ['o', hex] our own bytes. Only the exact file that was packed comes out."""
    out = bytearray()
    for step in recipe['steps']:
        if step[0] == 'c':
            _, name, at, n = step
            piece = sources[name][at:at + n]
            if len(piece) != n:
                raise Bad('a recipe asks for something outside its source')
            out += piece
        elif step[0] == 'f':
            out += bytes([step[1]]) * step[2]
        elif step[0] == 'o':
            out += bytes.fromhex(step[1])
        else:
            raise Bad('unknown step in a recipe')
    if len(out) != recipe['size'] or sha(out) != recipe['sha256']:
        raise Bad('the finished file is not the one that was packed')
    return bytes(out)

class Builds:
    """The two builds: what their files are, at once, and the files themselves when Fujifilm's file is there (`sources`)."""
    def __init__(self, folder):
        self.sources, self.made, self.recipes = None, {}, {}
        for name in BUILDS:
            try:
                with open(os.path.join(folder, name + '.json'), encoding='utf-8') as f: one = json.load(f)
                if tuple(sorted(one)) != NAMES or one['ffsys.bin']['sha256'] != FFSYS_SHA: raise ValueError
                self.recipes[name] = one
            except (OSError, ValueError, KeyError, TypeError): raise Bad(f'builds/{name}.json is missing or damaged')

    def digest(self, name):
        """What a build is known by."""
        return self.recipes[name]['ffboot.bin']['sha256']

    def files(self, name):
        out = {}
        for n, one in self.recipes[name].items():
            if one['sha256'] not in self.made: self.made[one['sha256']] = build(one, self.sources)
            out[n] = self.made[one['sha256']]
        return out

    def whole(self, files):
        """Whether these are the files of a card, no more and no less."""
        return sorted(files) == sorted(NAMES)

    def largest(self, name):
        """How large a file of ours with this name can be; -1 if we have none."""
        return max((one['size'] for recipes in self.recipes.values() for n, one in recipes.items() if n.upper() == name.upper()), default=-1)

    def ours(self, name, data):
        """Whether a file with this name and content is one that the helper wrote, or the beginning of one: a copy that was cut off."""
        for recipes in self.recipes.values():
            for n, one in recipes.items():
                if n.upper() == name.upper():
                    if sha(data) == one['sha256']: return True
                    if self.sources and len(data) < one['size']:
                        if one['sha256'] not in self.made: self.made[one['sha256']] = build(one, self.sources)
                        if self.made[one['sha256']].startswith(data): return True
        return False

AUTO = {'backup': 'BACKUP.TXT', 'rescue': 'RESCUE.TXT', 'check': 'CHECK.TXT', 'install': 'INSTALL.TXT', 'remove': 'REMOVE.TXT', 'daily': None}       # autostart/<name>.json, and the file that says what the card is
LEAVE = ('check', 'daily')                      # the cards that have FFAUTO.BIN, the leave to start without the buttons

class Cards(Builds):
    """The cards of the automatic start (docs/sd-start.md). They know the files of the ordinary builds as ours too, and what the camera writes on them."""
    def __init__(self, folder, builds):
        self.sources, self.made, self.recipes, self.saved, self.own = None, {}, dict(builds.recipes), set(), {}
        for name, text in AUTO.items():
            want = sorted(NAMES + ((text,) if text else ()) + (('FFAUTO.BIN',) if name in LEAVE else ()))
            try:
                with open(os.path.join(folder, name + '.json'), encoding='utf-8') as f: one = json.load(f)
                if sorted(one) != want or one['ffsys.bin']['sha256'] != FFSYS_SHA: raise ValueError
                self.recipes[name] = self.own[name] = one
            except (OSError, ValueError, KeyError, TypeError): raise Bad(f'autostart/{name}.json is missing or damaged')
        if self.digest('daily') != builds.digest('everyday'): raise Bad('autostart/daily.json is of another version')

    def whole(self, files): return not files or any(sorted(files) == sorted(one) for one in self.own.values())

    def largest(self, name):
        return {'RESULT.TXT': 4096, 'FLASH1.BIN': proof.SIZE, 'FLASH2.BIN': proof.SIZE}.get(name.upper(), super().largest(name))

    def ours(self, name, data):
        """Also what our cards make the camera write. A whole copy of the flash that is not saved on the computer may be the only one: that is not ours to delete."""
        if name.upper() == 'RESULT.TXT':
            try: return not data or bool(proof.report(data))
            except Bad: return False
        if name.upper() in ('FLASH1.BIN', 'FLASH2.BIN'):
            if len(data) == proof.SIZE: return sha(data) in self.saved
            return len(data) % 0x8000 == 0 and (not data or bool(self.sources) and data[:0x38] == self.sources['flash'][:0x38])
        return super().ours(name, data)

def downloads():
    """The folders where a browser may put what is fetched."""
    home = os.path.expanduser('~'); out = [os.path.join(home, n) for n in ('Downloads', 'Nedlastinger')]
    try:
        with open(os.path.join(home, '.config', 'user-dirs.dirs'), encoding='utf-8') as f:
            for line in f:
                if line.startswith('XDG_DOWNLOAD_DIR="'): out.append(line.split('"')[1].replace('$HOME', home))
    except (OSError, UnicodeDecodeError): pass
    return list(dict.fromkeys(out))

class Finder:
    """Looks for the official update file, again and again; a file that was looked at is not read twice."""
    def __init__(self, folders): self.folders, self.seen = list(folders), {}

    def look(self):
        """(its contents or None, files with its name that are something else)."""
        wrong = []
        for folder in self.folders + downloads():
            try: names = sorted(os.listdir(folder))
            except OSError: continue
            for name in names:
                if not (name.upper().startswith('FWUP0010') and name.upper().endswith('.DAT')): continue
                path = os.path.join(folder, name)
                try:
                    s = os.stat(path); key = path, s.st_size, s.st_mtime_ns
                    if key not in self.seen and s.st_size == UPDATE_SIZE:
                        with open(path, 'rb') as f: data = f.read()
                        if sha(data) == UPDATE_SHA: return data, wrong
                    self.seen[key] = False
                except OSError: continue
                wrong.append(path)
        return None, list(dict.fromkeys(wrong))
