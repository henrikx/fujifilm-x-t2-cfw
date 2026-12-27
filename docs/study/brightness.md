# When live view changes brightness during tracking (X-T2 4.41)
Marks: [README.md](README.md). Nothing here was measured on a camera; on a test camera live view was only seen to adapt from dark to bright and back while half press is held in AF-C.

## Why the follower refuses the subject
**The score, not the gates.** The follower takes the mean brightness of a place out before it compares [R, checked to the last bit, U]: each word of a reference is
(256 + p) x (2049 + sum of p over the 8 neighbours), p = pixel - mean of the place (`0x18952b4`). **Contrast is not taken out.** More exposure makes the subject's contrast larger too, so the right place differs from both references.
- It accepts a score up to **the last score + 60000** (parameter +0xf4; +0xa0 = 50000 for a subject with little colour). [R, U]
- The first look is never renewed, so a slow change adds up there; the last match only holds the change of one frame.

The recorded emulator runs (fern at 120 deg/s, flowers at 240), with the search started at the right place and, for the third row, the limit lifted [U]. They are recordings of **a big jump and brightening at once**, made with the screen in single point; not proof that brightening alone loses anything.

| score at the right place, thousands | fern | flowers | |
|---|---|---|---|
| picture stands still, brightens as recorded | 7-18 | 10-13 | kept |
| turned, brightness evened out | 38-52 | 55-65 | kept: limit about 62-64 on the first picture, then higher |
| turned and brightened | 68-88 | 89-109 | **refused**: limit about 69-71, from a last score of 9-11 |

- Blur, roll and the fraction of a pixel already use up most of the allowance after a turn; the brightening adds 25-50 thousand. Neither alone is too much. With the brightness evened out the margin is thin too: about 10 (fern) and 9 (flowers) thousand on the first picture.
- With Wide/Tracking chosen in the camera's own menu the first jump is smaller (4 start moments each, [E]): fern 120 deg/s stock 0 of 4, ours 4 of 4; flowers 240 deg/s stock 0 of 4, ours 1 of 4, lost at a first jump of about 225 px while it brightens.
- Gates off (brightness 60, colour 12) or on: the same result. So the guess in [arm-movement.md](arm-movement.md) (the limit of 60 levels) is wrong.
- **The movement prediction failed as well, in the flowers:** the jump is a third of the picture, so a third of each row shows something else; with other brightness the rows gave 30 (the limit) up instead of 0. Columns were right. Without brightening the same can happen: 1-4 of 141 jumps of three frames.
- The first turned picture shows the middle of the turn (the live-view output lags the file by some pictures), so its "true" place in the recordings is wrong; it is left out above.

**Colour becomes a gate after all when the change is larger** [U]: mean Cb and Cr and the colour strength of the first look (state +0x26c, +0x278, +0x264) are never renewed (parameter +0xe3 = 0). Colour grows and shrinks with exposure:
- brighter: the sum of the two differences passes 12, for a subject 28 + 24 from grey at about 1.25 times;
- darker: the likeness test (dot product squared against both strengths, 0.504, parameter +0xe4) fails at about 0.7 times.

The mean brightness is renewed with every match, so its limit of 60 needs a jump of 60 levels in one frame.

## How fast the camera's exposure changes
- Exposure is set from a **list of steps, one per live frame**, that a slower calculation refills: up to 8 entries of 30 bytes; two copies of this code, `0x1851cb4`/`0x1851a58`/`0x1853b98` and `0x1845220`/`0x18427b8`/`0x1842d18`. So it moves in small steps on every frame, not in jumps. [R]
- At the shooting screen without half press: a new list every 4 live frames (73 ms), 4 steps; the first change comes 73-92 ms after the scene's; two stops darker settles after 0.3-0.5 s with some swinging. [E, `emulator/exposure.py`] The emulator's meter and lens take part, and in the bright picture it never came to rest, so the speed is a hint only.
- **During a half press neither copy ran.** The picture got brighter once, over about 0.5 s, about 0.5 s after the press, and then stayed: a scene two stops darker or brighter changed nothing for 2.7 s. [E] That looks like exposure locked at half press. A test camera did adapt, so a setting (likely the menu item for AE lock with the shutter button in AF-C) or the emulator differs. **The speed during AF-C on a camera is not known.**
- Hence a range: 1.5, 4 and 8 stops per second, up to 2 stops. [A]

## The model for the tests
`scene/exposure.py`, `sim/exposure_bench.py`: meter over 12 x 16 zones of the visible picture, 80 ms late, a new aim every 73 ms, an even movement at the given speed; exposure acts on linear light, then an S curve on sRGB with hard clipping.
- The scene can have another light 8-14 degrees beside the subject (3 stops more or less): the turn goes from shade to sun or the reverse, and the subject keeps its own light. All cases start equally exposed. `press`: one stop up in the first 0.6 s, as in the emulator.
- Highlights: the cached **stills hold linear light above white** (up to 2.8-3.7), so lights that were white come back when the exposure falls. The frames are made twice, once 16 times darker, to keep that. The cached full renders are clipped and are not used here.
- Assumed: the meter, the curve, where the light changes, noise that stays at 2 levels.

## What was tried
Both in `sim/exposure_match.py`, on top of the movement prediction. Versions in the benches: `rows`, `matched`, `always`.

