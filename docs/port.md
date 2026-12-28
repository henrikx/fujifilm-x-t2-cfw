# One build with all our patches, started from the memory card (X-T2 4.41)

**[R]** read in the code, **[E]** seen in the emulator, **[U]** run in Unicorn, **[A]** assumed.

## The build
`all/build.sh` makes `work/all/ffboot.bin` and `ffsys.bin` from the files of `card/` plus `ultratrack/follow/`, `afmode/`, `menu/` and `ultratrack/square/`, each from its own sources, only at other addresses. `card/` and `work/card/` are untouched.

| place | what |
|---|---|
| `0x24000`-`0x24200` | `card/starter.S`, not a byte changed; its sum of the file, sum of the main part, wait of the second core as in `card-test.md` |
| `0x22e00` | `all/early.S`, `all/patch.c`: puts the changes in |
| behind it | only in the locked builds: `mov r0, #0; bx lr` for the write lock, and the name ULTRATRACK TEST |
| `0x23100`-`0x23800` | the table of changes: address, old word, new word. 101 rows, 3 more with measuring, 4 more when locked; the long file locked 121; 148 fit |
| `0x23800`, `0x23b00` | menu, AF mode memory |
| `0x24200`-`0x30ff8` | follower with both trackings: 52,608 of 52,728 bytes, 120 left. Compiled without the parts of `-Os` that make this code longer (`ultratrack/follow/link.sh`), 1,800 bytes less |
| `0x3ec00`-`0x3f000` | only in the long file: the mods of `mods/` ([mods.md](mods.md)); the follower may go up to there |
| `0x3f000`-`0x3fff8` | only in the long file: the bad pixels in videos, `pixels/`, 2,616 bytes |
| `0x23d80`-`0x24000` | the one square: 504 of 640 bytes |
| `0x170000`-`0x180000` | working memory for both trackings: the choice, the last two pictures, tables for searching |
| `0x180000`-`0x184000` | the improved Wide/Tracking's own |
| `0x184000`-`0x1dfc00` | UltraTrack's own, 367 KB, of which it uses 269 ([room.md](room.md)). In the long file the last 55 KB, from `0x1d2000`, are those of `pixels/`, and 64 bytes in front of them those of `mods/iso/` |

All of it is cleared at the start. At a press only the state of the chosen tracking is (`state`, `bytes` in its `struct tracking`).

- **Why there and not at the old places:** code never has to be copied, the firmware's own code for the AF mode setting stays, and there is room.
- **Changes to the firmware:** 101 words (105 with the write lock; more in the long file) in three steps: main part in the loader (`0x69c`, after its sum was right), second code segment at `0xcf7514`, menus at `0xcf75bc`. From the menus and the ui our code is too far for one jump, so two words at `0x13d4f00` lead on to `hook_bridge`, which tells the two by the caller.
- **All or nothing:** every old word of a step is compared before the first is written. If the second or third segment is not as expected, or the firmware reports that loading it failed, all earlier changes are taken back. At those moments no menu is open and no tracking runs. For that this core's access rights are switched off for one word at a time (domain register), interrupts off.
- AF MODE stays AF MODE; the sign that it works is ULTRATRACK in the list in AF-C.

**Proven:**
- `all/try_all.py together`: all checks of `menu/try_together.py` from the card start, 0 failed, no flash command, no patched byte changed at the end [E].
- `stock`, `card`, `ours`, `compare`: shooting screen, menu, half press, switch S/M/C, playback and back the same as in a normal start, pixel for pixel, but for the list with ULTRATRACK. Two pictures differ in brightness (right after the start, and after the turn to M), by exactly as much as with the card start alone [E].
- `damaged`: a changed word in the second or third segment, or a failed load: nothing left changed, the camera starts and takes a half press, no flash command [E]; each word one by one in `tests/test_all.py` [U].
- **Not shown:** real caches; that the domain register does the same on the camera (only needed when a segment was misread).

## Which tracking runs: `ultratrack/follow/choose.c`
The byte of the menu (`0x119357c`, 1 is WIDE/TRACKING chosen by hand, anything else ULTRATRACK, so that is the default) is read at the start message of a press and holds until the next press; a start after a focus scan keeps it [U, tests].

