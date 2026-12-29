#!/usr/bin/env python3
"""The search that looks to both sides first, in the whole firmware with ours in it. First all/build.sh.

  [LENS_DEPTH=5] emulator/python.sh ultratrack/emulator/ours_both_ways.py WHAT [BUILD]       WHAT: a function at the end of this file; BUILD: the word given to all/build.sh, else the one without a name

Made up as in ours_short_search.py. Each block has a contrast of its own: the subject lies in columns 0 to 2 of the window (the square is in column 1), and the background in the others."""
import os, struct, sys
what, build = (sys.argv[1:] + [''])[:2]
sys.argv = [sys.argv[0], 'found', build]
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'emulator')]
import camera, ours_short_search as o
D, S = o.DEPTH, o.SUBJECT
WIDTH = 4                                       # of a peak, in depths

class Run(o.Run):
    back, own, wide = None, None, 3                      # the background's place, None: it moves along 6 depths behind; own: a contrast for the subject's points instead; wide: columns that show the subject
    def __init__(s):
        super().__init__()
        s.quiet = True
        s.lens.blocks = s.blocks
        s.stops[0x1808f58] = lambda core: s.history('before')      # Fuji's plan is about to be made, and the scan before it is over
    def blocks(s, at):
        one = lambda place: .1 + .9 / (1 + ((at - place) / (WIDTH * D)) ** 2)
        if s.where is None:
            return [.3] * 49
        back = s.where - 6 * D if s.back is None else s.back
        return [(s.own or (lambda at: one(s.where)))(at) if k % 7 < s.wide else one(back) for k in range(49)]
    def history(s, when):
        c = s.c
        if c.word(c.word(o.SCAN) + 1, 'B'):
            log = c.word(0x1c2794c)
            s.say(when, hex(log), 'the own point in the last scan, 1/100:', *(round(c.word(log + 4 + 0x3f0 * 15 + 4 * k) / 2e5) for k in range(5)))
    def plan(s, core):
        s.history('after')
        super().plan(core)
    def result(s, core):
        if s.records and s.records[-1][1] > 6:
            r = s.now
            print('       ', 'points', ' '.join(f'{(s.c.word(r + 0xde + 20 * k, "h") - S) / D:.1f}' if s.c.word(r + 0xdc + 20 * k, 'B') else '-' for k in range(25)), '; Fuji\'s pick', (s.c.word(r + 0x4b2, 'h') - S) / D)
        super().result(core)

def begin(s):
    o.held(s); s.ask(1)

def farther(s):
    """The subject has gone 5 depths away, the background is 6 behind it."""
    o.held(s); s.where = S - 5 * D; s.ask(1); s.run(900)
def nearer(s):
    o.held(s); s.where = S + 5 * D; s.ask(1); s.run(900)
def nearer_narrow(s):
    """The subject in columns 0 and 1 only: most of the window is behind it."""
    s.wide = 2; nearer(s)
def farther_narrow(s):
    s.wide = 2; farther(s)
def still(s):
    """A needless ask, the background 6 depths behind: Fuji's pick was the background."""
    begin(s); s.run(900)
def deceived(s):
    """The same, but the subject's points get sharper all the way: the look says farther, and front takes the scan's end."""
    o.held(s); s.own = lambda at: min(max(1 - (at - S) / D * .06, .1), 1.6); s.back = S - 6 * D
    s.ask(1); s.run(900)
def flat(s):
    o.held(s); s.where = None; s.ask(1); s.run(900)
def dark(s):
    """Phase detection is not allowed any more once it has begun."""
    o.held(s); s.where = S - 5 * D; s.ask(1); s.until_plan(); s.phase = False; s.run(1500)
    s.lost = True; s.say('LOST'); s.run(1800)

def broken(s, plans, then):
    """Broken off 30 ms after so many plans."""
    o.held(s); s.where = S - 5 * D; s.ask(1)
    for _ in range(plans): s.until_plan()
    s.run(45)
    then()
def full_look(s): broken(s, 1, lambda: full(s))
def full_search(s): broken(s, 2, lambda: full(s))
def full(s):
    s.say('FULL PRESS'); s.c.pin(camera.S2, False); s.run(1200); s.c.pin(camera.S2, True); s.run(400)
