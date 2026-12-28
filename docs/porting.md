# Porting to another camera

For somebody who can read ARM assembly and has another Fujifilm body, or another version of the X-T2's firmware. First of all the others with X-Processor Pro: X-Pro2, X-T20, X-E3, X100F, X-H1. Then other processors.

**Everything here was found on one model, the X-T2, with firmware 4.41. No other body was looked at.** A few facts about others come from other projects, and are marked so. What another firmware has at which address, and whether it has it at all, has to be found. This page says what to look for.

> **Warning.** This can damage a camera for good. The factory adjustments of a body exist once, and nobody can give them back. Read [What must never be written](#what-must-never-be-written) before anything else. The files built for the X-T2 must never be put into another camera, and a changed address must never be tried on a camera to see whether it is right.

How things are known: **[R]** read in the code, **[E]** run in the emulator of the whole camera, **[U]** a part of the firmware run alone in Unicorn, **[C]** works on the one X-T2 tried, **[I]** concluded, **[A]** assumed, **[K]** general knowledge about cameras, not checked in any firmware. (In `study/`, [C] means calculated.) No mark: it is about our own code, or advice.

The tracking without the camera: [algorithm.md](../ultratrack/docs/algorithm.md). How everything is joined: [port.md](port.md). Memory: [room.md](room.md).

Contents: [What can be taken over](#what-can-be-taken-over) · [Other bodies](#other-bodies-and-versions) · [How to find things again](#how-to-find-things-again) · [Table: start and memory](#1-start-loader-memory) · [pictures and tracker](#2-the-pictures-and-the-follower) · [focus](#3-readings-choice-of-the-point-lens) · [short scan](#4-the-short-contrast-scan) · [menu and settings](#5-menu-af-mode-settings) · [square](#6-the-square) · [lock and checks](#7-the-write-lock-and-the-checks) · [Order of work](#order-of-work) · [Limits](#what-sets-limits) · [Never written](#what-must-never-be-written) · [Checklist](#checklist)

## What can be taken over

| | parts | why |
|---|---|---|
| **as it is** | the Python in `ultratrack/sim/rebuild/`, the scenes and marks in `ultratrack/sim/`; `ultratrack/follow/ultra_press.c`, `ultra_blob.c`, `ultra_look.c`, `ultra_grown.c`, `ultra_pixels.c`, `vote.c` | they know only pictures, places and times. The condition: the same reduced pictures, 320 to 40 wide in 4:2:2, and a processor with the same instructions |
| **new numbers** | `ultra_scene.c` (black bands), `ultra_square.c` (delay of the screen), `ultra_size.c` (addresses of the lens's data), `follow.h` (addresses and structures), `hooks.S`, `follow.ld`, `all/files.py`, `card/make.py`, `square.S`, `menu.S`, `af_mode.py` | the same idea at other places |
| **to be found anew** | every address; every structure of the firmware (messages, records, plans); every free place in memory; the way of the settings | nothing says that they are the same. Check fields one by one, also in a version of the same model |
| **may not exist there** | this area mode with its follower and 13 x 7 points; the reduced pictures; a grid of 7 columns with phase detection in the middle; the switch for one box; three positions S, C, M of the focus switch; space for our code; the start from the card | see the next section |

The rules in `wait.c` are general, but the file is full of the X-T2's records. Take the rules from [algorithm.md](../ultratrack/docs/algorithm.md#12-the-focus) and `ultratrack/sim/guard.py`, and the file as an example.

If the camera has no follower that can be replaced, this port does not fit. Then a task, the pictures and a way to the focus have to be found first, and that is another project.

## Other bodies and versions

**Another version of the X-T2's firmware.** The easiest case: most functions are probably there with small differences [A]. All addresses move, structures may grow, the settings may have other free bytes. Do the whole order of work all the same.

**Other bodies with X-Processor Pro.** The same generation of processor and sensor [K]. How much of the code is shared is **not known**. Known from other projects: the X-E3 starts from a card with the rear dial and Fn1 ([fuji-xe3-custom](https://github.com/nstarinsky/fuji-xe3-custom)), and the flash of an X-H1 was read in service mode ([openfugaku-tools](https://github.com/openfugaku/openfugaku-tools)).

What to think of, all [K]:

| body | differs in |
|---|---|
| X-Pro2, X100F | an optical finder with an overlay: another way of drawing, another parallax. With the optical finder the follower may get no pictures as here |
| X100F | a lens that is built in, one focal length. The data of the lens may lie elsewhere |
| X-T20, X-E3 | a touch screen, which can move the focus point; fewer buttons, so the keys for the start may differ |
| X-H1 | a stabilised sensor: the picture moves less than the body, in a way the tracker does not know |

**Bodies with contrast detection only** (among others X-Pro1, X-E1, X-M1, X-A1 [K]). The tracking needs no phase detection, only the live pictures. The focus has to be done in another way: hold the lens, and scan a short way when the subject's size says so. Hints and pseudocode: [algorithm.md](../ultratrack/docs/algorithm.md#a-camera-with-contrast-detection-only). For such a camera section 4 below, [the short contrast scan](#4-the-short-contrast-scan), is not an extra but the heart of the port, and the columns with phase detection in section 3 do not exist. These bodies have other processors too, so the next paragraph also counts.

**Other processors.** Expect nothing: another instruction set perhaps, other loaders, signed firmware perhaps, other pictures. The Python, the scenes and the rules stay useful. The code does not.

## How to find things again

**First unpack the firmware.** On the X-T2 the update file has a header of 0x25c bytes; behind it every byte is inverted, and what comes out is the content of the flash [R]. Packed parts have a header of 20 bytes with the unpacked and the packed size. `card/make.py` (`flash()`, `unpack()`) and `tools/unpack.py` do it, `tools/decode.py` only the inverting. Where the parts are loaded: `tools/base.py` guesses the address from pointers that hit the start of strings.

| part on the X-T2 4.41 | in flash | in memory |
|---|---|---|
| memory settings, 0x800 bytes: `ffsys.bin` | `0x210` | - |
| loader, 0x10000 bytes: the start of `ffboot.bin` | `0x20000` | `0` |
| kernel | `0x60000` | `0x40000` |
| tuning values, 256 KB | `0xc0000` | through the pointer at `0x1025344` |
| main part, packed | `0x230000` | `0xb51000` |
| recording side: focus, follower | `0x440000` | `0x13d4000` |
| menus and screen | `0x820000` | `0x24b7000` |

**Then the good anchors, the best first:**

1. **Numbers of tuning values.** The firmware asks for them by number: `0xce35e4(id)` gives a byte, `0xce35f4(id)` 16 bits [R]. The numbers stand as constants in the code. Find these two small functions (they are called from everywhere with a constant), list all calls with their number, and compare the lists of both firmwares. Whether the numbers are the same in another body is [A]; try it first, it would save most of the work.
2. **Message numbers and tasks.** The follower's task is 0x50, the task of the live pictures 0x3e. Messages: 0x1655, 0x1656, 0x1657, 0x1658, 0x163e, 0x161a to 0x3e, 0x174a to 0x50, 0xb2 to the focus task. They stand in tables beside the addresses of their handlers (the follower's: `0x1aa8540`) [R].
3. **Numbers of the arithmetic.** 70, 80 and 165 with a factor of 0.64 make the focus points; 0x159c is the size of a record, 100 of them in a ring; 0x24d820 is the follower's working memory [R].
4. **Strings.** There are few near the focus. Useful: `UI_SETP_FOCUS` (setting 0x232), `AFALL_FLG` (0x23e), `AFALL_FOCUS` (0x235), `[BACKUP]` near the settings, `Reccf_DetectExeInfo_` near the kind of shot, `MODE_AF_RESULT_OK` near the results [R]. A trap: `TSK_TRACKING` is about the brightness of the screen, and the `recbf...MatchTemplate` names belong to photo processing [R].
5. **What calls what.** A chain found at one end gives the next link. `tools/fw.py` lists calls, jumps and pointers of all parts; `tools/fn.py` and `tools/cq.py` read a decompiler's output that you make yourself.

**How sure is a find?** Never one sign alone. Take it as found when what it does, who calls it and which constants it uses all agree, and when a run in Unicorn gives the expected result. Write down for each address how you know it. A wrong hook is found in Unicorn in minutes, and on a camera by a frozen screen.

## The tables

"Where in our code" is where the number stands. "To check" is the least that must be shown before it is used.

### 1. Start, loader, memory

| what | X-T2 4.41 | where in our code | how to recognise it | to check |
|---|---|---|---|---|
| start from the card | rear dial pressed + Fn1 at power-on, slot 1; the processor's ROM loads `ffboot.bin` to address 0 and `ffsys.bin` [E, C] | - | not in the update file: it is in the processor. Other keys for other bodies are likely | the stop file `work/card/first/` made for your body: dark, nothing else. Read [card-test.md](card-test.md) first |
| length of the file | 0x31000 bytes tried [C]; 0x40000 at most, the kernel starts there | `card/make.py` `SIZE` | the loader's address for the kernel | emulator |
| memory settings | flash `0x210`, 0x800 bytes | `card/make.py` `MEMORY`, `FFSYS_SHA` | block 0 of the flash uses the same bytes at every start (code at `0x164`) [R] | **take them from your body's own firmware, never from another.** Wrong ones can keep the memory from working |
| loader: first instruction | word at `0x20` leads to `0x100` | `VECTOR`, `FIRST` in `card/make.py` | the reset vector | every old word is compared before it is changed |
| loader: hook | `0x69c`: all parts are unpacked, none has run, MMU off | `CALL` in `card/make.py`; `all/early.S` | behind the calls that unpack the parts, before the jump into the kernel | [E]: at the first instruction of the firmware all changes are there |
| second core | waits until the word `0xe974` is 0 | `RELEASED` in `card/starter.S` | the loader sets it to 0 after wiping the reason for the start, before it wakes core 1 (`0x584`) | `card/try_card.py early`: 24 moments. **Too early, and the settings in flash are reset** [E] |
| sums | whole file (last word); main part `0x045f12d1`, 0x45f35c bytes | `IMAGE_SUM`, `MAIN_SUM`, `MAIN_END` in `card/starter.S`; `MAIN_LEN` in `card/make.py` | our own sum: h = 31 h + word | a build for another version must not start |
| free place for code | `0x21100`-`0x31000`, behind the loader's stacks (`0x210a0`) | `all/early.ld`, `ultratrack/follow/follow.ld`, `ultratrack/square/square.ld`, `STACKS_END` in `all/files.py` | nothing uses it: no pointer, no write | the two proofs in [room.md](room.md): `room/places.py refs`, `room/survey.py`. **Both, for your firmware** |
| free working memory | `0x170000`-`0x1e0000`; what is free changes with the firmware | `STATE`, `OURS`, `ULTRA` in `ultratrack/follow/follow.ld`; `WORK` in `all/early.ld` | above the kernel's first free address (`0x16c014`), below the icons (`0x1e0000`) [R] | the same two proofs. It is full of rubbish at the start: clear it |
| second segment is loaded | `0xcf7514` | `CODE_LOADED` in `all/files.py` | the instruction that keeps the result behind the call that loads it | old word; the hook runs before anything of the segment does |
| menus are loaded | `0xcf75bc` | `UI_LOADED` | the same for the third | the same |
| a bridge | two words at `0x13d4f00`, in the empty end of a header page | `BRIDGE` in `all/files.py` | from the menus our code is too far for a jump (32 MB) | that the page is empty and can be run |
| empty the caches | data `0xcf20d0`, instructions `0x58f9c`, one range `0x58f84` | `all/early.ld`; `flush_cache` in `ultratrack/follow/hooks.S` | loops over the cache lines with `mcr p15`, c7 | read each: the emulator has no caches, so a mistake is not seen there |
| rights of the pages | table in [room.md](room.md) | `tests/rights.py` | page table made at `0x58868` [R]; read it from a running emulator with `room/places.py rights` | the Unicorn tests use **your** table. A read below `0x4000` or a write to a read-only page stops the camera for good [E] |
| reports of a crash | handler `0x57bc4`, a loop without end | - | the exception vectors | the emulator run stops there |

### 2. The pictures and the follower

| what | X-T2 4.41 | where in our code | how to recognise it | to check |
|---|---|---|---|---|
| reduced pictures | 320, 160, 80, 40 wide, 4:3, 4:2:2 (Y0 Y1 Cb Cr); addresses at +0x24, +0x28, +0x2c, +0x30 of the message | `struct message` in `ultratrack/follow/follow.h`; `open_pictures()` in `ultra.c` | `0x187d5b8` orders them in one job (`0x18bd370`); `0x1883a08` puts them into message 0x174a [R] | draw them from an emulator run. Colour order, first row, rows per line. An address can be 0 |
| time of the picture | +0x44 of the message, ms | `struct message` | compared with the time of the measurement later | grows with the pictures; the same clock as the record's |
| shape and black bands | rows of 480: 27 above and below at 3:2, 60 at 16:9; 1:1: also columns 107 to 532 of 640 | `open_pyramid()` in `ultra_scene.c`, `open_picture()` in `picture.c`, `picture_shape()` in `follow.h`; `BAND`, `SIDE` in Python | the start handler `0x1893670` has 0x1b and 0x1aa as constants [R] | one picture per shape. A band that is one row off is a still edge in every frame |
| how often | about 60 a second, 97 on the finder in the faster modes, 30, 20, 10 in low light; one that comes while the follower is busy is dropped [R] | nothing is fixed; all by ms | table of rates `0x19e820c`; `0x1871cbc` works it out | [frame-rate.md](../ultratrack/docs/study/frame-rate.md). Not measured on a camera |
| follower's copy of the message | `0x1c6dc00`; shape at +0x14 | `MESSAGE`, `picture_shape()` | the handler of 0x174a copies its payload there first | write down all of its fields from the code that sends it (`0x189fd2c`) |
| follower's state | `0x1c759dc`; the area it reports `0x1c75c74`; task state `0x1aaf2fc`, 2: following | `FOLLOWER`, `AREAS`, `TASK_STATE`, `GIVE_UP` | the main search takes both as arguments | the fields score, start, lost are read and written as expected in Unicorn |
| kind of a start | 2 for Wide/Tracking, +0x41 | `WIDE_TRACKING` | area mode 5 becomes 2, 7 becomes 3 (`0x1883a08`) | a start in each area mode |
| the switch for movies | drive dial 0x2c at `0x119f25c`, flag `0x1cfb269` | `movie()` in `choose.c` | the flag makes every second picture be skipped | in a movie nothing of ours runs |

**The hooks of the follower.** All in `FOLLOWER` in `all/files.py`, with the old word; the code in `ultratrack/follow/hooks.S`.

| at | instead of | ours | what it is for, and how to find it |
|---|---|---|---|
| `0x189d91c` | an instruction in the middle of the search `0x189d77c` | `hook_search` | before the original's search; it can be left out. The search's comparison is easy to know: sums of (256 + p) x (2049 + sum of the 8 neighbours), p against the mean of the place (`0x18952b4`) [R]. One caller, `0x18945b0` |
| `0x189e1e0` | an instruction where all ways through the search end | `hook_searched` | our score and place are written here |
| `0x1894648` | the call that sends the result | `hook_result` | the area for the camera; "given up" becomes "no match" |
| `0x18936b8` | the call that copies the start message (`0x18928b0`) | `on_start` | the start of a press, or after a focus scan |
| `0x1885260` | the call that copies message 0x1655 (`0x1875228`) | `on_press` | a new press. The handler of 0x1655 in the table of task 0x3e |
| `0x18853bc` | the same call in the handler of 0x1658 | `hook_rescan` | a new start is asked for after a scan |

In the middle of a function every register can be in use, the flags and the vector registers too. `hooks.S` says for each place what is free. That has to be read again for each firmware, also when the function looks the same.

**The vector unit** is off in a task until its first use. In the emulator a first use in Thumb code ended in a crash, so ours is in ARM code (`wake_vectors`) [E].

### 3. Readings, choice of the point, lens

| what | X-T2 4.41 | where in our code | how to recognise it | to check |
|---|---|---|---|---|
| grid | 13 columns, 7 rows; a point is 44.8 of 640 px; its middle is (70 column + 80) x 0.64, (70 row + 165) x 0.64 [R] | `COLUMNS`, `LAST_ROW`, `column_of()` in `wait.c`; `REACH` in `ultra_press.c` and `press.py` is half a point | `0x18b1010` flags the point under the follower, `0x17be594` rounds to it | every point there and back again |
| columns with phase detection | 3 to 9 | `PHASE_FIRST`, `PHASE_LAST` | the request asks for phase detection only with the window's middle inside | read the check, don't take it from advertisements |
| window | 5 x 5 points, its middle at least 2 points from the edge; in 1:1 in columns 4 to 8 [R] | `POINTS`, `SIDE` | tuning value 0x5b8d; `0x17be840` | with the follower at each edge |
| record | 0x159c bytes, 100 in a ring at `0x1b569b4`, index `0x1b569aa`; got with `0x18b4ff8(i)` | `struct record`, `INDEX`, `record_at` in `wait.c` | the ring is filled with 0xff before use (`0x18b505c`) | every field below |
| fields of the record | kind +4 (6 half press in AF-C, 2 burst, above 6 by contrast), area mode +9, points +0xa, window +0x12, aperture +0x20, zoom step +0x22, **depth of field +0x30**, clock +0x38, lens +0x3c, follower's place +0xa8 and its frame +0xac, status +0xb0, time +0xb8 | the same, with checks at build time | who fills them: `0x177081c`; who copies the follower's result: `0x17b0828` | fill a record in Unicorn with the original and look |
| a point | from +0xc4, 0x68 bytes each, 25: quality (0, 1 usable, 2 not), distance at +2, larger is nearer | `struct point`, `BAD` | the choice skips quality 2 | larger is nearer: turn the lens in the emulator, or read the conversion |
| outcome | from +0x1560: has a distance +0x11, distance for the lens +0x12, measured once +0x2b, goes on by phase +0x2c | `struct outcome` | read by `0x177081c` after the tracker | each value there is |
| choice of the point | `0x18b14d4` | `hook_choose`, `on_choose()` | scores 200, 85, 48 with tuning values 0x506x; the largest wins | a refused point is never chosen; with none left the lens stays |
| prediction | `0x18b8918`, called at `0x18ae18c` | `on_track()` | the main function of the ring | behind it the outcome is complete |
| window's middle | `0x17be840`, called at `0x17aee20` | `on_window()` | see window | the camera does not go over to contrast at the side |
| results | `0x1769a44`, called at `0x17728a4` and `0x176db0c` | `on_result()` | +2 of its argument: 0 in focus, 2 not; +4 the place of the lens | shutter with focus priority |
| kind of the request | `0x1731c44`: 8 half press in AF-C, not the first; 9 between pictures of a quick burst | `request_kind`, `HALF_PRESS`, `BETWEEN` | `0x17338ec` makes kind 8 of a request that goes on | log the kinds of a press, a burst, AF-ON |
| the sensor stage's own pick | `0x1d150c0` | `PICK` | used in place of the outcome for records of kind 0 | only quick bursts |
| lens now | `0xd489e8`, `0x11830a6` | `lens_now`, `LENS_NOW` | - | moves with the lens |
| lens at infinity | `0xd1ce48(zoom step, 0)` | `AT_INFINITY` in `follow.h` | reads the data of the lens | a lens at infinity gives nearly it |
| a unit of the lens in the picture | `0xd1e390`, 1/100 um, 0xffff: not known | `IN_PICTURE` in `ultra_size.c` | the depth of field is made with it (`0xd1e4a4`) | **it differs from lens to lens.** One number for all was wrong here |
| focal length | id 0x1a2134 + 2 x zoom step, 1/10 mm | `FOCAL_LENGTH` in `ultra_size.c` | a table of the lens's data | two lenses, a zoom at both ends |
| depth of field | the record's own; one is 17.3 um of defocus at f/2 | all of `wait.c` counts in it | `0xd1e418`, `0xd1e4a4` | goes with the aperture |

All pointers that lead to these can be 0 in some case. One such pointer has already frozen a camera ([testing.md](testing.md)).

### 4. The short contrast scan

Leave it out of a first port to a camera with phase detection. Without it the focus is held at the side, but a subject that comes nearer there is not found again.

| what | X-T2 4.41 | where in our code | how to recognise it |
|---|---|---|---|
| plan of a scan | `0x1808f58` makes it, called at `0x17b72f0`; the plan at `0x1b31870` | `on_plan()`, `struct plan` | called again at the end of every scan in the same request; kind 3 ends it |
| running scan | pointer at `0x1c27840`; **0 in a request that does not scan** | `SCAN` | - |
| phase detection next | byte `0x1c27830` | `PHASE_NEXT` | set when several scans had their peak in one place (`0x1767f9c`) |
| speed, range, movement | `0xd1d608`, `0x180119c`, `0x18013a4` | `slowest`, `keep_in_range`, `plan_movement` | called while the plan is made |
| to the lens's units | `0xd1f0b0` | `in_lens_units` | the best focus moves with the aperture |
| the points of a scan | record +0xdc, 20 bytes each | `CANDIDATES` | written by `0x176b530` |
| contrast of each picture | log behind the pointer at `0x1c2794c`, 7 x 7 blocks | `CONTRAST` | that it is the filter wanted was seen in the emulator only [E] |
| lens at each picture | `0x1cf5b5c` | `LENS_AT` | written by the motor driver, `0x183ebf8` |

More in [short-search.md](../ultratrack/docs/study/short-search.md). A plan the motor driver does not like leaves a request without an end: the focus task waits for a lens that was never sent off [R].

### 5. Menu, AF mode, settings

| what | X-T2 4.41 | where in our code | how to recognise it | to check |
|---|---|---|---|---|
| lists of the AF mode | property 0x232, four nodes: `0xea72c4`, `0xea7884`, `0xee5a10`, `0xeb1844` | `LISTS` in `menu/patches.py` | nodes of 24 bytes with the property's number at +2; the values 2, 3, 0, 7 | that there are no more; all ways in [menu.md](menu.md) |
| rows and values | `0xebdcb4`, 48 bytes a row; values `0xec94e0` | the same | end marks 0x7ffffffe and 0xffffffff | the row at the end is really not read |
| available, current, chosen, effect, left | `0x15579ec`, `0x15568d8`, `0x154b700`, `0x1551584`, `0xbbc924` | `HOOKS` in `menu/patches.py`, `menu/menu.S` | called with the property's number | `tests/test_menu.py` against the original |
| text | getter `0x2759098`; message 0xc61 is borrowed | `TEXT_ID` in `menu.S` | table of the language, 8 bytes a message | **0xc61 is for cameras with an optical finder** (its text says so). On an X-Pro2 or X100F it is probably in use: take another |
| focus switch | `0xc1b8c8`: 0x17 S, 0x18 C, 0x19 M | `AF_C` in `menu.S` | three keys | a body may have it elsewhere or as a menu |
| area mode | 5 is Wide/Tracking in AF-C, 1 Wide in AF-S; +0xa5 of the settings at `0x10cd5e0` | `AREA_WIDE` in `wait.c`, `AREA_MODE` in `choose.c`, `square.S` | `0xc1cd5c` makes one number of switch and mode | all modes in S and C |
| AF mode per switch position | code at `0xbce864`, tables `0xbeb9c4` and `0xbbd764`, nine bytes at +0x6e0 of the settings | `afmode/af_mode.py` | the tables hold a function per setting number | [af-mode-memory.md](af-mode-memory.md). This part can be left out |
| our choice | byte +0xd00 of the settings, `0x119357c`; note +0xd01 | `CHOICE` in `menu/patches.py`, `choose.c`; `menu.S` | bytes that no property and no code uses | `tests/test_stored_data.py`: the original starts with it and does not reset. **A byte that is in use changes a setting of the user** |

For a first port leave the settings alone. Keep the choice in memory only, or replace the camera's entry altogether. What that takes: [stored-data.md](stored-data.md#memory-only-for-a-first-try).

### 6. The square

| what | X-T2 4.41 | where in our code | how to recognise it | to check |
|---|---|---|---|---|
| one box instead of a group | tuning value 0x1650d, five readers: `0x1769eb8`, `0x1787bb8`, `0x17af4dc`, `0x17af558`, `0x17af59c` | `hook_one_box` | calls of `0xce35e4` with that number | **don't change the value itself: it lies among the factory adjustments.** The readers are led to a word of ours |
| where it is drawn | `0x24f8df0` in `0x24f88b4` | `SQUARE` in `all/files.py`, `ultratrack/square/square.S` | the box is a rectangle on the screen already, and not drawn yet; kind 20 | rear screen, finder, all views, turned camera |
| from picture to screen | `0x24f6770` gives a point's box | `PLACE` in `square.S` | the square is put between the camera's own boxes | in all shapes of the picture |
| do the boxes move? | `0x24f772c` in `0x24f76e4` | `MOVING`, `hook_moving` | asked at the start of the drawing | half press and AF-ON |
| delay | 0.13 s assumed, 70 ms led | `LEAD` in `ultra_square.c` and `shown.py` | - | film the screen in a swing |

### 7. The write lock and the checks

| what | X-T2 4.41 | where in our code | how to recognise it | to check |
|---|---|---|---|---|
| **write lock** | stored data: write `0xce3da4`, erase `0xce3f28`; firmware blocks: write `0xce3d40`, erase `0xce457c` | `LOCKED` in `all/files.py`, `locked` in `all/early.S` | go up from the two functions that send the commands to the flash (`0xc5a63c` write, `0xc5aedc` erase) and from the registers of its controller (`0xfff14000`): **every** way must lead through what is locked [R] | emulator: change settings, switch off, no erase and no write command arrives; the flash is the same byte for byte (`all/try_lock.py`) |
| the update file | sha256 in `card/make.py` | `UPDATE_SHA` | - | another file is refused |
| old words | every changed word is compared, at the build and in the camera | `changes()` in `all/files.py`, `all/patch.c` | - | `all/try_all.py damaged`: one word is different, and nothing of ours stays |
| **which body** | the main part's sum fits 4.41 of the X-T2 only | `MAIN_SUM` | - | don't loosen it. A new body gets its own sum and its own file |

**The lock is not absolute.** It covers these four functions, and it is taken back if a later part of the firmware is not as expected. The power chip is written all the same. See [port.md](port.md#the-write-lock).

## Order of work

Don't go on before a step is shown.

| step | do | shown when |
|---|---|---|
| 0 | read [stored-data.md](stored-data.md), [testing.md](testing.md), [card-test.md](card-test.md). Think about a backup of the flash, and that no way was found to write one back for an X-T2's adjustments | you know which data your body has only once, and where |
| 1 | unpack the update, find the load addresses, make the tables above for your firmware | each address has two signs that agree, and a note how it is known |
| 2 | give up early if something essential is missing | there is a follower, its pictures, the choice of the point, free memory |
| 3 | **Unicorn:** run the original's functions with made-up data: the search, the choice, the prediction, the menu's functions | they give what you expect, and you can change their result from outside |
| 4 | change `follow.h`, `hooks.S` and the rest; first a build **without any change of behaviour**: each hook does what was there and goes back | registers, flags, stack the same as the original's, in every hook |
| 5 | the tracker beside the Python on pictures in your camera's format | equal to the bit (`tools/check "ultra scenes"`). No write outside of our memory, with your camera's page rights |
| 6 | **emulator** of the whole camera, for your body | your firmware runs there unchanged: start, menus, half press. Without that go no further |
| 7 | the start from the card alone, with one changed text (`card/`) | start, menus, playback as before; the second core at 24 moments; damaged and wrong files don't start; no command to the flash |
| 8 | the write lock | settings changed, switched off: no command to the flash, contents the same |
| 9 | everything, locked | `all/try_all.py together`, `damaged`; `ultratrack/emulator/guide.sh`: presses in a row, side and middle, bursts, AF-ON, menus |
| 10 | somebody else reads the change | |
| 11 | **camera:** the keys alone; then the stop file; then the file with one changed text | each as expected, and a normal start afterwards with all settings as before |
| 12 | **camera, locked build** | the name says that it is locked. Several days of use: pictures, playback, bursts, all shapes, low light, other lenses |
| 13 | the settings: `store/try_store.py` on the very build that is to be used | the original starts with them, no reset; damaged records are handled as before |
| 14 | **camera, without the lock** | the choice is remembered, and Fujifilm's firmware starts as before |

**Why the locked build comes first:** in step 12 the unknown things show themselves: real caches, real timing, lenses, a pointer that is 0. If the camera goes wrong then, most of it is gone with the battery out, as the firmware could not store it. Without the lock wrong settings can be kept.

**Always a way back:**
- Nothing of ours is written to the camera (but for the start by itself, [sd-start.md](sd-start.md), if you install it). Battery out, card out, and the camera's own firmware starts.
- All changes or none: if one old word is not as expected, all are taken back.
- If it freezes, take the battery out instead of switching off, so that nothing is stored.
- Each fault found on the camera becomes a test that fails with the build that had it, before it is repaired.

**If there is no emulator for your body:** the one used here is [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools). Whether it has your body has to be looked up there. Without one, steps 6 to 9 are missing, and with them everything that has kept this project from doing harm. Don't replace them by trying on a camera.

## What sets limits

| | X-T2 4.41 | what it means for you |
|---|---|---|
| **time per frame** | how much there is, is **not known**. In instructions, without vector instructions: the original's search 16.7 million at most; our C code below 15 at a press and up to 13.5 later ([ultratrack.md](../ultratrack/docs/ultratrack.md#cost)) | stay under the original's own worst frame on your body. Measure that first, with the same scenes. A picture that comes while the follower is busy is dropped [R] |
| instructions are not time | waiting for the memory is not counted, and our code at the low addresses has only the first-level cache ([room.md](room.md)) | measure on the camera if you can |
| who waits | the follower's task runs on core 1 with priority 8; eye search, face search and histogram come behind it [E] | slow code of ours delays them too |
| **code** | 52,728 bytes for the follower, 52,608 used | about 10 KB less if WIDE/TRACKING stays Fujifilm's own (`IMPROVED_WIDE=0`) |
| **working memory** | 367 KB given to UltraTrack; it uses 269 KB ([room.md](room.md)) | plan 300 KB. The count that holds is that of the linked file |
| **stack** | 6,144 bytes in the follower's task, 1,888 used | large arrays are static. Measure it: fill it with a pattern |
| memory from one frame to the next | everything of the last picture is copied into our memory | the firmware uses its picture buffers again |
| two cores | the follower and the focus task run at the same time | one writer for each word, a count written after the data, `dmb` between |

If the time is short: leave out the improved Wide/Tracking, then the parts in [Making it fast enough](../ultratrack/docs/algorithm.md#making-it-fast-enough).

## What must never be written

- **The factory adjustments.** On the X-T2 `0x3840000`-`0x3a3ffff` in flash. No second copy and no sum over them was found [R]. On another body the place differs: **find it before the first start.** It is the source of the tuning values that `0xce35e4` gives; the firmware's table of the flash (`0xf7ecc4`) names the areas [R].
- **Not their copy in memory either.** If something were to store it, it would be changed for good. That is why the five readers of 0x1650d are led elsewhere.
- **Firmware blocks and the loader** in flash. Nothing here needs to write firmware.
- **No service functions** and no stored "debug mode".
- **No PIXEL MAPPING and no firmware update** with the card in. Neither was tried, and both may write data that exist only once.
- **No settings that are not proven free.** The camera resets itself if a record of its settings is not valid.
- Don't build a flash writer "for the backup". A tool that can write is the largest danger of all.

## Checklist

```text
Body:                Firmware version:              sha256 of the update file:

FOUND (address, how known, second sign)
[ ] load addresses of all parts            [ ] header and packing of the update file
[ ] loader: hook after unpacking           [ ] loader: word that holds the second core
[ ] memory settings (ffsys) of THIS body   [ ] keys for the start from the card, and their source
[ ] places where segments 2 and 3 are loaded
[ ] cache functions                        [ ] page table, copied into tests/rights.py
[ ] free place for code: read proof        [ ] pattern proof, all uses of the camera
[ ] free working memory: read proof        [ ] pattern proof, all uses of the camera
[ ] factory adjustments: place in flash, copy in memory
[ ] flash: functions that send commands, all ways to them, the ones to lock
[ ] follower: task, messages, state, area, score, start, "given up"
[ ] pictures: addresses, format, black bands for each shape, time
[ ] grid, columns with phase detection, window
[ ] record: every field used, larger is nearer, depth of field
[ ] choice, prediction, window, result
[ ] lens: place, infinity, unit in the picture, focal length
[ ] square: one box, drawing, screen place, moving
[ ] menu: all lists, rows, text number, functions
[ ] settings: free bytes, their proof      (or: nothing stored)

SHOWN
[ ] every old word compared, at the build and in the camera
[ ] hooks without a change of behaviour: registers, flags, stack
[ ] every pointer of the firmware tested against 0, with a test for it
[ ] C equal to Python on this body's pictures
[ ] nothing written outside of our memory
[ ] instructions of the worst frame against the original's       original:        ours:
[ ] stack used:            memory used:            code used:
[ ] emulator: the original firmware alone does everything the tests ask for
[ ] emulator: start from the card, 24 moments of the second core, damaged files, another version refused
[ ] emulator: write lock, flash the same byte for byte after switching off
[ ] emulator: everything together; a changed word leaves nothing of ours
[ ] read by somebody else

CAMERA (note the date and what was seen)
[ ] settings written down, C1 to C7 too     [ ] full battery, spare card, no USB
[ ] keys alone                              [ ] stop file: dark, then a normal start
[ ] one changed text; normal start, settings as before
[ ] locked build: its name says so          [ ] days of use without a fault
[ ] store test on the build without the lock, in the emulator
[ ] build without the lock                  [ ] Fujifilm's firmware starts as before
```
