# The ideas tested (X-T2 4.41)

Tests of the ideas in [ideas.md](ideas.md). Later studies went on from here: [arm-movement.md](arm-movement.md), [guard.md](guard.md), [stay-on-subject.md](stay-on-subject.md).

Labels: *sim* = original follower or distance-tracker code on made-up input, run for this document; *code* = read in the firmware; *inferred* = a reading of code that was not seen running.
No result here comes from a camera. The prototypes are Python that writes the follower's search start between frames.

## Development order

| Order | What | Why | Confidence |
|---|---|---|---|
| **Now 1** | Whole-image camera movement as the search start (idea 6) | The only change that kept the subject in every fast rendered turn: 21/21 against 0/21 for stock | high in sim, medium for the camera |
| **Now 2** | Compare each match with the first template (idea 2), and hold focus when it fails (idea 4) | Stock failures are silent, so nothing else can react to them. The check separated right from wrong matches | medium-high for the check, medium for the hold |
| **Now 3** | AF-C pulsing: byte 0x50a9 lower (78 -> 0..40), and find where the lens move is decided | The distance tracker amplifies measurement noise. One byte cuts that by about a third | medium in sim, low that it is what is seen on a camera |
| **Now 4** | Trace the AF-S "green" decision (idea 5, tracing only) | Green but unsharp has no other lead | medium-low that it leads to a fix |
| Next 5 | Depth as a second opinion on the match | Useful at close range and with long lenses, weak at 18-35 mm further away | medium-low |
| Next 6 | Dead zone for the lens: no move for an error inside the depth of field | Best cure for small pulsing in sim, but the place in the code is not known and one may exist already | medium |
| Next 7 | Prediction byte 0x5310 at 60-75, **not 90** (idea 1) | Fallback if 1 can't be built; helps smooth turns, hurts sudden reversals | high in sim |
| Next 8 | Wider search after a loss (second half of idea 3), only with the check from 2 | Not tested here | low-medium |
| Later | Smooth box (8), phase-detection trust (10), smaller window (9) | See corrections; 9 and 10 can't be judged locally yet | low |
| Drop | Coasting after a miss (first half of 3), fixed higher blur limit (7), shorter contrast scan (11) | No gain or a loss in sim; 11 works against sharpness | medium-high |

## Tests against stock
Kind 2, step 3. "Kept" = still on the subject on the last frame. Speeds are px of 640 per processed frame. Few seeds per case (4-6): differences of one or two sequences mean nothing.

**Rendered Classroom scene** (35 mm, 30 frames/s, 1/150 and 1/500 s, horizontal and diagonal; frames made by the 3D-scene work):

| peak turn | stock | 0x5310 = 75 | 0x5310 = 90 | whole-image movement |
|---|---|---|---|---|
| 60-120 deg/s (33-66 px) | all kept | all kept | all kept | all kept |
| 240, 360, 600 deg/s (133-331 px) | **0/21** | 0/21 | 2/21 | **21/21** |

The 2 kept at 90 are one turn with two noise versions. These 21 are only 12 different turns, some repeated with new noise, in one indoor scene. All stock failures were silent drift: the follower reported "found" while on the background.

**Synthetic scenes** (blur = share of the movement; new seeds):

| case | stock | 90 | whole-image |
|---|---|---|---|
| smooth turn, hard, peak 120, blur 0.07 / 0.3 | 4/6, 0/6 | 6/6, 2/6 | 6/6, 4/6 |
| diagonal 120, hard, both blurs | 9/12 | 11/12 | 12/12 |
| vertical 100, hard, both blurs | 8/12 | 10/12 | 10/12 |
| dead stop, hard, 60-110, both blurs | 17/36 | 20/36 | 22/36 |
| **sudden reversal, plain, 80** | **12/12** | **0/12** | 12/12 |
| sudden reversal, hard, 50 and 80 | 15/24 | 12/24 | 24/24 |
| hand shake, hard | 11/24 | 8/24 | 15/24 |
| 3 of 8 frames missing, 60 px, plain + hard | 0/24 | 0/24 | 17/24 |
| still camera, subject moving 50-90, hard | 17/24 | 17/24 | **15/24** |
| still camera, subject turning back, plain, 50 and 90 | 19/24 | 12/24 | 24/24 |
| lookalike beside the subject | 22/24 | 22/24 | **20/24** |
| subject leaves and returns, hard | 10/12 | 10/12 | 10/12 |

