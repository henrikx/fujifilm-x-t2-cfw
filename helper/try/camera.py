"""A pretend X-T2 and a pretend card, to try the helper without either. The card is a folder; the camera knows the two builds by their sums, and shows what a camera should show. It runs no camera code, and no real drive is touched."""
import os, shutil, struct, sys, time
from xt2helper import card, drives, recipe

def exif(n, model='X-T2', firmware='4.41'):
    """A small JPEG with the EXIF of the camera."""
    entries = [(0x10f, 'FUJIFILM'), (0x110, model), (0x131, f'Digital Camera {model} Ver{firmware}')]; rest, out = b'', struct.pack('<H', len(entries))
    for tag, value in entries:
        value = value.encode() + b'\0'
        if len(value) <= 4: out += struct.pack('<HHI', tag, 2, len(value)) + value.ljust(4, b'\0'); continue
        out += struct.pack('<HHII', tag, 2, len(value), 8 + 6 + 12 * len(entries) + len(rest)); rest += value
    body = b'Exif\0\0II*\0' + struct.pack('<I', 8) + out + bytes(4) + rest
    return b'\xff\xd8\xff\xe1' + struct.pack('>H', len(body) + 2) + body + b'\xff\xda\0\2' + struct.pack('<I', n) * 50 + b'\xff\xd9'

class Camera:
    START = 2                                                       # seconds until the picture comes
    def __init__(self, folder, builds, model='X-T2', firmware='4.41', freezes=False):
        self.root, self.model, self.firmware, self.freezes = os.path.join(folder, 'card'), model, firmware, freezes
        self.digests = {builds.digest(n): n for n in recipe.BUILDS}; self.place, self.mounted, self.shots = 'table', False, 0
        self.on, self.running, self.since, self.note = False, 'fujifilm', 0, ''
        os.makedirs(os.path.join(self.root, 'DCIM', '101_FUJI')); self.put('DCIM/101_FUJI/DSCF0001.JPG', b'an old holiday picture'); self.put('letter.txt', b'something else')
    def put(self, name, data):
        path = os.path.join(self.root, *name.split('/')); os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f: f.write(data)
    def program(self):
        try: return self.digests.get(recipe.sha(card.read(self.root, 'ffboot.bin'))) if self.place == 'camera' else None
        except card.Gone: return None
    # the hands
    def move(self, to):
        if self.on and 'camera' in (to, self.place): self.note = 'Switch the camera off first.'; return
        self.place, self.mounted, self.note = to, False, ''
    def switch(self, held=()):
        self.note = ''
        if self.on and self.running == 'frozen': self.note = 'The switch does nothing: it is frozen.'; return
        self.on, self.since, self.running = not self.on, time.monotonic(), 'fujifilm'
        if self.on and set(held) >= {'dial', 'fn1'}:
            self.running = self.program() or 'fujifilm'
            if self.freezes and self.running != 'fujifilm': self.running = 'frozen'
    def battery(self): self.on = False; self.note = 'Battery out, and in again.'
    def ready(self): return self.on and self.running != 'frozen' and time.monotonic() - self.since > self.START
    def shoot(self):
        if not self.ready(): return
        if self.place != 'camera': self.note = 'No card in the camera.'; return
        self.shots += 1; self.put(f'DCIM/100_FUJI/DSCF{self.shots + 1000:04}.JPG', exif(self.shots, self.model, self.firmware)); self.note = f'Click! Picture {self.shots}.'
    def format(self):
        if not self.ready(): return
        if self.place != 'camera': self.note = 'No card in the camera.'; return
        shutil.rmtree(self.root); os.makedirs(os.path.join(self.root, 'DCIM', '100_FUJI')); self.note = 'The card is formatted.'
    # the computer, in the place of drives.system()
    def drives(self): return [drives.Drive('/pretend/card', 'Pretend card reader', '', 32000000000, '', 'FAT32', self.root if self.mounted else None)] if self.place == 'computer' else []
    def mount(self, d): self.mounted = True; return True
    def unmount(self, d): self.mounted = False; return True
