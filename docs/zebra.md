# Zebra stripes on what will be blown (X-T2 4.41)

**[R]** read in the code, **[E]** seen in the emulated camera, **[U]** run in Unicorn, **[C]** seen or measured on one X-T2, **[I]** inferred. Built in `mods/zebra/`, together with `mods/highlight/` ([highlight-warning.md](highlight-warning.md)), which counts for it. **Not in the ordinary build: it has to be named**, see "Build".

**State:** tried on **one** X-T2 on 28 December 2026. Strong and faint stripes appeared there, on the screen and in the viewfinder. What follows says what was only seen in the emulator. **In bright light**, where live view stops the lens down, Fujifilm's blinking came in place of the stripes until 29 December 2026. That was a fault of ours, and it is corrected: the stripes come there on the camera, too [C] ([highlight-warning.md](highlight-warning.md), "Live view stopped down").

**Thanks to [FujiMod](https://fujimod.com):** their work first pointed us to the place where the stripes are drawn. The code is our own.

## What you see
LIVE VIEW HIGHLIGHT ALERT has to be ON (SET UP, SCREEN SET-UP, DISPLAY CUSTOM SETTING). In place of its blinking there are dark, see-through stripes at 45 degrees that stand still.

| what is recorded | stripes mean |
|---|---|
| JPEG only | **strong:** this is white in the JPEG |
| RAW, or RAW + JPEG | **strong:** this will be full in the raw file, by the sensor's own counts |
| RAW, or RAW + JPEG, while a half press or AF-ON is held, and where live view is brighter than the raw file will be (often at DR200 and DR400) or its aperture can't be compared with the photo's, or our counting has failed and is tried again soon | **faint:** nobody can say what will be full in the raw file just now; this is white in the JPEG |
| RAW, or RAW + JPEG, and nothing can be said for another reason | no stripes, and **Fujifilm's own blinking**, so that silence is not taken for "safe" |

- With the setting OFF there is neither, as always. If our part stays away for half a second, Fujifilm's blinking is back in full.
- **Only an aid.** The stripes trail the picture by about 0.1 s, up to 0.3 s when nearly every part has something full. Which points inside a part of the picture get the stripes is judged by brightness, see below. Bracket when it matters.
- **Where there are none:** film, playback, menus, the Q menu, the magnified view, with only information or two pictures on the screen, and over HDMI. Where live view goes on there, Fujifilm's blinking is as ever.
- They don't get into photos, films, the histogram, the tracking or the face detection: they are not painted into the picture. The buffers that these read were compared in the emulator after hundreds of looks [E].

**Not tried on a camera:** bursts and film with stripes (emulator only; in one short film on the camera there were none, as meant), the large RGB histogram, HDMI, two cards as RAW / JPEG, the ISO below 200 and above 12800 (no answer there, so it blinks).

## Where the stripes are drawn
**On the layer of texts and icons**, which the display mixes over the picture by itself. Our reason: without a new picture live view shows the same buffer once more, not filled anew [R]. Stripes mixed into the picture would then be mixed twice. Some views and tools also read those same buffers. On the layer both questions fall away.

| buffers of live view | for the display | for reading |
|---|---|---|
| records, 0x1c bytes each: address, state, pitch, width, height | `0x1cfbd80` | `0x1cfbe60` |
| buffers | from `0xa7d6000`, 0x180000 each, 7 in a row and one at `0x3d9ce000`; 4 in turn | from `0xa3bc000`, 0x96000 each; 3 in turn |
| size | 720 x 480 on the screen, 1024 x 682 in the viewfinder | 640 x 480 |
| points | `Y Y Cb Cr` for two, 8 bits each | the same |

- The picture unit fills both for each frame, set up at `0x187ec38`. States: 1, 2 being filled, 3 newest, 5 shown, 6 shown before, 0 free [R, E].
- Handed over 60 times a second on the screen: `0x187e338`, `0x187e1e0`, `0x1877f84`, core 0. What was handed over last stands at `0x1de8668`: +0x14 left, top, width, height; +0x1c where the buffer's first point is; +0x20 pitch; +0x2c the address [E]. In 16:9 the buffer is still 720 x 480, of which 405 rows are shown.
- Who reads which: histogram `0x18be92c`, the tracking `0x187d5b8` and the face detection `0x187ce90` read the ones for reading; some views (`0x1889b14`, `0x1889ef8`, `0x18882e8`, `0x188b21c`) those for the display; film has its own, from `0xcf1a000`; HDMI has a layer of its own [R].

**The layer:** two buffers, `0x354d000` and `0x384d000`; 720 x 480 on the screen, 1024 x 768 in the viewfinder; 4 bytes a point: cover, blue, green, red. Memory without a cache. These two addresses, and the buffers from `0xa7d6000`, also stand in the display code of [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools) (`crates/emulator-xpp/src/display.rs` and `blocks.rs`); here they were seen in the emulated X-T2 [E].
- Half see-through is normal use of it: the dark bars at the edges are Fujifilm's own, `0x00000056`, black that covers 86 of 255 [E].
- It is always drawn anew into the other, emptied buffer, 2 to 17 times a second, then shown through `0xcce634` (task `0x58`, vglib, core 0) [R, E]. We lay the known stripes there before it is shown, so they don't go out when a number changes.
- **No register is written.** Only empty points of the layer get a stripe, only points with exactly one of our two inks are emptied or changed.

## What decides where the stripes go
`rule()` in `ours.c` decides at each slice of a look, each drawing of the layer and each question whether to blink:

| recorded | counts of `mods/highlight/` | stripes | Fujifilm's blinking |
|---|---|---|---|
| JPEG only, held or not | not asked | strong, by brightness: the shown picture from 253 of 255 on, not any more below 250 | off |
| RAW, RAW + JPEG | at most 2 s old, and from after the last press | strong, in each of 8 x 8 zones as many blocks as were counted and a tenth more, the brightest first (`FM_Zebra_full`) | off |
| RAW, RAW + JPEG, while a press is held, and after it until there is a count, at most 2 s | not asked | faint, by brightness | off |
| RAW, RAW + JPEG | older; in the last 2 s live view was the brighter one, its aperture could not be compared with the photo's, or our limit failed (`brighter`) | faint, by brightness | off |
| RAW, RAW + JPEG | older, or nothing can be said | none | on |

- **When nothing can be said:** DR AUTO, ISO outside 200-12800: at once. A fault or a limit without effect passes ([highlight-warning.md](highlight-warning.md), "When it fails"), so it is faint stripes until then. No count (too dark, live view more than 5 stops darker, light or exposure that keeps moving): when the last count is 2 s old. So a turn of a dial changes nothing.
- **A press is held:** `0x1cfb164` is 5 or 6 in AF-C, 7 or 8 in AF-S, 15 to 105 ms after the press. The same for half press, AF-ON and both, screen and viewfinder, with SHUTTER AF off for AF-C and with UltraTrack [E]; only read. The zones of the statistics are 8 x 8 points then and nothing can be counted.
- **A photo or a series:** no stripes while live view is away, then the JPEG's, faint, until there is a count [U]. After a menu or playback the alert blinks until there is a count.
- **While live view changes** Fujifilm's paint flashed at each press [C]: it was let through for the 80 to 100 ms of the change, and until the next look came. **Now it stays off for at most 0.5 s after the last look at a picture**; the longest change that was measured, at a photo, is 280 ms. After that it is as without us. Only if there were stripes, or it was known that none are needed, before it: with DR AUTO it goes on blinking. At a press our stripes stay where they are, for a photo they go. After a photo or a series, however long, the 0.5 s begin when live view is back. Shown in the emulator (`emulator/zebra.py HELDFLASH`: before, the paint was in 38 to 97 of some 420 pictures, now in none) and by the tests; **not reported back from a camera yet.**
- **At the limit where live view becomes the brighter one** a count is kept for its 2 s, and a new count is taken at once, so strong stripes stay for at least 2 s. If the exposure jumps by more than one step (0.14 stop) from each few results to the next, nothing is counted: it blinks after 2 s.
- **Two cases with neither stripe nor blinking.** From dark to bright at DR200 or DR400, if the last count said "nothing full": up to 2 s. And one colour full alone (a red lamp at DR400, or while a press is held): the faint stripes only look at the brightness, and red alone never comes to 253.
- From one strength or rule to the other the new stripes take the place of the old, so there always are some. To another size or shape, or to none, all are taken away first.
- In a zone where all is white, those blocks in the brighter surroundings are taken; none that is much darker than the zone's brightest. Red and blue only count for what they have more than green, for they are counted too high beside full green ([highlight-warning.md](highlight-warning.md)).
- The counts are read with a number before and after, odd while the other core writes; a mix is thrown away and read again 10 ms later.
- Tried on a PC with photographs of one bright room, the raw file's own counts in place of the camera's: compared with stripes by brightness alone more of what is striped is really full, and a few more full points are missed. In white areas the brightness doesn't tell which ones are full. No larger full area was without a stripe.

**Does the camera record a RAW file?** Byte +0xb2 of the settings at `0x10cd5e0` (two copies, 0x1fa0 apart, `0x10c2fe0` says which counts), read in `rule()` only: 1 with FINE+RAW, NORMAL+RAW and RAW, 0 with FINE and NORMAL. The RAW function of a button makes it 1 as soon as it is pressed, and it is 0 again after one photo [E]. **It is a sign, not what the recorder obeys.** Never write to it.

## Time
**Reckoned, not measured on the camera.** Instructions are counted in Unicorn. Two figures come from [our measuring build](../measure/README.md) on one X-T2: a million instructions of our tracking took 3 to 5 ms on the clock, and memory outside the cache took 0.46 us for a read in a jumping order, 0.07 us for a write and 0.09 us for each 64 bytes of the picture [C]. That a point of the uncached layer costs as much as such a read is taken for granted [I]. The table adds the memory to the instructions; the 3 to 5 ms have waiting for memory and other tasks in them already, so that part is counted twice and **the numbers are on the high side**.

| | instructions | ms |
|---|---|---|
| on the path of the picture | a few reads for the blinking | about 0 |
| **the layer drawn anew**, 1,100 stripes, the usual most | 0.22 M | **1.8 to 2.2** |
| the same, a viewfinder that is all white; in the faint ink | 0.30 M; 0.33 M | 2.3 to 2.9 |
| the same, nothing bright; alert OFF | 0.02 M; 0.01 M | about 0.1 |
| **a slice of a look** (128 pairs of rows), screen; viewfinder | 0.29-0.39 M; 0.30-0.42 M | 1.3 to 2.5 |
| the dearest slice, with 400 stripes laid | 0.44 M | **2.1 to 3.0** |
| by the counts: the dearest slice | 0.44 M | 1.5 to 2.4, and what the layer takes |
| by the counts: a whole look, 32 zones with something full, none of them much | 1.3 M in 7 slices; viewfinder 1.9 M in 9 | 4 to 10 |
| by the counts: a whole look, both colours in all 64 zones | 6.2 M in 22 slices; 9.2 M in 26 | 18 to 46 |
| alert OFF, four times a second | 7,800 | 0.04 |

- **A look and its slices** run in the histogram's task (`0x86`, core 1, priority 9, behind UltraTrack's follower with 8), in the time in which it waits for its next message: only what nobody else there wants. The slices are 10 ms apart, a look begins 20 ms behind the last. That is 8 to 16 % of core 1 while something is white.
- **The layer drawn anew** is laid in vglib (task `0x58`, core 0, priority 7). `paf_sub0` (`0x81`, probably phase detection) has the same core and priority and waits for it, so this is the part that is kept short.
- **When there is too much, less is drawn.** More than 1,100 stripes (each in a pair of rows; about 8 % of the screen white, 5 % in the viewfinder) are thinned to each 2nd, 4th, 8th or 16th. Those that are left are there from end to end and are all laid before a new layer is shown, so none flickers.
- A slice by the counts stops before a zone that could take it beyond its share, whatever the zones hold.
- One person used it on one X-T2 with a large white area in the picture, in AF-S and AF-C, and found the focus as fast as before. That is an impression, nothing was timed.

