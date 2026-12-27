# Small, distant subjects: what limits them, and what a cheap change could gain (X-T2 4.41)

Marks: [README.md](README.md). **[U]** from `ultratrack/sim/small.py areas`, **[M]** with synthetic scenes. Nothing of this was built; UltraTrack ([ultratrack.md](../ultratrack.md)) came later and follows small subjects in its own way.
Sizes are in pixels of the 640 px wide picture (1 px = 9.4 sensor pixels). At 35 mm a pigeon at 25 m is about 25 px, at 200 mm at 140 m.
Following (where in the picture) and focusing (how far) are separate problems with separate limits.

## Short answer
- **Following** fails when a small subject *moves against its background*: stock loses all at 12-16 px, some at 24-32, none at 48. Standing still it mostly keeps even 12 px. A finer picture does not help; telling subject from background does:
  a small local search keeps 12 of 12 from 16 px at a few tenths of a million instructions. It is weaker than stock in an empty sky.
- **Focusing** is the harder limit: the areas are 45 px, and the background in them wins until the subject is about as large as the area. Using only the sub-readings on the subject gains little.
  Smaller areas around the subject gain much, and the firmware can already lay out areas of any place and size, down to 27 px, without measuring more.
- **91 is built in** for Wide/Tracking, but as a layout calculated for every measurement, so it can be replaced around the subject.

| option | gain [M] | cost | risk |
|---|---|---|---|
| **1. 5x5 areas of 27 px around the subject** instead of 45 px on the grid | 32 px: right 92 % of the time, now 5 % (55 % with the original follower); 24 px 27 %, now 1 %; 48 px 96 %, now 24 % | no more areas; a small patch at one call | later stages expect 13x7 points; boxes; noise on real pictures |
| **2. `Local` beside the original follower** | moving subjects from 16 px instead of 48 | 0.13 million by count of pixels, probably 0.3-0.5, and code space | no loss test yet; empty sky; synthetic only |
| 3. Areas of 15 px (0x11366 lowered) | 24 px 95 %, 16 px 39 % (with `Local`) | as 1 | unknown whether the hardware can; noisier on larger, plain subjects (48 px: worse than 27) |
| 4. Only the strips on the subject | 32 px 5 -> 23 %, 48 px 24 -> 34 % | nearly nothing | low |
| 5. Finest step of the original | none | up to 3 times | - |
| 6. Movement prediction alone | none here | 0.13-0.35 million | small birds in a clear sky get worse (Python version) |

**Recommendation:** 1 and 2 together, 1 first, because without it a well-followed small subject is still out of focus. Before any code: test 1 under "What only the camera can tell", which shows whether small areas measure well.

## Focusing: how the areas are chosen
- **The 13x7 grid in Wide/Tracking is built in, not a menu rule.** The grid follows from the AF area mode: `0xd5467c` gives modes 1, 3, 5 and 7 the 13x7 grid (`0xd54198`)
  and modes 0, 2, 4, 6 and 8 (single point) the same grid halved, 25x13. [R] Mode 5 also has 13 and 7 as constants in the window (`0x17be840`), in the follower's
  point (`0x17be594`) and in the weights (`0x18b1010`, step 70). So unlocking the menu would not be enough. Whether the menu has a rule on top was not traced.
- **325 points are not smaller areas by themselves.** The step is halved, the size is that of the focus frame: 100 % = 64x61 px, 50 % = 32x31 px. Neighbours overlap. At 100 % and up the
  firmware measures the whole frame *and* five areas of half its size in it (id 0x11368), so finer areas are already in use. [U]
- **Every area is a rectangle of its own.** `0x18aa56c` turns the request (`0x1b56330`) into a list of rectangles, up to 50; `0x18a0c68`/`0x18a0a14` hand them to the
  hardware **one after the other**, each with its own corner and size, and it returns the added-up lines. Nothing in this path needs the 13x7 grid. [R]
  In Wide/Tracking: 25 areas of 420 sensor pixels (45x41 px of 640) and one of 2100 over all. 4 sub-areas on top of each other: this was assumed in [focus-readings.md](focus-readings.md) and is now confirmed. [U]
- **A request may also carry its own rectangles:** flag +0x52, corner and size at +0x54, up to four more at +0x6c. Where it comes from was not traced (faces and eyes would fit). [R, U]
- **Smallest area: 252 sensor pixels wide (27 px of 640)**, 42 samples; narrower ones are widened. Height at least 4 lines in each sub-area. Both are tuning bytes (0x11366 = 42, 0x11367 = 4). [U]
  Whether the hardware and the correlation (up to 50 shifts) work with shorter lines is not known.
- **One byte makes the whole grid finer:** 0x5d41 (7) = 4 gives 5x5 areas of 27x26 px, 26 px apart. The 13 columns then cover only the middle 52 % of the width, about the part that has phase
  detection. [U] It changes single point and zone too, and the constant 70 in `0x18b1010` would no longer fit (it would flag the wrong point), so it is not a fix on its own.
