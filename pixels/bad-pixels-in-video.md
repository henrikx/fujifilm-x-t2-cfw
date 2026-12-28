# Bad pixels in video (X-T2 4.41)

Marks: **[R]** read in the X-T2's own code, **[E]** run (its code in Unicorn, or the whole camera in the emulator), **[I]** inferred, **[A]** assumed, **[C]** seen on a camera, one X-T2. Lists of a real camera were looked at in one camera only; what was learned there is marked **[one camera]**.

## Answer
- **The camera does correct bad pixels in movies, but with other lists than for photos. PIXEL MAPPING only makes a list for photos.** Movies and live view never read it [R, E]. A pixel that went bad after the factory is therefore repaired in photos and stays in every movie mode. With that list added the dots that were in it are gone from the videos [C].
- **A second correction finds bad pixels by itself, but it is off in movies at low ISO.** With the default adjustments it starts at gain step 900, which should be ISO 800 [R, E; the ISO is I].
- **The exact repair is built** (`pixels.c`, section 5): in the long file, videos use the list of PIXEL MAPPING, too.
- Another way, that filter switched on at low ISO (section 6), was not taken: it guesses, and may take stars and fine texture for dots.

## 1. The lists
All in the factory adjustments (RAM copy at `0x2c68000`, flash `0x3840000`). They are empty in the emulator.

| place | count | for | changed by PIXEL MAPPING |
|---|---|---|---|
| `+0xc9100`, `+0xec400` | `+0x2306`, `+0x2309` | photos; which one depends on ISO and exposure time (`0x1675e98`) | no |
| **`+0xc0000`** | first 3 bytes | **photos, on top of the first** | **yes, the only one** |
| `+0x9c000`..`+0xbbfff`, 4096 per half | `+0x2440`.. | live view between photos (`REC`), 4K | no |
| `+0x4a000`..`+0x91fff`, 4096 per half | `+0x2580`.. | live view, Full HD, high speed, AF, exposure | no |
| **`+0x139500`** | 3 bytes at `+0x2318` | **frames of a 4K film** | no |
| `+0xc8e00` (room for 170), `+0x92000`.. | `+0x2315`, `+0x25ca`.. | other whole frames in memory | no |

**What an entry stands for** [one camera]:
- Column: 2x, and 1 more in the list of the odd half; in 4K 408 more. Row: 2y in live view, 2y + 528 in 4K, 2y + 289 in Full HD, 4y + 1 at 120 and 100 frames.
- The 2 + 2 extra bits follow from the column modulo 6 and y modulo 3, the place in the colour pattern. So a right entry can be made for any pixel.
- **Pairs of green pixels, Full HD and high speed only:** in the raw rows 1 and 5 (modulo 6) the columns 0/1 and 3/4 belong together. The factory's lists have both or none, and never a pixel that its photo list has at column 1 or 4 only. So the camera reads the first and shows it in both places [I]: a bad first pixel needs two entries, a bad second one is not in the video.
- The list for recorded 4K frames has odd and even rows; the one of the stream has even rows only, and serves the picture on the screen.

**PIXEL MAPPING** [R]: `0x16ba578` -> `0x1677498` -> `0x15ae32c`.
- It takes one dark raw picture of 6032 x 4032 and stops if a part is brighter than 1074 (light leak). Pixels in the factory list `+0xec400` are left out.
- Bad means brighter than the dark level + 400. It allows 128 entries by default; above that the whole run fails and nothing is stored. The room is for 1024.
- It writes 0x1280 bytes: count and temperature, the entries, and the count again as a check (`0xce67f0`: one 64 KB block erased and written).
- Entry, 36 bits: x (14), kind (3), a zero, y (14), spread (4). Kind and spread come from x and y modulo 3: which neighbours of the same colour to use [R; meaning I]. Reading back what the firmware packed gives the same 128 pixels [E].
- Exposure time and ISO of the dark picture were not traced. The emulator refuses the menu item (battery).

## 2. Photos
`0x1676e40` collects up to three lists and `0x1681d30` runs a unit at `0xfff7e000` over the raw picture in memory, once per list [R]. In the emulated camera one photo ran it twice: `+0xc9100`, then `+0xc0040`, the list of PIXEL MAPPING [E].
Coordinates are those of the raw picture; there is one run for the whole width, no seam.

