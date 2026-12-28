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
`ultratrack/scene/exposure.py`, `ultratrack/sim/exposure_bench.py`: meter over 12 x 16 zones of the visible picture, 80 ms late, a new aim every 73 ms, an even movement at the given speed; exposure acts on linear light, then an S curve on sRGB with hard clipping.
- The scene can have another light 8-14 degrees beside the subject (3 stops more or less): the turn goes from shade to sun or the reverse, and the subject keeps its own light. All cases start equally exposed. `press`: one stop up in the first 0.6 s, as in the emulator.
- Highlights: the cached **stills hold linear light above white** (up to 2.8-3.7), so lights that were white come back when the exposure falls. The frames are made twice, once 16 times darker, to keep that. The cached full renders are clipped and are not used here.
- Assumed: the meter, the curve, where the light changes, noise that stays at 2 levels.

## What was tried
Both in `ultratrack/sim/exposure_match.py`, on top of the movement prediction. Versions in the benches: `rows`, `matched`, `always`.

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

**Wrong places**, drawn scenes, seeds 700-703, only 4 runs each, exposure one stop up or down in 0.3 s (`ultratrack/sim/exposure_checks.py`); share of frames on a wrong place, `rows` always the same as movement:

| | movement | matched |
|---|---|---|
| another subject in its place, brighter | 25 % accepted | **96 %** |
| subject leaves and returns, brighter | 23 % | **72 %** |
| hidden 0.3 s, brighter | 21 % | **40 %** |
| lookalike beside it, darker | 34 % | **64 %** |
| hidden 0.3 s, darker | 49 % | 21 % |
| constant brightness, all cases | | the same |

So the wider limits after a refusal let other things through. That was the condition for this fix, and it fails.

## In the combined fix (`ultratrack/sim/guard.py`) [U]
- **`rows` is part of it now.** In the recorded flowers the rows gave 30 up instead of 0 without it; with it 0. No drawn scene changed (114 runs below seed 1000).
- **The big jump with brightening is no loss there.** On both recordings the box is on the subject in every picture (difference from the look .3-.47, limit .5-.68): the original refuses the place, but the look, which allows for the change of light, sees the subject there and it is taken.
  Movement alone and `rows` still lose them.
- So the **wider limit at the predicted place was not built**: no failing case was left to try it on. 100 turns of 120 and 240 deg/s at 11 pictures/s with exposure "fast" and "press", seeds 700-705: 98 kept, 2 back after one picture, stock 0. A wider limit would only let the background in.

## Open, and traps
1. The very big jump with brightening is **open for the movement prediction alone**, solved in the combined fix (above). Ideas, none tried: let the wider limit count only at the predicted place; take the contrast factor from the tones around the subject's brightness instead of the mean; a second picture sooner.
2. The live limits (state +0x38 to +0x4c) are set from the tables after the search-start hook, so a scaled one stays there unless it is put back; it then grows with every lost frame. Colour references are the first look's, the mean brightness is the last match's.
3. Not run: 1.5 and 4 stops/s at 30 pictures/s, 60 pictures/s, focus scans, more than 1.7 stops, colder or warmer light, the whole firmware with either version.

