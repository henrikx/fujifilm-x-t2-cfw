# Bad pixels in video (X-T2 4.41)

Marks: **[R]** read in the X-T2's own code, **[E]** run (its code in Unicorn, or the whole camera in the emulator), **[I]** inferred, **[A]** assumed. Nothing here was seen on the camera.

## Answer
- **The camera does correct bad pixels in movies, but with other lists than for photos. PIXEL MAPPING only makes a list for photos.** Movies and live view never read it [R, E]. A pixel that went bad after the factory is therefore repaired in photos and stays in every movie mode. That dots seen in videos are such pixels is [I].
- **A second correction finds bad pixels by itself, but it is off in movies at low ISO.** With the default adjustments it starts at gain step 900, which should be ISO 800 [R, E; the ISO is I].
- **There is a small change to try:** eight words in a table, and that filter also runs from ISO 200 to 640. No new code, nothing in the adjustments. Whether it removes the dots, and what it does to fine detail, only the camera can show.
- The exact repair (give the movie the list of PIXEL MAPPING) looks possible for 4K while recording. For Full HD it needs facts that are only in a camera's own factory lists.

## 1. The lists
All in the factory adjustments (RAM copy at `0x2c68000`, flash `0x3840000`). They are empty in the emulator.

| place | count | for | changed by PIXEL MAPPING |
|---|---|---|---|
| `+0xc9100`, `+0xec400` | `+0x2306`, `+0x2309` | photos; which one depends on ISO and exposure time (`0x1675e98`) | no |
| **`+0xc0000`** | first 3 bytes | **photos, on top of the first** | **yes, the only one** |
| `+0x9c000`..`+0xbbfff`, 4096 per half | `+0x2440`.. | live view between photos (`REC`), 4K | no |
| `+0x4a000`..`+0x91fff`, 4096 per half | `+0x2580`.. | live view, Full HD, high speed, AF, exposure | no |
| `+0xc8e00` (room for 170), `+0x92000`.. | `+0x2315`, `+0x25ca`.. | whole frames in memory, 4K among them | no |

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
- **4K while recording** seems to go through memory: frames of 5248 x 3016 are stored, then the photo unit runs over each with `+0xc8e00` (`0x184ef5c`, `0x17276c0`) [R; "while recording" I]. The emulator could not be brought to 4K.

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

## 5. The change to try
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

### The exact repair, not built
- **4K:** give the unit a list in our own memory with the entries of `+0xc8e00` and those of PIXEL MAPPING, x - 408 and y - 528. Both are multiples of 6, so kind and spread stay right [E for the numbers; that the 528 is right, a crop from the middle, is I]. Hook: the result of `0x15a91c4` for kind 5. Our memory has to be flushed from the cache first. No extra run per frame.
- **Full HD:** the entries can be added to the copy of the list when the mode changes. Which rows the sensor reads, and what the 2 + 2 extra bits mean, is not in the code. It could be learned by comparing a camera's photo list with its Full HD list.

## 6. What to record on a camera
Lens cap on, viewfinder covered, manual exposure, 1/60 s, DR100, a warm camera (on for ten minutes). About 5 s each, no change in between:

| mode | ISO |
|---|---|
| Full HD 59.94P | 640, 800, 3200 |
| 4K 29.97P | 640, 800, 3200 |
| one raw photo, 1/60 s | 800, 3200 |

**640 against 800 is the test**: almost the same brightness, but the filter is off at 640 and on at 800.

| what the clips show | meaning |
|---|---|
| a few fixed dots at 640, gone or weaker at 800 | cause confirmed, and the change above should work |
| the same dots at 640 and 800 | cause still likely, but level 1 is too weak: the exact repair is needed |
| better at 800 in Full HD, not in 4K | the filter does not reach the 4K frames that are recorded |
| hundreds of dots | the factory lists are missing or switched off: another cause |
| dots at other places in each clip | noise, not bad pixels |

If the clips are black at 640, a dim, even, unsharp surface does as well. Don't run PIXEL MAPPING for it: it replaces the stored list, and it writes to the flash.

## Repeat
`work/venv/bin/python -I pixels/lists.py`, the same with `pixels/check.py`, and `emulator/python.sh pixels/watch.py photo|movie|movie-filter`. They use made-up lists in emulated memory only.
