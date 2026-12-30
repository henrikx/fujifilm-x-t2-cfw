# The warning at start: what is not on auto (X-T2 4.41)

**[R]** read in the code, **[E]** seen in the emulated camera, **[C]** seen on one X-T2. Built in `mods/startwarn/`. **Not in the ordinary build: it has to be named**, together with the stripes and the log.

**State:** the texts appear on **one** X-T2 since 29 December 2026 [C], in a build that showed them for 2 seconds. That they stay for 10 seconds, and that the aperture is red from f/9, ran only in the emulator so far.

## What you see
When the camera is switched on, each setting that is not on auto stands over live view for 10 seconds, with its value, near the dial or switch that changes it. With all on auto nothing comes. The shutter button or AF-ON takes it away at once. It blocks nothing: buttons, focus and photos work as always. It is meant to come after waking from sleep, too; that is only read.

| | yellow | red |
|---|---|---|
| ISO | below 3200 | from 3200 |
| SS, the shutter speed | fast enough | slower than 1/60, or than 1 / the focal length in mm if that is faster; BULB |
| EV | up to 1.3 | from 1.7 |
| F, the aperture | below f/9 | from f/9 |
| DRIVE, WB | all but single, and auto | |
| FOCUS M, OIS OFF | | always |

In film only MOVIE, in white. Not when the camera is switched on for playback. No EV when shutter speed, aperture and ISO are all set by hand, where it does nothing. Off: SET UP, SCREEN SET-UP, DISPLAY CUSTOM SETTING, last row, START WARNING.

The names below are from the firmware's own log texts.

## Where the settings are

| Setting | Where | Values |
|---|---|---|
| eRecordMode | byte `0x119f25c` | 0x21 P, 0x22 S (shutter fixed), 0x23 A (aperture fixed), 0x24 M (both), 0x2c film, 0x1d panorama, 0x1f multiple exposure [E]; 0x20 ADV. [R]: the emulator can't run that position of the dial, with the stock firmware either |
| the same from the dials alone | function `0xc1e6f8`(0) | 0x21 to 0x24, only reads; for panorama, multiple exposure and ADV. |
| eContMode | byte `0x119f260` | 0 single, 1 CL or CH, 4 the BKT position with its kind: 4 AE, 5 film simulation, 6 dynamic range, 8 ISO, 9 WB, 10 focus. 4, 1, 0 [E] |
| eModeRecFps | byte `0x119f774` | index of 3, 4, 5, 6, ..., 8 pictures/s: seen 2 at CL and 5 at CH [E] |
| eFocusMode | byte `0x119f2bc` | 0 is M, 1 to 9 AF-S and AF-C [E] |
| eISO | byte `0x119f2ca` | 0 to 6 AUTO, 7 up: 64, 80, 100, 160, 200, ... 51200, 0x20 is 125. The dial at 400 gives 0xe [E] |
| eExposure | signed byte `0x119f2ce` | thirds of a stop, seen -7, -3, 0, 5 [E] |
| eWhiteBalance | byte `0x119f2b2` | 0 AUTO, 1 fine, 2 shade, 3 to 5 fluorescent 1 to 3, 6 incandescent, 7 underwater, 8 to 10 custom 1 to 3, 0xb colour temperature |
| eModeColorTemperature | byte `0x119f2b3` | index of the 31 temperatures 2500 to 10000 K (`0xb59654` turns it into K) |
| eLensOisMode | byte `0x119f7c4` | 0 OFF, 1 ON, 2 none [R]; byte `0x1218e1f` is 1 if the lens has it. A lens without a switch always gives ON |
| the lens is there and works | byte `0x1218e0f`, byte `0x122eaf7` | 1. Without it the firmware says that the aperture is not on auto, so that is left out |
| shutter time as shown | int at `*(0x10c62b4)` + 0x300 | above 0: 1/x in 1/100; below: seconds in 1/100. Seen for 1/250, 1/100, 1/30, 1/4 and 1 s [E] |
| bulb | int at `*(0x119162c)` + 0x78 | -1 [R] |
| aperture as shown | u16 at `*(0x10c62b4)` + 0x316 | in 1/100 |
| the firmware shows dashes for them | bytes `0x226eae0`, `0x226eae1` | 1 |
| focal length now | function `0xd1d7c4`(u16 `0x1183008`) | 1/100 mm, 0 if not known; steps of the zoom: `0xd1d660`() |

## What happens to the camera

- `0x1218a70`: four bytes: the state now, before, before that, next. 1 and 2 power-on, 3 taking pictures, 4 playback, 5, 6 setup, 7 wireless, 0xd asleep, 0xe power-off. Only `0xc10f30` changes them, with the next one set when it is
  called. At power-on it comes from 1 to 3; playback 3 to 4 and back; opening the menu changes nothing [E].
- `0x1193f76` is 1 while the shutter button is half pressed, `0x121ac55` is 2 while AF-ON is held.