def off_look(s): broken(s, 1, lambda: off(s))
def off_search(s): broken(s, 2, lambda: off(s))
def off(s):
    s.say('LET GO'); s.c.half_press(False); s.run(400)
    s.at = o.MIDDLE; s.where = S; s.pick = S - o.CLOSE; s.say('PRESSED AGAIN, IN THE MIDDLE'); s.c.half_press(); s.run(700)
def af_s(s, plans=1):
    """Let go in the middle, then the focus lever to S and a press: Fuji's own scan, nothing of ours."""
    broken(s, plans, lambda: None)
    s.say('LET GO'); s.c.half_press(False); s.run(400)
    for pin, high in zip((9, 10), camera.FOCUS['S']): s.c.pin((10, pin), bool(high))
    s.pick = S - o.CLOSE; s.run(1500); s.say('AF-S, PRESSED'); s.stops[0x175a10c] = lambda core: s.say('request of kind', s.c.word(0x1d20c84 + 0x2c * s.c.word(0x1b1d78c, 'B'), 'B'))
    s.c.half_press(); s.run(1500)
def af_s_search(s): af_s(s, 2)
def then_burst(s):
    """Found, and then a quick burst."""
    s.drive(6)
    farther(s)
    s.stops[o.TAKEN] = lambda core: s.say('A PICTURE OF THE BURST, status', s.c.word(o.STATUS, 'B'))
    s.pick = S - 25 * D; s.where = S - 5 * D
    s.say('FULL PRESS'); s.c.pin(camera.S2, False); s.run(1000); s.c.pin(camera.S2, True); s.run(400)
def burst_in_look(s):
    """The burst's full press in the middle of the look."""
    s.drive(6)
    s.stops[o.TAKEN] = lambda core: s.say('A PICTURE OF THE BURST, status', s.c.word(o.STATUS, 'B'))
    s.pick = S - 25 * D
    broken(s, 1, lambda: full(s))

# A build with STRAIGHT: the size says how far, and the lens goes there at once (ultratrack/docs/study/focus-pulse.md)
def ahead(s, there, by_size, ms=900):
    o.held(s); s.where = there if there is None else S + there * D; s.ask(1, by_size); s.run(ms)
def at_once(s): ahead(s, 5, 5)
def at_once_farther(s): ahead(s, -5, -5)
def at_once_narrow(s):
    s.wide = 2; ahead(s, 5, 5)
def at_once_farther_narrow(s):
    s.wide = 2; ahead(s, -5, -5)
def at_once_far(s):
    """More than the 10 depths of a search after the look."""
    ahead(s, 13, 13)
def at_once_far_farther(s): ahead(s, -13, -13)
def too_far(s): ahead(s, 28, 28)
def far_behind(s):
    """The same, but what is behind it is where it was: not on the way."""
    s.back = S - 6 * D; ahead(s, 13, 13)
def narrow_behind(s):
    s.back, s.wide = S - 6 * D, 2; ahead(s, 5, 5)
def behind(s):
    s.back = S - 6 * D; ahead(s, 5, 5)
def wrong(s):
    """The size says nearer, and it has gone away."""
    ahead(s, -5, 5, 1200)
def wrong_farther(s): ahead(s, 5, -5, 1200)
def needless(s):
    """It has not moved at all; then the size says so again."""
    ahead(s, 0, 5, 1200)
def needless_farther(s): ahead(s, 0, -5, 1200)
def flat_again(s):
    """Nothing to see: asked every 3 s, as the follower does as long as it keeps its look."""
    o.held(s); s.where = None
    for _ in range(4):
        s.ask(1, 5); s.run(3400)
def off_ahead(s):
    """Let go in the middle of it."""
    o.held(s); s.where = S + 5 * D; s.ask(1, 5); s.until_plan(); s.run(45); off(s)
def ahead_then_burst(s):
    s.drive(6); at_once(s)
    s.stops[o.TAKEN] = lambda core: s.say('A PICTURE OF THE BURST, status', s.c.word(o.STATUS, 'B'))
    s.pick = S - 25 * D
    s.say('FULL PRESS'); s.c.pin(camera.S2, False); s.run(1000); s.c.pin(camera.S2, True); s.run(400)
def full_ahead(s):
    o.held(s); s.where = S + 5 * D; s.ask(1, 5); s.until_plan(); s.run(45); full(s)

if __name__ == '__main__':
    s = Run()
    try:
        globals()[what](s)
    except Exception as e:
        s.say('THE EMULATOR STOPS:', str(e)[:300])
    s.end()
