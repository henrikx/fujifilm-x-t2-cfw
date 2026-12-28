# The time limit for movies (X-T2 4.41)

**State:** The limit in `all/` is **15 minutes** since 28 December 2026 ([port.md](port.md)); before that it was 29:59. **A user reports that 4K overheated after about 20 minutes** [C, one report; which camera set-up, how warm the room was and whether the files play is not known]. With 15 minutes there is no proof either that every camera stays cool: stop at the temperature warning. The new limit itself was run in Unicorn only. The idea came from a note by [FujiMod](https://fujimod.com); thanks for it. What is written here was read in the X-T2's own code.

**[R]** read in the code, **[U]** run in Unicorn (the firmware's own functions, factory default adjustments), **[G]** guess. **[E]** run in the whole-camera emulator. What is built into `all/` stands above.

## Short
- The limit is a number of seconds per movie mode, stored in the factory adjustments. Each mode has **two: one without and one with the battery grip**. 4K: 10 min and 30 min.
- With the grip, the recorder runs the same code with the larger number. So the camera already handles 4K clips of 30 minutes: files, counters, card.
- The temperature warning and shutdown are separate code and don't use the limit.
- Extending it means 8 changed words in two tables in memory, no adjustment written.
- **15 minutes, not 29:59:** Fujifilm allows 15 minutes for Full HD at the same bit rate in the same body. What the grip changes for real is power, and perhaps heat.

## 1. Where it is
Seconds, 16 bit, adjustment ids `0x8e6a`-`0x8ea8` (`0xce35f4(id)`) [R, U]:

| mode | body only | with grip | files of at most |
|---|---|---|---|
| 4K 29.97 | 599 | 1797 | 320 s |
| 4K 25, 24, 23.98 | 600 (23.98 on the screen: 599) | 1799 (1797) | 320 s |
| Full HD 59.94, 29.97, 23.98 | 899 (recorder, 23.98: 900) | 1797 (1799) | 320 s |
| Full HD 50, 25, 24 | 900 | 1799 | 320 s |
| HD, all | 1797 or 1799 | the same | 633 s |
| Full HD high speed (100, 120) | 359 (`0x8f92`) | 359 (`0x8f94`) | 162 s |

The camera uses the smaller of two results, so both places have to change:

| | function | table | row | column without / with grip |
|---|---|---|---|---|
| before the recording: time left on the card, cut to the limit | `0x17036f0` | `0x199f560` | 0x28 bytes | +0x10 / +0x14 |
| start of the recorder: cut once more | `0x16ea0a8` | `0x1a9c4d4` | 0x38 bytes | +0x10 / +0x14 |

- The first result is the time asked for at the start (`0x1655e1c`) and is also handed on as the time left; the uncut time on the card is handed on beside it [R]. **The screen shows the uncut time on the card, not the limit** [E]: 74m42s with 60 GB free, in 4K and Full HD, the same with the original and with our build. So it does not tell which build runs. The function itself, called by the running firmware on the movie screen for all 22 modes, answers 1797 or 1799 in the four 4K modes with our build and 599 or 600 with the original; the other 18 are the same (`all/try_movie.py`) [E].
- At the start the recorder turns seconds into frames (`0x16e51b8`, 32 bit). `0x16e61f0` ends the recording at that frame [R, U].
- No code reads these ids directly, only the two tables [R]. Nothing adds up earlier recordings: after a stop at 10 minutes, the next start gets the full time again [R].

## 2. The grip
- The power controller's status has a byte "grip attached" (`0x122fa10`). It goes to the recording settings (`0x119f7b4`, the log calls it `eBatteryAttached`), then to the flag at `+0x80e` that picks the column [R].
- In the recorder that flag is read in one place only, for the limit [R]. The grip changes neither bit rate, file length nor buffers.
- Taking the grip off while recording ends the recording (`0x152a6ac`, event MOVIE_ABORT) [R].

## 3. Why it is there
| reason | verdict |
|---|---|
| file size | no. A new file starts every 320 s anyway; a 10 minute 4K clip is already two files [R, U] |
| counters, index, memory | no, up to 30 minutes: the grip uses the same code [R] |
| 29:59 | product decision: 1797 s at 29.97 is just under 30:00. Probably the old customs rule for video cameras [G] |
| 10 and 15 minutes without grip | power or heat in the body [G]. It fits that 4K gets less than Full HD at the same bit rate. No comment or code says so |

**Temperature** [R; levels U]: every 15 s the sensor's temperature (`0xc9add8`) and the processor's (`0xc9b024`) are compared with two adjustments each, and a second check of the processor side runs every second (`0xc9b288`). Results are normal, high, limit. The battery reports its own three levels. At "limit" a countdown starts, after that the camera shows its message and switches off (`0x14d9388`); the menu state that also handles MOVIE_ABORT leaves in the same way for these events (`0x13f0268`), so they should end a recording [R, inferred, not run]. None of it reads the limit, the length of the clip or the "grip attached" byte. One thing is open: the sensor's levels have two sets (200/208 or 207/215, raw), chosen by an input pin (port 3, bit 4) that I could not identify.

**So without the limit, temperature is the only brake.** With the grip it is that already between 10 and 30 minutes, but the heat in the body may differ: with the grip the current can come from the batteries in it [G].

## 4. What a longer clip runs into
| | |
|---|---|
| 4 GB | the seconds per file are worked out from 4,294,967,295 bytes and the highest bit rate (`0x1703540`), with no look at the card's file system: SDHC and SDXC split the same way [R, U]. 15 min = 3 files, 29:59 = 6 |
| index (MOV) | built per file, not for the clip. The lists of open files (2) and seconds (35) are reused [R] |
| counters | frames 32 bit, seconds 16 bit (65,535). No overflow near 30 min [R, U] |
| full card | the time asked for is never more than fits at the highest bit rate: 2 GB free gives 148 s, 8 GB 597 s, with or without grip [U]. It also counts free file numbers [R] |
| space | about 13.4 MB/s: 12 GB for 15 min, 24 GB for 29:59 |
| something goes wrong | each full file gets its end written and is closed while the next one runs (`0x16e6254`). A crash or a battery pulled out should cost the file being written, at most 5:20, not the earlier ones [R, not tried] |
| empty battery | one battery instead of three. How recording ends then was not followed |

Beyond 29:59 no Full HD or 4K mode has a value, so nobody has shown that the screen, playback and the rest cope.

## 5. The change
Two tables in the second segment, 4K rows, the column without grip. The new ids already exist and hold Fuji's own numbers:

| address | mode, table | old | 15 min | 29:59 |
|---|---|---|---|---|
| `0x199f570` | 29.97, before | `0x8e6a` | `0x8e86` | `0x8e78` |
| `0x199f598` | 25 | `0x8e6c` | `0x8e88` | `0x8e7a` |
| `0x199f5c0` | 24 | `0x8e6e` | `0x8e88` | `0x8e7c` |
| `0x199f5e8` | 23.98 | `0x8e70` | `0x8e86` | `0x8e7e` |
| `0x1a9c4e4` | 29.97, recorder | `0x8e6a` | `0x8e86` | `0x8e78` |
| `0x1a9c51c` | 25 | `0x8e6c` | `0x8e88` | `0x8e7a` |
| `0x1a9c554` | 24 | `0x8e6e` | `0x8e88` | `0x8e7c` |
| `0x1a9c58c` | 23.98 | `0x8e6e` | `0x8e88` | `0x8e7c` |

- [U] With either column only the 4K rows without grip change, in both functions (899/900 or 1797/1799). Full HD, HD, the grip's values and the length of a file stay the same.
- Only memory changes, gone at the next normal start. No flash, no adjustment, no temperature level touched.
- The table of changes in `all/` was made longer for it (`port.md`).
- The numbers are the update's defaults. The camera's own could differ; that Full HD offers 15 min and 4K 10 min there shows that the ids hold the same.

## 6. What to test on the camera, in this order
Without grip, full battery, a fast card (U3) with at least 32 GB free, freshly formatted, nothing important on it, room temperature. Stop at the first thing that is wrong.

1. **Original firmware**, 4K to its own stop at 10 min. Note: temperature sign, battery, two files. This is what the rest is compared with.
2. Our build: record 1 min in 4K, play it.
3. Record 12 min, stop by hand: three files, all play, no gap in picture or sound at the joints.
4. Card with about 5 GB free: it must stop by itself (about 6 min) with all files playable.
5. Let it run to its own stop at 15:00: three files. Leave it to cool before that, stay with the camera.
6. A Full HD clip still stops at 15 min (once is enough). If the temperature sign appears, stop by hand and note the minute.
7. If the camera ever switches off because of heat: check that the earlier files play, and stay below that time.

## 7. Not proven
- Heat and battery in the body alone past 10 min. No run here can show it.
- The whole recording with a changed limit: only the functions for limit, file length, stop and temperature levels were run, one by one, with the card's answers put in by hand.
- That the temperature message ends a clip cleanly.
- What the input pin for the sensor's levels is.
- How long the camera waits between "limit" and switching off (a byte at `0x1226255`, not looked up).
