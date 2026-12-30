# Room for our own code and memory (X-T2 4.41)

**[R]** read in the code, **[E]** seen in the emulator, **[I]** concluded, **[A]** assumed. The builds with and without the write lock have been tried on one X-T2 with 4.41; everything on this page is from the code and the emulator.

## Answer
| for | place | size | rights | how sure |
|---|---|---|---|---|
| **code** | `0x21100`-`0x31000`, the empty part of our own `ffboot.bin` | **64 KB**, 512 bytes of it the starter's | read, write, run; first-level cache only (see `port.md`, where the time goes); all tasks, both cores | two proofs; `0x24000`-`0x31000` in use on the camera tried |
| code, with the longer file | `0x31000`-`0x40000` | 60 KB more, the last 5 KB for `mods/` and `pixels/` | the same | the same proofs; built with `LONG_FILE=1`, **the ordinary build now: it starts on the camera** |
| code that is copied at the start | the free working memory below | about 98 KB, 43 in the longer file | the same | not built |
| **working memory** | `0x170000`-`0x1e0000`, 448 KB, **most of it taken** | free: **about 98 KB** at `0x1c7518`-`0x1dfc00`, behind what UltraTrack uses of its part, **43 KB in the longer file**, up to `0x1d1f00`, where `mods/` and `pixels/` begin; 16 KB at `0x180000` in a build with `IMPROVED_WIDE=0` | read, write, run | two proofs, in use on the camera tried |

- **The code needs no copying and no larger file.** The card file is 200,704 bytes and is loaded to address 0. What we don't fill is zeros, and the firmware never uses that memory. Code put there simply stays where it is.
- Code that is copied by the start may lie elsewhere too: it has to be out of the data cache before it runs, as with every change of code (table below).
- **Russian can stay.** Giving it up frees nothing, see below.
- **Not shown:** a movie being recorded, Wi-Fi in use, USB, sleep. The emulator can't do these. For them only the reading counts. Switching off was run later, from playback ([stored-data.md](stored-data.md)).

## Who has what in our file
The usual file (131,072 bytes of the 200,704; nothing moved there on 2026-12-29):

| place | owner | given | used |
|---|---|---|---|
| to `0x210a0` | the loader and its stacks, which grow down from there (its list at `0x378`) | | |
| `0x210a0`-`0x22e00` | nobody: 7,520 bytes between the stacks and us, 7,424 of them, from `0x21100`, proven free | | 0 |
| `0x22e00`-`0x23100` | `all/early.S`, `all/patch.c`: puts the changes in | 768 | 524, locked 568 |
| `0x23100`-`0x23800` | the table of changes, 12 bytes a row | 1,792 | 1,224, measuring and locked 1,308 |
| `0x23800`-`0x23b00` | `menu/` | 768 | 640 |
| `0x23b00`-`0x23d80` | `afmode/` | 640 | 542 |
| `0x23d80`-`0x24000` | `ultratrack/square/`; its first word is written while the camera runs | 640 | 504 |
| `0x24000`-`0x24200` | `card/starter.S`, not a byte changed | 512 | 512 |
| `0x24200`-`0x30ff8` | **the follower, `ultratrack/follow/`, one region** | 52,728 | with the subject's size, the look to both sides and the light measured by samples 52,712: **16 free** |
| `0x30ff8`, `0x30ffc` | empty, sum of the file | 8 | 8 |

With `LONG_FILE=1` the sums are at `0x3fff8`, and the follower's region ends at `0x3ec00`: 109,056 bytes. It also has UltraTrack in AF-S ([ultratrack-af-s.md](../ultratrack/docs/ultratrack-af-s.md)): follower 59,532, **49,524 free** (without the mods); `menu/` 744 bytes and up to `0x23b60` (864), so `afmode/` begins there and has 544 for its 542; `ultratrack/square/` 616 of 640; table 1,488 of 1,792, locked. Nothing else moves.

**`pixels/`** (bad pixels in videos, [pixels/README.md](../pixels/README.md); long file only) has the last 4 KB before the sums, `0x3f000`-`0x3fff8`: 2,616 of 4,088 bytes. In the working memory it has `0x1d2000`-`0x1dfc00`, 56 KB, of which it uses 51,840 bytes; UltraTrack's part ends at `0x1d2000` then. Two rows in the table of changes. Its code runs in the tasks `imgdc`, `movdc` and `recmvbk1`, with less than 200 bytes of their stacks. With `PIXELS=0` all of it is free again.