## The code
- `zebra.c` decides and lays (no address of a camera in it), `ours.c` is the layer around it. A stripe is 6 of 720 points wide in a row (8 of 1024), 4 across (6), then as much is left free.
- **Two strengths.** `INK` covers 128 of 255, `FAINT` 64: white of 255 becomes 128 and 191. The emulated display mixes `(picture * (255 - cover) + colour * cover) / 255` [E]; that the camera does exactly the same is not measured.
- **Dark:** what is blown is nearly white, so dark shows best, also in sunlight. The odd colour (`0x010201..`) tells our points from the camera's own.
- To change it: width `FM_Zebra_block`; strength and colour `INK`, `FAINT`; limits `FM_Zebra_FROM`, `FM_Zebra_UNTIL`; time between looks `STEP`, `REST`; how much in each `SLICE`, `MOST`, `MOST_AT_ONCE`.
- The shares of `mods/highlight/` lie at the beginning of its memory (`struct FM_Highlight_Given`); the build gives us the address (`COUNTS`). So zebra needs highlight in `MODS`; `all/build.sh` refuses it without.
- **Not with HDMI:** the camera shows the layer of the screen and right after it that of HDMI (`0xccea40`, kinds `0xb` and `0xe`). We leave both alone then, and for 2 s after.
- `0xcefb60`, where the histogram's task waits for its next message, was found by reading the firmware [R].
- Nothing of it writes to flash.

