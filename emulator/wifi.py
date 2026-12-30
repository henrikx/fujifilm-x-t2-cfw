#!/usr/bin/env python3
"""The fault of docs/wifi-freeze.md in the whole camera. It has no Wi-Fi here, so the one message that is too much is put in front of the first one that comes when playback is left, with the states of the
machines as they are while a picture is held; behind it all is put back. Without mods/wifi/ the firmware reports a state that can't be, with it the message is taken away. And the camera works on, with either.
In the emulator's container:

  emulator/python.sh emulator/wifi.py FOLDER...        folders of builds, with and without the mod: what is expected follows from that
Ends with 1 if something is wrong."""
import os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
FOLDERS, sys.argv = sys.argv[1:], sys.argv[:1]
sys.path[:0] = [os.path.join(ROOT, d) for d in ('card', 'emulator')]
import try_card
WORK, CALLED, MESSAGE, REPORT, ASKED = 0x2a52a18, 0x2a5ceb8, 0x2430c98, 0xbf9cb8, 0x97e5
STATES = {0x24318c4: 4, 0x2431976: 7, 0x243197a: 10}                    # a picture is held
MODE = 0x1218a70                                                       # 3 taking pictures, 4 playback
bad = 0

def check(what, good, more=''):
    global bad
    bad += not good; print(f'  {"ok   " if good else "WRONG"} {what} {more}', flush=True)

for folder in FOLDERS:
    print(folder)
    with open(os.path.join(ROOT, folder, 'ffboot.bin'), 'rb') as f: start = try_card.Start(f.read())
    c, there, reports, messages, todo, before = start.c, os.path.exists(os.path.join(ROOT, folder, 'mod-wifi.sym')), [], [], [0], {}
    for name, v in (1, 1010), (5, 1010), (6, 1010), (7, 555): c.b.xpp_adc_input('adc', name, v)
    for pin, high in zip((9, 10), try_card.FOCUS['S']): c.pin((10, pin), bool(high))
    def work(core):
        if there and c.reg(core, 'lr') < 0x40000: return                # the mod's own call of the original
        messages.append(c.word(MESSAGE, 'H'))
        if todo[0]:
            todo[0] = 0; before.update({at: c.read(at, 2) for at in STATES} | {MESSAGE: c.read(MESSAGE, 12)}); c.write(MESSAGE, struct.pack('<H', ASKED))
            for at, v in STATES.items(): c.write(at, struct.pack('<H', v))
    def worked(core):                                                   # back to the message that was there
        if before:
            for at, data in before.items(): c.write(at, data)
            before.clear(); c.b.reg_write(core, '"Pc"', CALLED)
    start.stops |= {WORK: work, CALLED + 4: worked, REPORT: lambda core: reports.append((round(c.ms), hex(c.reg(core, 'lr'))))}
    def key(name): c.key(name); start.run(150); c.key(name, False); start.run(2500)
    start.run(16000); check('live view', c.read(MODE, 1)[0] == 3)
    key('play'); check('playback', c.read(MODE, 1)[0] == 4 and len(messages) > 5 and not reports, f'{len(messages)} messages')
    todo[0] = 1; key('play'); check('the message came', not todo[0] and not before); check(f'{len(reports)} reports', len(reports) == (not there), reports)
    n = len(messages); seen = set()
    for _ in range(4): key('play'); seen.add(c.read(MODE, 1)[0])
    check('to and fro as always', seen == {3, 4} and len(messages) > n)
    check('the emulator is content', c.b.failure() == 'null' or c.b.failure() is None, c.b.failure())
print(bad, 'wrong'); sys.exit(bad > 0)