**Mods** ([mods.md](mods.md); long file only, `MODS=` leaves them out) lie in front of `pixels/`, also in a build without it, and the follower's place ends where the first of them begins.

| | code | working memory | rows in the table of changes |
|---|---|---|---|
| `mods/iso/` | `0x3ec00`-`0x3f000`, 1,024 bytes, 784 used | `0x1d1f00`-`0x1d1f40`, 64 bytes, 20 used | 3: `0x16058e8`, `0x24f9d5c`, `0x24f9d60` |
| `mods/highlight/`, only when named ([highlight-warning.md](highlight-warning.md)) | `0x3d400`-`0x3ec00`, 6,144 bytes, 5,800 used | `0x1ce800`-`0x1d1f00`, 14,080 bytes, 9,116 used | 2 (24 bytes): `0x1836ee0`, `0x16506fc` |
| `mods/zebra/`, only when named ([zebra.md](zebra.md)) | `0x3b000`-`0x3d400`, 9,216 bytes, 8,424 used | `0x1c8000`-`0x1ce800`, 26,624 bytes, 25,676 used | 5 (60 bytes): `0x18be96c`, `0x187b5a0`, `0x1878d4c`, `0xcce634`, `0xcce638` |
| `mods/log/`, only when named, with the three above ([card-log.md](card-log.md)) | `0x35000`-`0x38000`, 12,288 bytes, 10,244 used | in its part of the file, in place of the working memory, which is full: `0x38000`-`0x3b000`, 12,288 bytes, 11,968 used, 9,216 of them the text for the card | 14 (168 bytes): `0x1541910`, `0xe9d5b4`, `0xea5904`-`0xea5930` |
| `mods/startwarn/`, only when named, with the four above ([start-warning.md](start-warning.md)) | `0x33000`-`0x34c00`, 7,168 bytes, 6,708 used | in its part of the file: `0x34c00`-`0x35000`, 1,024 bytes, 204 used | 8 (96 bytes), and 14 of the log's fall away: `0x1541910`, `0xe9d5b4`, `0xe9d5b8`, `0xc10f30`, `0xc10f34`, `0x24c66b4`, `0x24c66b8`, `0x1650710` |
| `mods/formatguard/`, only when named, with the five above ([format-guard.md](format-guard.md)) | `0x21cc0`-`0x22100`, 1,088 bytes, in front of `menu/page.S`; 3,104 bytes to the loader's stacks stay empty then | in its part of the file: `0x220d0`-`0x22100`, 48 bytes, 40 used | 3, and 2 of the start warning's fall away: `0x24c66b4`, `0x24c66b8` |
| `mods/wifi/`, only when named, last in `MODS` with any of the others ([wifi-freeze.md](wifi-freeze.md)) | `0x33b00`-`0x33ef0`, 1,008 bytes, 996 used | in its part of the file: `0x33ef0`-`0x33f00`, 16 bytes, 3 used | 4 (48 bytes): `0x2a52a18`, `0x2a52a1c`, `0x2c2ea00`, `0x2c2ea34`; and 1 (12 bytes) of `mods/wifispeed/` ([wifi-speed.md](wifi-speed.md)), which has no code or memory: `0x2b60028` |

The next one goes in front of them: code before `0x33000`, where 1,396 bytes are left behind the follower (`0x35000` without the start warning, `0x3b000` without the log), memory before `0x1c8000`, where next to nothing is left; one that never has to live with `highlight` has code before `0x3ec00` and memory before `0x1d1f00`. With `iso`, `highlight`, `zebra` and `log` the table of changes is 1,740 of 1,792 bytes in the build without the lock, with the start warning 1,668.

