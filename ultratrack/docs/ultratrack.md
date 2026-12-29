# UltraTrack: our own subject tracking

It follows moving subjects, birds in the sky and small subjects much better than the original, and holds small things in photographs through fast swings. Weak: birds before leaves, and pressing beside something small in a real picture. All numbers here are from the simulator, on drawn scenes and photographs. The builds with and without the write lock have been tried on one X-T2 with 4.41; how well it follows there is not in these numbers. It follows in AF-C, and with the long file in AF-S with single point too: [ultratrack-af-s.md](ultratrack-af-s.md). This describes the Python version; `ultratrack/follow/ultra*.c` is the same in C, held against it bit by bit (`tools/check "ultra scenes"`).

## Results
Fresh seeds 3356-3379, `photos3` (38 small things in four panoramas chosen before the first run, seeds 3356-3357), run once. Before and now are two versions of ours. The original ran on seeds 3356-3359 of the drawn groups only.
Kept: never off the subject and never more than two frames waiting; off: farther than 20 pixels or half the subject. "+8": the same with 8 pixels more allowed. "Ends wrong": on something else at the end.

| kept | runs | original | before | now | now, fair | on it at the end: original / before / now | ends wrong: original / before / now | kept, +8: original / before / now | ends wrong, +8: original / before / now |
|---|---|---|---|---|---|---|---|---|---|
| fast swing (`swing`) | 288 | 14 of 48 (29 %) | 277 (96.2 %) | **281 (97.6 %)** | 281 | 21 of 48 / 288 / 288 | 19 of 48 / 0 / 0 | 14 of 48 / 280 / 286 | 17 of 48 / 0 / 0 |
| moving people and animals (`moving`) | 408 | 34 of 68 (50 %) | 365 (89.5 %) | **383 (93.9 %)** | 384 | 35 of 68 / 402 / 401 | 21 of 68 / 4 / 4 | 36 of 68 / 371 / 389 | 19 of 68 / 2 / 3 |
| small subjects (`small`) | 216 | 19 of 36 (53 %) | 207 (95.8 %) | **206 (95.4 %)** | 206 | 20 of 36 / 213 / 211 | 13 of 36 / 3 / 4 | 19 of 36 / 211 / 210 | 13 of 36 / 2 / 3 |
| pressed beside them (`smallpress`) | 216 | 3 of 36 (8 %) | 186 (86.1 %) | **183 (84.7 %)** | 183 | 6 of 36 / 196 / 192 | 30 of 36 / 20 / 24 | 8 of 36 / 201 / 201 | 26 of 36 / 11 / 13 |
| birds in the sky (`sky`) | 528 | 67 of 88 (76 %) | 513 (97.2 %) | **513 (97.2 %)** | 513 | 75 of 88 / 527 / 527 | 13 of 88 / 0 / 0 | 76 of 88 / 527 / 527 | 10 of 88 / 0 / 0 |
| pressed beside them (`skypress`) | 528 | 2 of 88 (2 %) | 509 (96.4 %) | **509 (96.4 %)** | 509 | 6 of 88 / 527 / 527 | 82 of 88 / 0 / 0 | 11 of 88 / 527 / 527 | 64 of 88 / 0 / 0 |
| birds before leaves (`leaves`) | 216 | 2 of 36 (6 %) | 24 (11.1 %) | **17 (7.9 %)** | 48 | 7 of 36 / 149 / 141 | 23 of 36 / 11 / 11 | 3 of 36 / 28 / 17 | 23 of 36 / 9 / 9 |
| pressed beside them (`leavespress`) | 216 | 0 of 36 (0 %) | 21 (9.7 %) | **15 (6.9 %)** | 48 | 1 of 36 / 135 / 130 | 31 of 36 / 10 / 9 | 0 of 36 / 25 / 15 | 27 of 36 / 9 / 8 |
| covers, crossings, lookalikes, large birds (`other`) | 336 | 12 of 56 (21 %) | 292 (86.9 %) | **291 (86.6 %)** | 291 | 27 of 56 / 333 / 332 | 27 of 56 / 3 / 3 | 18 of 56 / 311 / 311 | 22 of 56 / 1 / 0 |
| photographs, pressed on (`photos3`) | 228 | 153 (67 %) | 157 (68.9 %) | **167 (73.2 %)** | 167 | 160 / 192 / 197 | 62 / 33 / 30 | 153 / 188 / 205 | 62 / 2 / 3 |
| photographs, pressed beside (`photos3press`) | 228 | 32 (14 %) | 68 (29.8 %) | **73 (32.0 %)** | 73 | 52 / 95 / 98 | 176 / 128 / 127 | 88 / 134 / 148 | 114 / 61 / 61 |