**1. `rows`: compare the rows only in the common columns.** Row sums are kept in 8 strips of 20 columns; after the shift to the side is known, only strips that both pictures show count. Needs no knowledge of the exposure. **Recommended.**

**2. `matched`: that, and the references brought to the picture's brightness. Not recommended as it is: it takes other subjects (below).**
- The brightness is the ratio of the sums of what both pictures show, against one kept picture until it has moved 160 px to the side or 80 up or down. While held for 20 s it stays within 0.8 % [U]; measured from frame to frame it drifted 9 %.
- Before a search the words of the first look and the last match, the mean brightness, the colour of the first look and the score limits are multiplied by the change; afterwards they go back. Only after a refusal; each refusal changes over between scaled and not scaled.
- Scaling in every frame lost subjects near white that `rows` keeps: there contrast falls while the rest of the picture gets brighter (std 27 to 24 at a factor of 1.44), and the scaled references fit a place 45 px beside it.
- The limits go by the square of the factor when it gets brighter. With the plain factor the recorded flowers and fern stay lost: the right place scores 89-98 thousand, 87 is allowed.

## Results [U]
Turns of 60, 120 and 240 deg/s, three scenes, up to two start points each, 35 mm, hand version 2 with jolts, 16:9, same frames for all. Subject kept to the end without leaving it:

| 11 pictures/s (93 ms, as in the emulator), fresh seeds 710-712 | n | stock | movement | rows | matched |
|---|---|---|---|---|---|
| constant (3 lights) | 135 | 14 | 135 | 135 | 135 |
| follows the scene, 8 stops/s, scene as is (up to 0.6 stops) | 45 | 4 | 45 | 45 | 45 |
| into the light (1.3, up to 1.7 stops) | 45 | 3 | 41 | 45 | 45 |
| into the dark (0.8, up to 0.9 stops) | 45 | 8 | 43 | 43 | 43 |
| one stop up right after the press (3 lights) | 135 | 15 | 133 | 133 | 133 |

- Seeds 700-702, also at 1.5 and 4 stops/s, 450 runs: stock 23, movement 436, `rows` 450. The speed made no difference. (`matched` was changed after these, so its numbers there do not count.) 9 of 27 turns left out: the hand leaves the still or no start point.
- **30 pictures/s**, seeds 700-701, 135 runs: stock 62, movement 135. `rows` was not run alone there.
- **So a change of exposure of up to about 1.7 stops hardly matters for the movement prediction in these turns.** What loses subjects is a big jump between two pictures; brightness on top makes it worse.
- Worse than stock: one run (classroom, 240 deg/s, into the dark), the same for movement, `rows` and `matched`. No run that movement keeps is lost by `rows`.

**Big jump and brightening at once, the recorded emulator runs:** stock, movement and `rows` lose both and don't come back. `matched` is back on the subject after 1 refused picture (fern) and 3 (flowers). `rows` alone repairs the search start in the flowers, but the score is still refused.

**Wrong places**, drawn scenes, seeds 700-703, only 4 runs each, exposure one stop up or down in 0.3 s (`sim/exposure_checks.py`); share of frames on a wrong place, `rows` always the same as movement:

| | movement | matched |
|---|---|---|
| another subject in its place, brighter | 25 % accepted | **96 %** |
| subject leaves and returns, brighter | 23 % | **72 %** |
| hidden 0.3 s, brighter | 21 % | **40 %** |
| lookalike beside it, darker | 34 % | **64 %** |
| hidden 0.3 s, darker | 49 % | 21 % |
| constant brightness, all cases | | the same |

So the wider limits after a refusal let other things through. That was the condition for this fix, and it fails.

## In the combined fix (`sim/guard.py`) [U]
- **`rows` is part of it now.** In the recorded flowers the rows gave 30 up instead of 0 without it; with it 0. No drawn scene changed (114 runs below seed 1000).
- **The big jump with brightening is no loss there.** On both recordings the box is on the subject in every picture (difference from the look .3-.47, limit .5-.68): the original refuses the place, but the look, which allows for the change of light, sees the subject there and it is taken.
  Movement alone and `rows` still lose them.
- So the **wider limit at the predicted place was not built**: no failing case was left to try it on. 100 turns of 120 and 240 deg/s at 11 pictures/s with exposure "fast" and "press", seeds 700-705: 98 kept, 2 back after one picture, stock 0. A wider limit would only let the background in.

## Open, and traps
1. The very big jump with brightening is **open for the movement prediction alone**, solved in the combined fix (above). Ideas, none tried: let the wider limit count only at the predicted place; take the contrast factor from the tones around the subject's brightness instead of the mean; a second picture sooner.
2. The live limits (state +0x38 to +0x4c) are set from the tables after the search-start hook, so a scaled one stays there unless it is put back; it then grows with every lost frame. Colour references are the first look's, the mean brightness is the last match's.
3. Not run: 1.5 and 4 stops/s at 30 pictures/s, 60 pictures/s, focus scans, more than 1.7 stops, colder or warmer light, the whole firmware with either version.

Scripts: `sim/exposure_bench.py` (turns), `sim/exposure_checks.py wrong|hold|cost`, `emulator/matched.py` (recordings), `emulator/exposure.py` (the firmware's exposure steps).