- Why 90 fails: the search must cover |new movement - share x last movement|. In a reversal at speed v that is 1.9 v at 90 %, so the 120 px radius is passed at about 63 px instead of 86 px. A subject turning back at 70 px went from 10/10 kept to 0/10 (blur 0.07).
- 60 and 75 % kept smooth turns with fewer of these losses, but a sudden reversal at 80 px still fell from 5/5 to 0/5 (plain, blur 0.07).
- Coasting (3 frames, added to the 90 % setting) gained nothing in turns and hurt hand shake: 19/24 against 22/24 for 90 % alone (plain). A gentler version was not tried.
- Whole-image movement also held with a flat background, stripes, 30 % brightness flicker and a subject 300 px wide (5/5 each). Adding half the subject's own movement did not help when it turned back; start without it.
- **First-template check, Classroom:** on 89 correct matches 95 % scored under 17.4; the lowest of 75 wrong matches scored 26.2, so none would pass. Synthetic scenes: 0 % of random background passes at low blur, 0-12 % (plain difference) at blur 0.3. Tested with size changes up to 15 %, not with a turning face.
- 150 frames of hand-held shake without a turn gave no drift (3 seeds per scene). So drift comes from one wrong match, not from slow creep.
- A subject 24 px wide on a similar background was lost in 5/5 by every variant. Small subjects are a limit of the 32 px template.

## AF-C pulsing (small, around the right focus)
A first version used a tracker with a constant distance. What did not hold with a distance model is left out here: a much larger spread at 33 ms between measurements (it is 4.6, and 0x50a9 has no effect there), and a larger gain for moving subjects.

*Sim*, still subject, assumed noise 8 units (0.2 depth of field), 6 seeds:

| tracker mode, interval | stock spread | 0x50a9 = 0 | plus lens dead zone of 1 depth of field |
|---|---|---|---|
| mode 2 (burst, inferred), 125 ms | 23 (2.9 x the input) | 15 | 3; lens moves in 1 of 44 steps instead of 44 |
| mode 6, 125 ms | 8 (1.0 x) | 7 | not run |

- Cause in mode 2: it looks 128 ms ahead with a fitted line, so noise in the slope is multiplied. That is a tuning problem and a method problem.
- With 0x50a9 = 0 moving subjects got a little better: mean error 36 -> 31 at steady speed. **Cost** (first version, not repeated): the worst errors with an obstacle rose (95 % value 351 -> 461).
- It acts only at speed tracking 0 (AF-C sets 1 and 2); at speed 2 it changed nothing. Speed 2 pulses more (35 against 23). The minimum-samples and fit-flag bytes had no effect.
- A dead zone alone at 125 ms: lens moves 44 -> 10 of 44, moving-subject error 18 -> 23. Plain smoothing lags badly on moving subjects (error 97).
- **It depends on when it pulses.** During a burst: the above applies. Only at half press: the tracker output is probably ignored or barely amplified (*inferred*), so the missing piece is a dead zone in the lens drive, or contrast-AF wobble outside the central points.
- Of the listed ideas only 10 touches this. Setting to try today: speed tracking 0.

## Depth map
- **What exists (*code*):** each record holds up to 49 candidate points; in Wide/Tracking 5x5 are measured, so 25 of 91 points around the follower, not a map of the frame. Only the central 7x7 points have phase detection.
- **Stock uses depth already,** to choose the focus point (`0x18b14d4`), but the follower's point gets 85 and the best distance match only 48. A wrong match at a wrong distance therefore still wins. The follower itself never sees depth.
- **A turn barely changes distance,** so a jump is a good warning. But the separation on the sensor is f² x (1/near - 1/far). At f/4, depth of field about ±0.08 mm: 35 mm, 3 m against 6 m: 0.20 mm, usable; 35 mm, 10 against 15 m: 0.04 mm, invisible; 200 mm, 10 against 15 m: 1.3 mm, clear; 18 mm, 3 against 6 m: 0.05 mm, invisible.
- **(a) reject a match:** worthwhile, as a vote beside the template check, never a veto alone. **(b) find again:** weak, only 25 points near the old place. **(c) similar vegetation:** yes if it is at another distance, no for leaves around the subject. **(d) AF-S background:** possible, but needs the AF-S path first.
- **Doubts:** phase detection on fine, repeating foliage gives several possible answers, and far from focus or smeared by a turn it is least reliable. No data here. Measurements are matched to follower results by nearest time, so they can be from different frames.
- **Published use:** an Olympus patent tracks by focus distance and uses a jump to detect an obstacle, and names the weakness: another subject at the same distance (EP3018891B1). Depth-assisted trackers gain in tests, but with depth cameras within 8 m (arXiv 1912.00660).
- **Cost:** a few comparisons. **Local test:** yes, true depth from Blender at 25 points, with noise, missing values and delay as assumptions.

