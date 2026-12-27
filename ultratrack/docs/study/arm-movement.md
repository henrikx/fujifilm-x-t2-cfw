# Movement prediction as ARM code (X-T2 4.41)

Each live-view frame: measure how far the whole picture moved, and start the original search where that puts the subject. Same method as `Movement` in `ultratrack/sim/variants.py`.
Source `arm/` (C and two small assembler hooks), built by `arm/build.sh`, applied in memory by `ultratrack/sim/arm_movement.py`. **This is an early version.** The builds of this repository use `ultratrack/follow/` instead ([port.md](../../../docs/port.md), [ultratrack.md](../ultratrack.md)); this one is still used by tests. It never ran on a camera.
Marks: [README.md](README.md).

## Hooks
| address | original | now |
|---|---|---|
| `0x189d91c` in the search `0x189d77c` | `ldrb r8, [r5]` | `b hook_search`: saves r0-r3, ip, lr (the C code keeps r4-r11), writes the start to follower state +0xd0/+0xd4, does the replaced instruction, goes back to `0x189d920` |
| `0x1893c84`, end of the start handler `0x1893670` | `bl 0x1892960` | `bl hook_start`: remembers this picture, goes on to `0x1892960` |

- The flags are dead at `0x189d91c`: the next original instruction pair is a load and a compare. The stack is 8 byte aligned there. All registers and the stack above it are unchanged after the hook [U, test].
- `0x189d77c` has one caller, `0x18945b0`, which only the follower's message table names [R]. So everything runs in task 0x50 (priority 8), one message at a time; interrupts and other tasks never enter the added code.
- Integers only; no float or vector registers are used (compiled with `-mgeneral-regs-only`).
- Only for start kind 2 (Wide/Tracking). For other kinds the original start stays.

## The picture it measures
- The 160x120 level the camera already makes. The start and frame message carries its address (task copy at `0x1c6dc28`) [R]. 4:2:2, Y0 Y1 C0 C1, 320 bytes a row: the original copies it as width x height x 2 when its size step is 2 [R].
- Real addresses: five sets in a ring, first set 320 wide at `0xb256000`, 160 wide at `0xb27c000` [E].
- **Lifetime:** the set is marked in use (flag 4) when the message is sent and released when the follower's result arrives (`0x188430c`) [R]. The hook runs before that result. The set of the frame before is already released, so the sums are kept, not the picture.
- **Cache:** this memory is cacheable (section 0x54c16 in the page table) [E] and the resizer writes it without the processor. No cache call was seen for it. But before every frame's copy of the working image, the DMA driver writes back and empties the whole data cache on both cores
  (`0xc5fae4` -> `0xcf20a4(0,0)`; the switch for that, byte +0xc of the settings of channel 0x19 (`0xc600c8`) at `0xefd12c`, is 1) [R]. Both hooks run after that copy. The original reads its own copied image relying on the same thing.
- The black bands do not count: rows 7-112 in 3:2, 16-104 in 16:9, columns 28-131 in 1:1 (from `0x1c75c0c`).

## Method and cases
Sums of 160 columns and about 100 rows; the shift (up to 60 and 30 pixels, 240 and 120 in the 640 wide image) with the smallest mean difference, brightness taken out, compared as exact fractions.

| case | what happens |
|---|---|
| start, also a second press or a restart after a loss | movement set to zero, this picture remembered |
| frame gap | measured across the gap; more than the limit cannot be found, then any shift within it may come out, as in Python |
| lost | the movement adds up; the first frame after a match starts from zero again. "No match" is read from the score (+0x20 = 10000000) as well as the count: in frame-task modes 7 and 8 the original keeps the count at 0 |
| near the edge | the start stays 2 pixels inside on the left and top; on the right and bottom 20 for a 16 pixel area, as in Python, and 36 for a 32 pixel one |
| **a picture that does not fit the one before** (black frame, flash, exposure step) | **skipped: no guess, the sum is kept**, see below. Python lacks this |
| **plain picture** | **no movement if the two pictures agree within half a brightness level. Python lacks this**: on a plain wall with noise it took a typical shift of 160 and up to 240 pixels. In rendered turns (noise 4) every shift of one pixel or more made at least 1 level |

**When a frame is skipped.** In a direction the pictures do not fit if, at the best shift, the mean difference left is larger than the detail (mean distance from the mean) of either picture. The frame is skipped if both directions do not fit, or one does not and its shift is 4 pixels of 160 or more.
The next frame is then compared with the picture before the odd one. A second misfit in a row becomes the new reference, unless it is empty (under 1 level of detail in both directions). If the follower had a match in the skipped frame, the next one starts from zero.
Good frames of hands 420-421 left at most 0.63 of the detail (99%), black, half black and flash frames 0.55 to 280. So not every odd frame is caught, and a very small one looks like a good one.
**Never used in ordinary pictures:** 0 of 12904 frames in the turns and 0 of 3720 in the full renders below.

