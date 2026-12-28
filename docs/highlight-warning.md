# What will be full in the raw file, from the sensor's own counts (X-T2 4.41)

**[R]** read in the code, **[E]** seen in the emulated camera, **[U]** run in Unicorn, **[C]** measured on one X-T2, **[I]** inferred. Built in `mods/highlight/`. **It draws nothing itself:** the zebra stripes ([zebra.md](zebra.md)) and the log ([card-log.md](card-log.md)) use what it finds. Not in the ordinary build, it has to be named.

**State:** tried on **one** X-T2 on 28 December 2026: the counts are what the code says, and the shares fit the raw file for the colour that is full first. **Known fault:** the lens's aperture table (`0x1b2400`) is in 1/1000 stop, and this code takes it for 1/100 [R]. So whenever live view has another aperture than the photo will have, as in bright light, the limit is wrong. Live view two or more places of the lens's list more closed: usually nothing is said (numbers 6 and 4 below), and Fujifilm's blinking comes in place of the stripes [C]. One place more closed: the limit is about 3 stops too low, and too much is told as full, with strong stripes. Live view more open: it counts as the brighter one (number 1), with faint stripes, or as not known when many places apart. All but the blinking is reckoned from the code [I]. A correction is being made.

## Why
LIVE VIEW HIGHLIGHT ALERT goes by the brightness of the finished picture, 253 of 255 and up (the limit is factory adjustment `0x259`, read in `0x156f310` [R]). That is after white balance, film simulation and tone curve, not what the raw file can hold.

## What it gives
Only while LIVE VIEW HIGHLIGHT ALERT is ON: for each colour and each of 8 x 8 zones the share of points that will be full, 1/65535 of the zone's points, marked zones only and never below 0.1 %, and when it was counted (`struct FM_Highlight_Given`, the beginning of its memory).

| number, `why` | nothing can be said, because | the reader is told |
|---|---|---|
| 1 | live view is brighter than the photo will be, and something is full in it; often right at DR200 and DR400, whose raw files are 1 and 2 stops darker | when that was (`brighter`), and the last count grows old |
| 2 | our limit has no effect, or only after more than 6 results | at once |
| 3 | DYNAMIC RANGE AUTO | at once |
| 4 | the aperture of the photo or of live view isn't known, or they don't fit | grows old |
| 5 | something was not as it has to be: off until the camera is started anew | at once |
| 6 | live view is more than 5 stops darker than the photo: the limit would lie in the noise | grows old |
| 7 | the ISO is below 200 or above 12800: how those raw files are exposed is not known | at once |
| 8 | no count for 2 s: no exposure for the photo yet, light or camera that moves all the time, or zones of a size we don't know | is old |
| 9 | too dark to try the limit, once after each start and mode | grows old |

No count either in a menu, playback, half press, burst or film: the last one grows old. `RAW ?n` in the tests is this number.

## How it works
The statistics unit (`0xfff54000`) gives, for 8 x 8 zones and each colour, the sum of the points not above a limit, `0xfff54190`, **and how many they were**: white balance divides one by the other (`0x183090c`) [R], and on the camera they are counts [C]. The camera's own limit goes by DYNAMIC RANGE (`0x172bec8`): 4095, 2175, 1215 [U]. Three times a second the limit is ours for one result: 4095 / 2^(stops the raw file is brighter than live view), 0.05 stop lower. What is missing from the count is what will be full.

