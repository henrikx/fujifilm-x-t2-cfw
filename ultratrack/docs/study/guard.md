# Improving the original follower from outside (`ultratrack/sim/guard.py`)

One combined improvement around the original follower and its choice of the focus point: the original code runs, Python around it decides what may be believed. **It was the base of the improved WIDE/TRACKING in `ultratrack/follow/follow.c`** ([room.md](../../../docs/room.md)); UltraTrack ([ultratrack.md](../ultratrack.md)) is another tracker, written from scratch.
All pictures are rendered or synthetic, 35 mm, 16:9, with a simulated hand; the numbers describe the Python version, not a camera. Marks: [README.md](README.md). *kept* = never off the subject and never reported lost for more than 2 frames in a row. The study went through several versions; only the last results are given, and older ones where they show something the later don't.

## Results [M]
Last version, fresh seeds looked at once, "likely" readings ([focus-readings.md](focus-readings.md)). Kept / on the subject at the end / ends on something else:

| | runs | original | **combined** |
|---|---|---|---|
| still subject, fast swing, pressed on it | 408 | 240 / 257 / 130 | **406 / 408 / 0** |
| the same, pressed up to 22 px beside it | 108 | 52 / 58 / 24 | **108 / 108 / 0** |
| moving and small | 120 | 69 / 76 / 29 | **88 / 114 / 2** |
| hidden, lookalike, crossing and others | 84 | 23 / 40 / 44 | **78 / 79 / 1** |
| birds | 84 | 26 / 58 / 18 | **37 / 56 / 1** |
| runner beside a lookalike that stands there | 90 | 30 / 31 / 10 | **24 / 86 / 4** |
| the same, it appears only when the runner leaves | 90 | 35 / 37 / 11 | **31 / 54 / 35: not solved** |

- **Worse than the original:** birds on it at the end, subjects that change their shape (kept 3 of 6, original 5), a runner beside a lookalike (kept without any loss 24 against 30), and the last row.
- **Why the original doesn't go over to the lookalike:** it never looks far, it loses the runner instead. The wide search finds the lookalike sharp while the running subject is blurred, so no limit of likeness can tell them apart. What can: the other thing was already there beside the subject. What was never seen beside it can't be known.
- **Focus right, %, original / combined:** turns 42 / 70, changing exposure 64 / 81, mixed scenes 48 / 75.
- **Spoilt frames** (1, 3 or 6 black, white, too bright or covered frames in a turn, 336 runs): back on the subject at the end in all; one run sat on a wrong place for 0.4 s first.

## What each rule was worth [M]
An earlier version. Kept of 116 (29 kinds of drawn scenes and birds, 4 seeds) with one rule left out (rules: "The parts"):

| left out | fixed (44) | moving (44) | birds (28) | all | |
|---|---|---|---|---|---|
| none | 43 | 28 | 18 | 89 | |
| near (cost for distance) | 29 | 21 | **22** | 72 | needed for lookalikes, hidden and plain subjects; costs a few birds. Runs that end off the subject 21 against 2 |
| take | 30 | 19 | 13 | 62 | the most valuable one |
| centre | 42 | 23 | 16 | 81 | small walkers |
| unseen | 43 | 30 | 16 | 89 | nothing in "kept", as expected: "not seen" counts as lost. While lost the box is 13 px from the subject (median) against 58; hidden in a turn 6 against 113 |
| speed | 43 | 25 | 21 | 89 | **not proven:** moving subjects +3, birds -3. |
| peak | 43 | 25 | 24 | 92 | **not proven:** moving +3, birds -6. |
| distance | 43 | 28 | 18 | 89 | nothing here; it is for subjects that come closer (test) |

Removed without loss: a jump of the distance as a second witness, a check for a rival nearby, starting afresh after three refusals. Removing the second look was a mistake: 94 -> 82 of 116.

## Focus distance, in three settings of the readings [M]
An earlier version. **right %** / error median / error 90 % (depths) / longest time not right, median run (ms) / jumps of more than one depth per second. Right = within one f/2.8 depth of field of the surface under the pressed point. "all" = checks without movement prediction.