**To change in Python later** (`Movement` in `ultratrack/sim/variants.py`, not touched): the plain picture, this skip rule, no guess beyond the limit, "no match" from the score in modes 7 and 8, and the 36 pixel edge.

## Memory
| | place | bytes used / there |
|---|---|---|
| code | `0x13d4100`, rest of the header page of the rec segment | 2676 / 3840 |
| state | `0x1aa9100`, rest of the last page of its initialised data | 1136 / 3840 |

How they are known to be free:
- Zero from `0x13d403c` to the page end `0x13d5000`, and from `0x1aa90c0` to `0x1aaa000`, where the uninitialised data begins [R]. Page filling [I].
- No word in the three large segments, no movw/movt pair and no call from code points into the parts used [R, test]. The few references near them are to `0x13d4000`, `0x13d402c` and `0x13d4030`, the header with its short list of pointers.
- Rights in the page table the running firmware uses: code page readable and executable, not writable; state page writable, not executable [E].
- Filled with a marker instead of zeros before any code of the segment ran, the firmware booted to the same shooting screen and the same MENU screen, and the marker was untouched after 30 s [E]. In Unicorn the original follower and frame task never read or wrote there, through start, loss and restart [U].
- **Watched in the running firmware:** both areas, all reads, writes and fetches by the processor for 100 s from the shooting screen on (half presses, menu, 16:9, playback and back): none by other code, on either image [E]. As a control, the same watch saw a million accesses by the added code in one press.
  Writes by DMA are not seen by it, but at the end the areas were unchanged on the original image, and with the patch the code was unchanged and nothing past the state (`0x1aa9570`) was written.
- **Not shown:** reached through a computed address in a mode not run: taking a picture, playback of real pictures, movie, USB, a card or lens the emulator lacks. The state starts as zero because the image has zeros there.

## Cost
Instructions per live-view frame in Unicorn, `ultratrack/sim/arm_bench.py cost`:

| scene | stock: median, most | with the ARM code: median, most | added code: median, most | stack used, original / added |
|---|---|---|---|---|
| still, detail | 0.93 M, 0.93 M | 1.05 M, 1.06 M | 0.13 M, 0.13 M | 1888 / 928 |
| turn 60 px/s, detail | 1.02 M, 1.40 M | 1.31 M, 1.69 M | 0.29 M, 0.29 M | 1888 / 928 |
| turn 1000 px/s, detail | 1.25 M, 1.52 M | 2.13 M, 2.58 M | 0.35 M, 0.35 M | 1888 / 928 |
| turn 1000 px/s, plain | 1.27 M, 1.44 M | 1.99 M, 2.36 M | 0.29 M, 0.35 M | 1888 / 928 |
| subject gone, detail | 9.30 M, 9.63 M | 9.59 M, 9.98 M | 0.29 M, 0.35 M | 1888 / 928 |

- A still picture is cheap because it agrees with the last one. The budget was 1 M.
- In the fast turns the total grows by more than the added code: the original search itself took longer there. Not looked into.
- Stack: the added code reaches 928 bytes below the task's call, the original 1888, of 6144. So no more stack is needed.
- **Not counted:** waiting for memory. The 38 KB of the image are read right after the cache was emptied.

## Results
**This build** (after four repairs), stock and the build before them on the same frames:

| subject kept | stock | before | now |
|---|---|---|---|
| fresh hands, seeds 520-522, ordinary turns | 177 of 240 | 240 of 240 | 240 of 240 |
| the same with a focus scan | 0 of 30 | 0 of 30 | 0 of 30 |
| full renders, seeds 100-103 | 39 of 96 | 96 of 96 | 96 of 96 |

No turn was kept by stock only. The rest of this section is about the first build.

All [U], 35 mm, 16:9, hand version 2, both versions with the same frames. `variants.Movement` is the Python version with the rows of the picture (16-104).
- **Same estimate and start:** the 48 full renders (16 scenes, both halves at 30 frames/s), one start point each: all 1812 searches start at the same pixel as in Python and all 1860 frames give the same position and score.
  Also equal in the constructed cases of `ultratrack/tests/test_arm_movement.py`: random pictures, beyond the limit, gaps, loss, restart, second press.
- **Against version "movement" in `guard_bench.py`** the first start differs by one working pixel in half of the runs, because `guard.py` counts from the start point and not from the middle of the matched area. The positions then differ by at most 4.5 pixels of 640 and never in the outcome.

| subject kept | stock | Python | ARM |
|---|---|---|---|
| fresh hands, seeds 500-501, ordinary turns, 60-240 deg/s | 116 of 149 | 144 of 149 | 144 of 149 |
| the same with a focus scan at 120 deg/s | 0 of 19 | 0 of 19 | 0 of 19 |
| full renders, seeds 100-103 | 39 of 96 | 96 of 96 | 96 of 96 |

- No run of the 264 ends differently with ARM than with Python. 8 turns were skipped: no focus point on the subject stays in the picture.
- The 5 ordinary turns that both versions lose: 4 at 240 deg/s and 30 frames/s, all with hand 500 (stock loses them too), and **one that stock keeps** (fern, 120 deg/s, 60 frames/s, hand 501, off for 84 ms). Causes not looked into; they belong to the method, not to the ARM code.
  So the 240 of 240 of earlier hands does not hold for these two.
