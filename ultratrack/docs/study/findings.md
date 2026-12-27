# The AF-C tracker and the follower: what the code shows (X-T2 4.41)

The first study. Later ones corrected parts of it; the corrections stand at the place. Marks and words: [README.md](README.md).

Addresses are load addresses: boot helpers `0x40000` (work/seg_060000.bin: memcpy, 64-bit divide), main `0xb51000` (work/seg_230000.bin), rec `0x13d4000` (seg_440000.bin), ui `0x24b7000` (seg_820000.bin).
"Inferred" means read from code, not observed running.

## Path of the AF-C menu settings
recording input block `0x119f25c` (+0x97 sensitivity, +0x98 speed, +0x99 zone)
-> `FUN_00d09450` -> engine object +0xf9 / +0xfa (getters `0xd32040`, `0xd320d0`; zone getter `0xd32160`)
-> per-frame fill functions `0x177081c 0x1789584 0x176cd24 0x17acce0 0x17ad04c`
-> tracker config `0x1b569ac`: [3] sensitivity `0x1b569af`, [4] speed `0x1b569b0`, [5] zone `0x1b569b1`, [6] `0x1b569b2`.

## Tracker
- Main entry `0x18b8918` (no args, called through `0x18ae184`); parameter load and init `0x18b5118(rec, prev)`; motion fit `0x18b7e18` using `0x18b2f90(out, n, samples, order, 0)`.
- History: ring of records of 0x159c bytes at `0x1b569b4`, u16 index `0x1b569aa` (record = index % 100). `0x18b505c` advances and fills with 0xff, `0x18b4fd8` returns the index, `0x18b4ff8(i)` the record.
- Record fields (inferred): +4 mode, +9 area mode (4 = zone), +0xc frames since start, +0x38 time, +0x3c measured position, +0x1526 selected candidate, +0x1538.., +0x153a outlier state (0 accepted, 1/2 held, 3 re-acquired), +0x1571 ok, +0x1572 output/predicted position, +0x1577 quality, +0x1578 position used, +0x1580 time used.
- Each measurement is gated against the prediction. An outlier is held until `last accepted time + hold` (`0x1b563ec`), then the tracker re-acquires. Sensitivity 0 re-acquires at once.

## Tuning bytes
`0xce35e4(id)` returns byte `id` of a 256 KB blob (pointer `0x1025344`). Factory copy: flash 0xC0000, `tools/cfg.py`.
The camera uses its own stored copy, filled from the factory copy when erased, so a given body may differ.
- hold = `2*b*S + c + a*S*S/10`, a,b,c = ids 0x50c0..2 = 107,166,1 -> S0..4 = 1, 343, 707, 1093, 1500 (unit ms; run in the simulator)
- The blob in RAM (`0x2c68000`, 2 MB) also holds lens and calibration data at ids >= 0x40000 that is not in the update.
- gate width: 0x50c4 (x4), 0x50c6, 0x50c7, 0x50c8 (x4); minimum samples for the motion fit: 0x5091; fit flags 0x5090

## Simulator (ultratrack/sim/)
`work/venv/bin/python -m pytest tests`; `work/venv/bin/python -I ultratrack/sim/compare.py [--sensitivity N] [--speed N] [--set 0x50c0=200]`.
The tracker code runs unmodified in Unicorn (Cortex-A15: it uses sdiv). Stubs: `0xcf48f8` (RTOS trace), `0xc2ac58` (log),
`0xd21ce0` (position -> distance, needs the lens table; returns a constant). `0x18b3fa4` (debug assert) raises.

Guessed record inputs (`ultratrack/sim/tracker.py`): mode +4 = 2 (taken as AF-C), area mode +9 = 1, one area (+10 = 1), lens at the
previous output, +0x20 aperture index (third stops, asserted <= 30), +0x22 focal 55, +0x2c 550, +0x30 depth of field 40
(gates scale with it), clamp +0x32/+0x34 +-20000, timestamps +0x38/+0xb8/+0x1514 equal, candidate confidences
+0x40..+0x67 = 10000, +0xc8 distance constant. Larger position = nearer (read from the distance table interpolation).