| | stock | movement alone | all | all + movement |
|---|---|---|---|---|
| turns, easy (40) | **60** / 2.81 / 4.0 / 83 / 7.4 | **82** / 0.34 / 1.5 / 66 / 7.3 | **93** / 0.28 / 1.2 / 33 / 1.3 | **92** / 0.29 / 1.3 / 33 / 1.5 |
| turns, likely (130) | **47** / 2.28 / 4.5 / 233 / 9.0 | **59** / 0.97 / 3.4 / 167 / 9.1 | **72** / 0.64 / 1.9 / 167 / 2.2 | **67** / 0.68 / 2.5 / 233 / 3.0 |
| turns, hard (40) | **15** / 6.00 / 9.8 / 500 / 17.7 | **19** / 4.79 / 9.1 / 366 / 18.7 | **37** / 1.76 / 3.2 / 466 / 2.5 | **32** / 2.08 / 4.1 / 466 / 3.9 |
| full renders, easy (48) | **44** / 2.14 / 2.9 / 350 / 3.5 | **71** / 0.71 / 1.2 / 116 / 2.2 | **71** / 0.77 / 1.3 / 33 / 1.2 | **72** / 0.74 / 1.2 / 33 / 1.0 |
| full renders, likely (96) | **38** / 2.54 / 4.2 / 350 / 6.2 | **62** / 0.89 / 3.1 / 133 / 7.0 | **66** / 0.83 / 1.8 / 133 / 1.5 | **69** / 0.73 / 1.8 / 133 / 1.7 |
| full renders, hard (48) | **10** / 4.81 / 6.9 / 566 / 11.6 | **13** / 4.43 / 6.7 / 466 / 12.4 | **14** / 2.47 / 3.8 / 567 / 2.3 | **16** / 2.34 / 3.7 / 566 / 2.5 |
| drawn scenes, easy (74) | **52** / 2.18 / 2.9 / 450 / 3.7 | **65** / 1.42 / 2.2 / 116 / 3.9 | **80** / 0.51 / 1.3 / 0 / 0.9 | **82** / 0.47 / 1.0 / 0 / 0.9 |
| drawn scenes, likely (111) | **48** / 2.17 / 3.5 / 433 / 5.5 | **57** / 1.65 / 2.9 / 199 / 5.6 | **76** / 0.68 / 1.5 / 0 / 0.9 | **74** / 0.78 / 1.7 / 133 / 1.1 |
| drawn scenes, hard (74) | **28** / 2.82 / 4.7 / 848 / 8.2 | **36** / 2.22 / 4.4 / 382 / 9.3 | **48** / 1.69 / 3.9 / 466 / 2.3 | **48** / 1.67 / 3.6 / 466 / 2.3 |

- The combined version is right at least as often as the original in all three settings, and the focus jumps 2 to 6 times less often. **How often it is right at all differs so much between the settings (92, 67, 32 % in turns) that this is open.**
- **Movement prediction alone** repairs the follower, not the jumping of the focus.
- **The price of holding:** a wrong distance is held longer too (likely and hard turns).
- **Small subjects (24 px):** 5-8 % right in every version and setting. The AF area is 45 px wide [R], so the background decides the reading; no choice among readings can help. [small-subjects.md](small-subjects.md).
- **Plain subjects:** bad in the original too; the readings are of the background's edge beside them.

## Why an older *wait* ended beside a narrow subject [M]
- Its own point gives no reading in about half of the records. *Wait* then took a point beside it within 2 depths **and learnt that distance**. The ground there is 1-3 depths away: step by step the expected distance walked off the subject, and then the right reading was the odd one and refused.
- A second trap: while the follower was not *sure* (the subject looks different as it grows) no other distance was ever believed: a camera that refuses to focus.
- So only the follower's own point tells the distance now. The price: a fast approaching subject whose own point rarely gives a reading is followed later (80 % invalid: right 81 % instead of 95).

## A focus scan sends a restart by itself [R]
- After a scan that moved the focus by more than a set depth the firmware sends 0x1658 with the user's old point (`0x175eb5c`, `0x1789c10` -> `0x17b05e4` -> `0x1887b08`). **Nothing else sends it.**
- A new press never does: `0x17b04cc` sends 0x1655 (`0x18879d0`), and only while the follower is off; 0x1656 (`0x1887a4c`) has switched it off before. So the two can be told apart by the message.
- If the camera has turned by then, stock starts on the background: 0 of 10 rendered scan runs stayed on the subject. [M, tuning]
- The prototype keeps the first look and starts again where the subject is now; while it is lost it ignores the message.
- The press may start out of focus, so in the first 400 ms a *sharper* first look replaces the old one. A smeared one never does. The scan's timing (100-250 ms) and blur (4 px) in the bench are assumed. [A]
  A scan that ends later than 400 ms after the press is not covered.

## The parts
- **look:** 32x32 pixel patch from the press, compared at 320 wide: mean difference in detail plus tone and colour, divided by the patch's contrast. Limit 0.68; 0.5 while the subject is lost (100 ms without a match).
  A second patch, renewed by 1/180 per ms (half at most), finds the exact place and allows slow change. **Whether a place may be used is always decided on the first look.** The mean of both decides only which of two places it is,
  the expected one or the one the original found. (Only the first look cannot learn the background.) Only the picture is used, not the black rows.
  Both looks allow for a change of light, measured from frame to frame on the part that both frames show: turning towards the sky no longer counts as light.
- **good matches:** up to one background place in ten passes 0.68, none passes 0.5. After 200 ms without a match of 0.5 or better the subject is also looked for elsewhere, by the rules for a lost one; if that finds nothing, all goes on as before.
  Only good matches count as "usual", and without one for 200 ms the match is not *sure*, so no new distance is believed (wait).
