# How often the follower gets an image (X-T2 4.41)

Marks: [README.md](README.md). Read only: nothing here was observed running.

## Answer
- **The follower is offered every live-view frame in stills mode, not every Nth.** [R] It handles one at a time; a frame that arrives while it is busy is dropped, not queued. [R]
- **Live view runs at about 60 frames/s in good light, or 97 on the viewfinder in the faster performance modes.** In low light it steps down to 30, 20 and 10 (or 48, 32, 19 and 7.5). [R: tables; I: what selects them]
- **In a burst there is a gap at every shot** (no live view, so no follower frames). The follower keeps its state and carries on afterwards. [I] The length is not in the code read.
- **Wide/Tracking uses start kind 2**, if area mode 5 is Wide/Tracking ([half-press.md](half-press.md) confirms it). [R: 5 -> 2]
- Unknown: the follower's processing time per frame. If it exceeds a frame period the real rate halves.

The stock limit of 120 px per processed frame, at 35 mm (17 px per degree, so 7.1 degrees per frame):

| frames/s reaching the follower | 97 | 60 | 48 | 30 | 20 | 10 |
|---|---|---|---|---|---|---|
| limit, degrees/s | 685 | 420 | 340 | 210 | 140 | 70 |

Across a gap the limit is 7.1 degrees / gap: 50 ms 140 deg/s, 100 ms 71 deg/s, 125 ms 56 deg/s. These gap lengths are examples, not measurements.
So search range is not a likely cause of loss in steady live view in good light; burst gaps and low light are the cases where it can be.

## 1. What triggers a frame
1. Live-view start registers sensor-timing callbacks (`0xd16d70` in `0x187f410`, `0x1881500`). Each finished frame sends a message to task 0x3e:
   0x1604 (normal live view, `0x187f7d8`), 0x1607 (`0x1880524`) or 0x160b (between shots, `0x18817d4`). [R; "between shots" I]
2. The handler (`0x187fa1c`, `0x1880b78`, `0x1881a2c`) calls `0x187d5b8`, which starts building the pyramid. It returns without doing so if the
   previous one is unfinished (`0x1cfb195`) or live view is stopping (`0x1cfb16c`, `0x1cfb1b8`). [R]
3. Pyramid done: `0x1879728` -> message 0x163e -> `0x187e780`, which clears the busy flag, calls `0x18853fc` (start, only when idle) and raises event 1. [R]
4. Event 1 goes through a state table (`0x1aa7684`, state `0x1cfb321`): state 3 (tracking, ready) -> `0x18844dc` -> `0x1883a08` -> message 0x174a,
   then state 4. In state 4 (busy) event 1 has the common "not used" handler `0x1875c5c`. The result (message 0x161a) returns it to state 3. [R]

- **Divider:** `0x187d5b8` skips frames only if `0x1cfb269` == 1: every 2nd, or every 4th for sensor rate codes 11 and up (`0x187b1f0`). That flag is movie mode. [R; "movie" I]
- `0x1885258` (0x1655) only enables the follower. `0x1885374` (0x1657) stores the latest AF point and its time; `0x18853b4` (0x1658) asks for a new start. [R]
- **It restarts itself after a loss.** Result 6 (`0x1884ab8`) stops the follow and passes through state 7 to idle, and the next frame starts a new one. [R; "lost" I]
  Start position (`0x18853fc`): the last AF point sent by the AF task if at most 1000 old (id 0x16504, ms [A]), else the follower's own last position. [R]
  Start kind 3 (area mode 7) never restarts. [R] The AF task sends that point from its per-frame fill functions through `0x17b0734`. [R]

## 2. Live-view rate
- `0x1871cbc` computes frames/s x 100 from table `0x19e820c` [rate table][step] of tuning ids. [R] It is the rate used for live-view sensor modes in the debug text (`0x1725324`). [R]
- Factory values [R]:

| rate table | step 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| 2 | 59.75 | 29.88 | 19.92 | 9.96 | - |
| 3 | 59.75 | 59.75 | 29.88 | 19.92 | 9.96 |
| 4, 5 | 96.94 | 48.47 | 32.31 | 19.39 | 7.46 |

- **Light:** `0x17e0480` compares a brightness value (`0xd2f2d4`) with a threshold per step and takes a slower step when it is darker. [R; "brightness" I]
- **Display and performance mode:** the group (`0x18185f0`, table `0x19c0ac8`) combines display `0xd2c040` (2 and 4 viewfinder, 1 rear screen [I]) with a three-way
  setting (`0xd31da8` through `0x19c0ff0`). Only viewfinder plus setting 1 or 2 leads to tables 4/5; the others give 2/3. [R]
  That the setting is the performance/boost mode is [I]; which menu entry gives which value was not traced.
- **AF-C:** no dependence on it was found in the parts read; not proven absent. Tables 2/3 (and 4/5) are probably 50/60 Hz flicker variants. [I]
- Shutter speed: see 4. That the callbacks in 1 run at the sensor rate is [I].

## 3. During a burst
- Live view between shots is a separate start (message 0x15ee, `0x1774304`, called from the capture sequence `0x1749c34`, `0x174a1b4`) and stop
  (0x15f1, `0x17744b4`). [R; that this is the AF-C burst I] Its frames take the same path to the follower. [R]
- Between stop and next start no frame message is sent, so the follower gets nothing. After a start, the frame-done handler for normal live view skips images until the
  second sync (`0x1cfb154` < 2 in `0x187f7d8`) [R], so expect the exposure and readout plus about two frame periods (33 ms at 60). [I]
- It continues, not restarts: with the follower enabled (`0x1cfb398` == 1) the stop routine `0x1874bec` waits for the frame in progress and does not
  send the cancel event `0x18842c4`; the start `0x1881500` does not touch the follower's state. [R] So the first frame after the gap is searched with the old template. [I]
- **Gap length: not determinable from the code read**, because it depends on exposure, readout and hardware timing.

## 4. Exposure of live view
- It has its own exposure program: program number and step are set by the live-view exposure code (`0x18428c0`, `0x18538c8`). [R; "exposure" I]
- Table `0x19adadc` gives a value per step that fits the longest exposure (APEX x 100): 1/120 and 1/60 s at 60 frames/s, 1/30 at 30, 1/20 at 20, 1/10 at 10
  (table 3); 1/100 at 60 and 1/33 at 30 (table 2); 1/100 or 1/120 at 97 (tables 4, 5). [R: numbers; I: meaning]
- The photo's shutter speed was not seen as an input, but the exposure calculation was not read to the end. **Own exposure is likely, not proven.** [I]
  If so, blur at a 1/150 s photo setting can be larger in the follower's image than in the photo.

## 5. Start kind
- `0x1cfb272` is byte 10 of the live-view settings, from `0xd25f1c`, the same area-mode getter that `0x17aed68` uses for the 5x5 window (`0x179e8dc`, `0x1773ac0`). [R]
- `0x1883a08`: 5 -> kind 2, 7 -> kind 3, other -> 0, and only while the follower is enabled. [R] That Wide/Tracking = 5 is confirmed in [half-press.md](half-press.md); it is also supported by
  mode 7 taking its start point from elsewhere (`0xd287bc` in `0x17b04cc`) and never restarting.

## 6. Input images
- `0x187d5b8` shrinks the 640-wide live image to 320, 160, 80 and 40 wide in one hardware job (`0x18bd370`). [R] `0x1883a08` passes these plus the 640x480 original. [R]
- **The whole frame, not a crop** [I]: `0x18853fc` maps the AF point onto 6400x4260, centred in 6400x4800, then divides by 10. [R]
  So the 3:2 picture is 640x426 in the 640x480 image, with 27 rows above and below. What those rows contain is not known.
  640 px across the full width also agrees with 17 px per degree at 35 mm.