Seen running (depends on those guesses, and on the constant distance, with which the weights for distance do nothing: [point-choice.md](point-choice.md)):
- Modes 2 and 6 use the motion fit; 1, 3, 4, 5 return the measurement with these inputs. Mode 2 predicts 128 ms ahead at
  frame intervals of 125 and 250 ms.
- Static subject: a jump of 800 is held for the hold time (sensitivity 0 re-acquires at once, 2 after 5 held frames at 125 ms).
- The gate is not symmetric: a jump of +200 (nearer) is accepted at once, -200 is held. With noisy or moving input a
  nearer obstacle at +800 is sometimes accepted on its first frame whatever the sensitivity.
- Speed 2 changes more than prediction: noise error goes up and a 0.5 s obstacle is not resisted (20 seeds).

## Tracker mode (record +4), partly traced
- Fill `0x177081c`: mode = table `0x19a6e50`[`0x1d02f68`], which is the identity for 0..6 (7 -> 0). `0x1d02f68` is set by `0x1773184`: 6 if `0x1731c44()` == 8,
  2 if flag `0x118bb4c` == 1 (getter `0xd33290`, setter `0xd33264`), else 7 or 0. So this path gives only 0, 2, 6 (or 7 -> 0).
- The flag `0x118bb4c` is set only through `0x1730b58` (static reading, not seen running): cleared by `0x1693674` (its debug string is
  `Reccf_DetectExeInfo_`), set to 1 by the capture callback `0x1693cf8`, event 7, when the shot kind `0x1691338` == 1.
  Kind 1 is the fallback when byte +0x44c of the `0x16a79a0()` settings is not 0 and no special mode applies; probably drive = burst (inferred).
  So mode 2 = "a burst has started" is likely, and before that the tracker runs in mode 0, where its output is ignored.
- Not shown: that the focus switch must be at C. The other fill functions (0x1789584, 0x17acce0, 0x17ad04c, 0x176cd24) set the mode from other variables.

## Emulator limits for AF work
The X-T2 profile of the public emulator (openfugaku-tools) names no wiring for the shutter button or the focus switch. Found and used in `emulator/camera.py`: S1 and S2 are GPIO bank 0 pins 0 and 1 (low = pressed),
the focus switch bank 10 pins 9 and 10, followed also while the camera is on ([af-mode-memory.md](../../../docs/af-mode-memory.md)). Half presses in AF-C work ([arm-movement.md](arm-movement.md), "Full emulator"). Focus readings and lens are still not real.

## Following the subject across the frame (Wide/Tracking)
Ruled out: `TSK_TRACKING` (`0xcbd418`) adjusts screen brightness (Ev tables); the `recbf*MatchTemplate` names sit in a list of photo-processing steps.

Chain:
1. `0x17b04cc` starts the follower with the chosen start position: `0x18879d0`(done `0x17ade5c`, result `0x17adeb4`, x/y...) sends message 0x1655 to task 0x3e.
2. Task 0x3e (module around `0x1887000`-`0x188c000`) works on reduced copies of the live image (`0x18882e8`: 640 or 1024 wide source, next level smaller).
   It has its own tuning ids: 0x8257..0x825d, 0x830c..0x8318, 0x831f..0x8326. The matching itself is in the "chase" task, below.
3. Each result (x, y, status, time) goes to the AF task as message 0xb2 -> `0x17af400` -> ring of 100 at `0x118bbf0` (writer `0xd2e1e0`).
4. `0x17b0828` copies the result closest in time (offset id 0x5088 = 1) to the AF record: +0xa8 x, +0xaa y, +0xb0 status (0 = found), +0xac time.
5. `0x18b1010` maps it to the nearest of 91 AF points (13x7; x = (70*col+80)*0.64, y = (70*row+165)*0.64) and flags that point (0x4000),
   neighbours at a similar distance (0x2000, radius id 0x502a = 1) and the nearest-focus one of those (0x8000).
6. `0x18b14d4` scores up to 7x7 candidate points around +0x12 and the highest wins. A point outside that window cannot be chosen (`0x18b0050` returns 0xff).