- The places are in `all/early.ld`, `all/build.sh`, `ultratrack/square/square.ld` and `ultratrack/follow/follow.ld`. `all/files.py` (`regions()`) refuses to build if two of them touch, or a part is not in its own (only the follower gives way, to the mods); `tests/test_all.py` checks it for each build.
- **What keeps the distance to the stacks:** they start at `0x210a0` and grow away from us, only a function that gives back more than it took could write above. We begin 7,520 bytes farther up; in the long file 4,192, with `mods/formatguard/` 3,104.
- **`0x21cc0`-`0x22100`** (`mods/formatguard/`) lies in the range of the two proofs below, which were made from `0x21100` on. In the emulated camera nothing from the stacks on to `menu/` changed but the mod's own memory [E] (`emulator/formatguard.py RIGHT`).

**The long file since version 0.5** (`all/build.sh`, `LONG_FILE=1`): `menu/page.S` at `0x22100`, `menu/` `0x22a00`-`0x22e00`, the table up to `0x23900`, `afmode/` `0x23900`-`0x23b40`, the square from `0x23b40`; `mods/zebra/` `0x3b600`-`0x3d900`, `mods/highlight/` `0x3d900`-`0x3f100`, `pixels/` from `0x3f500`. The usual short file is as above.

## Our improved Wide/Tracking
It is in the build for use.
- **Out:** `IMPROVED_WIDE=0 all/build.sh [locked]`: WIDE/TRACKING in the menu is Fuji's untouched tracking then, and the follower 10 KB shorter.

## The longer file, `LONG_FILE=1`
**The ordinary build since 27 December 2026: it works on the camera tried,** and starts about 0.2 s later by feel. It has 61,440 bytes more for the follower. Five things are only in this file: following birds that turn and flocks ([birds.md](../ultratrack/docs/birds.md)), UltraTrack in AF-S ([ultratrack-af-s.md](../ultratrack/docs/ultratrack-af-s.md)), the repair of bad pixels in videos ([pixels/README.md](../pixels/README.md); `PIXELS=0` leaves it out), the ISO in use ([iso-in-use.md](iso-in-use.md); `MODS=` leaves it out) and the cure for a square that stays white after going to and fro (`AFTER_BLUR`, 872 bytes, [going-nearer.md](../ultratrack/docs/study/going-nearer.md); `AFTER_BLUR=0` leaves it out). Built with `LONG_FILE=1 card/build.sh`, then `LONG_FILE=1 all/build.sh ...`, into `work/card-long/` and folders with `-long` behind the name.
- 262,144 bytes is the most: the loader puts the kernel at `0x40000`. The ROM takes what the directory says, without a limit ([boot-rom.md](../boot-rom/boot-rom.md)). The starter in flash ([sd-start.md](sd-start.md)) takes 131,072 to 1,048,576 bytes, a multiple of 4.
- One instruction of the starter differs, the low half of the sum's address (`0x24030`). `ffsys.bin` is the same file: it holds memory settings, no length.
- The follower now goes to about `0x318c0`, behind the end of the short file.

## The two proofs
**1. Nobody points there [R].** `room/places.py refs` lists every address built in code, every constant, call and jump into a place, in the loader, the kernel and the three code segments.
- No jump goes there, and no load or store uses such a number as its address. The numbers in that range are settings numbers, lengths, times, pin numbers and parts of calculations.
- `0x21100`-`0x40000`: the loader's stacks end at `0x210a0`, the kernel starts at `0x40000`.
- `0x170000`-`0x1e0000`: the kernel notes `0x16c014` as its first free address (`0x40624`) and makes one pool of 4 KB there. The icons start at `0x1e0000`.
- `0x21100`-`0x24000`, by itself: 20 places in the code build such a number. They are offsets for `0xce36c4` (gives `*(0x1025344)` + offset: the copy in memory of the factory adjustments, far from here once that pointer is set), lengths and settings numbers; none is used as an address, and no jump goes there. The 149 plain words were all looked at: runs of settings numbers one after another (`0xf811e8`-`0xf82d28`), curves and tables of numbers, packed code. No pointer among them [R].
- **Weak point:** in the whole of both places about 2,000 and 8,600 plain words in the data have a value in these ranges. They look like sizes, colours and pictures; they were not checked one by one. An address calculated in several steps would not be found either.

**2. Nothing changes it [E].** All 64 MB were filled with a random pattern before the first instruction, then the camera was used, and the pattern compared (`room/survey.py`). This also sees writes by devices.