Scripts: `ultratrack/sim/exposure_bench.py` (turns), `ultratrack/sim/exposure_checks.py wrong|hold|cost`, `ultratrack/emulator/matched.py` (recordings), `emulator/exposure.py` (the firmware's exposure steps).

## UltraTrack and the light [simulator, `ultratrack/sim/rebuild/light.py`]
The version with this in it has been used on one X-T2. The numbers below are all from the simulator.

**What was wrong.** UltraTrack compares the subject with how it looked at the press, brought to the light of now. That light was a product of ratios, each of the whole picture against the one before. Exposure makes dark things brighter by more
than bright ones, and white ones not at all. So the fall when a window comes in was seen smaller than the rise after it, and every swing left an error. After 8 s with the exposure free it was 0.38 stops off (median; 1.58 for the worst tenth), with the lock 0.07.
Samples above 240 and below 8 left out: about half of that. Only samples about as bright as the subject as well, and their middle ratio instead of the sum's: 0.04.

**What was changed** (`usual` and `measure` in `ultratrack/sim/rebuild/anchor.py`; in the camera `ultratrack/follow/ultra_light.c`):
1. The light is measured against a kept picture until the content has moved by 64 pixels, so errors add up less often.
2. Only samples of 8 to 239 that are half to one and a half times as bright as the subject; the middle one of their ratios.
3. If fewer than a third of them agree with it within an eighth (two thirds for a jump, unless it is a jump back to the kept picture's light), the two pictures don't show the same, and the light stays as it was.
   The picture is kept for another second then (added after the first proof, see below).
4. A look brought to more light is cut off at white, as the camera does.
5. The tones of the subject and its surroundings (`Tones`) are counted as in the light of the press.
6. (Taken out again, see "Green on something else".) The limit for how uneven a spot's surroundings may be goes with the light when it gets brighter. It was the only limit of the spot that failed because of the light alone (44 pictures in 2 scenes). Most refusals (`ring`: something else beside it) are the same with the lock.

**Fixed before the proof.** Everything above was chosen on seeds 6 to 29. The proof is one run, closed loop, on seeds from 30 on, each scene four times (lock and 8 stops/s, `LIGHT=before` and now):
- `light.py`, 8 s: swing and pan with asis, sun, window, seeds 30-53, every third scene (48). 3.6 s: the same and shade, seeds 54-77, every sixth (32).
- What counts: square white with the exposure free, now against before. And it must not get worse with the lock, nor "green on something else".
- `ultra.py` with constant light on look-alikes, crossings and covered subjects, seeds from 5000; `nearer.py`, seeds 30-41, 3:.4:2000 and 3:.4:3:1000.

**The first proof, and what it found.** [1.] Seeds 30-53, 8 s: white 23.4 -> 21.3 % with the exposure free (-2.1 +- 1.8), 20.0 -> 18.1 % with the lock. Seeds 54-77, 3.6 s: 21.4 -> 16.8 % free (-4.6 +- 2.1), 19.4 -> 19.8 % locked.
[2.] Something that fills the view for 0.85 s (`covered`): one run of 12 was lost that wasn't before. On 96 more (seeds 5012-5059, `covered:95` and `covered:70`) 27 were lost, before none, **with constant light**. The picture that covered the view
became the kept one, and against that the scene that came back looked darker by a quarter. So now the picture is kept for a second when nothing agrees, whatever movement is seen meanwhile. After that 0 of the 96 were lost.
Known limit: a cover only a quarter darker than the scene is still taken for a change of the light, and if the picture moved meanwhile, the way back may not be seen (an expected failure in `ultratrack/tests/test_steady_light.py`).

**Fixed before the second proof.** As the method changed, the first proof doesn't count for it. The same again, all of it on new seeds: `light.py` 8 s seeds 78-101, 3.6 s seeds 102-125; `ultra.py` 12 seeds from 6000;
`covered:70`, `:95` and `:140` with 48 seeds from 6100; `nearer.py` seeds 42-53. What counts is the same, and the two lengths are also taken together.

**The second proof.** Mean of the scenes, +- one standard error; "off" is out of focus:

| | white, lock before / now | white, free before / now | green on something else, free before / now | off, free before / now |
|---|---|---|---|---|
| 8 s, 48 scenes | 19.7 / 20.2 % | 30.5 / **24.0 %** (-6.5 +- 2.0; 18 less, 2 more) | 1.3 / 1.8 % (+0.5 +- 0.3) | 41.5 / 41.2 % |
| 3.6 s, 32 scenes | 21.8 / 18.7 % | 16.0 / 15.1 % (-0.9 +- 2.1) | 1.8 / 3.2 % (+1.4 +- 0.8) | 33.3 / 35.3 % |
| both, 80 scenes | 20.6 / 19.6 % (-1.0 +- 1.0) | 24.7 / **20.4 %** (-4.3 +- 1.5; 24 less, 4 more) | 1.5 / **2.4 %** (+0.9 +- 0.4; 10 more, 2 less) | 38.2 / 38.8 % (+0.6 +- 1.1) |

- **Better:** white squares with the exposure free, now about as few as with the lock (+0.8 +- 1.8). The light is 0.09 stops off instead of 0.46.
- **Worse:** green on something else with the exposure free. The plan said it must not get worse, so that point is **not met**. Eight of the ten scenes were lost for most of the time anyway, and one has 3 % where it had none; in the last (`pan:window`, seed 102) a subject that was mostly held is now mostly lost (white 18 -> 72 %).
- **No better:** the focus. Without the lock it is still off 3.1 +- 1.3 points more of the time than with it.
- **With the lock** nothing got worse: green on something else 1.0 and 1.0 %. With constant light, 13 cases of look-alikes, crossings and hidden subjects (12 seeds from 6000) give the same table.
  `covered`: 143 of 144 kept, before 144: one run of `covered:95` is lost, the only loss with constant light that is left.
- **Going nearer** (12 seeds each): 12 and 12 kept, and 10 before, 11 now.
- All of this rests on the model of the camera: its S curve, and an exposure that moves by 8 stops/s. How fast the X-T2 really moves it is not measured. An aperture that moves or pulses is not in it either.
- **In the camera code:** 496 bytes more, 568 were free then ([room.md](../../../docs/room.md)). Equal to the model on the 17 scenes of `tools/check "ultra scenes"`. Measuring the light takes at most 0.47 million instructions in three scenes; with the 13.5 million of the dearest later frame known that is about 14 (added up, not measured together). The dearest press stays below 14.5.
  Bringing the tones to the light of the press costs besides, which was missing here: a division for each pixel, up to 2 million in a press and 1.7 in the full search for a lost subject known by its tones. Now a table of the 16 steps of brightness for each row, with the same results: presses 0.1 to 0.6 million less (`flat:plain:10` 9.97 -> 9.35), that search 0.4 to 0.6 less (9.36 -> 8.81).

**Green on something else: where it came from.** [the 80 scenes of the second proof, taken apart]
- `pan:window` seed 102 goes wrong at 817 ms before and now alike, with the right light: the subject slips to what is beside it, whose looks are just below the limit. The new version finds it again sooner (1183 ms instead of 1433), and it slips a second time.
  `swing:window` seed 106 is 100 ms at 31 to 34 pixels, just over the 30 that count as something else. In neither did a wrong light let it through.
- In all of them together: 2.6 of the 3.2 s more start from a white square, with a wrong place taken in the search. 1.9 of the 3.2 s are small spots. Spots taken without a look at how they look: 17 wrong ones before, 40 now.
- One change at a time, 40 scenes with spots and boxes (green on something else: 2.4 % before, 4.1 now): without point 6, 3.5 (26 wrong spots); with it only while the subject is seen, 3.5; tones not brought to the light of the press, 3.7.
- So point 6 is out: it was to keep hold of a subject, and it let wrong places through in the search. White there 32.8 -> 33.8 % (+1.0 +- 0.6).
- Stricter when the light has changed since it was seen: no use. Most of the wrong places are taken when it has changed by less than a quarter of a stop. A match of the looks below 100 was never wrong (119 right), from 100 up both happen.
- The rest has no single gate: with the old, wrong light less matched at all, right or wrong.

**Fixed before the third proof.** `light.py` on new seeds, once: 8 s seeds 126-149, 3.6 s seeds 150-173, the same cases (80 scenes), each with the lock (now), free before and free now.
Wanted, free now against free before, both lengths together: green on something else no worse within one standard error, and white clearly less (more than two).

**The third proof: both met, white only just.** Free, before / now; +- one standard error:

| | white | green on something else | off |
|---|---|---|---|
| new, 8 s, 48 scenes | 27.5 / 21.1 % (-6.4 +- 2.9) | 2.6 / 2.3 % (-0.3 +- 0.4) | 37.2 / 36.5 % |
| new, 3.6 s, 32 scenes | 18.1 / 18.2 % (+0.1 +- 1.0) | 0.7 / 0.3 % (-0.5 +- 0.4) | 33.0 / 32.4 % |
| **new, both, 80 scenes** | 23.8 / **19.9 %** (-3.8 +- 1.8; 19 less, 8 more) | 1.8 / **1.5 %** (-0.3 +- 0.3; 5 less, 4 more) | 35.5 / 34.8 % (-0.7 +- 1.2) |
| the old 80 again, only a check | 24.7 / 20.9 % (-3.8 +- 1.4) | 1.5 / 2.1 % (+0.6 +- 0.3; was +0.9) | 38.2 / 38.8 % |

- The old scenes still have a little more green on something else, the new ones a little less. Part of the difference between the two is chance; over all 160 it is about +0.1 +- 0.2.
- The gain is in the 8 s, and mostly in subjects from photos (14.0 -> 7.7 %). After 3.6 s there is none in the new scenes.
- **Not as good as with the lock** (new scenes): white 19.9 against 18.9 % is within the error, but green on something else is 1.5 against 0.4 % (+1.1 +- 0.5), and lost 20.8 against 17.8 %.
- Room: 52,120 bytes, 608 free; that is 456 more than before the light was changed. The size given under the second proof was before point 6 went out.