## Corrections to [ideas.md](ideas.md)
- **Ranking:** idea 1 is not the best and 90 is the wrong value. Its table reproduces, but had no sudden reversal. Idea 6 is not "only if frames are far apart": it won on busy backgrounds too.
- **Idea 6 is easier than stated.** The follower keeps its search offset in two words (state +0xd0/+0xd4, `0x1c75aac`/`0x1c75ab0`), read at the start of `0x189d77c`. A patch before that call only has to overwrite them. The cost estimate (0.2-0.3 million instructions) is plausible; slow image memory is not included.
- **Idea 3:** coasting has no support. **Idea 2** needs no gradual correction as in the paper; a yes/no check is enough. The paper's third method is a finer alignment on one 972-frame video, so it supports the principle only.
- **Idea 8:** the drawing path is not unknown. `0x17af6f8` redraws after each result, at most once per 20 ms (id 0x1650b), and `0x17af570` moves a *group* of boxes on the 13x7 grid. Byte 0x1650d = 1 would show one box, but it is read in 4 other functions. After a loss the boxes stay where they were: no sign of loss.
- **Idea 4:** the hold in the tracker is triggered by distance, not by follower status. The cited Fujifilm patent (US 12,464,236) chooses which frame's data to use; in the part that was read it does not describe holding the lens. Weak support.
- **Idea 5:** the Intel patent describes repeated measuring, not a final check before "in focus". Weak support for that claim.
- **Idea 10/11:** the figures 1/3, 2/3 and 0.06 s are not on the X-H1 page; they are on the "has the AF gotten faster" page, which is about the X-T2. That page also confirms the rewritable DSP.
- Sources that hold: template update, both camera-movement papers (68.12 -> 69.06 is the right row pair), MOSSE's value of 7, motion-blur study, US 9,678,303, US 11,372,196, US 10,917,555, US 9,100,573. Not opened: the remaining patents, the user guide and 1 euro filter pages.

## Missing ideas
- **Turning past the central 7 of 13 columns** leaves phase detection. A perfect follower still ends in slower contrast AF there. (Taken up later: [focus-jump.md](focus-jump.md), [short-search.md](short-search.md).)
- **AF aperture:** forum users say AF-S focuses wide open and AF-C at the working aperture. If so, focus shift can give "green but soft" with a correct AF.

## Assumptions that matter most
| Assumption | If wrong | Cheapest way to settle it |
|---|---|---|
| The follower gets too few frames | At 30 frames/s stock kept every turn up to 120 deg/s, faster than most recomposing. Then a failure on the camera is **not** search range, and Now 1 fixes the wrong thing | Film the screen in slow motion during a recompose with stock firmware: update rate, frozen (lost) or wandering (drift). No patch needed. Hint in the code: a 20 ms redraw limit suggests results can come faster than 50 per second |
| The focus window follows the box before the burst | At half press the window may follow only for one kind of AF request (`0x17aed38`, *inferred*) | Done: [half-press.md](half-press.md) |
| Live view uses a short exposure | At blur 0.3 every variant loses more turns on busy backgrounds | Same recording |
| The Classroom scene stands for real pictures | Vegetation outdoors has more lookalikes, movement by wind, near branches moving differently | Done: [findings.md](findings.md), outdoors |
| Start kind 2, factory tuning bytes in the camera | Radius 80 instead of 120 px | Done, kind 2: [frame-rate.md](frame-rate.md) |