- Each tracking is a `struct tracking` (`follow.h`) with `start`, `before`, `after`, `result` and its state: `follow.c` and `ultra.c`. UltraTrack: `ultratrack.md`.
- **For comparing, in the emulator:** `all/build.sh fuji-wide` leaves WIDE/TRACKING to Fuji's untouched tracking, `all/build.sh fuji-ultra` leaves ULTRATRACK to it; the other entry is ours. Files in `work/all-fuji-wide/`, `work/all-fuji-ultra/`. The entry left to Fuji gives the same places and scores as the original alone [U, tests].
- **Movie: the tracking is the original, untouched** (what is changed for movies: the length of 4K, below, and in the long file the list of bad pixels, `pixels/`). Known by the drive dial's code 0x2c (`0x119f25c`) or the frame task's flag `0x1cfb269`; with the dial on movie (position 7) both are set in the emulator [E]. There a half press did not start the follower at all, neither with the movie's own area mode nor with 5 written in its place [E]; that is one try, not a proof. A movie being recorded was not run.
- The memory check with the dial really on movie: both our places untouched (`room.md`).

## 4K up to 15 minutes without the battery grip: `MOVIE` in `all/files.py`
Eight words in the two tables that cut a recording's length ([recording-limit.md](recording-limit.md), section 5) point at the numbers that Full HD uses without the grip. No code, no adjustment written; the temperature warning and shutdown are not touched. `tests/test_movie_limit.py`: both functions with every mode, only 4K without the grip changes; a card with little room still ends it earlier [U]. In every build of `all/`; for a comparison use the original firmware. No long clip has been recorded on a camera with it yet.

## The write lock
The locked build is for the first tries on a camera, the unlocked one for normal use after that. Both work on one X-T2 with 4.41; without the lock the choices are remembered and the original firmware starts with the settings as before.
`all/build.sh locked` (`work/all-locked/`): the first word of the four functions through which the firmware erases and writes its flash (`0xce3da4`, `0xce3f28`, `0xce3d40`, `0xce457c`) jumps to "nothing done, all went well". As long as it is in force, **whatever is chosen is gone after a restart**, settings, C1-C7, counters and error log included.
- **In force before the firmware runs:** the four words are in the main part, changed at `0x69c`. At the first instruction of the firmware, on either core, they are there, and the second core is still in the loader then [E]. If the main part is not that of 4.41, the firmware is not started.
- **It can be taken back while the camera runs:** if the second code segment or the menus are not as expected, or their loading fails, `segment_loaded` (`all/patch.c`) puts back every changed word, the four of the lock too. Then the ordinary firmware runs and writes as always.
- **Not covered:** a normal start; the power chip (date, the 16-byte head of the settings); code that would write to flash without these four functions. The loader has a flash driver of its own; no erase or write was seen from it [E].
- **Do not use PIXEL MAPPING or a firmware update with this card in.** Neither was tried, and both may write what exists only once.
- **How to tell:** the menus say ULTRATRACK TEST. ULTRATRACK without TEST: our changes are in, without the lock. Neither: the ordinary firmware.
- **Tried** [E]: `all/try_all.py together locked`, and `all/try_lock.py`: from the flash of a used camera ULTRATRACK, WIDE/TRACKING, another setting, SHOOTING MENU RESET, OFF. It switches off by itself, asks twice to write, no command reaches the flash, which is the same byte for byte; the original starts from it as before. PIXEL MAPPING refuses in the emulator ("ensure the battery is fully charged"), so it was not tried.

## What our code writes outside of its own memory
While the camera runs. Own memory: `0x170000`-`0x1e0000`, and the square's word at `0x23d80`. All of it is gone at a normal start, but for the settings.

