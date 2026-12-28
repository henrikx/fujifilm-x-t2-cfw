#!/usr/bin/env python3
"""The whole X-T2 4.41 in the emulator, driven from Python: shutter button, focus switch, pictures, breakpoints.

Runs in the container (emulator/python.sh SCRIPT). Uses the emulator's own Python module (emulator/build-python.sh); nothing in ref/ is
changed. Times are guest milliseconds since power-on.
"""
import collections, importlib.util, json, os, struct, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
MODULE = os.path.join(ROOT, 'work', 'emu-target', 'release-emulator', 'lib_native.so')
OUT = os.path.join(ROOT, 'work', 'emu-out')
CAMERA = {'body': 'xt2', 'firmware': '4.41', 'firmware_files': {'update': 'firmware/4.41/FWUP0010.DAT'},
          'settings': {'language': 'en', 'setup': 'done'}}
HZ = 48_000_000                         # board ticks; the command line tool counts at_ms with 54 MHz
S1, S2 = (0, 0), (0, 1)                 # GPIO bank and pin, low when pressed
FOCUS = {'S': (1, 0), 'C': (1, 1), 'M': (0, 1)}         # bank 10 pins 9 and 10; also read while the camera is on (docs/af-mode-memory.md)
SETTINGS, SETTINGS_LEN = 0x10cd5e0, 0x1fa0              # two copies of the camera settings; +0xa5: AF area mode
WIDE_TRACKING = 5
# Keys on one analog input (channel 3): where the bounds of each key are in the configuration the firmware has loaded.
CONFIGURATION, NO_KEY = 0x1025344, 1022
KEYS = {'q': 14332, 'up': 14352, 'down': 14348, 'left': 14344, 'right': 14340, 'menu': 14336, 'back': 14328}
PLAY = (7, 6)                           # playback button, low when pressed
# The commands the lens takes, a bit each, from the lens data; the emulator's lens has none, so the firmware's stand-in for an unknown lens is used, which leaves 0x00 to 0x7f out.
# The firmware sends no iris order then, but waits for its end all the same (ultratrack/docs/study/point-press.md). 0x60 to 0x62: the iris, which emulator/patches/lens-iris.patch answers.
LENS_COMMANDS, LENS_KNOWN, IRIS = 0x122eab6, 0x122eaf7, 0b111

def native():
    spec = importlib.util.spec_from_file_location('fujimod._native', MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class Camera:
    """focus: position of the focus switch. The other arguments replace parts of CAMERA."""
    def __init__(s, focus='C', **changes):
        s.emulator = native().emulator
        s.b = s.emulator.Board.open_camera(json.dumps(CAMERA | changes))
        s.b.set_execution_policy('exact')
        for pin, high in zip((9, 10), FOCUS[focus]):
            s.pin((10, pin), bool(high))

    @property
    def ms(s):
        return s.b.now * 1000 / HZ

    def run(s, ms, stops=None):
        """stops: {address: function}, called with the core before the instruction there runs. Registers: s.reg(core, 'r0')."""
        end = s.b.now + int(ms * HZ / 1000)
        s.iris()
        if not stops:
            return s.b.run_until(end, s.b.boot_quantum)
        for core in (0, 1):
            s.b.instruction_points(core, list(stops))
        while s.b.now < end:
            s.b.run_window(sum(s.b.instructions) + 10 ** 12, s.b.boot_quantum, pause_at_tick=end)
            event = s.b.instruction_event()
            if event:
                core, pc = event
                stops[pc](core)
                s.b.instruction_resume(core, pc)
        for core in (0, 1):
            s.b.instruction_points(core, [])

    def iris(s):
        """The lens has an iris: again each time the firmware has read what the lens can do."""
        at = LENS_COMMANDS + 0x60 // 8
        if s.word(LENS_KNOWN, 'B') == 1 and s.word(at, 'B') & IRIS != IRIS:
            s.write(at, [s.word(at, 'B') | IRIS])

    def reg(s, core, name):
        return s.b.reg_read(core, json.dumps({'Arm32': {'R': {'sp': 13, 'lr': 14, 'pc': 15}.get(name) or int(name[1:])}}))

    def area_mode(s, mode=WIDE_TRACKING, point=(6, 3)):
        """AF area mode and point, written to both copies of the settings; the menu would write them again. The screen
        doesn't follow: it stays in single point (watch.choose_tracking uses the menu)."""
        for k in (0, 1):
            s.write(SETTINGS + k * SETTINGS_LEN + 0xa5, [mode])
            s.write(SETTINGS + k * SETTINGS_LEN + 4, struct.pack('<II', *point))

    def half_press(s, down=True):
        s.pin(S1, not down)

    def key(s, name, down=True):
        """'play' or one of KEYS."""
        if name == 'play':
            return s.pin(PLAY, not down)
        low, high = sorted(struct.unpack('<HH', s.read(s.word(CONFIGURATION) + KEYS[name], 4)))
        s.b.xpp_adc_input('adc', 3, (low + high) // 2 if down else NO_KEY)

    def read(s, address, n):
        return s.b.physical_read(address, n)

    def word(s, address, fmt='I'):
        return struct.unpack('<' + fmt, s.read(address, struct.calcsize('<' + fmt)))[0]

    def write(s, address, data):
        s.b.physical_write(address, bytes(data))

    def pin(s, where, high):
        s.b.xpp_gpio_input('gpio', *where, high)

    def screenshot(s, name):
        """work/emu-out/NAME.png of the LCD."""
        import zlib
        out = []
        for output, _, w, h, rgba in s.b.display_frames():
            rows = b''.join(b'\0' + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))
            chunk = lambda kind, data: struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
            png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b'')
            out.append(os.path.join(OUT, f'{name}-{output}.png' if output else name + '.png'))
            with open(out[-1], 'wb') as f:
                f.write(png)
        return out