- Only the 35 mm lens and still subjects. The full renders had been seen before; the hands 500-501 had not.

## Full emulator
The whole 4.41 firmware with its own tasks, driven from Python (`emulator/camera.py`, `follow.py`, `endure.py`). All [E]; both images get the same input.
The patch is put into guest memory 300 ms after the start: the firmware loads the segment between 100 and 150 ms and has not used any of it at 300 ms.

**What happens at a half press:** the shutter pin goes low; the firmware's own code sends 0x1655 with the point to the frame task, 5 ms after the AF task took the request, and the follower gets its start and then a picture every 93 ms. On release 0x1656 follows. The AF task keeps asking and storing readings, about every 73 ms.
- **Both hooks run, in task 0x50**, `hook_start` once per press and `hook_search` in every search.
- **Same result as the Unicorn bench:** the recorded messages and levels put through the follower there give the same area, score and lost count in all 18 searches of each run (two scenes, both images; 72 of 72).

**Both images lose the subject as soon as the picture turns** (lost count rises to 15, the area stays at 318):

| scene, turn | subject ends at x | stock, as recorded | ARM, as recorded | stock, even brightness | ARM, even brightness |
|---|---|---|---|---|---|
| fern, 120 deg/s | 67 | 318, lost | 318, lost | 148 | 64 |
| flowers, 240 deg/s | 70 | 318, lost | 318, lost | 318, lost | 68 |

- **Cause: brightness together with movement.** After the half press the emulator's live view brightens by itself, from a mean of 128 to 167 within about 0.6 s, also with a picture that never changes (`emulator/watch.py`). A still subject survives that (lost count 0, two pictures); a turned one is lost at the first turned picture. Brought back to the brightness of the file (`ultratrack/emulator/brightness.py`, in Unicorn, two scenes, one hand), the ARM version follows both. Why the two together fail is not traced yet.
- **On a test camera** the exposure was seen to adapt while half press is held in AF-C tracking, from dark to bright and back. How fast, and whether it also brightens right after the press as here, is not known. The bench keeps the brightness of rendered turns constant, so its results don't cover this.
- **AF mode.** In the runs above Wide/Tracking was only written into memory: the follower ran, but the screen stayed in single point. `emulator/watch.py` chooses it in the camera's own menu. With that, four start moments of the turn (400, 430, 460, 490 ms after the half press), one hand, the same brightening, "kept" = area on the subject at the end:

| scene, turn | stock | ARM |
|---|---|---|
| fern, 120 deg/s | 0 of 4 (2 lost, 2 on another place) | 4 of 4 |
| flowers, 240 deg/s | 0 of 4 (lost) | 1 of 4, 3 lost at the first turned picture |

- The three losses are a jump of about 225 px between two pictures while the picture brightens; the same kind of jump was followed with even brightness (table above). The timing of the pictures differs between the runs, so the effect of the menu alone is not separated.
- The firmware's own tracking boxes are not drawn in Wide/Tracking, because the emulator gives no focus measurement ([stay-on-subject.md](stay-on-subject.md), B).

- **Keeps running:** 3 minutes of one half press with the picture turning there and back (1961 searches), 5 short presses, menu, playback ("NO IMAGE") and back, and a press after each. 16:9 was chosen in the camera's own menu and reached the follower (shape 9). No fault, no error reported by the firmware (so no send failed for a full queue), the same number of searches on both images, and every task that sent messages while waiting before still did after.
- The follower took 11 to 13 ms (median) with the ARM code and 16 to 18 without. That is the emulator's clock, not the camera's.

**Not the camera's own there:**
- Sensor, image processor and lens: the picture is a file put in at the live-view output, 640 wide. The 320, 160 and 80 levels come from our model of the reducer (`emulator/patches/live-view-levels.patch`); its weights 1 2 1 in both directions are assumed. The bands above and below are grey (128), as the firmware fills them.
- AF readings are whatever the emulator's registers give. The AF task accepts them and goes on, but **whether they are valid focus readings was not checked**, and the lens does not focus.
- The AF area mode (Wide/Tracking) and the point are written to the settings in memory. Playback loads the settings again, so they were written again before each press.
- Processor speed, cache and memory timing. A picture every 93 ms is far slower than the camera.

## Risks on a real camera
- Time: the frame task drops a frame that arrives while the follower is busy. If the follower is close to a frame period already, the added time can halve its rate. Neither time has been measured on a camera.
- Cache: rests on reading the driver. Were it wrong, old pixels would give wrong shifts, not a crash.
- The real 160x120 level comes from a hardware resizer, with real noise, blur and exposure steps. The simulated one is a box filter.
- What fills the picture decides: a large moving subject, or something passing close by, is taken for camera movement.
- Two instructions of a running system are replaced. A mistake there stops the camera, not just the focus.