Weights (ids; column 3 is used for every area mode except 4 and the first branch; that it is Wide/Tracking is inferred):
| | 0x504x | 0x505x (mode 4 = zone) | 0x506x (other) |
|---|---|---|---|
| similar distance to prediction, 6 steps | 48 39 28 25 18 15 | 48 39 32 29 18 15 | 48 39 28 25 18 15 |
| follower's point (+d) | - | 8 | 85 |
| its neighbours (+c) | - | 6 | 48 |
| nearest-focus of those (+e) | - | 4 | 0 |
So in the third set the follower outweighs the distance prediction, and when it is wrong or late the AF point goes with it.

Open when this was written, answered below: how the follower searches (range per frame, rate, when it gives up).

### The follower itself: "chase" task (0x50)
- Task loop `0x18932e4`, message table at `0x1aa8540`, buffers/state `0x1c75840`.. , input messages at `0x1c6dc00`.., work buffer 0x24d820 bytes (`0x1dafd98`).
- Start and every frame are the same message 0x174a (`0x189fd2c`, sent by `0x1883a08`); payload byte 0 = 1 starts, 0 is the next frame. The task's handler
  table depends on its state (`0x1aaf2fc`). `0x189b728` (parameter load) runs once at task start (`0x1893254`), start kind/size-step bytes are applied by `0x189c930`.
- A frame is not resized by the follower: `0x18943c8` copies one of the images the message points to and `0x18945b0` -> `0x189d77c` searches it. The
  message carries an image pyramid (offset 0x20..0x30: 640x480, 320x240, 160x120, 80x60, 40x30; sizes inferred from the copy length).
  (`0x1893ce0` and the resize at `0x172250c` are on another message, not used by this path.)
- Pixels: 4:2:2, two luma bytes then two chroma bytes (luma x at x + (x & ~1), row = width*2).
- Two parameter sets: 0x53xx, or 0x51xx for start kind 1. Start kinds 2 and 3 (AF-C passes `0x1cfb272` 5 -> 2, 7 -> 3; Wide/Tracking is
  area mode 5, so kind 2: [frame-rate.md](frame-rate.md), [half-press.md](half-press.md)) replace part of the 0x53xx set through id tables `0x1a072f0` and `0x1a06f30`, 4 size steps (ids 0x16500.., 0x166a6..).

### How the AF window follows (area mode 5 = Wide/Tracking)
- `0x17af400`: every follower result with status "found" is turned into an AF point (`0x17be594`, 13x7 grid, clamped at the edges) and stored (`0xd2e2c4`).
- `0x17aed0c` copies it to the point used for measuring (`0xd2e368`); `0x17aed68` reads that as the window centre (`0xd2e340`, then `0x17be840`) when the area
  mode is 5 and either the burst flag `0x118bb4c` == 1 or `0x17aed38()` == 1. Mode 5 = Wide/Tracking is inferred, not confirmed.
- Window size = id 0x5b8d in both directions, factory value 5, so 5x5 points; `0x17be840` keeps its centre at least 2 points
  from the edge (columns 2-10 or narrower, rows 2-4), so a subject at the very edge is not centred in it. So the window is re-centred on the follower; if the follower keeps up, the 7x7 limit only matters for one update.
  If the follower loses the subject, the point is not updated.

