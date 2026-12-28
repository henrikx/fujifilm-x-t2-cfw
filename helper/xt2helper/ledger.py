"""mine/autostart.json: what has been proven on the way to the automatic start. Each proof is sealed together with those before it, and its files are looked at again every time: a changed, missing or added line closes everything behind it. The files are named from mine/, so that the helper's folder can be moved.
The seal stops mistakes and simple edits. It is no lock against somebody who takes the script apart."""
import hashlib, hmac, json, os
FIRST = ('backup', 'rescue', 'check')               # all of them before the install card
LATER = ('after', 'normal', 'daily')                # `after`: the check card says that the start is installed. That is proof enough, however it came there
KEY = b'xt2-helper autostart, form 1'

def digest(path):
    h = hashlib.sha256()
    try:
        with open(path, 'rb') as f:
            for part in iter(lambda: f.read(1 << 20), b''): h.update(part)
    except OSError: return None
    return h.hexdigest()

class Ledger:
    def __init__(self, folder):
        self.folder, self.path = folder, os.path.join(folder, 'autostart.json')
        self.proofs, self.notes = {}, {}
        self.seen = {}                          # {(path, size, time): sum}: the copy of the flash is large, and it is asked for often
        self.spoiled = False                    # there is a file, but it can't be trusted
        try:
            with open(self.path, encoding='utf-8') as f: read = json.load(f)
            if not isinstance(read['proofs'], dict) or not isinstance(read['notes'], dict) or not hmac.compare_digest(read['seal'], self.seal('notes', read['notes'], '')): raise ValueError
            self.proofs, self.notes = read['proofs'], read['notes']
        except FileNotFoundError: self.spoiled = any(n.startswith(('backup-', 'RESULT-')) or n == 'rescue.jpg' for n in os.listdir(folder)) if os.path.isdir(folder) else False      # deleted, but what it was about is still there
        except (OSError, ValueError, KeyError, TypeError, AttributeError): self.spoiled = True

    def digest(self, path):
        path = os.path.join(self.folder, path)
        try: s = os.stat(path)
        except OSError: return None
        key = path, s.st_size, s.st_mtime_ns
        if key not in self.seen: self.seen[key] = digest(path)
        return self.seen[key]

    @staticmethod
    def seal(name, facts, before):
        return hmac.new(KEY, json.dumps([name, facts, before], sort_keys=True).encode(), hashlib.sha256).hexdigest()

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path + '.new', 'w', encoding='utf-8') as f:
            json.dump({'proofs': self.proofs, 'notes': self.notes, 'seal': self.seal('notes', self.notes, '')}, f, indent=1)
            f.flush(); os.fsync(f.fileno())
        os.replace(self.path + '.new', self.path)

    def note(self, name, *value):
        """Read a note, or write it when there is a value."""
        if value: self.notes[name] = value[0]; self.save()
        return self.notes.get(name)

    def holds(self, chain):
        """The names of the proofs that hold, in order, up to the first that does not."""
        out, before = [], ''
        for name in chain:
            one = self.proofs.get(name)
            try:
                facts = one['facts']
                if not hmac.compare_digest(one['seal'], self.seal(name, facts, before)): break
                if any(self.digest(path) != want for path, want in facts['files'].items()): break
            except (TypeError, KeyError, AttributeError): break
            out.append(name); before = one['seal']
        return out

    def all(self, chain, upto=None):
        names = chain[:chain.index(upto) + 1] if upto else chain
        return self.holds(chain)[:len(names)] == list(names)

    def facts(self, name):
        """The facts of a proof that holds, else {}."""
        return self.proofs[name]['facts'] if any(name in self.holds(c) for c in (FIRST, LATER)) else {}

    def paths(self, name): return sorted(os.path.join(self.folder, p) for p in self.facts(name).get('files', ()))

    def prove(self, name, files=(), **facts):
        """Only possible when everything before holds. What came after is forgotten."""
        chain = FIRST if name in FIRST else LATER
        k = chain.index(name)
        if self.holds(chain)[:k] != list(chain[:k]): raise RuntimeError(f'{name} before its time')
        facts['files'] = {os.path.relpath(path, self.folder).replace(os.sep, '/'): digest(path) for path in files}
        if None in facts['files'].values(): raise OSError('a file of the proof is missing')
        before = self.proofs[chain[k - 1]]['seal'] if k else ''
        self.drop(name)
        self.proofs[name] = {'facts': facts, 'seal': self.seal(name, facts, before)}
        self.save()

    def drop(self, name):
        """This proof and all behind it."""
        for chain in (FIRST, LATER):
            if name in chain:
                for n in chain[chain.index(name):]: self.proofs.pop(n, None)
        self.save()