**The photographs (`photos2`, `photos3`, `photos3press`, the ones in 1:1) were handed to every tracker, the original too, as red, green and blue where brightness, Cb and Cr are expected. `ultratrack/sim/rebuild/photos.py` is corrected since (`ultratrack/tests/test_scene_colours.py`), but these runs were not repeated: all their numbers on this page, also the comparison of full and the camera's colour, are provisional. The drawn scenes and the animation are not affected.**

**The present version with the right colours**, run once (seeds 3356 and 3357, `ultra.py photos3 photos3press --first 3356 --seeds 2`), kept / on it at the end / ends on something else: `photos3` 201 / 215 / 12 of 228, `photos3press` 63 / 79 / 149 of 228. The other trackers were not run again, so this is no comparison.

**Measured with full colour, which the camera does not have: the photographs are too good by about 5 of 100** ("With the camera's colour" below).

Fair: waiting up to 200 ms after a cover does not count.

- **Asked, and reached or not:** moving 90 %: yes. Fast swing 98 %: 97.6 %, two runs short of it. Small pressed beside 90 %: no.
- **Wrong while it says "seen"** (more than 8 pixels over the limit, share of the visible frames): swing 0, sky 0, moving 0.5, small 0.6, other 0.2, photographs 1.7 %; but 4.9 % pressed beside something small, 27 % pressed beside in photographs, **17 % before leaves (11 % before this round)** and 28 % pressed beside there.
- Behind a cover it says "seen" more often than before: moving 11 % of the hidden frames (before 5), as the side that shows counts now.
- Pressed beside something small in a photograph it often follows what lies at the press. In a real picture that is not always wrong, but the marks count it so.

### With the camera's colour
All of the above gave UltraTrack a colour for every pixel; in the camera two pixels beside each other share one. The bench does the same; `COLOUR=full` brings the old way back. Kept / on it at the end / ends wrong, and kept with 8 pixels more allowed; seeds 3300-3307, `photos2` 3324-3325, all used before:

| | runs | full colour | camera's colour | +8: full / camera |
|---|---|---|---|---|
| `swing` | 96 | 96 / 96 / 0 | 94 / 96 / 0 | 96 / 96 |
| `moving` | 136 | 129 / 134 / 2 | 130 / 135 / 1 | 132 / 133 |
| `small` | 72 | 70 / 71 / 1 | 71 / 72 / 0 | 71 / 71 |
| `smallpress` | 72 | 58 / 62 / 10 | 61 / 65 / 7 | 68 / 70 |
| `sky` | 176 | 171 / 176 / 0 | 170 / 176 / 0 | 175 / 175 |
| `skypress` | 176 | 170 / 176 / 0 | 169 / 176 / 0 | 175 / 175 |
| `leaves` | 72 | 5 / 49 / 1 | 4 / 48 / 2 | 5 / 4 |
| **`photos2`** | 228 | **184** / 195 / 31 | **173** / 195 / 32 | **212 / 204** |

The drawn scenes hold. **Photographs lose 11 runs (80.7 to 75.9 %)**: 20 kept only with full colour, 9 only with the camera's. Mostly things of 16 pixels; 6 of the 20 by at most 4 pixels, 5 only by waiting, 4 off for a while, 5 lost. Nothing was changed for it. Seven tests of single scenes are lost with it too; they are marked as expected failures (`SHARED_COLOUR`) and pass with `COLOUR=full`.

### After the repairs
Four repairs (1:1, slow changes of light, a press on a black picture, rounding), detail in 8 bits, without `runs_on`, the guess after an unclear shift and the outline. Camera's colour, the same used seeds, kept / on it at the end / ends wrong:

| | runs | before | after |
|---|---|---|---|
| `swing` | 96 | 94 / 96 / 0 | 94 / 96 / 0 |
| `moving` | 136 | 130 / 135 / 1 | 130 / 135 / 1 |
| `small` | 72 | 71 / 72 / 0 | 71 / 72 / 0 |
| `smallpress` | 72 | 61 / 65 / 7 | 61 / 65 / 7 |
| `sky` | 176 | 170 / 176 / 0 | 171 / 176 / 0 |
| `skypress` | 176 | 169 / 176 / 0 | 170 / 176 / 0 |
| `leaves` | 72 | 4 / 48 / 2 | 5 / 53 / 2 |
| `photos2` | 228 | 173 / 195 / 32 | 173 / 194 / 32 |

All of the difference comes from the repairs; the steps after them changed no number here. Before leaves it waits less (34.9 instead of 40.3 % of the frames) and is wrong a little more (7.8 instead of 6.8 %). These scenes are 3:2. **In 1:1 the repairs matter**, kept before / after: swing 5 / 12 of 12, moving 24 / 25 of 25, sky 36 / 36 of 37, photographs 34 / 46 of 59. Lost with the outline: plain cups 32 -> 29 of 32.

## Cost
Million instructions a frame, counted for ARMv7 without NEON (`cost.py`); instructions, not cycles. Of 2952 drawn and 456 photographed runs: the press 14.5 at most (before 16.0), later 15.6, and **one frame of 16.03** (a bird before trees). The present version on the photographs: 16.31 at most. Before: 17.4. The original's most: 16.7.

That is the count of the Python version, made before the last changes for speed. **The C code**, counted in Unicorn: the dearest press known is below 15 (`ultratrack/tests/test_ultra_arm.py`), a later frame up to 13.5, on pictures made to break it. Found by searching, no proof that there is nothing dearer.

## How a frame goes
Code: `ultratrack/sim/rebuild/anchor.py` (the order is that of `Tracker.step`), `press.py`, `blob.py`, `shown.py`. All integers; places are 1/16 pixel of a 640 x 480 picture, brightness factors 1/4096, costs 1/256 of "as unlike as chance". Input: the camera's own reduced pictures, 320, 160, 80 and 40 wide, 3 bytes a sample, the time in ms, and once the pressed place. Output: place, state (seen, held by the scene, not seen for 250 ms), square, instructions.

**At the press** (`press.spot`), in this order; the first that finds something decides:
1. The press lies on a spot that stands out from plain surroundings (`Blob`): that spot. Up to 32 pixels half size its middle is followed, on a larger one the pressed place. If nothing is there and next to nothing in the picture, it is tried again every third frame for a second (`FLOCK`).
2. One of the two places within 22 pixels that differ most is such a spot: the nearer one.
3. Within 22 pixels something small has twice as much fine detail as anything beside it (`Grain`): that. If the press lies on it (closer than 3/4 of its half size, or within 8 pixels and with at least 4/5 of its detail there), the pressed place on it.
4. The same for one of 40 pixels, with less; not if the press itself lies on more detail than that. It is only centred, not followed by its detail.
5. Within 22 pixels the tone of one place is unlike that on all sides (`unlike`): that.
6. Else the pressed place. Then the looks, and the tone table are taken there.