- **Cost:** the number of areas sets the number of hardware runs and correlations; smaller areas have fewer lines and samples (27 px: 60 % of the samples of 45). [R] So 5x5 small areas should not take
  longer than the 5x5 now. The time itself is not known. [A]

## Focusing: what it gains
Model `ultratrack/sim/readings.py`, setting "likely"; the background is 15 depths of field (f/2) behind; asked at the place the follower reports; right = within one depth of field at f/2.8 *and* the
follower on the subject. No lens and no choice between points: the area at the follower's place is used, the last reading is held. For smaller areas the noise per sample is raised by the lines they lose.
- `point` = the AF point as now, `parts` = only its strips at that place, `small` = an area of its own 27x27, `low` = 27x15, `tiny` = 15x15 (needs 0x11366 = 24).

% of the time right / jumps per second of more than 3 depths, mean of the 6 cases (not the birds), 4 fresh seeds (800-803) each. [M]

| subject | follower | point | parts | small 27x27 | low 27x15 | tiny 15x15 |
|---|---|---|---|---|---|---|
| 12 px | stock | 0 % / 2.1 | 0 % / 4.6 | 0 % / 3.7 | 0 % / 3.5 | 2 % / 4.8 |
| 12 px | local | 0 % / 2.2 | 0 % / 5.2 | 0 % / 4.5 | 1 % / 2.1 | 8 % / 3.1 |
| 16 px | stock | 0 % / 3.9 | 0 % / 4.1 | 1 % / 2.7 | 4 % / 2.3 | 9 % / 2.8 |
| 16 px | local | 0 % / 4.7 | 1 % / 4.2 | 2 % / 2.7 | 8 % / 0.5 | 39 % / 2.6 |
| 24 px | stock | 1 % / 3.7 | 6 % / 3.0 | 14 % / 2.7 | 27 % / 1.4 | 70 % / 1.7 |
| 24 px | local | 1 % / 3.7 | 6 % / 2.7 | 27 % / 1.3 | 36 % / 1.2 | 95 % / 0.2 |
| 32 px | stock | 5 % / 3.4 | 23 % / 3.4 | 55 % / 2.0 | 60 % / 1.9 | 87 % / 0.5 |
| 32 px | local | 5 % / 3.5 | 23 % / 3.2 | 92 % / 1.3 | 92 % / 0.9 | 95 % / 0.7 |
| 48 px | stock | 24 % / 4.2 | 34 % / 4.7 | 96 % / 0.2 | 94 % / 0.3 | 82 % / 0.9 |
| 48 px | local | 24 % / 4.1 | 34 % / 4.7 | 96 % / 0.2 | 96 % / 0.3 | 88 % / 0.4 |

- **Hopping and hunting:** smaller areas are noisier, but on small subjects the focus jumps *less*, because the jumps come from the mix of subject and background, not from noise (32 px: 3.5 a second now, 1.3 with 27x27).
  Readings on the subject spread by 0.3-1.8 depths. Too small is worse on a larger, plain subject (48 px: 15x15 88 %, 27x27 96 %). Only one area was read here; hopping between 25 small ones and what the lens does with it were **not** tested.
- With a 15x15 area the shift range left in the model is short; the firmware compares up to 50 shifts and may refuse such lines.
- **At 35 mm focus hardly matters far away:** at f/2.8 everything beyond about 24 m is within the depth of field of infinity (f^2/distance < 52 um). At 200 mm that is 770 m. So finer focusing matters for long lenses and near things.

## Following
Runs that end on the subject, of 4 (in brackets: % of the frames on it), fresh seeds 800-803, 50 frames, hand-held with jolts, 35 mm; stock / movement prediction / `Local`. [M]

| case | 12 px | 16 px | 24 px | 32 px | 48 px |
|---|---|---|---|---|---|
| still:low | 4 (55) / 3 (57) / 4 (100) | 3 (98) / 3 (97) / 4 (100) | 4 (98) / 4 (98) / 4 (100) | 4 (100) / 4 (98) / 4 (100) | 4 (93) / 4 (96) / 4 (100) |
| still:middle | 4 (58) / 3 (56) / 4 (100) | 3 (98) / 3 (98) / 4 (100) | 4 (100) / 4 (100) / 4 (100) | 4 (100) / 4 (100) / 4 (100) | 4 (100) / 4 (100) / 4 (100) |
| still:high | 3 (50) / 2 (50) / 4 (100) | 3 (98) / 3 (98) / 4 (100) | 4 (100) / 4 (100) / 4 (100) | 4 (100) / 4 (100) / 4 (100) | 4 (100) / 4 (100) / 4 (100) |
| moving:low | 0 (5) / 0 (5) / 3 (89) | 0 (14) / 0 (14) / 4 (100) | 2 (75) / 2 (76) / 4 (100) | 4 (100) / 4 (100) / 4 (100) | 4 (99) / 4 (98) / 4 (100) |
| moving:middle | 0 (5) / 0 (5) / 3 (80) | 0 (12) / 0 (12) / 4 (100) | 1 (40) / 1 (42) / 4 (100) | 1 (56) / 1 (60) / 4 (100) | 4 (100) / 4 (100) / 4 (100) |
| moving:high | 0 (23) / 0 (11) / 4 (100) | 0 (52) / 0 (50) / 4 (100) | 4 (100) / 3 (98) / 4 (100) | 4 (100) / 4 (100) / 4 (100) | 4 (100) / 4 (100) / 4 (100) |
| bird:clear | 4 (100) / 0 (9) / 3 (79) | 4 (100) / 2 (76) / 3 (79) | 4 (100) / 4 (100) / 3 (79) | 4 (99) / 4 (99) / 3 (79) | 3 (92) / 3 (92) / 3 (94) |
| bird:trees | 0 (26) / 0 (26) / 0 (28) | 0 (27) / 0 (27) / 0 (28) | 0 (29) / 0 (29) / 1 (45) | 1 (40) / 0 (29) / 0 (26) | 2 (61) / 0 (30) / 3 (94) |