- **jump:** after a match away from the expected place nothing is learnt, no look is taken anew and the match is not sure, until one is 0.25 or better; the search stays wide so long, and after 200 ms the subject is looked for elsewhere too.
- **near** (the cost for distance): 0.2 per 100 pixels away from the predicted place, at most 0.2, added to the difference. Free: 16 pixels, plus 1 per 16 ms since the last match, plus 1/8 of the picture's movement and of its change.
  If the subject is seen at the predicted place, a place elsewhere must look better by more than its cost plus 0.1, and the original searches only the free area.
- **take:** the original finds nothing that may be used, but the look sees the subject within 8 pixels of the predicted place: the original takes it there. After a loss: where the wide search saw it.
- **unseen:** while the subject is lost its box and the window of the focus points stay at the predicted place, at least 16 pixels inside the picture. The original's own last match is not touched.
- **centre:** the middle quarter of the look counts 8 times as much as the rest: the user put the point there, and a small subject fills no more.
- **lost** is read from the score, not from the original's count of lost frames, which stays 0 in frame task modes 7 and 8.
- **distance:** when the distance has changed by 5 %, and at least 3 depths, gradually, both looks are taken anew: the subject has another size then. Not in the first 400 ms.
- **wait**: the follower's point if its reading fits the subject's distance, else the points beside it that fit, else none and the focus stays; none while the follower is lost.
  Fits = within 3 depths at f/2 (one at f/2.8), more by the subject's own speed; that does not widen with time. **Only the follower's point tells the distance**; its first 200 ms by their median.
  A reading there that does not fit is believed after 90 ms if it is nearer, 140 ms if farther (4 and 6 readings at 30/s), whatever the points beside it say. While the match does not look as usual only a nearer one is.
  Taken out: learning from neighbours, two readings that go on in one direction, 4 nearer ones in a row, waiting for "no fitting point".
- **restart:** searches 160, 240, 360, then 800 px around the expected place (0, 100, 250, 500 ms after the last match, or after the last good one). First look only, every second row, odd and even by turns; the exact place is then found at 320 wide. The frame task's own restart is suppressed.
  While lost and not seen by the wide search the original gets a search radius of 1 and its find is refused.
- **speed**: the subject's own movement is carried on for 800 ms. Nothing is learnt from a jump that is not clearly the subject, nor from a place found again.
- **stands out** (`peak`): at the expected place a match up to 0.8 will do if it is less than .55 of what the places 12 px beside it differ, in one of the two looks. Such a match teaches nothing and is not *sure*.
- **movement:** as `variants.Movement`, but rows are compared only in the columns that both pictures show ([brightness.md](brightness.md)); refined with the look. New press: everything is reset.
  Compared is not the last picture but one up to 32 px back (`Light.KEEP`): from frame to frame less than 2 px counted as none and the rest was rounded to 4. Error after 1 s of an even turn: 41 -> 5 px at 40 px/s, 71 -> 13 at 200 px/s.
- **Found on the way:** the original's search rings step by 2 working pixels, so a start one pixel off can miss a subject right beside it, also in stock. [M, two seeds]

## Cost [M]
- Usual frame about 61 thousand pixels compared, lost about 564 thousand (the wide search). Instructions per pixel are not known: 1.5 is hopeful, 3-4 likelier.
- The original's own part falls, because it searches only a few pixels while the look sees the subject: turn at 120 deg/s 3.5 -> 0.5 million instructions a frame (median).

## What an ARM version has to hook
| address | what |
|---|---|
| `0x189d91c` | write the search start (state +0xd0/+0xd4), exact to a working pixel |
| `0x189e1e0` | every way through the main search ends here: to refuse, set state +0x20 to 10 000 000. The original then restores the old template itself. To use another place, write it to the rectangle at +32 and a score of 50 000. Used this way in the simulator |
| search parameters, +1 | the search radius: smaller while the subject is seen at the predicted place, put back after the frame |
| the shown rectangle and the focus point | write the predicted place while lost |
| `0x188430c` | frame task, follower's result: turn code 4 into 5, or 5 into 4 to start again at a found place |
| `0x18853b4` | frame task, message 0x1658 after a scan: start at the subject's present place, or ignore it while lost |
| start message 0x174a, +0x48 | exact start pixel instead of the focus point's centre |
| `0x18b14d4` | before it: clear the flags of points that may not be chosen |

## Limits
- Rendered subjects stand still; only the synthetic scenes have moving ones. Other lenses were not run.
- One measurement per 33 ms [A]. How good real readings are is not known. The lens is taken to stand at the subject's distance while measuring, so a wrong focus does not spoil the next reading in the model.

Scripts: `ultratrack/sim/guard.py`, `ultratrack/sim/guard_bench.py`, `ultratrack/sim/versus.py`. Tests: `ultratrack/tests/test_guard.py`, `ultratrack/tests/test_guard_bench.py`.