**Every frame**
1. **Light.** A picture that is suddenly black or white is skipped for up to 500 ms; nothing is touched. A change by more than half scales the kept detail.
2. **The scene's shift** (`SceneMotion`): truncated differences on detail pictures (brightness minus its 5 x 5 mean). All shifts up to 368 x 176 pixels at 40 wide, the best four finer at 80, the best at 160, there around the subject, as the hand also rolls. Then against an older picture (`key`), so that errors do not add up. It says "not sure" if there is detail in too few places or no shift stands out; then the next frame is compared with the frame before that one (`before`). Expected place = last place + shift.
3. **Spots.** `Blob`, then `Tones` (how much more often a tone occurs in the subject than around it), each around the place the subject would fly to and the place where the scene puts it, wider the longer it is not seen. Found: that is the place, done. Not believed: a spot more than 16 pixels off if the subject has stood in the scene until now (`stood_still`), or one of its tones that does not move on like the subject (`believed`). Since 2026-12-28 the spot's size and tone follow a bird that turns, and up to six others like it are remembered (`among`, `refit`, `relearn`; [birds.md](birds.md), there also what was measured, in the simulator only); in the long file only (`FLOCK`).
4. (The outline of a plain subject was here; dropped for room.)
5. **Looks.** Samples of the subject at three scales (12 x 12, 20 x 20, 9 x 9 at 320, 160, 80 wide) from the press (`first`) and lately (`recent`). Inner and outer area are compared by patches; each patch counts as moved with the subject or as left behind with the scene, whichever fits better, the middle one always as the subject. Searched around the expected place, where it runs to, and at the three best places of the coarse scale. `fits` has the limits; a far place must be more alike and better than the near one.
6. **Something small with detail** (`Grain`) must also have that detail.
7. **A side is enough** (`partly`): a walker that goes behind something, or comes out, is looked for where its own way has brought it, by a strip and by the half of it, on the side that comes out first; in the first 200 ms also on the side that goes in last. Such a finding changes neither its way nor its looks.
8. **`slipped`**, every fourth frame in which the first look fits badly: it is looked for close by.
9. **Nothing found, but it stands.** Two rules say "seen" at the place where the scene puts it, only if the subject stood in the scene until now and the shift is sure:
   - `in_the_blur`: the picture turns at 20 pixels in 33 ms or more, or did 100 ms ago, and the subject was seen for sure at most 200 ms ago. What it looks like is not asked. This is what kept the photographs in fast swings.
   - `stands`: leaves and grass are finer than the samples. The first look fits if what lies between neighbouring samples is allowed, and does not fit all around.
10. **Else it waits**: carried by the scene (a bird: by its own flight). After 250 ms the whole picture is searched in turns; after 3 s only the look of the press counts.
11. **Afterwards**: movement, course, a new recent look at most every 250 ms if calm. A new first look if the subject has looked different for 130 ms, but not if half of it still looks as before: then it only goes behind something.
12. **`left`**: if the middle of the first look has gone from where it was, and all around is unchanged, for three frames, the state is "waiting": a bird flew off and the box stayed.

A bird that is not seen for more than 200 ms is looked for by its tones in one frame and by its looks far away in the next. That is meant to keep every frame below about 15 million instructions; in the final run of the Python version the most was 15.6, and 16.03 once; the C code needs less (see Cost).

## Easy to get wrong in C
- Divisions round down (Python `//`), also for negative numbers. `>>` on signed values does the same, `/` in C does not.
- `s.ex, s.ey` (expected place) is changed on the way: for a bird its flight is added. `scene` is the place before that, and `in_the_blur` uses that one.
- Two looks can be the same object (`first is recent`): then they are carried and compared once.
- `whole`, `seen_at`, `sure_at`, `turned` are times of different things: seen not only by a side; seen in any way; seen without the help of the scene; last fast turn.
- Movements are per frame and are scaled when the time between frames changes.
- The press clears everything. `tones.r`, `grain` can also be switched off later.
- Rows outside the picture (3:2, 16:9) are never compared; samples beyond the edge repeat the last one.

## Focus
`focus.py`, numbers from seeds 2000 and up, 74 runs with modelled readings: right in 78 % of the time (combined fix 76, stock 49), with hard readings 63 % (55, 32). Subjects going away with hard readings are worse than with stock (37 against 62 %). Subjects of 16-24 pixels: 12-42 %, a focus point covers about 45 pixels.

## Memory
8 bits a sample, counted by hand for a full 4:3 picture. Kept from frame to frame, about 85 KB:

| what | KB | what for |
|---|---|---|
| detail of the last frame, 160 + 80 + 40 wide | 25 | the scene's shift |
| detail before an unclear frame, the same | 25 | shift over a jolt; 5 of 432 swings are lost without it |
| detail of an older picture, 160 wide | 19 | small errors of the shift do not add up |
| brightness of the last frame, 40 wide | 1 | light |
| looks: press, first, recent, with one more sample on every side | 7 | what it looks like |
| counts of 1024 tones, twice 16 bits, and their weight | 5 | birds and spots |
| places, times, limits | < 2 | |

Working space about 136 KB, counted in the third round and not again: weights and running sums of the spot search. Together **about 223 KB** (367 are free). **The camera code takes 269 KB** ([room.md](../../docs/room.md)), as the spot search needs more working space.

## Not tested
Real pictures from the camera, flocks, real plumage, real focus readings, other lenses than 35 mm, cycles on the camera's processor. The panoramas have no parallax and no depth: everything in them is sharp.
