#!/usr/bin/env python3
"""FORMAT stops once at the card the camera was started from (docs/format-guard.md), in the whole camera with the image of a card, never a real one. In the emulator's container, after all/card_images.sh and
LONG_FILE=1 MODS="iso highlight zebra log startwarn formatguard" all/build.sh:

  ALL_BUILT=work/all-highlight-zebra-log-warn-format-long emulator/python.sh emulator/formatguard.py CASE...     each case in a run of its own
  RIGHT     the menu with RIGHT: stopped, all that forgets the first press, a held and a bouncing key, the second press, CANCEL, OK: formatted; then a photo and the log on the empty card, and FORMAT without a stop
  OK        the menu with MENU/OK, and BACK from the question
  BUTTONS   delete and the dial
  OTHER     another card in the slot, which is not stopped; ours again, which is
  ORDERS    the order from a computer and from a program that steers the camera: refused with an answer, slot 2 not
  FINDER    the text in the viewfinder
Ends with 1 if something is wrong. Pictures: EMU_OUT/formatguard-*.png"""
import json, os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CASES = sys.argv[1:]; sys.argv = sys.argv[:1]
BUILT = os.path.join(ROOT, os.environ['ALL_BUILT'])
sys.path[:0] = [os.path.join(ROOT, d) for d in ('card', 'emulator')]
import camera
camera.CAMERA['sd_card'] = {'image': 'work/cards/fat.img'}
import try_card
SYM = {n: int(a, 16) for a, _, n in map(str.split, open(os.path.join(BUILT, 'mod-formatguard.sym')))}
IMAGE = open(os.path.join(BUILT, 'ffboot.bin'), 'rb').read()
ELEMENT, QUESTION, ORDER, DRIVER, CARD, MENU_OPEN = 0x24b9ffc, 0x14a8edc, 0xced7e8, 0x966124, 0xff9140, 0x1180b20
MENUS, PARK, COMPUTER, SET, LOG = 0x13dff1c, SYM['CODE'] - 0x40, 0x1586c5c, 0xb51098, 0x2f9         # MENUS: where that task takes an event
DELETE, DIAL = (13, 6), (0, 13)
TEXT = ['THIS CARD STARTS OUR PROGRAM.', 'FORMAT TAKES IT AWAY.', 'PRESS AGAIN TO FORMAT ANYWAY.']
TO_LIST = 'menu/1200 left down*5 right*3'
bad = 0

def check(what, good, more=''):
    global bad
    bad += not good
    print(f'  {"ok   " if good else "WRONG"} {what} {more if not good else ""}', flush=True)

class Camera:
    def __init__(s, finder=False):
        s.start = try_card.Start(IMAGE); s.c = s.start.c
        s.texts, s.asked, s.formats = [], 0, []
        s.start.stops |= {ELEMENT: s.element, QUESTION: s.question, DRIVER: s.formatted}
        for pin, high in zip((9, 10), camera.FOCUS['S']): s.c.pin((10, pin), bool(high))            # at C the emulated camera stands still after a picture, with Fuji's firmware too
        s.run(16000)
    def element(s, core):
        if SYM['CODE'] <= s.c.reg(core, 'lr') < SYM['CODE_END']:
            s.texts.append(s.c.read(struct.unpack('<I', s.c.read(s.c.reg(core, 'r0') + 8, 4))[0], 40).split(b'\0')[0].decode())
    def question(s, core): s.asked += 1
    def formatted(s, core): s.formats.append(chr(s.c.reg(core, 'r1')))
    def run(s, ms): s.start.run(ms)
    def keys(s, names):
        for w in names.split():
            name, _, wait = w.partition('/'); name, _, times = name.partition('*')
            for _ in range(int(times or 1)):
                s.c.key(name); s.run(150); s.c.key(name, False); s.run(int(wait or 600))
    def tap(s, pin, ms=200): s.c.pin(pin, False); s.run(ms); s.c.pin(pin, True); s.run(600)
    def files(s):
        out = []
        def walk(entries):
            for e in entries:
                if e['kind'] == 'file': out.append(e['path'])
                walk(e['children'])
        walk(json.loads(s.c.b.card_tree('sd', None))['entries'])
        return out
    def expect(s, what, asked, text):
        """Since the last time: did the question come, and does the text of the last drawing stand there?"""
        check(what, (s.asked, s.texts[-3:]) == (asked, TEXT if text else []) and not s.formats, (s.asked, s.texts, s.formats)); s.asked = 0; s.texts.clear()
    def stopped(s, what, key='right'): s.keys(key); s.expect(what + ': stopped, with the text', 0, True)
    def call(s, at, *args):
        """A function of the firmware in the menus' task, in between what it does there; the answer goes to PARK."""
        c, state = s.c, {}
        def put(core, k, v): c.b.reg_write(core, json.dumps({'Arm32': {'R': k}}), v & 0xffffffff)
        def begin(core):
            if state: return
            state.update(core=core, regs={k: c.reg(core, f'r{k}') for k in (*range(13), 14)})
            for k, v in (*enumerate(args), (14, PARK)): put(core, k, v)
            c.b.reg_write(core, '"Pc"', at)
        def end(core):
            for k, v in state['regs'].items(): put(core, k, v)
            c.b.reg_write(core, '"Pc"', MENUS); state['done'] = True
        s.start.stops |= {MENUS: begin, PARK: end}; s.c.half_press(); s.run(500); s.c.half_press(False); s.run(1000)       # a half press for an event
        del s.start.stops[MENUS], s.start.stops[PARK]
        check(f'{at:#x} was called', 'done' in state)
    def picture(s, name): s.c.screenshot('formatguard-' + name)
    def list(s):
        """By a half press into live view, then the menu, which opens at its first row."""
        s.c.half_press(); s.run(800); s.c.half_press(False); s.run(2000); s.keys('menu/1200')
        if not s.c.read(MENU_OPEN, 1)[0]: s.keys('menu/1200')
        s.keys('left down*5 right*3')
        s.asked = 0; s.texts.clear()
    def alive(s):
        """Out of the menu, and a photo. The first one after a half press that leaves the menu is lost in the emulated camera, with Fuji's firmware too."""
        s.c.half_press(); s.run(800); s.c.half_press(False); s.run(1000); n = len(s.files())
        for _ in range(4):
            if len(s.files()) > n: break
            s.c.half_press(); s.run(800); s.c.pin(camera.S2, False); s.run(300); s.c.pin(camera.S2, True); s.c.half_press(False); s.run(4000)
        check('a photo is taken and saved', len(s.files()) > n, s.files())

