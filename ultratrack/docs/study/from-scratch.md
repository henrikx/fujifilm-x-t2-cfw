# Subject tracking and focus, designed from scratch

The design came first, written without looking at the findings about the original or its code: phase 1. Phase 2 is the first prototype against the original.
It has since become UltraTrack; [ultratrack.md](../ultratrack.md) has what it is now and its results. **The numbers of phase 2 are those of the early prototype.** Numbers marked (assumed) are not measured on the camera.

## What the problem really is

1. **During a recompose the subject hardly moves; the camera does.** A 60 deg/s
   turn at 35 mm is about 17 px per frame of 640 (17 px/deg, 60 frames/s), at
   200 mm nearly 100. A walking person at 5 m, 35 mm is about 4 px per frame. So
   the largest motion is shared by the whole picture, and can be measured from
   the whole picture, which is far easier than measuring it on a small, blurred
   or plain subject.
2. **"Lost" and "wrong" are different.** Jumping to the background is the worst
   result; waiting is acceptable. The tracker has to say "I don't know" and
   still have a good guess of where the subject is.
3. **Appearance and distance fail in different places.** Appearance fails among
   lookalike leaves, on plain subjects and in motion blur. Distance fails on
   plain and repeating surfaces, outside the central points, and when subject
   and background are close in depth. Neither may veto the other when it is
   itself unsure.
4. **The lens is a separate decision.** A better position must not mean more
   lens movement: the lens moves on evidence that the subject's distance
   changed, not on each new reading.
5. **Bursts and slow light make gaps.** Motion over a gap can be several times
   the per-frame motion, so search range must grow with elapsed time, not frames.

## Four designs

### A. Scene-anchored tracker (picked)

Hold the subject's position in *scene* coordinates; the camera's motion is a
separate, first estimate.

1. *Scene motion.* About 24 blocks spread over the 80-wide copy, each giving a
   truncated difference surface; surfaces are summed, so blocks that disagree
   (moving things, the subject itself) are outvoted. Refined on the 160 copy
   around the winner. Output: shift + quality (best against runner-up).
2. *Prediction.* Subject = last position + scene motion + own slow velocity.
3. *Subject search.* Small window around the prediction at the pyramid level
   where the subject is 12-24 samples wide. The subject is a grid of small
   patches, brightness-mean removed, each with a truncated difference, summed
   (partly hidden subjects still win). Compared with two stored looks: the one
   from the half-press (never changed) and a recent one (changed only when sure).
   A distance-from-prediction cost breaks ties, so one leaf among many equal
   leaves is held by *where it is*, not by how it looks.
4. *States.* `locked`: update all. `coasting` (match poor or ambiguous): the
   position follows the scene motion alone, looks frozen, lens held. `searching`
   (coasting for longer): window grows with time; a candidate must resemble the
   half-press look, clearly beat the runner-up, not contradict the distance, and
   repeat on the next frame. `gone`: after a time limit, or when the anchored
   position has left the picture. Then hold the lens; a new press starts afresh.
5. *Distance.* One-dimensional estimate (lens units) with its uncertainty, fed
   by readings under the subject only, gated by the uncertainty. Readings are
   used to veto a jump (clear, repeated disagreement) and to choose between
   near-equal candidates, never to pull the box by themselves.
6. *Lens.* Move when the estimate differs from the lens position by more than a
   dead band made of the depth of focus and the reading noise; otherwise stay.