| address | what | who |
|---|---|---|
| `0x1c6dc48`, `0x1c6dc4c` | start place in the follower's copy of the message | `choose.c`, a start |
| `0x1c6dc42` | subject size in the same copy, to 0 | `choose.c`, a start |
| `0x1c759fc`, `0x1c75aac` (2 words) | score of the search, its start | `follow.c`; UltraTrack only the score |
| `0x1c75be8` | frames without the subject, kept at the limit, else the original gives up | `choose.c` |
| `0x1c75c74`-`0x1c75ca3` | the box for the camera, the last match | `follow.c`, `ultra.c` |
| the byte `after_frame` is given (`0x1c75891` in Unicorn) | result code: "holding" in place of "given up" | `choose.c` |
| `0x1b56748`, 25 words; in the present record: quality of the 25 points, +0x158c | refused focus points; the hold of the focus | `wait.c`, AF task |
| +0x158b of the present record, in a burst with the subject at the side | no second measurement before the picture | `wait.c`, `on_track()` |
| +0x1572 of the present record, with the subject at the side and no reading of it | the subject's last own distance: there the lens goes | `wait.c`, `on_track()` |
| the plan of a contrast scan `0x1b31870`, before its first reader; made anew for each | a short search, or staying where the lens is | `wait.c`, `on_plan()` |
| byte `0x1c27830` to 1, after a short search | the next request asks for phase detection | `wait.c`, `on_result()` |
| bytes 2 and 3 of a request's result, in the memory of `0x17727ac` or `0x176db0c`'s caller | "in focus" or not for a subject held at the side | `wait.c`, `on_result()` |
| the two words `0x17be840` is given (the window centre, in its caller's memory) | the column, 3 to 9 | `wait.c`, `on_window()` |
| the box on its way to the screen, on the ui's stack | place, size, colour | `square.S` |
| `0x119357c` | the chosen entry. **A setting: the firmware saves it with its own** | `menu.S` |
| `0x1194ca1` | the entry the cursor is on, not saved | `menu.S` |
| `0x1192f5c`-`0x1192f64` and the same in the second bank (+0x1724); nine old bytes as the firmware would (`OLD` in `af_mode.c`); `0xffd0a0`+ the same offsets | AF mode of C and of S/M. **Settings, saved by the firmware**; the last: the values for undoing | `af_mode.c` |

- And once, at the start: the words of the table (`all/patch.c`).
- For the follower a test compares every store of its code with this list, but for the loops over pixels (`test_what_it_writes_outside_of_its_own_memory`; what those write: `test_ultra_hostile.py`) [U]. The other rows are read from the code.
- `mods/iso/` writes the text of the ISO item where the firmware's own function would (`0x2262d54`, up to 6 bytes), and sends the firmware's message `0x8033` to draw it again ([iso-in-use.md](iso-in-use.md)).
- `pixels/` gives the firmware the address and the length of a list in our memory in place of the factory's: in the firmware's own note of the two lists for the sensor's unit, and for the frames of a 4K film in a copy of its order on our stack ([bad-pixels-in-video.md](../pixels/bad-pixels-in-video.md), section 5).
- No code of ours writes to flash or into the factory adjustments. In the emulator all 2 MB of their copy are compared after presses with both entries [E].

## Running
`all/build.sh` (needs `card/build.sh` before), `pytest tests/test_all.py` (21 tests, 7 s; for the locked build `ALL_BUILT=$PWD/work/all-locked` before it), `WALL_SECONDS=2400 emulator/python.sh all/try_all.py together` (about 10 minutes), `stock`, `card`, `ours`, `damaged` (2 minutes each), then `work/venv/bin/python all/try_all.py compare`.
`ultratrack/follow/build.sh`, `pytest ultratrack/tests/test_follow_arm.py` (about 10 minutes); `ultratrack/sim/follow_bench.py run FILE`, `table FILE` (about 1 hour, 3 workers); `emulator/python.sh all/turn.py card|stock NAME FRAMES` (frames: `work/emu-py/frames/`) (1 minute), `all/turn.py sheet NAME ...`; `ultratrack/sim/follow_cost.py --jobs 6` (6 minutes); `pytest ultratrack/tests/test_wait_arm.py` (4 minutes); `emulator/python.sh emulator/full_press.py 4` (1 minute); `ultratrack/sim/burst.py` (3 minutes).
