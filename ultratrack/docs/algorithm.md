# The tracking, without the camera

The algorithm of UltraTrack in general form: for any camera, or for a program that follows something in a film. It is meant to be enough to write it anew without our code.

**Which version.** The pseudocode describes the code of this repository at commit `98a8b30` (27 December 2026): `ultratrack/sim/rebuild/anchor.py`, `press.py`, `blob.py`, `grown.py`, `shown.py` for the tracking, and `ultratrack/sim/guard.py`, `ultratrack/sim/short_search.py` for the focus. The C code in `ultratrack/follow/` is the same rules. Where a rule here and the code disagree, the code is right.

**How good it is** is in [ultratrack.md](ultratrack.md): numbers from drawn scenes and photographs in a simulator, not from a camera. What a given camera must offer, and where it is on the X-T2: [porting.md](../../docs/porting.md).

Contents: [The idea](#the-idea) · [What it needs](#what-it-needs-from-a-camera) · [Notation](#notation) · [Parameters](#parameters-and-how-to-scale-them) · [Main loop](#1-the-main-loop) · [States](#2-the-states) · [Movement](#3-the-movement-of-the-whole-scene) · [Light](#4-light) · [Press](#5-the-press) · [Looks](#6-the-look-and-its-comparison) · [Spots](#7-small-spots-and-tones) · [Search by looks](#8-where-to-search-and-what-to-believe) · [Learning](#9-after-the-decision) · [Size](#10-growing-and-shrinking) · [Square](#11-the-square) · [Focus](#12-the-focus) · [Speed](#making-it-fast-enough) · [Minimal version](#a-minimal-version) · [Testing](#testing-without-a-camera)

## The idea

1. **First the scene, then the subject.** Most of the movement in the picture is the camera's. It is measured from the whole picture, which is easy, and says where a subject that stands in the scene is now. Only what is left over is the subject's own movement.
2. **Several ways to know the subject**, the surest first: a spot before plain surroundings, its tones, its look, a side of it, its place in the scene.
3. **Being unsure is an answer.** If nothing is found, the place is carried on and the state says so. The focus then stays. A wrong place that is called right is worse than waiting.
4. **The look of the press is kept.** A second, recent look helps with slow changes, but it never replaces the first without a reason.
5. **The focus believes the picture more than one reading.** A distance that does not fit needs time to be believed.

## What it needs from a camera

```text
# in
next_picture() -> (levels, time)       # one per live frame
press() -> (x, y)                      # once; everything starts anew
readings(time) -> Record               # distances at focus points, for the focus only
lens() -> place
# out
set_point(x, y)                        # where to measure next
set_square(x, y, side, sure)           # what the user sees
set_focus(place) ; hold_focus()        # the lens
scan(from, to, step) -> [(point, place, contrasts)]      # a short contrast scan, optional
```

| what | how exact and how often here | may be left out? |
|---|---|---|
| picture | brightness and two colours, 8 bits, reduced to 320, 160, 80 and 40 wide; the 640 x 480 grid is the unit for places. 30 or 60 a second in most tests | no. Without colour the spots and tones are probably weaker (not tested) |
| time of the picture | ms, of the exposure, not of the arrival. Gaps are allowed | no |
| which part shows the picture | black rows and columns, exactly | no: a black edge that does not move is taken for the scene |
| press | the place, better than about 22 pixels | no |
| distance readings | per point: valid or not, and a number that grows evenly with defocus. With them the depth of field in the same unit, and the time of the measurement | yes: then the tracking is left, and focus by short contrast scans, see [contrast only](#a-camera-with-contrast-detection-only) |
| the lens's place | in the unit of the readings, with each record | yes, but then no hold at the side |
| the lens's place for infinity, focal length, how far a unit goes in the picture | once per lens and zoom step | yes: then size says nothing about distance |
| exposure | **not used.** The change of light is measured from the pictures | yes. A camera that tells it could save section 4 |
| command: point | one of the focus points | yes, if the camera measures everywhere |
| command: focus, hold | a place, or "stay" | for the focus, no |
| command: scan | from, to, step; back comes the best place of each point, better all its contrasts | yes: then nothing helps where there is no phase detection |

## Notation

- Integers everywhere. `a // b` rounds **down**, also below zero. `trunc` rounds towards zero. `nearest(a, b)` is a / b rounded to the nearest, alike for both signs.
- **Places are in 1/16 pixel of a picture 640 wide.** `px` in the text means a whole pixel of it: `6 px` is 96 units. A **cell** is one sample of the 320 wide picture, so 2 px.
- `big(v)` is the larger of `|v.x|` and `|v.y|`. Distances between places are measured like that, not as the crow flies.
- **Costs**: 0 is alike, 256 is as unlike as chance, 512 is the most.
- **Factors** (`light`, `size`) are 1.0 at the press. In the code they are 1/4096.
- `P[w]` is the picture `w` wide, with `Y`, `Cb`, `Cr`. Samples outside the part that shows the picture repeat its last row or column. Places there cost 512.
- `box_mean(a, r)`: the mean of the (2r+1)² samples around each one.
- Between frames `s.` holds the state. What is not mentioned stays as it was. All of it is new at a press.

## Parameters, and how to scale them

**The simplest port scales the picture, not the numbers:** reduce yours so that its width counts as 640 and keep everything. Then only the field of view and the frame rate are left to think of.

The value is the one here. "Goes with" says what to do if yours differs:
- **picture**: a length; multiply by your width / 640, if you don't scale the picture.
- **view**: an angle; 35 mm gives about 17 px a degree here. Multiply by your px per degree / 17.
- **rate**: per frame. Tested with 30 and 60 frames a second. Multiply by 30 / yours if you go far below.
- **time**: ms, keep it. **levels**: of 256. **none**: a share or a cost, keep it.

| name | value | goes with | what for |
|---|---|---|---|
| **scene** | | | |
| `REACH_40` | 23, 11 samples of 40 wide = 368, 176 px | view, rate | the largest movement between two pictures |
| `KEEP` | 4 | none | coarse shifts that are refined |
| `SURE` | 1.12 | none | so much worse the next best shift has to be |
| `EVIDENCE` | 0.5 level | levels | so much worse it is three samples beside the best |
| `BLOCK`, `DETAIL`, `PLACES` | 8 samples of 80 wide; 1.5 levels; 6 | picture; levels; none | detail in so many blocks |
| `AROUND` | 32, 24 samples of 160 wide each way | picture | the movement is measured here, around the subject |
| `KEY_FAR` | 200 px (100 up and down) | picture | then the older picture is replaced |
| `BRIDGED` | 3 frames | rate | tries over an unclear frame |
| `FAST` | 20 px in 33 ms | view | the picture is blurred |
| **looks** | | | |
| `INNER`, `OUTER`, `WIDE` | 12 of 320, 20 of 160, 9 of 80 wide = 24, 80, 72 px | view | the areas that are compared |
| `STAYED` | 40 | none | price for calling a patch background |
| `LOCK_FIRST`, `LOCK_RECENT` | 200, 150 | none | accepted near the expected place |
| `FAR_FIRST`, `FAR_RECENT`, `MARGIN` | 165, 150, 50 | none | accepted far from it, and so much better |
| `SURE_FIRST`, `CLEAR`, `NOTHING` | 90, 215, 300 | none | see `fits` |
| `PRIOR` | 40 | none | price of each doubling of the distance beyond 8 px |
| `SAME` | 14 | none | a smaller gain is noise |
| `CHANGE`, `CHANGED_FOR` | 130, 130 ms | none, time | when the first look is replaced |
| `RENEW`, `HOLD`, `HURRY`, `CALM` | 110, 250 ms, 45, 4 px a frame | none, time, none, rate | when the recent look is replaced |
| `SLIPPED`, `AWAY`, `GAIN` | 50, 100, 30 | none | looking beside the box |
| `HALF` | 150 | none | accepted for a side of the subject |
| `STANDING` | 60 px a second | view | what is slower through the scene stands |
| `LOOSE`, `BESIDE` | 110, 40 | none | leaves and grass |
| `LEFT`, `AROUND_SAME` | 50, 15 | none | the subject left, the box did not |
| **times** | | | |
| `SEARCH_AFTER` | 250 ms | time | then it searches everywhere |
| `BRIEFLY` | 200 ms | time | so long earlier knowledge is trusted |
| `RECENT_FOR` | 300 ms | time | then the recent look is dropped |
| `FIRST_ONLY` | 3000 ms | time | then only the look of the press counts |
| `BLIND`, `BLACK`, `WHITE` | 500 ms, 5, 245 | time, levels | a black or white picture |
| **spots** (cells) | | | |
| `SIZES` | 3 4 6 8 12 16 24 32 | view | half sizes |
| `FAINT` | 10 (Y + Cb + Cr) | levels, noise | the least difference from the surroundings |
| `PLAIN`, `RING`, `ALIKE`, `UNEVEN` | 24, 96, 205, 128 of 256 | none | plain surroundings |
| `LEAST`, `MOST` | 90, 512 of 256 | none | accepted weight against the usual one |
| **press** (cells) | | | |
| `PRESS_REACH` | 11 = 22 px | **your focus points**: half their distance | how far the press may be off |
| `CENTRED` | 16 | view | up to here the middle of a spot is meant |
| `BUSY`, `LESS` | 2, 25/16 | none | so much more fine detail than beside it |
| `UNLIKE` | 6 | none | so much more unlike in tone than is usual there |
| **size** | | | |
| `TRIED` | -24 -12 0 12 24 48 of 256 | rate | sizes that are tried |
| `UNLIKE_SIZE`, `CLEARLY` | 100, 40 of 240 | none | accepted difference; for a small spot |
| **square** | | | |
| `LEAD` | 70 ms | **your screen's delay** | drawn ahead in a swing |
| `SMALLEST`, `USUAL`, `LARGEST` | 24, 30, 360 px | picture | its side |

The focus has its own in [section 12](#12-the-focus).

## 1. The main loop

**Why this order:** the movement of the scene makes every later search small. The cheap and sure ways to know the subject come before the dear ones. What is learned comes after the decision.

```text
frame(P, time):
    s.gap = time - s.seen_at
    if no look yet:                                             # the first picture after the press
        if mean brightness not in BLACK..WHITE, and not longer than BLIND since the first picture:
            return the pressed place, ANCHORED                  # wait for a picture that shows something
        s.whole = s.tried = time;  s.turned = time - 1000
    else if the picture is suddenly black or white (section 4):
        state = SEARCHING if s.gap >= SEARCH_AFTER else ANCHORED
        shift = 0;  return finish(learn = no)                   # nothing kept is touched, not even the time

    dt = time - s.time
    if dt > 0:                                                  # movements are per frame
        if s.dt is known and differs: scale v, u, steady by min(dt, 4 s.dt) / s.dt              # each to the nearest
        s.dt = dt
    s.time = time

    adapt the kept pictures if the light jumped (section 4)
    shift, sure = scene.step(P, around s.at, bridge = s.unseen > 0)        # section 3
    if not sure: shift = 0
    s.adrift = scene.torn or (s.adrift and s.unseen > 0)
    if big(shift) * 33 >= FAST * s.dt: s.turned = time
    measure the light (section 4)
    if no look yet: meet(P); return finish()                    # section 5

    was = s.at;  put = expected = s.at + shift
    carry the places of all looks along by shift
    s.doubt = no
    s.known = 0 if not sure, else min(s.known + 1, 8) if s.unseen == 0, else s.known
    turns = s.gap > BRIEFLY and s.blob and s.tones              # both too dear for one frame: they take turns

    if by_spot(...): return finish()                            # section 7
    if s.tones: expected = where the bird flies to (section 7)
    seen, near = by_looks(...)                                  # section 8

    if seen: learn(seen)                                        # section 9
    else if in_the_blur() : s.at = put;       seen_by_scene()
    else if stands()      : s.at = expected;  seen_by_scene()
    else: wait()
    return finish()

seen_by_scene():  s.unseen = 0;  s.seen_at = time;  state = LOCKED          # not s.sure_at

wait():
    s.at = expected
    v = nearest(7 v / 8), with tones nearest(127 v / 128);  u = nearest(7 u / 8)
    s.unseen += 1
    state = SEARCHING if s.gap >= SEARCH_AFTER else ANCHORED
    if s.gap > RECENT_FOR: s.recent = s.first
    if s.gap > FIRST_ONLY: s.first = s.recent = s.origin;  move s.at into the picture

finish(learn = yes):
    if state is LOCKED and no blob:                             # the box stayed, the subject went
        s.gone = min(s.gone + 1, 6) if left_behind() else max(s.gone - 1, 0)
        if s.gone >= 3: state = ANCHORED
    clamp s.at to at most 320 px outside of the picture         # a swing may take it out and bring it back
    if s.at is outside of the picture and state is LOCKED: state = ANCHORED
    if learn: grow()                                            # section 10
    move the square (section 11)
    return s.at moved into the picture, state, square
```

| state variable | meaning |
|---|---|
| `at` | the place, may be outside of the picture |
| `v` | the subject's own movement against the scene, per frame |
| `u` | its movement in the picture, per frame |
| `steady` | `v` smoothed over the last frames, for a spot |
| `course` | its own movement in 1024 ms, a mean over `walked` frames, 8 at most |
| `ahead` | where it would be if it went on like that since it was last seen well |
| `seen_at`, `sure_at`, `whole` | when it was seen in any way; seen without the scene's help; seen not only by a side |
| `own` | the size of `v` at `sure_at` |
| `turned` | when the picture last moved fast |
| `unseen` | frames in a row without it |
| `origin`, `first`, `recent` | the look of the press, the one that counts as the first, the latest. They can be one and the same |

**Pitfalls**
- The four times are not the same thing. `seen_at` is renewed with the scene's help, `sure_at` is not. With one for both the tracker could trust itself in a circle: "seen" because the scene says so, and the scene believed because it was "seen".
- `expected` changes on the way: for a bird its flight is added. `put` stays what the scene said.
- Movements per frame have to be scaled when a frame is dropped.

## 2. The states

LOCKED: seen. ANCHORED: not seen, held by the scene. SEARCHING: not seen for 250 ms. To the outside only two count: LOCKED or not. The state is worked out anew in every frame.

```mermaid
stateDiagram-v2
    [*] --> LOCKED: press, something to know it by
    [*] --> ANCHORED: press on nothing in an empty picture, or on a black or white one
    LOCKED --> LOCKED: spot, look, a side of it, held through a blur, or stands
    LOCKED --> ANCHORED: not found, or left behind for 3 frames, or outside of the picture
    LOCKED --> SEARCHING: not found, and the last frame it was seen in is 250 ms ago
    ANCHORED --> LOCKED: found, or explained by its size
    ANCHORED --> SEARCHING: 250 ms since it was last seen
    SEARCHING --> LOCKED: found, or explained by its size
    SEARCHING --> ANCHORED: found, but left behind or outside of the picture
```

| after a frame | when, exactly |
|---|---|
| LOCKED | `by_spot` found it; or `by_looks` gave a place; or `in_the_blur`; or `stands`; or `grow` found it at another size (section 10) |
| ANCHORED | none of these and `gap < 250`; or it would be LOCKED but `gone >= 3`; or it would be LOCKED but the place is outside of the picture |
| SEARCHING | none of these and `gap >= 250` |

`gap` is taken at the start of the frame, from the last frame with a sighting. A subject that was only "left behind" stays ANCHORED: its `seen_at` is renewed in every frame. The search itself changes with `gap`, not with the state: at 80 ms (wider), 100, 120 (stricter), 200, 250, 300 and 3000 ms.

At the press: LOCKED if there is a blob, or if the pressed place has any detail or colour, or if there is detail in six places of the picture. Otherwise ANCHORED.

## 3. The movement of the whole scene

**Why:** at 120 degrees a second and 30 frames a second a subject jumps about 70 px from frame to frame (17 px a degree). Searching that far for a small subject finds lookalikes. The whole picture has far more detail and can't be mistaken for something else.

**How:** detail pictures are compared, brightness minus its 5 x 5 mean, so the light does not count. Differences are cut off, so that the parts that move otherwise count little.

```text
detail(P, w) = clip(P[w].Y - box_mean(P[w].Y, 2), -127, 127)            # w = 160, 80, 40; only the part with the picture
diff(a, b, x, y, cap) = mean of min(|a[j][i] - b[j+y][i+x]|, cap) over the overlap, in 1/256 level

scene.step(P, at, bridge):
    now = details of P;  last = s.last;  s.last = now
    before = s.before if bridge else none;  s.before = none
    if before:                                                          # the last frame's movement was unclear: measure across it
        shift, sure = between(before.picture, now, at - before.moved)
        if sure: s.skipped = 0;  s.before = none;  return shift - before.moved, yes
    shift, sure = between(last, now, at)
    if before: s.before = (before.picture, before.moved + (shift if sure), before.frames + 1) if before.frames < BRIDGED else none
    return shift, sure

between(last, now, at):
    s.torn = no
    if no last: s.key = now[160], moved 0;  s.sparse = blocks(now[80], 1.2 levels) < PLACES;  return 0, yes
    cap[w] = clip(3 * int(mean |last[w]| + 1), 6, 60)

    # coarse: 40 wide, every shift, every second row
    c[x, y] = diff(last[40], now[40], x, y, cap[40])                    # |x| <= 23, |y| <= 11
    typical = median(c)
    c[x, y] += typical * (3|x| // 2 + 2|y|) // 256                      # a small overlap fits by chance
    take the 4 lowest, each at least 2 apart from the others, and (0, 0)

    # middle: 80 wide, the 3 x 3 shifts around twice each of them
    (x, y) = the lowest, at equal cost the smaller shift
    rival = lowest of those more than 2 from (x, y), else twice its cost
    s.quality = min(rival, typical) / cost(x, y)
    sure = s.quality > SURE
    beside = mean cost at 3 samples left, right, above, below of (x, y)
    if (s.places > 0 and not enough(last[80], x, y))
       or (beside - cost(x, y) < EVIDENCE and (not sure or big(x, y) > 20)):
        s.key = now[160], moved 0
        s.torn = s.rich                                                 # there was detail everywhere: so it moved too far, or was blurred
        s.before = (last, 0, 1) if s.skipped < 2 else none
        s.skipped += 1
        return 0, no
    s.skipped = 0
    if sure: s.rich = blocks(now[80], 1.5 levels) >= 3 * PLACES or (s.rich and s.quality < 2)

    # fine: 160 wide, around the subject
    shift, low = refine(last[160], now[160], 2x, 2y, at)
    s.noise = min(low in whole levels + 1, 6)
    if not sure and s.rich: s.torn = yes;  s.before = (last, 0, 1)

    # once more against an older picture, so that small errors do not add up
    total = s.key.moved + shift
    if sure and s.key and |total.x| < 200 px and |total.y| < 100 px:
        t, cost, inside = refine(s.key, now[160], total to the nearest sample, at - s.key.moved)
        if inside and cost <= 1.5 low + 0.5 level and big(t - total) <= 6 px:
            shift = t - s.key.moved;  s.key.moved = t
            return shift, sure
    s.key = now[160], moved 0
    return shift, sure

blocks(d, level) = how many blocks of 8 x 8 samples have a mean |d| of at least so much
enough(d, x, y):
    full = the blocks with 1.5 levels;  stay = those whose middle, moved by (x, y), is still in the picture
    return stay >= s.places and 5 * stay >= full

refine(a, b, x, y, at):                                                 # -> shift in 1/16 px, cost, not at the edge
    m = the 64 x 48 samples of a around `at`, pushed inside so that all shifts below stay in both pictures
    if they do not fit, or their mean |detail| is under 3/4 of the whole picture's: m = all of a, every second row and column
    c = diff of m at the 5 x 5 shifts around (x, y)
    if m is the part and the lowest is at the edge: go on from there, twice at the most
    return the lowest + vertex() in both directions, c, whether it is not at the edge

vertex(l, m, r) = (l - r) / (2 (max(l, r) - m)) samples if max(l, r) > m, else 0         # rounded down to 1/16 sample
```

`s.places` is `PLACES` at first. If the press was on something that is no spot, it becomes 0 for good: then what little detail there is belongs to the scene. It is `PLACES` again when a blob is found later.

**Use of it:** `put = at + shift` is where a subject that stands is now. The looks carry their own places along, so that a patch of background can be known as background.

**Pitfalls**
- **An empty sky with one bird** fits a shift very well: the bird's. Hence `enough`.
- **A shift that moves all detail out of the overlap** also fits. Hence `EVIDENCE` and the price for far shifts.
- **The hand also rolls the camera**, so the movement differs from place to place. Hence the part around the subject.
- **Small errors add up** from frame to frame. Hence the older picture.
- **One unclear frame in a swing** loses all of its movement. Without the bridge, 5 of 432 swings were lost ([ultratrack.md](ultratrack.md#memory)).

## 4. Light

**Why:** a camera changes its exposure while the picture turns. A look taken before then differs everywhere.

```text
brighter(a, b, shift, middle, until) = how much brighter b is than a, 40 wide, over the parts that show the same; none if they are narrower than 4 samples
    ok = the pairs with both samples in 8..239                          # black and white say nothing
    like = those of them with middle <= a + b <= 3 middle               # half to one and a half times as bright as the subject
    take like, with fewer than 32 of them ok;  none if that has fewer than 32
    k = the middle one of the ratios b / a, clamped to 1/16..16
    agree = the share of pairs with |b - k a| <= k a / 8 + 1 level
    none if agree < 1/3, or < 2/3 if k is over 1/4 away from both `until` and 1         # they do not show the same
    return k

suddenly black or white:                                                # only within BLIND of the last picture that counted
    (now < BLACK and was >= 3 BLACK) or (now > WHITE and was < WHITE - 25)              # means; longer than that it is the light there is
before scene.step:   k = mean(now) / mean(last);  if k < 1/2 or k > 2: multiply all kept detail pictures by k
at the press:        s.middle = Y at the subject;  s.lit = (now, light 1, moved 0, seen now)            # the kept picture
after scene.step:    s.lit.moved += shift
                     twice:                                             # the second time with the light just found
                         k = brighter(s.lit.picture, now, s.lit.moved, s.middle * (s.lit.light + s.light) / 2, s.light / s.lit.light)
                         if k: s.light = clamp(s.lit.light * k, 1/16, 16)
                     if k: s.lit.seen = time                            # else the light stays as it was
                     if (k and big(s.lit.moved) >= 64 px) or time - s.lit.seen >= 1000 ms:
                         s.lit = (now, s.light, moved 0, seen now)

a look taken at light L is compared as:  Y * k,  128 + (C - 128) * k,  k = s.light / L          # not at all if |k - 1| < 1/16
    and cut off at 0 and 255: what was white stays white, as in the camera
```

**Pitfalls**
- **Not from frame to frame.** The error of each step stays in the product. Measured against a kept picture the light has only one step's error until the content has moved by 64 px.
- **Not the ratio of the sums.** A camera's curve makes dark things brighter by more than bright ones, and white ones not at all. With all samples the way up and the way down differ, and the light does not come back to where it was. Hence only samples about as bright as the subject, and the middle one.
- **Something that covers the view** is no change of the light: then few samples agree, and the kept picture stays for a second. A cover only a quarter darker than the scene is still taken for light.
- Contrast goes with the light too, so it is scaled as well. What this gained and what it did not: [brightness.md](study/brightness.md).

## 5. The press

**Why:** a focus point is coarse. Points are 45 px apart here, so the subject can be 22 px beside the press. If the place next to a bird is taken as the subject, the sky is followed.

```text
meet(P):
    s.blob, s.at, s.grain = what_is_meant(P, s.at)
    s.origin = s.first = s.recent = Look(P, s.at)
    s.plain = brightness contrast of its inner and its outer area <= 2 and colour contrast of the inner <= 6
    if s.blob: state = LOCKED
    else if s.plain and scene.sparse: state = ANCHORED                  # nothing here and next to nothing anywhere: perhaps a bird
    else: scene.places = 0;  state = LOCKED
    s.tones = Tones(P, s.at, s.blob);  if s.grain: s.tones = none       # detail says more
    all times = now;  square = side_for(s.blob or s.tones, s.grain);  size = 1

what_is_meant(P, p):
    here = Blob(P, p)                                                   # section 7
    if (here and big(here.offset) <= here.r // 2 + 1 cells and here.rough <= 100) or here.r > CENTRED:
        return centred(here)                                            # 1. the press lies on a spot
    for q in the 2 places within 11 cells that stand out most:          # 2. a spot beside it
        b = Blob(P, q, half size at most 12);  if b and b.rough <= 100: m = its middle
            away = big(m - p) - b.r / 2 cells;  candidate if away <= 12 cells
    if candidates: return the one with the least away, followed at its middle
    if here and here.rough <= 100: return centred(here)
    g = Grain(P, p)                                                     # 3. something small with much detail
    if g:
        on it = big(p - g) <= 3/4 g.r cells, or <= 4 cells and detail(p) >= 4/5 detail(g)
        m = p if on it else g's middle;  remember g's offset to it
        if g.r is 10 cells: return no blob, (p if detail(p) >= 1.5 detail(m) else m), no grain          # 4. a larger one is only centred
        return no blob, m, g
    return no blob, most_unlike_tone(P, p) or p, no grain               # 5. a tone unlike all around, 6. the press itself

centred(b): if b.r <= 16 cells the middle of the spot is followed, else the pressed place, with the offset kept
```

```text
stand out: d = sum over Y, Cb, Cr of |mean of 3 x 3 - mean of 25 x 25|
    take the largest within reach, and one more at least 5 cells from it; only if d >= 5 levels and >= 2.5 times the mean of d

Grain(P, p): fine = sum over Y, Cb, Cr of |9 * sample - 9 * mean of 3 x 3|
    for r in 3 4 5 6 8:   more(q) = (mean of fine in the box of q + 9) / the largest of the same at the 8 boxes 2r + 2 cells away
    the r and q within 11 cells with the largest `more`, if it is at least 2;  usual = more
    else r = 10, if more >= 25/16
Grain.find(p, reach, least = 5/8): the place within reach where more * (1 - 3/8 * away / reach) is largest, if there more >= least * usual

most_unlike_tone: for r in 2 6:  m = means of the boxes; least(q) = the smallest difference (Y + Cb + Cr) from the 8 boxes 2r + 1 cells away
    usual = the value that 3/4 of the places within 11 + 6 cells stay below, + 2 levels
    best = largest least * (1 - 2/5 * away / 11) within 11 cells; but the best within 4 cells of the press if it has 5/8 of that
    of the two r the one with the larger ratio to its usual; it counts only if least >= 6 usual
```

**Pitfalls**
- The largest detail near the press is often the background's. "More than on **every** side" is what makes it a small subject.
- On a large subject its parts must not be taken for small ones: they have detail beside them.
- In photographs, pressing beside something small still fails often: 32 % kept, a provisional number. There is often something at the press itself.
- A press on a black picture must wait. Otherwise black is the subject.

## 6. The look and its comparison

**Why:** a look must survive blur, a change of light, a cover, and a background that changes behind the subject. One area with one difference does not.

```text
Look(P, p):
    inner = 12 x 12 samples of P[320], outer = 20 x 20 of P[160], wide = 9 x 9 of P[80], each centred on p, with one more sample around
    contrast[area] = mean |Y - mean Y|;  colour contrast the same on every second sample
    light = s.light;  place = p                                         # carried along by the scene from now on

surface(look, area, q, loose = no) -> cost per patch:                   # inner 3 x 3 patches, outer 5 x 5, of 4 x 4 samples; wide 1
    t = the look's samples at the light of now;  z = the picture's samples at q
    off = clip(mean(z.Y - t.Y), -16, 16)                                # inner: 8. A little brightness is free
    limit = clip(3 * contrast, 24, 90)
    e = mean over the patch of min(|z.Y - off - t.Y|, limit)
    g = mean over every second sample of min(|z.Cb - t.Cb|, 40) + min(|z.Cr - t.Cr|, 40)
    cost = 256 * (max(e - noise, 0) + max(g - noise, 0)) / (contrast + 3 + noise)                       # noise: scene.noise, levels
    at most 512;  512 if the middle sample is outside of the picture
    loose: only what lies outside of lo..hi counts, lo and hi halfway from the sample to its lowest and highest neighbour

joint(look, q, loose = no):
    for every patch but the middle one of each area:
        cost = min(cost at q, cost of the same patch where the scene carried the look + STAYED)         # it may be background
    in = weighted mean of the inner patches, weights 1 2 1 / 2 4 2 / 1 2 1
    out = weighted mean of the outer patches, weights 4 in the middle, 2 in the ring around it, 1 at the rim
    return max((in + out) / 2, (middle patch of inner + middle patch of outer) / 4)
```

`joint` is worked out on a grid of 2 px. The outer area moves in steps of 4 px, so two places share it.

**Pitfalls**
- **Patches of sky fit anywhere.** So the middle patch always has to be the subject, and has to fit by itself: the `max` in the last line.
- Without `STAYED` every patch is cheap as background, and the subject can be anywhere.
- Dividing by the contrast makes one limit good for dull and for rich subjects. The `+ 3 + noise` keeps a plain subject from making noise count.
- Leaves and grass are finer than the samples: the same leaf gives other values half a sample on. `loose` allows for that, but fits more places, so it is only used in `stands`.

## 7. Small spots and tones

**Why:** a bird beats its wings: its look is a new one in every frame, and most patches are sky. What stays is that there is something of its tone, and nothing else around it.

### A spot before plain surroundings

```text
Blob(P, p, most = 32):                                                  # P[320], all in cells
    for mode in (one tone, several tones):
        for r in SIZES up to most:
            around = box_mean(P, 3r);  D = P - around                   # differences from the surroundings
            tone = mean of D over the 5 x 5 samples at p, each weighted by |D|1             # |.|1: sum over Y, Cb, Cr
            if |tone|1 < FAINT: next r
            every = 0;  w = weight(D);  spot = settle(w, p, r)
            if mode is one tone: t = the largest |D|1 in the box of p
                if t >= 60 and at least a quarter as many samples as have weight have none, but |D|1 > max(20, t // 6):
                    every = max(40, t // 4);  w = weight(D);  spot = settle(w, p, r)                    # dark wings, a light belly
            if spot.ring <= 48 and big(spot - p) <= r + 2:
                even = |sum of D|1 / sum of |D|1 in the box, over samples above FAINT, >= 205/256
                find its core;  mass = spot.mass;  offset = core - p
                rough = max(PLAIN, 1.5 * unevenness(spot))
                if r > 12 and (not even or rough > 128) and not (every and rough <= 64): give up in this mode
                return found
        if no several tones were noticed: break
    return none

weight(D) = clip((d - 64) * 256 / 192, 0, 256),  d = 256 * (D · tone) / (tone · tone), or 256 * |D|1 / every if every
settle(w, p, r): move the box of half size r to the centre of the weight in it, at most 4 times
    mass = weight in it;  ring = 256 * (weight within r + max(r, 6) - mass) / mass
unevenness(spot) = mean |D|1 from r + 1 + r // 2 to r + max(r, 6) around it, 256 = |tone|1 (or every)
core: for r >= 6, if (even or every) and the box is less than 100/256 full: settle again with r // 3 (at least 2)
      from the expected place (from the spot if that is over r / 2 away); taken if within r. It is the body, which stays while the wings beat. Else the spot
```

```text
Blob.find(P, p, reach, q):                                              # p and q: two places where it can be
    p, q += offset;  away(z) = the smaller distance of z from p and from q
    full(z) = weight in the box of z;  good = min(256 * full / mass, 256)
    the two best places by good - 128 * away / reach, within reach, 2r + 2 apart, good >= LEAST;  settle each
    clean(spot, k) = ring <= RING * k and LEAST <= 256 * spot.mass / mass <= MOST
    if there is no known mate and the best one is not clean: none
    if there are two:
        with a known mate: the one from which the other lies where the mate should be, if that is clear (one error under half of the other)
        else the nearer one, if the other is at least twice as far; else none
        if the other has at least half the weight:
            if they are more than a box apart and the mate is known: take it out of the picture, it is no unevenness; settle again
            if they are more than a box apart or the mate is known: remember it as the mate
    one = known mate, only one spot, and the mate should be within 3r + 2                               # the two are one now
    if there is a known mate: the chosen one has to be clean, twice as much ring allowed if `one`
    if not `one` and unevenness(spot) > rough: none
    return it with its core
took(spot): mass += (spot.mass - mass) // 16
```

The **mate** is another spot like the subject: a second bird. Its place is kept relative to the subject, with a speed, for 1000 ms. It counts as known after three sightings. When two birds cross, this tells which one is which.

### Tones

The same search before surroundings that are not plain. The weight of a sample says how much more often its tone occurs in the subject than around it.

```text
number(sample) = 16 steps of Y, 8 of Cb, 8 of Cr = 1024 tones           # colours in steps of 4 around grey, the rest in the outer steps
    Y first brought to the light in which the tones were learned: the middle of its step * light then / light now, at most 255          # a table of 16, not a division a sample
count(samples) = how often each tone occurs, spread to the neighbours in each direction (1 2 1) / 4, 4096 in all
W[t] = clip(256 * (own[t] - 2 other[t]) / (own[t] + other[t]), 0, 256) if own[t] > 4, else 0

Tones(P, p, blob):
    with a blob: own from its samples with weight >= 128, other from the rest outside of it; the same r and offset
    else for r in 4 6 8 12: own from the box, other from r + 2 + r // 4 to 2r + 6 around it
        good if settle(W) gives ring <= RING, weight >= 48/256 of the box, and a middle within r // 2 + 2
learn(p, seen): other += (count of the surroundings - other) // 4                                       # every time
    if seen: own += (count of the samples there with weight - own) // 32                                # slowly
there(q): is at least LEAST of the usual weight at q?
```

`find` is the one above with `W` as the weight, without unevenness and mates.

### The use of both in a frame

```text
by_spot():
    for cue in (blob, tones):
        if cue is tones and turns and s.unseen is odd: next
        spot = cue.find(P, was + u, reach = min(24 + 3 max(s.gap - 20, 0) / 8, 320) cells, put + v)
        q = spot's core - offset
        if s.gap <= BRIEFLY and stood_still() and big(q - put) > max(16 px, cue.r cells): next          # what stood does not jump
        if cue is tones and not believed(q): return no
        cue.took(spot)
        if cue is blob: { s.trial = none;  s.still = 0 }
        if not cue.even:                                                # it has a pattern: the look says better where
            f = look_around(q, 6 samples, expected = q);  if f.first <= CHANGE: q = f.place
        tones.learn(q, seen = cue is blob)
        s.ghost = s.ghost + shift + steady if s.still and s.ghost, else q
        v += (q - put - v) // max(s.unseen + 1, 2);  u += (q - s.at - u) // max(s.unseen + 1, 2)
        s.at = q;  state = LOCKED;  s.unseen = 0;  s.seen_at = s.sure_at = time;  s.own = s.changed = s.kept_for = 0
        if cue is tones, no blob, and 100 ms since the last try: try Blob(P, q); keep it if its r is 1/2 to 3 times the tones';  scene.places = PLACES
        if s.known < 4: steady = 0
        else if not s.still: steady += nearest(v - steady, 6), or steady = v if it was 0
        return yes
    if not turns or s.unseen is even: { s.trial = none;  s.still = 0 }
    return no

if s.tones and not found, expected becomes:
    if s.known >= 4: v = steady if s.unseen == 0 and big(steady) >= 2 px;  expected = put + v
    else expected = was + u, unless sure and scene.rich and the first look fits at put at least as well (inner area)
    move it into the picture;  tones.learn(expected, seen = no)

believed(q):                                                            # a dark gap in the leaves has the bird's tone too
    w = steady;  trial = s.trial;  s.trial = q
    if big(w) < 2.5 px:                                                 # it stood
        return yes if there is a blob, or q within max(16 px, r cells) of expected + v, or s.known == 0
        return look_around(q, 4).first <= LOCK_FIRST
    if trial: m = q - trial - shift                                     # the spot's own movement
        s.still = min(s.still + 1, 6) if 4 (m · w) < w · w else max(s.still - 1, 0)
    if s.still >= 3:                                                    # it stands in the scene: it is not the bird
        if s.still == 3 and s.ghost: expected = s.ghost - w
        v = w;  return no
    if s.gap <= 100 and q within max(6 px, r / 2 cells) + big(w) // 2 of expected + v: return yes
    s.agreed = s.agreed + 1 if trial and big(m - w) <= 3/4 big(w) else 0
    return s.agreed >= 2
```

**Pitfalls**
- **The middle of the weight moves with the wings.** Hence the core.
- **`steady`, not `v`:** one wing beat is a large movement.
- Before leaves there are always gaps of the bird's tone, and this is still the weakest case: 8 % kept.
- A second bird close by makes the surroundings "uneven". So a known mate is taken out before the surroundings are judged.

## 8. Where to search, and what to believe

```text
far_cost(q): d = the smaller distance of q from expected and from expected + v
    return 4 * min(d, 8 px) in px + prior * (bits of d // 8 px)         # 0 below 8 px, 1 below 16, 2 below 32, ...
    prior = PRIOR if s.gap < 80 or s.tones, else PRIOR / 2

look_around(p, reach):                                                  # reach in samples of 2 px
    looks(q) = (joint(first, q) + joint(recent, q)) / 2 on the grid around p
    best = the least looks + far_cost
    if there is a grid place within 1 px of expected, and it is worse than best by SAME at the most:
        s.doubt = best is more than 2 px from expected;  return expected                                # noise must not decide
    return best, sharpened by vertex() on looks                         # with .first, .recent, .total

far_places():                                                           # at most 3
    middle and reach in samples of 8 px: expected, 16 x 13;  32 x 20 if s.gap >= 80 or s.adrift
    if s.gap >= SEARCH_AFTER or s.adrift: in turns expected, the left and the right half of the picture
        (a quarter from the edge, at half height, reach 20 across; in 1:1 at 240 and 400 px)
    the 3 lowest of surface(first, wide) + surface(recent, wide) (once if they are the same) + far_cost (not if adrift), 3 samples apart
```

```text
by_looks():
    near = look_around(expected, 8 if s.gap < 100 else 12)
    if big(v) > 6 px: near = the better of it and look_around(expected + v, 4)
    others = look_around(q, 4) for q in far_places()                    # not in the frames in which it is the tones' turn
    near = the best of near and the others within 16 px of it;  far = the others beyond 16 px
    away = s.gap > 120                                                  # what covers it may look a little like it

    seen = none
    if near.first <= CHANGE or fits(near, FAR_FIRST if away else LOCK_FIRST, LOCK_RECENT)
       or (s.changed > 0 and s.gap < 100 and near.recent <= RENEW / 2): seen = near
    f = the one of far with the least looks                             # not total: a runner is far off within a frame
    if fits(f, FAR_FIRST, FAR_RECENT, MARGIN): seen = f
    if seen and s.tones and not tones.there(seen): seen = none
    if seen and s.plain and (not sure or expected is outside of the picture): seen = none

    if s.grain:                                                         # only a place with that much detail can be it
        kept = seen;  seen = none
        q = grain.find(expected + v, min(12 + max(s.gap - 40, 0) / 8, 40) cells)
        if q: f = look_around(q, 2, expected = q)
            if f.first <= FAR_FIRST or (f.recent <= LOCK_RECENT and not away): seen = f
            if kept and kept.first + MARGIN / 2 < f.first and grain.find(kept, 2, least = 1/2): seen = kept

    s.ahead += shift + course * dt / 1024;  drop it if it leaves the picture or s.adrift
    s.part = no
    if not seen and s.ahead and s.walked >= 4 and not (s.plain or s.tones or s.grain):
        g = partly(first, s.ahead, 12, strips = yes);  brief = time - s.whole <= BRIEFLY
        if g.cost <= HALF and g.cost <= 5/8 g.elsewhere and (not brief or g within 6 px of s.ahead): seen = g;  s.part = yes

    s.slow = s.slow + 1 if near.first > SLIPPED else 0
    if s.slow is a multiple of 4 (not 0): seen = slipped(near) or seen
    return seen, near

fits(o, first, recent, margin):
    rival = the least looks of all other places more than 16 px from o, and NOTHING (512 for near while not away)
    if a margin is given and o.looks + margin >= rival: no
    if o.first <= SURE_FIRST and 5 o.first <= 2 * min(first of those others, NOTHING): yes              # nothing else is half as good
    return (o.first <= first and o.recent <= recent) or (o.first <= SURE_FIRST and o.recent <= CLEAR)
        or (o.looks <= CLEAR and 2 o.looks <= rival)
```

```text
partly(look, p, reach, strips):                                         # it goes behind something, or comes out
    sides = the side in front by its course; also the one behind if time - s.whole <= BRIEFLY
    for each side: a strip (the patches beyond the middle) if strips, and the half with the middle
        cost(q) = mean of inner and outer patches of that part;  elsewhere = the least cost more than 4 samples from the best
    return the one that stands out most (cost / elsewhere)

slipped(near): a = the least joint(first, q) within 16 samples of near
    needed gain = max(GAIN, a // 3) if near is seen and a <= AWAY, else a + 10
    return q if a + gain <= near.first

stood_still(): sure and scene.rich and scene.quality >= 300/256 and s.own, big(steady), big(v) all <= 4 px
               and not (s.walked >= 4 and big(course) > STANDING)
in_the_blur(): stood_still() and not s.plain and time - s.sure_at <= BRIEFLY and time - s.turned <= BRIEFLY / 2
stands():
    no if not sure, s.plain, s.blob, s.adrift, or it walks (as above)
    with tones only if scene.rich and big(steady) <= 1.5 px and big(v) <= 2 px
    c = joint(first, expected, loose) within 6 samples;  here = its least within 2 samples;  rim = the mean of its outermost places
    return here <= (LOOSE if s.gap <= SEARCH_AFTER else LOOSE / 2) and rim - here >= BESIDE
```

**Why these limits**
- **Two looks.** The recent one follows slow changes. But it may have been taken in a blur, or of what covers the subject. So a very good first look is enough by itself.
- **Beating others is worth more than being good.** A blurred subject has a high cost everywhere, but nothing else is half as good.
- **`in_the_blur` does not ask what the subject looks like at all.** In a fast swing it can't look like itself. This rule is what kept photographs through fast swings.
- **`stood_still` guards both ways:** what stood does not jump, and only what stood may be held by the scene.

**Pitfalls**
- A place found by a side of the subject must not teach anything: neither look nor course.
- A walker loses the box little by little, and the recent look goes along with the box. Only the first look notices. Hence `slipped`.
- After a loss the limits get stricter, not looser: what covers the subject looks a little like it.

## 9. After the decision

```text
learn(o):                                                               # seen by its looks; put: where the scene had it
    m = o - put
    if o.first <= CHANGE and not s.part:
        if s.unseen == 0: s.walked = min(s.walked + 1, 8);  course += trunc((clip(m, 40 px) * 1024 // dt - course) / s.walked)
        s.ahead = o
    v = (v + m) // 2 if big(m) < 12 px, else m // (s.unseen + 1)
    u = (u + o - s.at) // 2
    if not s.part: s.whole = time
    s.at = o;  s.unseen = 0;  s.seen_at = s.sure_at = time;  state = LOCKED;  s.own = big(v)

    if time - s.turned > BRIEFLY / 2:                                   # not in a blur
        s.changed = s.changed + dt if o.first > CHANGE and o.recent <= RENEW else 0
    if s.changed >= CHANGED_FOR:                                        # it looks different by now, and gradually
        s.changed = 0
        if s.plain or big(course) <= STANDING or partly(first, s.at, 4, strips = no).cost > 4/5 o.first:
            s.first = Look(P, s.at)                                     # else half of it looks as before: it goes behind something
    s.kept_for = s.kept_for + dt if s.doubt and s.kept_for < 200 ms else 0
    if o.recent <= RENEW and o.first <= LOCK_FIRST and s.kept_for == 0
       and (time - s.renewed >= HOLD or big(shift) > CALM or o.recent > HURRY):
        s.recent = Look(P, s.at);  s.renewed = time

left_behind():                                                          # with the look of the press, where the scene carried it
    no if that place is over 12 px from s.at, or the inner contrast is under 7
    c = its inner patches at the best of the 3 x 3 places there;  rim = mean of the 8 outer ones
    return rim <= AROUND_SAME and middle patch >= max(LEFT, 3 rim)
```

**Pitfalls**
- **Renewing the recent look in every frame** adds up errors of a fraction of a pixel until the box has slid off. So it is held for 250 ms if nothing calls for a new one.
- **`doubt`:** a slow movement of its own only shows against a look some frames old.
- **A bird that flies off** leaves a background that fits all around. `left_behind` sees that only the middle has gone.

**Losing and finding again**, in one place: up to 80 ms searches stay small. From 120 ms on the limits are stricter. Until 200 ms the scene may hold a standing subject through a blur. From 250 ms on the whole picture is searched in turns. From 300 ms on only the first look counts, from 3 s on only the look of the press. It is never given up; a new press ends it.

## 10. Growing and shrinking

**Why:** looks are compared at one size. At about 1.5 times the size the subject no longer looks like itself ([going-nearer.md](study/going-nearer.md)). The same when it goes away.

```text
Size.step(P, p, seen, small):                                           # after each frame. A look of 24 x 20 samples of brightness
    if no look: if seen: take one at p (needs 4 levels of contrast);  return no
    p += off;  middle = total * (1 + rate * dt)
    for k in TRIED: cost[k] = unlike(the picture around p read as if it were middle * (1 + k / 256) large)          # never from a finer picture than the look was
    best = the least cost, at equal cost the size nearer to middle;  same = cost at the unchanged total
    if cost[best] > (CLEARLY if small else UNLIKE_SIZE):                # nothing fits: the size stays
        rate *= 3/4;  steady = 0;  after 5 such frames, if seen: a new look at the place;  return no
    wants = wants + 1 if same - cost[best] >= 6 + cost[best] / 8 else 0
    at rest = rate < a third a second, and (rate > -a third or best is one of the larger sizes)
    if at rest and wants < 3: keep the total, use the shift found for it
    else: total = that size, sharpened by vertex() between the tried ones (12/256 apart), within 1/8..12
    off += half of the shift
    if off is over 8 sample distances of the look: drop the look, steady = 0, return no                 # the place is somewhere else by now
    rate += (the change just seen - rate) / 2, at most 1/8 in 16 ms
    steady += 1
    if seen and total is over 3/2 or under 2/3 of the size at the look: take a new look
    return yes

unlike: the look is brought to the mean and the contrast of the picture of now; a picture with under 3 levels of contrast fits nothing (255)
    level = summed contrast of the picture of now // 32 + 35            # over 28 x 20 samples, 2 more on each side
    d = over 15 patches of 8 x 4 samples the sum of min(summed |difference|, 2 level)
    return 8 * the least d // level, over shifts within 2 samples each way, and that shift              # 240 at most
```

`off` is the way from the followed place to the look's own middle. The look covers 48 px across at the press, 2 px a sample; the distance of its samples grows with the subject, from 1.5 up to 8 px. The reduced picture is chosen so that a sample of it is at most about two of the look. `small`: a spot of less than 8 cells half size.

```text
grow():                                                                 # at the end of each frame
    if not Size.step(P, s.at, state is LOCKED, small): return
    if state is not LOCKED:                                             # perhaps it doesn't look like itself because it has grown or become smaller
        q = s.at + Size.off
        if not 16/17 learned <= total <= 17/16 learned and steady >= max(s.unseen, 3) and Size.cost <= 80 and s.gone < 3 and q in the picture:
            s.at = q;  state = LOCKED;  s.unseen = 0;  s.seen_at = s.sure_at = time;  learned = 0;  s.first = s.recent = Look(P, q)
        return
    if s.gap <= 100 and steady >= 3 and not 8/9 learned < total < 10/9 learned:
        s.first = s.recent = Look(P, s.at);  s.renewed = time;  s.changed = 0
        if not 4/5 known_at < total < 6/5 known_at: s.origin = s.first;  known_at = total
        make blob and tones anew if there were any
        if it has grown and a spot is 32 cells already: drop that cue   # its looks are better from now on
        if total > 2: s.grain = none
        learned = total
```

`learned` is the size at the last new look, `known_at` the one of `origin`; both 1 at the press.

**Pitfalls**
- **A plain or black picture counts as "grown"** if the look's contrast is simply scaled down to it. So the picture needs contrast itself.
- At rest a new size has to be clearly better three times, else the square pumps.
- **Reading a smaller size from a finer picture** than the look came from makes it unlike the look by that alone. Then the size stands still when the subject goes away.
- **Blur looks like growth.** With the lens far behind, a subject that goes away can seem to become larger.
- Two birds that cross look like one larger bird. So a small spot has the stricter limit.

## 11. The square

**Why not a filter:** a filter that calms the noise trails behind in a swing. So the square is carried by what is well known, the scene's shift and the subject's usual movement. Only the rest is smoothed.

```text
side_for(spot r, grain r) = max(1.4 * 2 * half size in px, 24), or 30 if neither is known               # half size = 2 px * r
square.step(dt, at, shift, seen, size):                                 # dt 1..100 ms
    want = clamp(side at the press * size, 24, 360);  side = clamp(side, want * 15/16, want * 17/16)
    predicted = place + shift + own speed * dt;  e = at - predicted
    if big(e) > 24 px: place = at;  speeds = 0;  done                   # found again elsewhere
    share = min(max(big(e) - 3 px, 0) / 6 px + dt / 96 ms, 1)           # hardly followed when small, at once when large
    place = predicted + share * e;  own speed += share * e / dt / 16
    if not seen: own speed *= 7/8
    way = the movement of the place in the picture, smoothed over about 30 ms
    lead = way * LEAD, at most 40 px, times clamp((|way| - 40 px/s) / 40 px/s, 0, 1)
draw at place + lead, in another colour if the state is not LOCKED
```

**Pitfalls:** the screen shows a picture later than it was taken; about 0.13 s was assumed here. Leading by all of that shoots past where a swing stops, 70 ms did not. **The focus uses the tracker's place, never the square's.**

## 12. The focus

**Why:** the usual rule takes the best reading near the point. When the subject gives none for a moment, that is the background's. So the question is not which point is best but **which reading is believed**.

Distances are in the lens's or the camera's own unit, **larger is nearer**. `depth` is the depth of field in that unit, from the record. All rules count time, not records. They were made to be the same at 7 and at 97 records a second.

| name | value | |
|---|---|---|
| `NEAR` | 3 depths | so far off a reading still fits |
| `CLOSER`, `FARTHER` | 100 ms and 2 readings, 160 ms and 4 | must speak for another distance, nearer or farther |
| `SETTLE` | 200 ms; up to 600 ms with fewer than 3 readings | at the start the median counts |
| `SILENT` | 200 ms | then the points beside may teach |
| `NONE` | 100 ms | then any point of the window may begin |
| `CARRY` | 300 ms | the subject's speed is carried on so long |
| `LONGEST` | 200 ms | one record counts no longer than that |
| `HELD` | 1000 ms | a hold, and what a refusal keeps the camera from |
| `GREW` | 1/8 | "it has grown"; 1/9 less: "it has become smaller" |
| `STEPS`, `AWAY` | 3 readings, 12 depths | going away step by step: all three together 12 depths, four 6, five 4 |
| `LEAVES` | 500 ms | so long after the last such step the lens goes after them |
| `REST`, `ASIDE` | 500 ms, 10 depths | a lens that rests so near is there |

### Which reading is believed

```text
allowed(record, follower's point f, sure, lost) -> the points that may be used:
    passed = min(time since the last record, LONGEST)
    usual += (size - usual) * passed / 1000 ms                          # the size's mean over the last second
    if lost: forget the doubts;  return none                            # the focus stays
    near = the valid points within 1 of f;  own = the reading at f, if valid

    if nothing was used yet, or this is the first reading at f itself:
        if nothing was used yet, near is empty and 100 ms have passed: near = all valid points
        if near is empty: return none
        take own, else the nearest point to f, of equal ones the nearer distance; begin the history with it;  base = (it, size);  return it
    if own is short() and a point of near is not:                       # on the edge: it reads half of the background
        if speaks(own, farther, passed / 8): base = (own, size);  return f, used
        own = none, near without f
    if own: passed = min(time since the last reading at f, LONGEST)
    if own and sure and still settling:
        median of all readings so far is the distance;  base = (median, size);  return f if within NEAR of it, else none

    under way = steps >= STEPS
    if own, or near is not empty and under way:                         # only f itself can begin it
        d = own, else the nearest distance of near;  most = the nearest distance of near
        if (sure or under way) and depth <= recent - d <= (recent - infinity) / (2 if under way else 4)
           and most <= (top - steps * depth if steps else recent):      # nothing beside it still reads where that began
            steps += 1
        else: steps = 0;  top = d
        recent = d
        if under way now and (steps - 2) * (top - d) >= AWAY depths:
            leaving = time;  forget the doubts;  goal = d;  use d;  return that point

    x, slack = expected distance now (below);  gate = NEAR - 1 + min(slack, 4) depths
    fits = the points of near within gate of x                          # if grew(), shrank() or leaves(): of anything between the recent distance and x
    if grew(): fits += own (without it: the points of near) if nearer than the recent distance and as_large()
    if own is farther than the recent distance and as_small(own): fits += f;  if it did not fit before, forget the history
    if own:
        if f in fits: doubts -= passed / 2; forget them if they were for farther or are used up;  use own;  return f
        if own is nearer and the size has grown by 1/8 since the goal was read: passed *= 2
        if speaks(own, nearer or farther, passed if sure or nearer, else passed / 8): use own;  return f
    else if near is not empty and f was silent for SILENT:
        b = the point of fits (or of near) closest to x
        if fits: forget the doubts, use b                               # it teaches
        else if not sure and speaks(b, ..., passed / 8): return b, used
    return fits                                                         # empty: the focus stays

speaks(d, side, ms): another side than before: begin anew;  add d and ms
    yes if ms >= 100 and 2 readings (nearer), or >= 160 and 4 (farther);  the history is then these readings
```

```text
expected(now): the last 7 readings, at least 25 ms apart;  now at most 300 ms after the last one that was used
    speed = (median of the newer half - median of the older half) / their median times, 0 if they differ by less than 1 depth
    x = median of the last 3 + speed * (now - their median time);  slack = 1 + |speed| * time since the last reading, in depths
goal = the last own reading that was used while the tracker was sure, or in leaves()
    if points near f are used that lie more than NEAR from the goal: the goal is forgotten, as the focus goes somewhere else,
        unless as_large() or as_small(); if as_large(), then the new distance is the goal, once the size is calm and the distance has come about as much nearer
grew():        the size is over 1/8 above the smaller of `usual` and the size at the goal
by_size():     infinity + (goal - infinity) * size / size at the goal
as_large(d):   grew() and d <= by_size() + (by_size() - goal) / 4 + NEAR
shrank():      the size is over 1/9 below the size at the goal
as_small(d):   shrank() and d is no farther than by_size() by more than max((by_size() - infinity) / 8, NEAR)
leaves():      within LEAVES of `leaving`
short(d):      the size is over 1/8 above the base's, and d - infinity < 3/4 (base - infinity) * size / base size
```

**Pitfalls**
- **Points beside f must not teach** while f speaks. They led the distance away step by step until the subject itself did not fit.
- **Farther needs longer than nearer:** the edge of a point only ever sees something farther away. So a farther reading is right at once in two cases only: the subject has become as much smaller, or the readings go away step by step.
- **The size is late when a subject leaves from very near:** the picture is blurred before it is smaller by a ninth. But the readings then go away in even steps, while something behind a subject at rest comes as one leap.
- **Only f may begin the steps.** A wall or a hedge that slopes away beside a subject at rest looks the same to the points beside it.
- **No refusal of f may last for good.** An unsure tracker slows the farther ones down to an eighth, it does not stop them.
- **The camera's own fallback:** after some seconds without readings it may run the lens through its range. A rule that refuses readings has to keep it from that for `HELD`, and then let it. If the subject's distance is not known, readings more than one point away from f don't renew that hold, else nothing would ever find the subject again.

### Prediction

The speed above only decides which reading is believed. Where the lens goes in a movement is the camera's own prediction. Two things are added in the middle of the picture:

```text
if sure and grew():  target = the recent distance if points near f were used without f itself, else by_size()
    if target is more than NEAR nearer than where the camera sends the lens: send it to target
if goes() and (sure or leaves()) and not lost and (own was used, or nothing near f was):
    if the goal is more than NEAR farther than where the camera sends the lens: send it to the goal;  going = yes

goes():  lately = the size is over 1/9 below `usual`;  going = going and lately
    return leaves() or going or (lately and the goal is no farther than infinity + (base - infinity) * size / base size, with the slack of as_small())
```

A subject that goes away is an outlier to the camera's prediction at first, so the lens would stand still. It is sent only to a distance that was **read**, never by the size alone.

### At the side, where nothing can be measured

```text
at_side = the goal is known, the subject is seen outside of the columns with phase detection, and the tracker was sure within 2 HELD
while at_side:
    keep the measuring window inside those columns, so that the camera does not scan
    if it has just come to the side and grew(): goal = by_size()
    lens to the goal, if nothing near the subject was measured there
    there = the lens is within NEAR of the goal, or rests for REST within ASIDE of it
    "in focus" = there and the tracker was sure within HELD
    if the lens is not there for HELD: the goal is forgotten, and the camera may scan
```

The time since the tracker was sure is counted in its own time, in which a gap without pictures is 250 ms at most. Otherwise a burst would end the hold.

### The short scan at the side

```text
ask: while the focus is held and the lens has been there, once the picture is calm (2/16 px a ms at the most):
    compare the look of the subject at 5 sizes 24/256 apart with no change, one size a frame, and then its height alone
    ask if the size has changed by 10 % (nearer than 1.5 m: 5 %) and by 4 depths, clearly, three times in a row and for 500 ms
    the height has to have changed too: who turns round gets wider, not taller
    not within 3 s of the last ask
request: at_side, lens there, sure, no burst, 3 s since the last scan of this press; else the ask is dropped
look:    three pictures, a step farther, at the goal, a step nearer (a step: at most 2.5 depths)
    the subject's point must be sharper by a tenth on one side than in the middle and on the other side; else back to the goal
search:  from the goal 10 depths that way, never further
place:   of the 3 x 3 points around the subject's: groups within 1.5 depths; the nearest median of a group of two or more
    not if at least 3 points show no subject and half of them say the same (within 2 depths)
    not if the points whose place it is were not seen to fall: the best picture is neither the first nor the last,
        and the lens stood at least 1 depth from its last place
goal = the place, if there is one;  the lens goes to the goal in any case, then phase detection is asked again
```

**Pitfalls**
- **A contrast that only rises** gives the end of the scan as its "peak".
- **The background is in the window too.** What lies behind the subject can't be in front of it: hence the nearest group.
- After a scan the size has to be learned anew, but only when the lens is back: before that the picture is not sharp.

### A camera with contrast detection only

**Not built and not tried.** What follows is put together from the hold and the short scan above, which were made for the part of the X-T2's picture without phase detection. Those ran with Fuji's own code in an emulator with a made-up lens; the points marked (idea) did not run at all.

**The tracking stays as it is.** Sections 1 to 11 use only pictures and times. The follower says where the subject is, how large, and whether it is sure. With slower live view, scale by time as in [Parameters](#parameters-and-how-to-scale-them).

**The focus is "at the side" in the whole picture.** There are no readings, so "Which reading is believed" and the camera's prediction fall away. What is left: hold the lens at `goal`, and measure again only when there is a reason. Do not scan all the time: each scan makes the picture unsharp, for the user and for the follower.

```text
press:   the camera's own contrast AF once, in a small window on the subject;  goal = its place;  remember the size of the subject there
each picture:
    aim the window at the follower's point
    lens at goal;  "in focus" = the lens is there and the follower was sure within HELD
    if the follower is not sure: no scan, the lens stays
    reason = the size has changed (the "ask" above)
          or the contrast at the subject's own point has stayed clearly below what it was at goal, while its look still fits     # (idea)
    if reason, and the last scan is long enough ago:
        first = nearer if the subject has grown, farther if it has shrunk, else not known
        look:    a step farther, at goal, a step nearer: which side is sharper?
        search:  that way only, a short range, until the contrast has been seen to fall again
        goal = the place, if there is one;  else the old goal
        lens to goal;  when it is there, and not before: learn the size and the contrast anew
```

- **Contrast has no sign.** One picture says "less sharp", never which way. The size gives a first guess for free: `by_size()` says about how far as well. The look of three pictures then confirms it, or contradicts it. Do not leave the look out: who turns round or stretches out an arm changes size too.
- **Steps in depths of field**, not in units of the lens. Here a step is at most 2.5 depths and the search goes at most 10. A search of 5 depths took 4 to 6 pictures; look and search together 270 to 350 ms in the emulator, at 18 ms a picture. With slower live view it takes longer, at 30 pictures a second perhaps up to twice that.
- **A peak has to be seen from both sides.** The best picture may not be the first or the last of the scan. Else the end of the range is taken for the subject.
- **The background is in the window.** Use the smallest window there is, or several small ones: of the places around the subject take the nearest that two or more agree on. With one large window the background wins often, most of all when searching farther.
- **Compare contrast with care** (idea). It also falls when the light goes down, when the subject turns, or when the picture is shaken. Divide it by the brightness, do not compare in fast swings, and want it for some 300 ms.
- **Which picture belongs to which place?** The lens moves while the picture is exposed and read. Note the lens's place for the time of the exposure; a delay of one picture is an error of a whole step.
- **While the lens scans, the follower must not learn.** Let it go on by the movement of the scene and the looks it has, and take no new look and no new size from unsharp pictures.
- **A subject that comes steadily nearer** (idea). Between scans send the lens to `by_size()`, and let each scan correct it. This needs the lens's place for infinity. Without it, use the last two or three places and their times, and carry on for no longer than `CARRY`. For one that goes away, only go to places that were measured.
- **Keep the camera's own full scan away** while the follower is sure, and let it come after the subject has been lost for `HELD`. It is what finds the subject again when everything here is wrong.

**Expect less than with phase detection:** a slow or steady subject should work, one that runs straight at the camera will often be behind. A good order to build it: tracking and square alone, then hold with one scan at the press, then the scan when the size changes, and the ideas last. Where these places are in the X-T2's firmware, as an example of what to look for: [porting.md](../../docs/porting.md#4-the-short-contrast-scan).

## Making it fast enough

None of this changes the result by intent; where the reference already does it, it is said. Counted instructions, not cycles, for ARMv7 without vector instructions, from [ultratrack.md](ultratrack.md#cost): the press below 15 million, a later frame up to 13.5 (the Python version, before the last changes for speed: 14.5, 15.6, one frame of 16.03). The camera's own tracking has 16.7 at most. The time a frame may take is **not known**. Memory: about 85 KB kept from frame to frame, the rest working space.

| what | where |
|---|---|
| Running sums for all box means | reference and C |
| Coarse to fine: 1081 shifts at 40 wide instead of the same reach at 160 | reference |
| Every second row at 40 wide, every second row and column in the fallback of `refine` | reference |
| Colour compared at every second sample | reference |
| Dear searches take turns: blob and tones by frames, the far places by thirds, the size at the side one a frame | reference. Meant to keep a frame below about 15 million |
| After a find at another size only the look is made; blob and tones wait for the next frame | reference |
| Costs of the background patches are kept for a frame | reference |
| Detail in 8 bits: differences are cut off at 60 anyway | reference |
| Vector instructions for the loops over pixels | C, `ultratrack/follow/ultra_pixels.c`; the plain version gives the same results |
| Looks stored in the order the vector loop reads them | C, `ultratrack/follow/ultra_look.c` |
| Following the outline of a plain subject was dropped for room | it cost 3 of 32 plain cups |

If you have time to spare: compare every row, search blob and tones in every frame, and search the whole picture at once after a loss.

## A minimal version

Build in this order, and measure after each step. The figures are from this project's simulator. **Those for photographs are provisional** (the colours were handed over wrongly, see [ultratrack.md](ultratrack.md)), and most steps were never measured alone: then no figure is given.

| step | gives | figure, if there is one |
|---|---|---|
| 1. `scene.step`: coarse, middle, fine. The place is carried by the shift | recomposing on a subject that stands | with the camera's own search started there: 234 of 240 rendered hand-held turns kept, without it 109 ([from-scratch.md](study/from-scratch.md), an early version) |
| 2. The first look, `joint`, `look_around`; "not seen" as an answer | the subject's own movement, covers, lookalikes | an early version kept 275 of 340 such scenes, the camera's own 140 (same page) |
| 3. The recent look, the far places, `fits` | slow changes, runners, finding again | not measured alone |
| 4. `enough`, the bridge, the older picture | empty skies, jolts, no creeping | the bridge: 5 of 432 swings |
| 5. Blob, with the press beside it | small birds | the early version without it was on none of 24 birds of 25 and 35 px in an empty sky at the end, the camera's own on all 24; now 97 % of the sky scenes are kept |
| 6. `in_the_blur`, `stood_still` | photographs in fast swings | not measured alone |
| 7. Tones, grain, `partly`, `slipped`, `stands` | leaves, small detailed things, walkers behind something | birds before leaves are still weak: 8 % |
| 8. Size | coming nearer | focus ready 300 ms after a move from 3 to 0.4 m in 1 s, before 658 (median, modelled) |
| 9. The square of section 11 | no trailing, no trembling | see [square.md](study/square.md) |
| 10. The focus rules; hold at the side; short scan | no jumps to the background | see [guard.md](study/guard.md), [short-search.md](study/short-search.md) |

Steps 1 and 2 are a usable tracker. For a program that only follows something in a film, leave out 9 and 10, and take the size of step 8 for the frame around it.

## Testing without a camera

Everything is in `ultratrack/sim/`. Pictures are fetched or drawn; none come from a camera.

| what | file |
|---|---|
| drawn scenes: textures, own movement, covers, something in front, lookalikes, turning into something else, growing, roll | `ultratrack/sim/rebuild/worlds.py` |
| birds: clear, cloudy, blue, before trees, behind a branch, with beating wings, several sizes and noise | `ultratrack/sim/rebuild/birds.py` |
| small things in photographed panoramas | `ultratrack/sim/rebuild/photos.py` |
| rendered scenes with depth and parallax | `ultratrack/sim/scene3d.py`, `ultratrack/scene/` |
| the hand: tremor, uneven turns, overshoot, roll | `ultratrack/scene/hand.py` |
| distance changes, blur until the focus is there | `ultratrack/sim/rebuild/distance.py`, `nearer.py` |
| people and things at the side, nearer, farther, turning | `ultratrack/sim/rebuild/size_scenes.py` |
| focus readings: an area, not a pixel; easy, likely, hard | `ultratrack/sim/readings.py` |
| marks | `ultratrack/sim/score.py` |
| run cases; compare versions | `ultratrack/sim/rebuild/ultra.py`; `ultratrack/sim/versus.py` |

**Marks for one run** (`ultratrack/sim/score.py`): a frame is **off** if the tracker says "seen" more than 20 px or half the subject's size away. **Kept**: never off, and never more than two frames in a row unseen. **Back**: not kept, but right at the end. **Lost**, **slip**, **drift**: how it ended. A frame in which the subject is hidden is right if the tracker says so.

**What to include**
- **Look-alikes:** a copy of the subject beside it, before a plain and a detailed background; two birds that cross.
- **Hidden subjects:** 0.3 and 0.8 s behind something, during a turn too; something that passes in front; one that walks behind something and comes out.
- **A press beside the subject**, up to 22 px.
- **Nothing to hold on to:** an empty sky, a plain subject, a black picture.
- **The camera's own faults:** shared colours of two pixels, black bands, dropped frames, noise, blur, exposure that changes in a turn.

**Rules that saved us from fooling ourselves**
- Count "wrong while it says seen" by itself. A tracker that never says "lost" looks good otherwise.
- Tune on some seeds, report others, and use fresh ones once.
- Choose the subjects in photographs before the first run.
- Many runs of one scene are not many scenes.
- Check the colour order of your pictures: ours was wrong for the photographs.
- Compare the fast version with the slow one bit by bit, on the same pictures (`ultratrack/sim/rebuild/ultra_arm.py`).

## Not known

Real pictures of a camera, flocks, real plumage, real focus readings, lenses other than 35 mm, and the time a frame takes on the camera. More in [ultratrack.md](ultratrack.md#not-tested).