7. *Box.* The shown box is the tracked position; scene motion is applied to it
   undamped (so it doesn't lag in a turn), only the residual is smoothed.

Weak spots: a scene with nothing to measure (sky, snow, fog) gives no anchor;
a subject filling the frame *is* the scene (harmless, both move alike); near
subjects while the photographer walks (parallax) violate one shift for all; roll
and zoom are not modelled (roll of 5 deg moves the edge by 28 px of 640); a still
lookalike exactly where a hidden, moving subject is expected.

### B. Discriminative correlation filter plus colour

Learn a filter that answers "subject" against its surroundings and update it
each frame; add a subject/surroundings colour histogram. KCF [1] reports hundreds
of frames/s; Staple [2] reports over 80 frames/s and states the reason to combine:
filters depend on spatial layout and suffer from deformation, colour suffers from
light changes. Long-term variants keep a second, conservatively updated memory
and only re-detect when confidence is low [3].

Weak spots here: fixed search window, so a fast turn moves the subject out of it
(an infrared tracking study adds whole-image motion before the filter for exactly
this reason, and reports fewer failures, e.g. 48.47 to 44.55 for Staple, with
overall accuracy about unchanged [4]); learning each frame slowly absorbs the
background; needs FFTs with wide dynamic range in fixed point.

### C. Particle filter over position, size, distance and confidence

A few hundred guesses, each scored by appearance, colour and distance. Naturally
holds several candidates when unsure. Weak spots: with precise prediction from
scene motion the useful space is a few pixels wide, and a complete search there
is cheaper than 300 random samples; without that prediction, 300 samples over a
60 px wide uncertainty are too thin. Random behaviour is hard to verify.

### D. Layers: cut the subject out by motion, colour and distance

Label each cell of a coarse grid as subject or background, using motion against
the scene, colour models and distance, and follow the region. Handles shape
change and gives the right box size. Weak spots: at a half-press with a still
camera there is no motion difference; distance has only 7x7 to 13x7 points, too
coarse for small, far subjects; leaves on leaves share colour and nearly share
distance. Good as a helper for choosing the subject's extent at the press.

## Cost arithmetic (A)

Assumed 1.5 instructions per compared pixel with the ARM `USAD8`-style 4-byte
difference instructions including loads and loop (0.25 load, 0.25 difference
each, the rest unaligned access, truncation, bookkeeping). NEON would be lower.
No official A7 timing was found, so instructions are not cycles.

| step | pixels compared | instructions |
|---|---|---|
| scene, 80 wide: 24 blocks of 10x10, 17x11 shifts | 449k | 0.67M |
| scene refine, 160 wide: 24 blocks of 16x16, 5x5 | 154k | 0.23M |
| subject: 24x24 samples, 13x13 shifts, 2 looks | 195k | 0.29M |
| subject refine, one level finer, 5x5, 2 looks | 115k | 0.17M |
| searching only: 41x27 shifts at the coarse level, 1 look | 638k | 0.96M |
| means, surfaces, states, distance | | 0.15M |

About 1.5M normally, 2.5M while searching; under the 5M aim. B needs roughly six
64x64 transforms per channel (6 x 4096 x 12 x ~4 = 1.2M per channel), so 3-10
channels are 4-12M. C at 300 guesses of 24x24 with 2 looks is 0.5M plus the
resampling, but needs A's scene step too. D is 1M or more, plus A's scene step.

## Choice

**A**, because it uses the one fact the use case gives for free (in a turn the
whole picture moves with the subject) and because it degrades to a good guess
instead of a wrong lock. It borrows [3]'s frozen memory and high bar for
re-detection. If A loses, the expected reasons are parallax, scenes without
texture, and subjects that turn or change shape; tests must include these.

Predictions to check in phase 2: A clearly better in fast turns, hidden subjects,
lookalikes and plain subjects; no gain with a still camera and a quickly moving
subject, possibly worse there; worse in scenes with little background detail.

## Sources

Opened: [1] arxiv.org/abs/1404.7584 (abstract), [2] arxiv.org/abs/1512.01355
(abstract), [3] arxiv.org/html/1707.02309, [4] mdpi.com/1424-8220/20/2/566.
Found but not readable (refused), so nothing here rests on them: voting of
keypoints (CMT, CVPR 2015), forward-backward error (ICPR 2010), an independent
Cortex-A7 timing table.

---

# Phase 2: the prototype against the original

Design A arrived at two ideas that [ideas-evaluation.md](ideas-evaluation.md) already had (whole-picture
movement, first look), so those are confirmed, not new. New here: patches that may belong to the background, candidates from the
whole picture that must clearly win, the answer "I don't see it", staying at the expected place without evidence.

Code: `ultratrack/sim/rebuild/` (`anchor.py` tracker, `focus.py` distance and lens, `worlds.py`, `birds.py` scenes, `bench.py`), tests `tests/test_rebuild_*.py`. Integers only, but numpy: there was no firmware code yet.

## How it was judged
- Same frames and same start pixel for all: the original (`session.py`, with its restart), the patches `movement` and `both` (movement +
  first-look check) of `variants.py`, and the rebuild. Marks: `ultratrack/sim/score.py`. kept = never more than min(20 px, half the size) off and never
  lost for more than two frames; back = not kept, but right at the end. 35 mm only, hand-held (`ultratrack/scene/hand.py` version 2).
- The rebuild has a third answer, "held by the scene": the place is estimated, the subject not seen. It counts as **lost** below.
- **Two versions.** Version 1 was frozen, then run on seeds 100-111. That showed two faults, fixed with development seeds 0-5 only
  and frozen as version 2: (1) on an empty sky the scene movement jumped by about 370 px, and bare sky passed as the subject;
  (2) after a turn it said "lost" for flowers at 60 frames/s: the recent look had been renewed with blurred pictures, did not fit the sharp one
  any more, and so was never renewed again. The place was right all that time.
- **How independent.** Moving, bird and "other" cases: seeds 200 and up, first looked at after version 2 was frozen. Full renders: never used
  for building. Stills: version 2 ran on the seeds 100-111 that had shown the faults, so that row is not fresh for it. The bird scene was
  used to fix version 2 (other seeds). Diagonal, smooth full renders of the classroom and flowers were looked at while building version 1.
- **One pixel can decide.** `session.Camera` starts the original on (319, 239), not (320, 240). On flowers at 120 deg/s and 30 frames/s it
  slips 50-58 px from one and stays within 4 px from the other. That explains 18/18 kept against 17/18 slips in two earlier tables. So every run here starts
  on a given pixel: the centre and a quarter of the size to each side, or a random one within a quarter.

## Results: kept/back/lost/slip/drift, then % of frames wrong

| | runs | stock | movement | both | rebuild (v2) |
|---|---|---|---|---|---|
| hand-held turns, full renders, flowers and fern, 120-240 deg/s | 240 | 109/7/0/13/111, 48 % | 234/2/0/4/0, 1 % | **240**/0/0/0/0, 0 % | 238/2/0/0/0, 0 % |
| hand-held turns from stills, 3 scenes, 120-360 deg/s | 216 | 109/3/0/0/104, 45 % | **205**/5/0/0/6, 3 % | 189/22/2/0/3, 1 % | 200/12/0/4/0, 2 % |
| moving, hidden, lookalike (next table) | 340 | 140/33/35/4/128, 24 % | 177/21/31/4/107, 21 % | 184/29/73/3/51, 10 % | **275**/18/32/5/10, 3 % |
| birds (table below) | 113 | 36/42/24/2/9, 2 % | 35/35/22/5/16, 5 % | 33/24/55/1/0, 1 % | 16/19/69/5/4, 2 % |

Moving, hidden and lookalike cases, 20 runs each, synthetic pictures; kept (wrong %):

| | stock | movement | both | rebuild |
|---|---|---|---|---|
| crosses the picture, 20 / 50 / 90 px per frame | 20 / 14 / 0 | 20 / 11 / 0 | 20 / 11 / 0 | 20 / **20** / **12** |
| walks during a turn | 2 (57) | 5 (48) | 15 (7) | **19** (0) |
| similar one beside it, plain / detailed | 11 (19) / 8 (27) | 9 (11) / 12 (17) | 9 / 12 | **20 / 20** (0) |
| hidden 0.3 / 0.8 s in a turn | 0 (57) / 0 (57) | 9 (42) / 9 (38) | 13 (16) / 13 (16) | **20 / 20** (0) |
| something passes in front | 9 (4) | 14 (3) | 15 (0) | **20** (0) |
| view covered 0.85 s while turning | 5 (16) | 11 (15) | 11 (7) | **20** (0) |
| small and walking, detailed, 16 / 24 / 40 px | 0 (72) / 1 (39) / 18 | 0 (71) / 5 (40) / 18 | 0 (45) / 0 (9) / 14 | **14** (16) / **18** (8) / 20 |
| small and walking, plain, 16 / 24 / 40 px | 2 (49) / **13** (3) / 18 | 1 / **14** / 20 | 1 / 11 / 20 | 0 (0; lost 68 %) / 3 (0; lost 42 %) / 20 |
| hardly any detail, walking | **19** (4) | **19** (0) | **19** (0) | 9 (26) |

Birds at 35 mm, flying at 8-15 m/s, one sharp turn; on the bird at the end (kept + back) of 12, by wing span:

| sky | px | stock | movement | both | rebuild |
|---|---|---|---|---|---|
| empty | 25 / 35 / 50 | **12 / 12** / 10 | **12 / 12** / 11 | **12 / 12 / 12** | 0 / 0 / 5 |
| empty | 70 / 90 | **8 / 5** | 5 / 5 | 5 / 4 | 4 / 4 |
| empty | 130 | 7 | 7 | 3 | **9** |
| empty | 215 | **9** | **9** | 8 | **9** |
| clouds / blue / trees behind (5 runs) | 90 | **7** / 6 / 2 | 0 / **7** / 2 | 0 / 1 / 0 | 0 / 4 / 0 |

So small birds are followed by the original (25 px was the smallest tried) and *not* by the rebuild, which needs about 130 px. It mostly says so: wrong in 2 % of
the frames, at most 8 % in one case. A larger bird turns too fast in the picture for all of them. Not run: branch, side, 50 px before trees and clouds.

Other cases, rebuild only, 20 runs each (no comparison: the run of the other versions reached its time limit): 242 of 260 kept; the worst is a plain subject
before a plain background of its colour, 16 of 20.

**Focus** (`bench_focus.py`, since replaced by `ultra_focus.py`; seeds 5000-5019). All readings are MODELLED, and the original focus code was not compared; the "plain rule" moves the lens
to each new reading. Share of time in focus, plain rule -> rebuild: 70 % of readings missing 23 -> 99; only the edges readable 1 -> 74; hidden 1 s
58 -> 100; tracker one point off 54 -> 94; approaching fast 64 -> 85; subject only one point wide 1 -> 0. Lens moves per second 2-23 -> 0-4.5.
Holding still also counts as in focus, and the share of frames with an update was not measured, so read this as "does not pulse", no more.

## Cost
Estimate (1.5 instructions per compared pixel): dearest frame of a run 3.5-4.9 million in the median, 5.9 at most; just over the aim of 5. The original measured
0.9 at rest, 3.0 in a turn, 6.9 in a full search ([findings.md](findings.md)).

## Where the rebuild is worse
- Small birds and anything small, plain or changing its shape before an empty background; the looks use fixed areas of 24-80 px.
- Small plain walkers (it gives up, does not go wrong), and a moving subject with hardly any detail (26 % wrong).
- Turns of 360 deg/s at 60 frames/s: fern 7 of 12 kept and 23 % wrong, `movement` 12 of 12.
- It says "lost" more often than needed (2-3 % of frames in turns), and "held by the scene" is wrong if the subject itself walks.

## Rebuild, patch or a mix
**A mix, patch first.** For the main case, recomposing after the half-press, the `movement` patch gives nearly the whole gain
(234 of 240; with the look check 240) for about 0.5 KB. The rebuild adds nothing there.
It earns its place when the subject moves itself, is hidden, or has a lookalike beside it: 275 of 340 against 177-184. But replacing the original altogether would lose
the small birds. So: (1) patch `movement`; (2) then add the rebuild's *decision* beside the original search: where the scene carries the
subject, what else fits, "not seen" instead of a jump, no restart on the background; (3) leave the original in charge when the background has no detail. Steps 2 and 3 together
are **not tested**; that is the next experiment.

A full rebuild would replace search, template and loss handling of the follower task (0x189d77c on) and give its answer to the choice of focus points. It could keep the reduced
pictures, frame and result messages (0x174a, 0xb2/0x161a), distance readings, lens drive and the drawn box. Guess: 1000 lines of C, 10-16 KB
of code, 50 KB of buffers, against 0.5 KB for `movement`. Risks: time per frame, finding that memory, and all states of the follower that the prototype does not know.

## How sure
High that stock fails and `movement` repairs turns (456 runs with hand movement, but only two or three scenes). Medium for moving, hidden and lookalike cases: clear margins, but
synthetic pictures made for this. Medium for small birds: a drawn bird. Low for focus. Nothing here was compared with camera images.
