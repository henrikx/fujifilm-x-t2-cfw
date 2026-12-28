"""A pretend X-T2 and two pretend cards (or one), to try the helper without either. The cards are folders; the camera knows the card files by their sums, and shows what a camera should show. It runs no camera code, and no real drive is touched."""
import os, random, shutil, struct, sys, time
from xt2helper import card, drives, proof, recipe

def exif(n, model='X-T2', firmware='4.41', serial='PRETEND1'):
    """A small JPEG with the EXIF of the camera."""
    entries = [(0x10f, 'FUJIFILM'), (0x110, model), (0x131, f'Digital Camera {model} Ver{firmware}')]; rest, out = b'', struct.pack('<H', len(entries) + 1)
    for tag, value in entries:
        value = value.encode() + b'\0'
        if len(value) <= 4: out += struct.pack('<HHI', tag, 2, len(value)) + value.ljust(4, b'\0'); continue
        out += struct.pack('<HHII', tag, 2, len(value), 8 + 18 + 12 * len(entries) + len(rest)); rest += value
    at = 8 + 18 + 12 * len(entries) + len(rest); out += struct.pack('<HHII', 0x8769, 4, 1, at); rest += struct.pack('<HHHII', 1, 0xa431, 2, len(serial) + 1, at + 18) + bytes(4) + serial.encode() + b'\0'
    body = b'Exif\0\0II*\0' + struct.pack('<I', 8) + out + bytes(4) + rest
    return b'\xff\xd8\xff\xe1' + struct.pack('>H', len(body) + 2) + body + b'\xff\xda\0\2' + struct.pack('<I', n) * 50 + b'\xff\xd9'

def flash(stock):
    """All 64 MB of the pretend camera: Fujifilm's firmware, and made-up adjustments, of which two places are empty."""
    r = random.Random(1); noise = lambda n: r.getrandbits(8 * n).to_bytes(n, 'little'); out = bytearray(b'\xff' * proof.SIZE); out[:len(stock)] = stock
    out[proof.MARK:proof.MARK + 2] = b'\xaa\xaa'; a = proof.ADJUSTMENTS; out[a:a + 0x200000] = noise(0x200000); out[a + 0x202:a + 0x204] = b'\x55\xaa'
    for at, n in (0x50000, 0x10000), (0x110000, 0xa0000): out[a + at:a + at + n] = b'\xff' * n
    return out

LETTERS = {'green': 'GOOD', 'green_gap': 'GOOD', 'red': 'NO', 'red_blink': 'ERROR', 'green_red': 'BATT'}
SAYS = {'STOCK': 'blink1', 'SD-ON': 'blink2', 'SDOFF': 'blink3', 'HALF': 'blink4', 'OTHER': 'red_fast'}
class Camera:
    START, WORK = 2, 3                                              # seconds until the picture comes, and that a card of the automatic start works
    def __init__(self, folder, builds, model='X-T2', firmware='4.41', freezes=False, cards=None, stock=None, state='STOCK', rom=True, one=False):
        self.one = one; self.stock, self.state, self.rom, self.wrote, self.second = stock, state, rom, [], os.path.join(folder, 'second'); os.makedirs(self.second)
        self.root, self.model, self.firmware, self.freezes = os.path.join(folder, 'card'), model, firmware, freezes
        self.digests = {cards.digest(n): n for n in recipe.AUTO} if cards else {}; self.digests.update({builds.digest(n): n for n in recipe.BUILDS}); self.place, self.mounted, self.shots = 'table', False, 0
        self.on, self.running, self.since, self.note, self.answer = False, 'fujifilm', 0, '', ''
        os.makedirs(os.path.join(self.root, 'DCIM', '101_FUJI')); self.put('DCIM/101_FUJI/DSCF0001.JPG', b'an old holiday picture'); self.put('letter.txt', b'something else')
    def put(self, name, data):
        path = os.path.join(self.root, *name.split('/')); os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f: f.write(data)
    def program(self):
        try: return self.digests.get(recipe.sha(card.read(self.root, 'ffboot.bin'))) if self.place == 'camera' else None
        except card.Gone: return None
    def result(self):
        s = proof.ROM if self.rom else '12345678'
        return f'FLASH: {self.state if self.rom else "ROM?":5}\r\nBOOT ROM: {"KNOWN" if self.rom else "NOT KNOWN, STOP"}, {s} {s} 00000000\r\nCARD: FILE ACCEPTED, 0490 MS\r\nFLASH CHIP, MAKER: 00000020\r\n'.encode()
    def light(self):
        """What the light on the back does now. The work of a card is done the first time that it is asked for after WORK seconds."""
        name = self.running
        if not self.ready() or name not in ('backup', 'check', 'install', 'remove'): return ''
        if time.monotonic() - self.since < self.START + self.WORK: return {'backup': 'orange_blink', 'check': ''}.get(name, 'orange')
        if not self.answer:
            self.answer = 'red'
            if name == 'backup':
                one = flash(self.stock)
                if self.state != 'STOCK': one[0x3a] ^= 0x40
                self.put('FLASH1.BIN', one); self.put('FLASH2.BIN', one); self.answer = 'green_slow'
            elif name == 'check': self.put('RESULT.TXT', self.result()); self.answer = SAYS[self.state] if self.rom else 'red_slow'
            elif name == 'install' and self.rom and self.state in ('STOCK', 'HALF', 'SD-ON'): self.state, self.answer = 'SD-ON', 'green'; self.wrote.append(name)
            elif name == 'remove' and self.state in ('HALF', 'SD-ON'): self.state, self.answer = 'SDOFF', 'green_gap'; self.wrote.append(name)
        return self.answer
    def menu(self):
        """What the menu shows, or '' while it does not open: the card writes."""
        if self.running == 'rescue': return 'rescue'
        if self.running not in ('install', 'remove'): return 'afmode'
        said = LETTERS.get(self.light()); return f'af={self.running[0].upper()}:{said}' if said else ''
    # the hands
    def change(self):
        """The other of the two cards."""
        if self.one: self.note = 'You have only this one card.'; return
        if self.place == 'camera' and self.on: self.note = 'Switch the camera off first.'; return
        self.root, self.second = self.second, self.root; self.place, self.mounted, self.note = 'table', False, 'The other card.'
    def move(self, to):
        if self.on and 'camera' in (to, self.place): self.note = 'Switch the camera off first.'; return
        self.place, self.mounted, self.note = to, False, ''
    def switch(self, held=()):
        writes = self.on and self.light() == 'orange'; self.note, self.answer = '', ''
        if writes: self.note = 'You switched off while it WRITES. A real one may be dark now.'
        if self.on and self.running == 'frozen': self.note = 'The switch does nothing: it is frozen.'; return
        self.on, self.since, self.running = not self.on, time.monotonic(), 'fujifilm'
        if self.on and set(held) >= {'dial', 'fn1'}:
            self.running = self.program() or 'fujifilm'
            if self.running == 'daily': self.running = 'everyday'
            if self.freezes and self.running != 'fujifilm': self.running = 'frozen'
        elif self.on and not held and self.state == 'SD-ON' and self.place == 'camera' and os.path.exists(os.path.join(self.root, 'FFAUTO.BIN')): self.running = {'daily': 'everyday'}.get(self.program(), self.program() or 'fujifilm')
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