1. **Which limit.** The exposure of live view is at `0x1d6fa6e`, `0x1d6fa70`, `0x1d6fa72`, that of the photo in the reading of the automatic exposure (`0x1c21ac4`; [iso-in-use.md](iso-in-use.md)); its sensitivity is the sum of the four parts at +0xc, also with AUTO ISO. Live view's fits the counts at every DR: from DR100 to DR400, same scene, it fell 1.00 stop and the means 1.01 [C]. The raw file of DR200 and DR400 is exposed 1 and 2 stops below what the ISO says, which goes into the limit. The aperture of live view and photo is compared through the lens's own table [R], **in the wrong unit: the known fault at the top.** **The emulated lens has no such table, so no test in the emulator could show it.** DYNAMIC RANGE as chosen: `0x10cd5e0` + 0x98 of the copy that counts, 0 AUTO, 1 to 3 DR100 to DR400 [E].
2. **Who else reads this.** The white balance (`0x184d094`, to `0x1833f78`) and the photo's own exposure and white balance (`0x18567f8`, from a copy of the whole result by `0x1856c98`) [R, E]. Both get their numbers after our hook at `0x1836ee0`, which runs in the interrupt before anyone is told of the result, so both see what we hand on.
   - Our limit is set at the first of two results that nobody asks for (live view reads two of four [E]), and taken back at the next.
   - Every result of a turn, and one more, gets the last numbers made with the camera's own limit put back before anyone sees it.
   - At DR100 the white balance got every number exactly as without us. At DR200 and DR400 about one of nine that it reads is up to two frames old (0.04 s), but made with its own limit [E].
   - Another mode while a result of ours is under way: the kept numbers are scaled to the new zones and handed on until ours can no longer come.
   - The sums for exposure and focus are not limited [C for the 16 x 16 means]. The rest is not measured on a camera, so the first test compares them; if they drop, the old ones are put back in that same result, `?5`, and never again.
3. **When a limit is in force.** The test: limit 0 for one result, after which every lit point has to be missing in one of the next six. That number of results is the delay for this mode. Only a result of exactly that age counts, if the register stood untouched and live view's exposure was the same within one step (0.14 stop). Three tests without effect, 32 results apart: `?2`. In too little light nothing is tried at all.
4. **Modes.** Only `0x23`-`0x27`, idle live view (`0x24` [C], `0x24` and `0x26` [E]), and zones of a size for which the number of points is known: half pressed they are a dummy of 8 x 8 points.

**Writes:** the one register, in one function (`set_limit()`), only the camera's own value or one up to 4032, and 0 in the test. No calibration data, no flash. The unit writes its own limit at every start (`0x17173b4`), so another mode never begins with ours [R, E].

**Steady:** a zone is marked from 0.1 % (at least 10 points) and unmarked after two results in a row below 0.05 %.

**The scale begins at 0**, so 4095/2^n is right, though 4095, 2175 and 1215 look like a black level of 255: under a lens cap the zones are at 1 to 3, and at half the exposure the means are half of what they were from 5 up to 3300 [C].

## Against the raw file [C]
A few photos of one room with a bright window and a red lamp, 35 mm f/2 lens at f/2, ISO 800, DR100, on one X-T2:
- **Right for the colour that is full first**, mostly green: 5 % told, 2.9 % in the raw file, 4.8 % from a third of a stop below full; none told where there was none. With exposure compensation as without.
- **Red is told too high beside burnt-out green**, 5 % for 0.3 %, and blue at about half of green, in lamps too. Not corrected here; the stripes only take what red and blue have more than green.
- One reading said 14 % for all colours where the raw file had 3 %. Not explained and not seen again.

## Keep PREVIEW PIC. EFFECT ON
OFF was not tried, in the emulator or on a camera. Live view may take the rule of DR400 then; for a photo at DR100 too little would be shown, by up to 2 stops [I].

## Not known, and not corrected
- The known fault at the top.
- `?5` may be false: if the scene gets darker by two stops or more in the few results of the one test after the start, that is taken for a limit that reaches the exposure sums [R]. Off until the next start, nothing else.
- PREVIEW EXP./WB IN MANUAL MODE off: live view may be brighter than the photo, then `?1`. Flash is not known to us at all: its light is not in the count.
- ISO 100-160 and above 12800.
- The zones cover 5952 x 3840 points; some 80 rows at the top and bottom don't count.
- What the zones cover in the magnified view. After how many results the real unit takes the limit: the test finds it, the number was not read out.

## Cost
Instructions [U]: a result 5,513 at most (three times a second, less for the others), the test 23,710 (once per mode), a reading of the exposure 11,900 when there is a new count. Alert off: 82 and 72.

## Build and tests
As in [zebra.md](zebra.md). `MODS="iso highlight"` counts and nobody sees it. `mods/highlight/test.c`, `tests/test_highlight.py` (a made-up unit, 1 to 3 results late, with everything the camera does in between), `emulator/highlight.py S|C|MOVIE|MENU [delay]`: the emulated unit doesn't count, so its numbers are made up by the test.