## 3. Live view and movie
The correction sits in the stream from the sensor (`0xfff3b000`). When the sensor mode changes, `0x170c5d4` picks two lists, one per half of the columns (even/odd [I]), and copies up to 4096 entries each to `0xfff3b200` and `0xfff3f200` [R, E]. Entry, 32 bits: x (13), 2 bits, y (13), 2 bits, mark at the last one.

| movie | sensor modes | pixels read | lists | also for frames in memory |
|---|---|---|---|---|
| 4K 30/25/24 | `0x1b`-`0x1d` | 5216 x 2976, middle | `+0xac000`, `+0xb0000` | `+0xc8e00` |
| Full HD 60/50/24 | `0x1e`-`0x20` | 6032 x 1724, half the rows | `+0x52000`, `+0x56000` | `+0x93000` |
| Full HD 120/100 | `0x21`, `0x22` | 6032 x 862, a quarter | `+0x5a000`, `+0x5e000` | `+0x94000` |

- Asked for all 69 sensor modes, the firmware never picks `+0xc0000` [E: `pixels/lists.py`]. No other code reads it [R: search for the place; one worked out at run time could be missed].
- In movie mode (Full HD 60) the emulated camera loaded the two lists above and not the one of PIXEL MAPPING, which was filled in too [E].
- **4K while recording** [R; not run in the emulator, which can't record]: raw frames go to memory, and the recorder (`0x16e81fc`) has each one developed like a photo. `0x1676e40` sees the drive code of a film and the size 3840 in the frame's record, uses `+0x139500` alone, and skips the list of PIXEL MAPPING. (An earlier version of this page said it was `0x184ef5c` with `+0xc8e00`; that was wrong.)
- **With 4K chosen, the screen before a recording runs in the modes of Full HD**, `0x1e`-`0x20` [E: `pixels/try_film.py`].

| possible cause | verdict |
|---|---|
| movies skip the correction | no: switched on by default (adjustment `0xb4` = `0xbd`, bit 5) [R, E]. A camera could differ |
| **a separate list that is not updated** | **yes** [R, E] |
| a list that doesn't fit the readout | nothing points to it: every readout has its own list and offset [R] |

If the switch were off or the lists empty, one would see hundreds of dots, not a few [I].

## 4. The filter that finds them by itself
In the same unit: registers `0xfff3b158`-`0xfff3b168`, switched on by bit 22 of `0xfff3b004` [E]. `0x15a96e4` picks a level from gain and exposure time [R]. Defaults:

| gain step (ISO [I]) | 500-800 (up to 640) | 900 (800) | 1000 (1600) | 1100 and up (3200) |
|---|---|---|---|---|
| Full HD, high speed, 4K, movie-type live view | **off** | level 1 | level 2 | level 3 |

The emulated camera at ISO 200 had step 700, filter off [E]. Switch: bit 0 of `0xb4`, on by default. Higher level = stronger is [I].

## 5. The repair (`pixels.c`, in the long file; `PIXELS=0` leaves it out)
| what | hook | done there |
|---|---|---|
| Full HD, Full HD 120/100, 4K on the screen | `0x15a94c0`, the list of one half is picked | factory's entries and those of PIXEL MAPPING on the rows of the mode, sorted, in our memory; the firmware copies them to the unit as always |
| frames of a 4K film | `0x1677204`, the unit in memory is about to run | the same single run, with our list: the factory's as it is, those of PIXEL MAPPING behind it, all rows |

- **Unchanged:** photos, live view between photos, autofocus. They get exactly what they got [E]. The adjustments and the flash are only read; a test fails at any write outside our memory and the unit.
- **In doubt, Fujifilm's own list:** the unit is to go through the two lists in different modes (next point; 4K films only), count and its copy differ, no or more than 1024 pixels, one outside the sensor, PIXEL MAPPING switched off in `0xb4`, a factory list that is empty, unsorted or too long (over 2048), adjustments not loaded.
- **The mode of the unit in memory**, in the byte `0xc9` of the adjustments: a run has one mode, 2 if the bit of its list is set, else 0. Bit 2 is for the factory's list (`0x1676fb8`), bit 4 for the one of PIXEL MAPPING (`0x1677188`) [R, E]. Joined lists are one run, in the mode of bit 2. So if the two bits differ, there is no joined list, and 4K films stay as Fujifilm makes them. The unit in the stream (Full HD, high speed, 4K on the screen) has not this question: it has one mode for all it gets, from bit 5 (`0x15a94e0`), and PIXEL MAPPING has none there; our entries are written in the form of the factory's. What mode 2 does in either unit is not known.
- **When and where** [E]: tasks `imgdc` and `movdc`, both on core 0, at a change of the sensor mode. If one comes while the other is at it, it gets the factory's list. The list for 4K films is made on the film screen, once, and again after a new PIXEL MAPPING.
- **Cost, instructions of ours** [E] (made-up lists, about 1,200 entries of the factory and 120 pixels): 90,000 per change of mode, 330,000 the first time, 720,000 with 1024 pixels; well under a few milliseconds [I]. 83 per frame of a 4K film, no extra run of the unit.
- **Whole emulated camera** [E, `pixels/try_film.py`]: live view to film, then seven film modes in the menu; each time the unit had exactly the expected entries, the original the factory's. Not run there: a recording, high speed and the way back to live view (the emulator hangs, with the original as well).
- **On a camera** [C] (28 December 2026, lens cap on, ISO 640, 1/60 s): Full HD 59.94P had 19 spots that stay in one place before and 2 after. In 4K all spots that were in the list of PIXEL MAPPING are gone; a recording started and stopped. There were some weak spots in 4K that were not there before; the cause was not shown. Not tried: high speed, HDMI.

## 6. The other way: the filter at low ISO (not used)
Unpacked segment `seg_440000`. Each word is the number of an adjustment; the new one is that of the first step where level 1 is on.

| address | old | new | | address | old | new |
|---|---|---|---|---|---|---|
| `0x1970f54` | `0x28a8` | `0x28b0` | | `0x19724f8` | `0x2830` | `0x2838` |
| `0x1970f68` | `0x28aa` | `0x28b0` | | `0x197250c` | `0x2832` | `0x2838` |
| `0x1970f7c` | `0x28ac` | `0x28b0` | | `0x1972520` | `0x2834` | `0x2838` |
| `0x1970f90` | `0x28ae` | `0x28b0` | | `0x1972534` | `0x2836` | `0x2838` |

Left: Full HD and high speed. Right: 4K. Only `0x15a96e4` uses these tables [R].

- **Checked** [E, `pixels/check.py`]: level 1 at every gain below 900; from 900 on the same as before; the modes for photos and their live view unchanged.
- **Checked in the emulated camera** [E, `pixels/watch.py movie-filter`]: at ISO 200 in Full HD the five registers get the values of level 1 and bit 22 is set; every other register of the unit is the same as without the change.
- **Cost:** no work for the processor. The unit already runs like this from ISO 800, so no dropped frames are expected [I].
- **May get worse:** stars, glints and very fine texture at low ISO, as they are today from ISO 800 on [I].
- **Not known:** if level 1 is strong enough; if the filter works on the 4K frames that are recorded, or only on what the screen shows; if a camera's adjustments have the default limits.

## 7. The clips for a comparison
Lens cap on, viewfinder covered, manual exposure, 1/60 s, DR100, a warm camera (on for ten minutes). About 5 s each, no change in between:

| mode | ISO |
|---|---|
| Full HD 59.94P | 640, 800, 3200 |
| 4K 29.97P | 640, 800, 3200 |
| one raw photo, 1/60 s | 800, 3200 |

**640 against 800 is the test of the filter**, best without the repair (`PIXELS=0`): almost the same brightness, but the filter is off at 640 and on at 800.

| what the clips show | meaning |
|---|---|
| a few fixed dots at 640, gone or weaker at 800 | the filter of section 6 would help, too |
| the same dots at 640 and 800 | level 1 of the filter is too weak |
| better at 800 in Full HD, not in 4K | the filter does not reach the 4K frames that are recorded |
| hundreds of dots | the factory lists are missing or switched off: another cause |
| dots at other places in each clip | noise, not bad pixels |

If the clips are black at 640, a dim, even, unsharp surface does as well. For a comparison before and after, don't run PIXEL MAPPING in between: it replaces the stored list. And never with our card in the camera: it writes to the flash.

## Repeat
`work/venv/bin/python -I pixels/lists.py`, the same with `pixels/check.py`, and `emulator/python.sh pixels/watch.py photo|movie|movie-filter`, `ALL_BUILT=work/all-locked-long emulator/python.sh pixels/try_film.py ours|original`, `emulator/python.sh pixels/callers.py` (tasks and cores). They use made-up lists in emulated memory only.