| run | what was done | both places |
|---|---|---|
| normal start | shooting, menu, a list, setup menu, Q, half press, **a picture taken**, its playback, zoom, playback menu, back, the buttons Fn1, Fn2, AE-L, AF-L, delete, both dials, view mode, focus switch S/M/C | untouched |
| normal start, seven times | six more positions of the drive dial (bursts, bracketing, ADV. and others), each with two pictures and playback; panorama only up to the picture, there the emulator ends | untouched |
| card start with the 30 KB test function in the file | as the first run | untouched, our file unchanged |
| movie | card start with the test function; drive dial on movie (position 7, drive code 0x2c), sound chip replaced by plain memory, two presses for start and end, menu, playback. No sign on the screen that a recording started | untouched, our file unchanged |
| Wi-Fi | Fn1 in playback; the driver starts, finds no chip | untouched so far |

**Once more**, with another pattern and looking at `0x21100`-`0x24000` by itself: the normal walk, all drive positions, movie and Wi-Fi as above: not a byte changed. The highest one that anything writes below `0x40000` is at `0x2049f`, in the stacks. With our build and with the long file: nothing in our part of the file changed but the starter's own mark (`0x24120`) [E]. `watch` again too: no read, write or fetch by either core in both places over the whole walk [E].

In the first run every single read, write and fetch by both cores in the two places was also recorded, from the first instruction on: **none** (`watch`, 114 s of camera time).

## How the code gets there
Shown in the emulator with a harmless function (`room/test.S`, `room/try.py`) [E]:
1. The ROM loads `ffboot.bin`, with our code in it, to address 0. The sum over the whole file covers our code too.
2. At `0x69c` in the loader the main part is unpacked. Our code there puts one jump at `0xcf7514`.
3. The firmware comes to `0xcf7514` when it has loaded the segment at `0x13d4000`. That is before anything in it runs and before it is made read-only. Our code compares the old word, writes the new one and empties the data caches.
4. At a half press with Wide/Tracking the follower's task (`0x50`, core 1) ran the function: 30 KB of instructions, 120 KB of working memory filled. Three presses, three runs, everything right afterwards, no write to flash.

- A plain `b` or `bl` reaches from there to all of the main and the `0x13d4000` segment (32 MB). For the ui segment (from `0x24b7000`) an `ldr pc` is needed.
- **Reading another file from the card** would need the ROM's functions or the firmware's; more to go wrong, nothing gained.

## Rules for whoever changes the code
Rights, from the page table while running [E]; both cores use the same table, made by core 0 (`0x58868`) [R]:

| memory | rights |
|---|---|
| `0`-`0x4000` | nobody |
| `0x4000`-`0xb51000` (our file, kernel, icons, texts) | read, write, run |
| main code to `0xdf8000`; `0x13d4000`-`0x190c000` | read, run |
| tables `0xdf8000`-`0xf98000`, `0x190c000`-`0x1a8a000` | read |
| data `0xf99000`-`0x13d4000`, `0x1a8a000`-`0x24b7000`, and `0x2c67000`-`0x40000000` | read, write |
| `0x40000000`-`0x80000000` | read |
| `0x80000000`-`0xf0000000` | nobody |
| the chip's registers, from `0xf0000000` on | read, write, run |
| ui `0x24b7000`-`0x2c67000` | read, write, run |

| what is changed | when | caches |
|---|---|---|
| main part | at `0x69c`, MMU off | write the line back; each core empties its instruction cache when it starts (`0x49004`) [R] |
| segment `0x13d4000` | at `0xcf7514` (295 ms) | `0xcf20d0` writes back both data caches. The firmware then makes it read-only (`0xcf2100`, 418 ms) and with that empties the instruction caches of both cores (`0x58844`) [R, E] |
| ui | at `0xcf75bc` (5.7 s) | `0xcf20d0`, then empty the instruction caches yourself with `0x58f9c`: that the firmware does it later is chance [E]. If the segment is ever loaded again it goes through here again [I] |
| code while the camera runs | avoid it | `0xcf2100(start, length, rights)` changes rights: 7 write, 5 run only, 3 data |