def right():
    s = Camera(); s.call(SET, LOG, 0, 0); s.run(3000); before = s.files();      # with the log ticked
    s.keys(TO_LIST); s.expect('the list: nothing yet', 0, False); s.picture('list')
    s.stopped('first press'); s.picture('stopped')
    s.keys('back'); s.texts.clear(); s.keys('right'); s.expect('BACK and in again: no text', 0, False); s.stopped('after BACK')
    s.c.half_press(); s.run(800); s.c.half_press(False); s.run(1000); s.texts.clear(); s.list(); s.keys('down'); s.expect('half press, and the menu again: no text', 0, False); s.stopped('after a half press')
    s.keys('back down up right'); s.texts.clear(); s.stopped('after another row')
    s.keys('back right'); s.texts.clear(); s.c.key('right'); s.run(3000); s.c.key('right', False); s.run(300); s.expect('one long press', 0, True)
    s.keys('back right'); s.texts.clear()
    for _ in range(4): s.c.key('right'); s.run(40); s.c.key('right', False); s.run(40)
    s.run(300); s.expect('a press that bounces', 0, True)
    s.keys('right/900'); s.expect('second press: the question', 1, False); s.picture('question')
    s.keys('menu'); s.expect('CANCEL', 0, False); s.stopped('after CANCEL')
    check('the card as it was', set(before) <= set(s.files()), s.files())
    s.keys('right up menu/4500'); check('formatted once, our slot', s.formats == ['A'], s.formats); s.formats.clear()
    check('the card was emptied', not set(before) & set(s.files()), s.files()); s.picture('after'); s.asked = 0; s.texts.clear()
    s.alive(); s.run(8000); check('the log makes its file anew', '/XT2STATE.TXT' in s.files(), s.files())
    s.list(); s.keys('right'); s.expect('our files are gone: the question at once', 1, False)
    s.list(); s.alive(); check('flash untouched', not any(s.start.flash()[0]))
    whole = s.c.read(0x210a0, 0x22a00 - 0x210a0); mine = [a - 0x210a0 for a in (SYM['STATE'], SYM['STATE_END'], SYM['line'], SYM['line'] + 84)]         # behind the loader's stacks: docs/room.md
    wrong = [hex(0x210a0 + k) for k, (a, b) in enumerate(zip(whole, IMAGE[0x210a0:0x22a00])) if a != b and not (mine[0] <= k < mine[1] or mine[2] <= k < mine[3])]
    check('from the stacks on to menu/ only our memory changed', not wrong and any(whole[mine[0]:mine[1]]), wrong[:8])

def ok():
    s = Camera(); s.keys(TO_LIST); s.stopped('first press', 'menu'); s.picture("ok"); s.keys('menu/900'); s.expect('second press: the question', 1, False)
    s.keys('back'); s.expect('BACK from the question', 0, False); s.stopped('after it', 'menu'); s.list(); s.alive()

def buttons():
    s = Camera(); s.c.pin(DELETE, False); s.run(2500); s.tap(DIAL); s.c.pin(DELETE, True); s.run(1000); s.expect('delete and the dial: the list', 0, False); s.picture('buttons')
    s.stopped('first press', 'menu'); s.keys('menu/900 up menu/4500'); check('second press, OK: formatted', (s.asked, s.formats) == (1, ['A']), (s.asked, s.formats))

def other():
    s = Camera(); card = s.c.read(CARD, 16); check('the card is known', any(card) and s.c.word(SYM['guard'] + 16), card.hex())
    s.c.write(CARD, bytes([card[0] ^ 1]) + card[1:]); s.keys(TO_LIST + ' right'); s.expect('another card: the question at once', 1, False); s.keys('back')       # the emulator has one card number for all
    s.c.write(CARD, card); s.stopped('ours again')

def orders():
    s = Camera(); answers = []; before = s.files()
    s.start.stops[COMPUTER] = lambda core: answers.append(s.c.reg(core, 'r0'))
    s.call(ORDER, COMPUTER, 0x41); check('from a computer: refused, and it gets an answer', answers == [1] and not s.formats and s.files() == before, (answers, s.formats))
    s.list(); s.stopped('and the menu as ever'); s.alive()
    s.call(ORDER, COMPUTER, 0x42); check('slot 2 goes on to the driver, which has no card there', len(answers) == 2 and s.files(), answers)

def finder():
    s = Camera(); s.c.pin((0, 15), False); s.run(200); s.c.pin((0, 15), True); s.run(800); s.keys(TO_LIST); s.stopped('in the viewfinder'); s.picture('finder')

for case in CASES:
    print(case); {f.__name__: f for f in (right, ok, buttons, other, orders, finder)}[case.lower()]()
print('GOOD' if not bad else f'{bad} WRONG'); sys.exit(bool(bad))