- still = the subject stands in the scene and the camera turns 10 degrees; moving = 3 px a frame against the scene, 30 frames/s; bird = drawn birds, 60 frames/s. low / middle / high = contrast to the background.
- **Stock:** a subject that stands still is mostly kept (12 px 11 of 12, 16 px 9 of 12, then all; at 12 px it sits about 6 px off). One that moves is lost at 12 and 16 px (0 of 24 runs), at 24 px 7 of 12 end on it, at 32 px 9 of 12, at 48 px 12 of 12.
- **Movement prediction:** no gain for small subjects, and a **loss for small birds in a clear sky** (12 px 0 of 4, 16 px 2 of 4; stock 4 of 4). This is the Python version; the ARM one was not run here.
- **`Local`:** moving subjects 10 of 12 at 12 px, 12 of 12 from 16 px. In a clear sky it is worse than stock (3 of 4 at every size, stock 4 of 4 up to 32 px). A bird that passes before trees is lost by all, except at 48 px.

- **The original's finest step does not help.** Factory code with a 16x16 px template (id 0x16500 = 4), a radius of 16 or 30 px and the movement prediction, 3 tuning seeds: moving 12 px subjects lost in 9 of 9 runs, as stock;
  24 px 4 and 3 of 9 kept (stock 4). Cost for one run each at 24 px: stock 1.6-3.1 million instructions in the median frame, up to 18.6; radius 16 1.6-2.3; radius 30 4.6-7.5. [M]
- **Why:** the template contains background, and background moves with the scene. If the subject moves against it, "stayed with the scene" fits better than the truth, and one wrong match makes the
  background the new template. [inferred from the runs: subjects that stand still in the scene are kept at 12 px by every version, moving ones are lost within about 3 frames]
- **The cheap idea, `Local` in `ultratrack/sim/small.py`:** (1) the movement of a ring of scene next to the subject, starting from the whole picture's movement; (2) a search over a few pixels around scene + own
  movement, template weighted to the middle; (3) pixels that moved with the scene while the subject did not lose their weight. Compared pixels x 1.5: 0.13 million instructions, 0.22 in an empty sky,
  plus 0.13-0.35 for the whole picture's movement. **An estimate:** weights and two templates probably cost 2-4 times that in real ARM code. [A]

## Limits of this
- Synthetic textures and drawn birds, no camera image. In "moving" the subject goes 3 px per frame at an even speed in a straight line, which suits `Local`. Turning, hiding and lookalikes were not tried with it.
- `Local` never reports a loss, so it goes wrong silently, and some of its marks may drop once it has a loss test. Its limits were set by hand and not tuned (3 tuning seeds, run once).
- 4 seeds a case: differences of one run mean nothing.
- "point" is not the firmware's choice among 25 points, which can only pick one of the same large areas. Its hopping is in [point-choice.md](point-choice.md).
- Lenses, sharpness far from focus, and the hardware's noise on small areas are not in the model.

## What only the camera can tell
1. **Do small areas measure well?** AF-S, single point, long lens, a thin post or sign against a far background: focus with the frame at 100 % and at the smallest size (50 %), 10 pictures each, focus thrown off in between. Sharp post in how many?
2. **Does Wide/Tracking focus behind small subjects?** The same post in AF-C Wide/Tracking, post under the start point, 10 pictures at a distance where it is one third and where it is twice as wide as one focus box.
3. **Following:** film the screen (60 frames/s, tripod) while the camera, held by hand, tracks a walker who is about half a focus box wide, before bushes and before a plain wall.

## For whoever goes on
- `ultratrack/sim/small.py`: `areas()` (original layout code), `Scene`, `follow()`, `Local`, `focus()`, `run()`; tests in `ultratrack/tests/test_small.py`.
- For focus: hook the call of `0x18aa56c` in `0x18aadd0` and rewrite the grid that `0x18adb84` returned (width, height, corner, columns, rows); check in the emulator what the later stages do with column and row (`0x18b1010`, `0x18b14d4`, the drawn boxes).
- Dead ends: size step 4 of the original (above); more points in the menu.