- The square on the screen has a word at `0x23d80` that is written while the camera runs.
- **A read of `0`-`0x4000`, or a write to a read-only place, stops the camera for good**: its handler at `0x57bc4` is a loop without end, live view stands still, only taking out the battery helps [E]. A pointer of the firmware may be 0 at times: test it. `0x1c27840` (the running contrast scan) is 0 in a request that does not scan because the picture is as sharp as before. The tests in Unicorn have the camera's rights from `tests/rights.py`; a run of the whole emulator has them anyway.
- Working memory is **full of rubbish** at a card start. Clear it before use; don't count on zeros as `arm/` does now.
- Our code can be overwritten by a stray write; there is no write protection. It could be protected with `0xcf2100`, not tried.
- The follower's stack is 6,144 bytes, of which 1,888 are used. Large arrays belong in the working memory.
- xt2-fx-secondary-menu puts its code at `0x24200` and data at `0x1aa91b0`, where `arm/` has its state. **The two can't be used together.**

## Working memory
`0x170000`-`0x1e0000`; who has what: `ultratrack/follow/follow.ld`. UltraTrack's part is `0x184000`-`0x1dfc00`, 367 KB, of which it uses 269 KB up to `0x1c7518` (the section `.ultra` in the linked file, `arm-none-eabi-size -A work/all/follower.elf`); in the long file the last 55 KB of it, from `0x1d2000`, are those of `pixels/`, and 64 bytes in front of them those of `mods/iso/`; the improved Wide/Tracking has 16 KB at `0x180000`, the measuring build ([`measure/`](../measure/README.md)) 1 KB at `0x1dfc00`. The start clears all of it, so what is copied there must be copied after that.

## Processing time
- The follower ("chase", `0x50`) has priority 8 and may run on core 1 only [E: task list; I: meaning of the core field, from the two idle tasks]. `room/tasks.py` prints all tasks.
- Before it on core 1: timers, keys, sensors, `calc1` (`0x3a`, 6, the busiest) and `paf_sub1` (`0x82`, 7). Behind it: eye and face search, histogram. They get what we leave, so slow code of ours delays them too.
- Time left per frame: **not known**, the emulator has no real timing. As a measure: stock takes 0.9 million instructions on a still picture and up to 9.6 million when it searches. UltraTrack counts 1.2 to 3.5 million usually and up to 13.5 million on pictures made to break it, a press below 15 (counted in the C code; waiting for the memory is not in it). The original's most is 16.7 ([ultratrack.md](../ultratrack/docs/ultratrack.md#cost)).

## Rejected
| place | why |
|---|---|
| `0x8c800`-`0x108000`, 494 KB, also untouched | reserved for page tables, 512 of 1 KB (`0x58264`); it grew from 18 to 31 tables in our runs. **A trap** |
| 24 KB at `0xfa7b76` | not executable, and code points into it |
| four of 11 KB from `0xf59b48`, 4-8 KB in the `0x13d4000` segment | read-only, not executable, between tables of the same kind |
| `0x600000`-`0x630000`, `0x670000`-`0x6f0000`, `0x7d0000`-`0x8f0000` | next to or inside the place for fonts of some languages (`0x670000`, 1.4 MB, table `0xf7f054`); not needed |
| **Russian texts** | each of the 35 languages has 256 KB in flash and is loaded to the same `0x630000` when chosen (`0xce50a0`, table `0xf7ee2c`) [R]. Removing one frees flash only, which we don't write. So it stays and can't crash anything |

## Unknown
- Movies, Wi-Fi in use, USB, sleep: only the reading, no run.
- Real caches: the emulator has none. The cache steps above are read, not shown.
- Whether another memory user appears with a lens or card the emulator lacks.

## Scripts
- `room/places.py rights RAM`, `refs START END`; `room/tasks.py RAM`.
- `emulator/python.sh room/survey.py map|drive|movie|wifi|watch NAME [flash|card|test] [seed]`: 2 to 6 minutes, `watch` much longer. `room/build.sh`, then `emulator/python.sh room/try.py`: 1 minute.
- `tests/test_room.py`: 12 tests, 3 seconds; they use what the runs left in `work/`.
- In the movie and Wi-Fi runs the registers of two devices without a model were replaced by plain memory with a "ready" bit.