## How to draw

- `0x24c0040`(number) of the ui draws the whole screen anew each time, about twice a second at rest and at once at a press, also AF-ON [E]. At its end it calls `0x24c66b4`, whose first two words can be moved: what is drawn
  there lies on top, and the next drawing without it leaves nothing. What is drawn after `0x24c66b4` (at `0x24c64f0`) is never seen [E]. The number is in the u16 `0x22e75ec`; live view has 1 to 0x42, 0x47 to 0x66 and 0x79 to 0x8f.
- `0x24b9ffc` draws one element: 84 bytes (`struct element` in `ours.c`), kind 0xd is a text of one byte a letter at +8. Colour at +0x3c (strength in %, B, G, R), the edge at +0x44 the same way. Without a box width (+0x1c) nothing is seen.
- `0x24bbf4c`(0x8033, 0) asks the ui for a new drawing. It doesn't wait, and one that is still to be done counts for all (`0xcf8a18`). `0x1638a38` stops the camera for good if the queue is full, so it isn't used here.
- `0x119e445`: 0 the screen (720x480), 1 and 2 the viewfinder (1024x768, but drawn in 640x480), 4 HDMI, where we draw nothing.
- **Upright** (AUTOROTATE DISPLAYS): each live screen has a twin that is turned, 0x27 for 0x26 and so on. `0x24bae18`(0x5a) turns what is drawn from then on; x and y are then those of a screen 480 wide, and x is where the text ends [E].
  Fuji draws both upright ways the same, and lets **the hardware turn the whole layer by 180 degrees** for one of them, right side up (`0x119e453` is 1, `0xcce6a4`) [R]. The emulator doesn't turn it. We have places for both.
- The firmware's own things at the edges (screen): the bar on top to y 43, date and time at start x 360-612, y 52-80, the hand of the OIS x 4-36, y 40-75, the scale of the exposure compensation x 4-38, y 150-310, the drive mode x 4-36,
  y 316-346, AF-C x 82, y 397-432, the bar at the bottom from y 436, dynamic range x 684-716, y 205-240, in film the sound level x 60-95, y 260-390, in panorama the sweep x 90-180, y 100-116.

## The mod
- `startwarn.c`: the lines with their colours, and when they are shown. No camera in it; `test.c` was written first.
- `ours.c`, all on core 0. One writer for each state:

| Hook | Task | Does |
|---|---|---|
| `0xc10f30` entry, `on_mode` | the first task at power-on, then the menus' | a number that is odd after a start (1, 2, 0xd or 0xe to 3), even after any other change |
| `0x24c66b4` entry, `on_drawn` | the ui's | shows it for 10 s from the first drawing of live view; 10 s after the start at the latest. Reads the settings anew each time |
| `0x1650710` call, `on_tick` | 3, 14 times a second | a clock: asks for a drawing at the end, at a press and each 250 ms between. Nothing when no warning is shown |
| `0x1541910` call, `on_ticked` | the menus' | our row; calls the log's function first |

- A button that was pressed before the warning is seen (to wake the camera) ends it only when it is let go and pressed again. When the firmware tells of such a press on a real wake-up is not known; tried with the logic, and in the emulator with live view already there.
- A setting that is not certain is left out: pointers outside of memory, numbers we don't know, dashes in the firmware's own display, no working lens. A focal length that is not known, or a zoom step that the lens doesn't have: only the 1/60 rule.
- **Menu:** START WARNING, the last row of SCREEN SETTING, DISP. CUSTOM SETTING, behind the log's; ticked from the start. It is the firmware's setting 0x2fb (OVF_CUSTOM_FOCUS), which no menu of the X-T2 has, kept by the firmware as the log's. That it is kept over power-off is concluded from the log's choice, not tried. If the byte in your camera is not 0 already, the row is unticked and no warning comes until it is ticked.
  Our list has a place of its own, as the table of changes has no room for a second row; the log's changes there are left out then (`"instead"` in the facts).
- **Building:** `LONG_FILE=1 MODS="iso highlight zebra log startwarn" all/build.sh`. Without `startwarn` every file is the same byte for byte as without the mod.
- **Tests:** `mods/startwarn/test.c`, `tests/test_startwarn.py`; `emulator/startwarn.py` with its cases.

## Not known
- [R] only: waking from sleep. The emulator switches off after two minutes (0xe) and never wakes; the changes of state are tested by themselves.
- [R] only: a real lens's ring, OIS switch and focal length were not looked at one by one on the camera; the emulator's lens has none, so its data was written into memory. ADV. on the drive dial stops the emulator, also with the stock firmware. The camera held upright.
- LARGE INDICATORS MODE makes the firmware's own numbers bigger; what lies where then was not looked at.
- Zebra stripes with the right side up: the layer is turned there too, and `mods/zebra/` doesn't know `0x119e453`. To be looked at in that mod.