## Follower simulator (ultratrack/sim/chase.py, ultratrack/sim/pan.py)
`ultratrack/sim/chase.py` runs the chase task's own dispatcher and handlers in Unicorn. Stubs: cache maintenance, time stamps, semaphore and mutex calls, the DMA copy
(reports failure, so the code copies itself), a log dump, two trace calls; message send is queued and delivered back. Assumed: the pyramid images are a
box filter of the 640x480 frame (the camera's resizer is not emulated), Cb before Cr, 4:3 without crop (**wrong for the camera:** a 3:2 picture has bands of 27 rows above and below, [frame-rate.md](frame-rate.md)), one start message per follow, start position given
as a pixel, flags `0x3c`/`0x3d`/`0x3f`/`0x42` of the payload = 0 (so the size step comes from id 0x16500/0x16501), ids from 0x40000 up = 0.
`ultratrack/sim/pan.py` makes synthetic noise-texture scenes, not camera images; the numbers below show how the code behaves, not what the camera will do.

Frame interface (any source): `chase.Frame(image, time, x, y, size, visible)`; image is 480x640 luma, 480x640x3 (Y, Cb, Cr) or 614400 bytes of 4:2:2;
x, y, size are the true subject in 640x480 pixels. `chase.Chase(cfg_overrides, start_kind, size_step, start=(x, y), patches, resize, count)`,
`.step(frame)` -> `Result`, `chase.run(chase, frames)`. The follower takes a start point only, no rectangle.

### What the runs and the code show
- Working image at the factory step (3): 320x240; kinds 2 and 3, steps 1..4 = 80x60 .. 640x480. Step 1 (and kind 0) refuses the start here: its
  template (204x153) does not fit 80x60.
- Template 16x16 working pixels at step 3 (32x32 image pixels). Search radius = params+1: kind 2 steps 2..4: 30/60/80 working pixels (ids 0x16528,
  0x165a9, 0x1662a), kind 3: 20/40/80 (0x1672c, 0x167ad, 0x1682e). Kind 2 step 3 = 60 = 120 image pixels = 3/16 of the frame width; kind 3 = 1/8.
  (The static note "radius +0x126 = 40" was a coarse stage that params+0x146 = 0 leaves off.)
- One jump of up to 120 px is found, 128 px is not (kind 2, step 3). The search does not widen afterwards.
- Motion prediction exists but is small: the next search centre is shifted by params+8 = 40 % (id 0x5310) of the last frame's movement, clipped to the
  image. After a miss the movement is 0.
- Early stop: rings without a better candidate > params+0x87 (18 at step 3, id 0x165ac) ends the search.
- Acceptance: the search rejects candidates over three sum-of-differences limits. The one that loses blurred frames is the third, 900 x 100 (id 0x53b9,
  `0x189d77c` picks it by score band). With the blur of a 64 px/frame pan (16 px smear, shutter 0.25 of the movement) the subject is rejected although it
  is inside the radius; without blur 112 px/frame is followed. Raising 0x53b9 to 0xffff accepts blurred frames (table below).
- Lost: the position is held, the previous template restored, and the same search repeats every frame. Status byte 2 for params+0xdc frames
  (30 kind 2, 20 kind 3), then 1 (the AF side gets result code 4); the task still searches if frames keep coming and re-acquires a subject that
  comes back inside the radius. On the camera the frame task starts it again after a loss ([frame-rate.md](frame-rate.md)), which this simulator lacks.
- Template: rebuilt from the matched position on every accepted frame (`0x18968b4`) and the last match is one of two references: **the first look is kept as the other and never renewed** (corrected by [follower-slip.md](follower-slip.md); an earlier version said there was none). A wrong match that passes the limits
  becomes the template: in the "hard" scene (background like the subject) fast pans end on the background without ever reporting lost.
  A still subject crossed by another textured object, and a subject leaving the frame and returning, did not move it in these scenes.
- Kind 3 refuses a start whose template area is too flat (`0x189a21c`, id 0x531e = 16); kind 2 starts anyway.
- Frame interval: nothing in the step uses time (the time stamp is only logged); prediction and the lost limit count frames. It cannot be read from this code.
- CPU, guest instructions for one step (Unicorn, counted per block; static / 32 px pan / full search that finds nothing), in millions:
  step 2: 0.17 / 0.72 / 2.0; step 3 (factory): 0.90 / 3.0 / 6.9; step 4: 6.1 / 30 / 29; step 3 with radius 90: 1.0 / 3.1 / 12.7;
  radius 120: 1.2 / 3.3 / 18.8. Without the early stop a static frame at step 3 costs 7.6.

**The rendered turns below contradict the blur limit found here;** read these as the behaviour on synthetic noise only.

### Pan results (kind 2, step 3, `ultratrack/sim/pan.py`, synthetic scenes; blur 0.25 of the movement, noise sigma 2)
Sequences still on the subject at the end. Speeds in 640x480 pixels per processed frame; "ease" is 0 -> peak -> 0 over 12 frames (fewer above about
60 px, so the subject stays in the frame); "raised" = 0x53b9 set to 0xffff.

| pan | plain, factory | hard, factory | plain, raised | hard, raised |
|---|---|---|---|---|
| one jump | 120: 5/5, 128: 1/5 | 120: 5/5, 128: 0/5 | | |
| constant | 48: 5/5, 80: 2/5, 112: 1/5, 144: 0/5 | 48: 5/5, 80: 2/5, 112: 0/5 | 128: 3/3, 160: 0/3 | 48: 3/3, 80: 1/3, 112: 0/3 |
| ease, peak | 112: 5/5, 144: 4/5, 176: 2/5, 208: 0/5 | 80: 5/5, 112: 1/5, 144: 0/5 | 176: 2/3, 208: 0/3 | 112: 1/3, 144: 0/3 |
| out and back, peak | 144: 5/5, 176: 3/5 | 80: 5/5, 144: 1/5, 176: 2/5 | | |

- Constant pan without blur (both scenes, factory): 112 3/3, 128 0/3.
- Radius 120 (0x165a9) alone changes nothing with blur (constant 80..160 still fails). With 0x53b9 raised too, plain scene: constant 160 3/3,
  200 2/3; ease 208 3/3, 260 2/3. Hard scene: no gain.
- Raising 0x53b9 costs accuracy and safety: in the hard scene the follower drifts onto the background already at a constant 64 px, and after the
  subject left the frame it took background instead of reporting lost. So it is not a fix on its own.

## 3D scene (ultratrack/scene/recompose.py, ultratrack/sim/scene3d.py)
A virtual camera in Blender 5.3 (Cycles, CPU) turns to put a subject off-centre; the frames go into the original follower (kind 2, factory bytes).
**The images are rendered, not camera images.** `work/venv/bin/python -I ultratrack/scene/fetch_scene.py` once, then
`work/venv/bin/python -I ultratrack/sim/scene3d.py [--scenes classroom,plain] [--focal 35] [--fps 30] [--shutter 1/150] [--speeds ...] [--set ID=BYTE]`
(`--verify` checks the truth). `--set` takes one byte per id; `--set` runs stock and changed firmware on the same cached frames.

Scenes: `classroom` = Blender's "Classroom" demo file by Christophe Seux (CC0, https://download.blender.org/demo/test/classroom.zip), its own lights,
camera replaced; `plain` = one soft wall. In both the subject is a 0.2 m head (Suzanne) with a procedural skin texture, floating 2 m ahead at 35 mm.

Assumptions: 23.6 mm sensor width = 640 px, square pixels; distance grows with focal length (2 m at 35 mm, 1.03 at 18, 3.1 at 55, 11.4 at 200), so the
subject is 95 px wide at every focal length; f/2.8, focus fixed on the subject's start distance; yaw only and yaw+pitch moves that end 220-240 px
off-centre, eased (the speed given is the peak), 2 cm hand translation; blur from the real exposure; global shutter; noise sigma 2 added afterwards;
the follower gets every frame at 30 or 60 fps (the real rate is unknown); box-filtered pyramid as in the simulator. No occlusion, wind or moving subject.

Truth check (mask renders without blur): a marker at the subject's centre is within 0.10 px (mean 0.05); the head's silhouette bounding box centre is
within 0.96 px of the truth (mean 0.1-0.7).

### Results (6 runs per cell: yaw and yaw+pitch, 3 noise seeds; "kept" = never more than half the subject's width off)
| scene, lens, fps, shutter | kept 6/6 up to (deg/s) | 0/6 at (deg/s) | how it fails |
|---|---|---|---|
| classroom 35 mm, 30, 1/150 | 120 | 240, 360, 600 | drifts off, silently |
| classroom 35 mm, 30, 1/500 | 120 | 240, 360, 600 | drifts off, silently |
| classroom 35 mm, 60, 1/150 | 360 | 600 | drifts off, silently |
| classroom 18 mm, 30, 1/150 | 240 | 480 | drifts off, silently |
| classroom 55 mm, 30, 1/150 | 80 | 160 | drifts off, silently |
| plain 200 mm, 30, 1/150 | 40 (31 px max error) | 80 | reports lost |
| plain 35 mm, 30, 1/150 | 120; also 240 | 180, 360 | reports lost |

- The limit is the movement between two processed frames, not blur. Kept cases have steps up to about 100 px of the 640x480 frame, failing classroom
  cases 118 px and more (search radius 120 px). 1/500 (peak blur 8 px at 240 deg/s) fails the same speeds as 1/150 (27 px), and 60 fps at
  360 deg/s keeps the subject with 40 px peak blur. **This contradicts the synthetic pans**, where 16 px of blur lost the subject (limit 0x53b9).
- Plain 35 mm is not monotonic: lost at 180 deg/s (largest step 100 px), kept at 240 (123 px). The result depends on where the frames fall in the move;
  treat limits as good to a factor of about 1.5, not to a few deg/s.
- In the classroom a failure is never reported as lost: the follower settles on something else. A real scene is worse than the plain one in this way.
- The limit scales with focal length as expected (about the same pixel steps at every lens). 200 mm does not fit in the classroom.
- `--set 0x5310=90` (prediction 40 % -> 90 %, one byte) on the same frames: no cell loses; gains only at classroom 35 mm 30 fps 1/500 240 deg/s
  (0/6 -> 3/6) and 55 mm 160 deg/s (0/6 -> 3/6). No change at 35 mm 1/150, 18 mm, 60 fps or plain 35 mm (30..360 deg/s).
  This is much less than a constant-acceleration pan suggests: a fast recompose is only 2-4 frames long, so the last step predicts the next one poorly.

Not measured here: plain 35 mm at 60 fps and 1/500, plain 18/55 mm, speeds between the last kept and first failed one.

### Outdoors, and turns made from one wide still
**Scene** `outdoor` (ultratrack/scene/outdoor.py): sunny meadow edge built from Poly Haven models and sky (CC0, polyhaven.com; `ultratrack/scene/fetch_outdoor.py`, list with
sha256 in `ultratrack/scene/outdoor_files.json`, 430 MB; Blender needs about 3.5 GB). Real plants from 0.9 m, around the subject at 2 m, and trees from 5 to 60 m; the
sky image is light and backdrop. Nothing moves (wind is a follow-up). Subjects, both 2 m ahead at 35 mm: `flowers` (orange gazanias, 0.25 m, stands out)
and `fern` (0.3 m, among other ferns). Frames are 640x426 with black rows above and below. Also saved: depth per pixel in metres (`load_depth`).

**Turns from a still, now the default** (ultratrack/sim/turn.py): a camera that only rotates sees no parallax, so all frames are cut from one wide still per scene,
subject and lens. `--full` renders every frame, for a final check. Not covered by the default: hand movement (0 instead of 2 cm), rolling shutter,
defocus that turns with the camera. `--phases 0,0.25,...` shifts the frames relative to the movement; outdoors 30 fps is every second frame of 60.
- Time: 0.8 s per sequence plus about 80 s once per still, against about 74 s per sequence fully rendered (loaded host). The follower takes about 1 s per run.
- Truth: marker within 0.06 px; subject outline, also of only the part not hidden by other plants, at 35 mm mean 0.4-0.8 px, max 1.4;
  at 200 mm mean 0.5-0.8, but 2.0-2.1 (max 2.4) for the part of the fern that grass does not hide.
- Against full renders without hand movement (`ultratrack/sim/compare_turn.py --exact`, 2 sequences): subject position differs by 0.02 px on average (max 0.09), brightness by
  4-5 levels (the still has 32 samples, the full render 8 and is a little softer); 18 of 18 runs end the same.
- Against 29 full renders with 2 cm of hand movement (`ultratrack/sim/compare_turn.py`, flowers only): position 0.05-0.13 px on average (max 0.43), brightness 14-16
  levels (parallax and noise). How the runs end is compared below, under Results. No fern sequence with hand movement was rendered.

**Results** (with the strict pass mark of `scene3d.verdict`: kept = never more than 20 px or half the subject off. Before that, slips of
45-58 px onto the grass beside the plant counted as kept.) Factory, 1/500 s, noise sigma 2; runs kept; 4 phases x 3 noise seeds, at 30 fps also both choices
of frames; count phases, not runs. Frames cut from stills, without hand movement. Horizontal / diagonal:

| 35 mm, deg/s | 60 | 120 | 180 | 240 | 300 | 360 | 480 |
|---|---|---|---|---|---|---|---|
| flowers, 60 fps (of 12) | 12 / 12 | 12 / 12 | 12 / 12 | 7 / 12 | 0 / 3 | 3 / 3 | 0 / 0 |
| fern, 60 fps (of 12) | 12 / 12 | 12 / 12 | 12 / 12 | 6 / 12 | 0 / 12 | 0 / 3 | 0 / 0 |
| flowers, 30 fps (of 24) | 24 / 24 | 21 / 24 | 0 / 3 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| fern, 30 fps (of 24) | 24 / 24 | 17 / 24 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| classroom head, 60 fps (of 8, both directions) | 8 | 8 | 8 | 8 | 8 | 5 | 0 |
| classroom head, 30 fps (of 8, both directions) | 8 | 8 | 8 | 1 | 0 | 0 | 0 |

| 200 mm (subject at 11.4 m), deg/s | 20 | 40 | 60 | 80 |
|---|---|---|---|---|
| flowers, 60 fps (of 12) | 12 / 12 | 10 / 12 | 0 / 0 | 0 / 0 |
| fern, 60 fps (of 12) | 12 / 12 | 12 / 12 | 0 / 9 | 0 / 0 |
| flowers, 30 fps (of 24) | 16 / 24 | 0 / 0 | 0 / 0 | 0 / 0 |
| fern, 30 fps (of 24) | 24 / 24 | 0 / 0 | 0 / 0 | 0 / 0 |

- Safe outdoors up to about 50 px per frame at the peak of the move; horizontal turns start to fail at about 65 px, and nearly all are lost from 100 px. The
  classroom holds about 100 px. The subject and picture area differ too, so not all of that is the vegetation.
- **Near the limit, stills are not a stand-in for full renders with hand movement:** with the strict mark 27 of 261 runs end differently (not 9). At 120 deg/s and
  30 fps, horizontal, the follower slips off the flowers in 17 of 18 full-render runs, against 3 of 18 from stills. Use `--full` for a final comparison.
- Every failure is silent drift: the follower always reports a match. In the ten sequences looked at frame by frame it jumps in one or two frames, near the peak speed,
  to other vegetation 67-290 px away and stays there; its match score is then 43000-67000, against 10000-18000 when it kept the subject.
  In six of the eight failures the wrong place was nearer or farther than the subject by 0.4 m or more, in the other two (fern on fern) by 0.2 m.
- The plant that stands out does no better than the one that does not.

### The same outdoor turns, hand-held

Turns with measured hand movement (`ultratrack/scene/hand.py`): tremor, uneven speed, overshoot, correction, roll. Stock follower, 35 mm, 1/500 s,
horizontal and diagonal, 6 hands, one noise seed, cut from stills (no camera translation). Kept of all runs, strict mark, flowers and fern together:

| peak deg/s | 60 | 120 | 180 | 240 | 300 |
|---|---|---|---|---|---|
| 60 fps | 24/24 | 24/24 | 24/24 | 18/24 | 10/24 |
| 30 fps | 47/48 | 39/48 | 9/48 | 0/48 | 0/48 |
| smooth control, horizontal only, 60 fps | 24/24 | 24/24 | 24/24 | 13/24 | 0/24 |
| smooth control, horizontal only, 30 fps | 48/48 | 38/48 | 0/48 | 0/48 | 0/48 |

- The hand's rotation does not make the stock follower fail earlier; the limit is still how far the picture moves between two frames. It does not fail later either,
  as far as this shows: the two controls differ in direction and seeds as well.
- Nearly all failures are silent (drift or slip); none was reported as lost.

Run: `ultratrack/sim/scene3d.py --scenes outdoor --dirs horizontal,diagonal --speeds 60,120,180,240,300 --fps 60,30 --shutter 1/500 --hands 6 --seeds 1`.