## Build
`MODS="iso highlight zebra log" LONG_FILE=1 all/build.sh locked`, later without `locked`: `work/all-locked-highlight-zebra-log-long/`, `work/all-highlight-zebra-log-long/`. That has the log too, which is off until it is ticked ([card-log.md](card-log.md)). `MODS="iso highlight zebra"` is the same without it; zebra always needs highlight. Only when named; without them the file is byte for byte the ordinary one.

## How it was shown
- `mods/zebra/test.c`, `tests/test_zebra.py`: the logic, and the built code with the camera's memory rights: every point of the layer against a second reckoning, bad pointers and sizes, a layer drawn anew in the middle of a look, messages at any pace, HDMI beside the screen, random runs. It writes to its own memory and the layer, nowhere else.
- `emulator/zebra.py SCREEN|FINDER|WIDE|FILM|MENU|RGB|RAW|RAWFINDER|RAWLENS|HELD|HELDFINDER|HELDFLASH|SCENE`: the whole camera from the card files; each ends with the flash as it was. The emulated sensor counts nothing, so its counts are made up there.
- The emulator's exposure hunts between two values for ever, so white and stripes come and go in idle there. Half pressed it stands still, and so do the stripes.

## Not proven
1. On a camera: that Fujifilm's paint no longer flashes at a press of AF-ON, and stripes over a long time at f/8.
2. The times above, next to UltraTrack, in Boost.
3. That the display mixes our cover exactly as it does Fujifilm's 86 of 255.
4. That the live picture's brightness picks the right points in a zone.
5. That the picture is not read while it is half filled: the edge of a stripe may then be one picture old. It harms nothing.
