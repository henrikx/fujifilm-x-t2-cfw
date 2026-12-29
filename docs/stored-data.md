# What the camera stores, and what our changes do to it

**No sign that our changes can damage or reset stored data.** With all three patches (`afmode/`, `menu/`, `arm/`) a real power-off in the emulator wrote the same two records as the original firmware: the counters and the main settings. In the settings only the bytes meant to differ did. Both our version and the original start from that flash without a reset, and store again.
Three things to know:
- **The factory adjustments of the body (`0x3840000`-`0x3a3ffff`) exist once.** No second copy and no sum over them was found [R]. None of our code goes near them.
- **The camera resets itself in some cases, patched or not:** no valid settings record, no valid C1-C7 record, or a bad 16-byte head in the power chip. One damaged store is enough: with C1-C7 unreadable, the ordinary settings were reset too [E].
- Our bytes do reach flash, at power-off or standby. A first try without that: see "Memory only".

Marks: [R] read in the code, [E] run in the emulator, [I] inferred, [A] assumed. The results here are not from a camera. On one X-T2 with 4.41 the unlocked build keeps the choices after switching off, and the original firmware then starts with the settings as before. Sources: [FX] [xt2-fx-secondary-menu](https://github.com/wyjyyayy/xt2-fx-secondary-menu), [OF] [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools). Scripts: `store/`, tests: `tests/test_stored_data.py`.

## The flash, 64 MB
From the firmware's own table at `0xf7ecc4` (blocks of 64 KB) [R]. "Two halves": records are added one after another, and a half is erased only when the newest record is in the other one.

| from - to | what | written when, by | protection | unique? |
|---|---|---|---|---|
| `0x0000000`-`0x00bffff` | loader, start area | update `0xce5edc` | none found | no |
| `0x00c0000`-`0x331ffff` | firmware. Default adjustments at `0x0c0000`; "complete" mark at `0x331001e` | update, service commands | mark erased first, written last | no |
| `0x3320000`-`0x381ffff` | correction data of up to 20 lenses, 4 blocks each | a lens is registered, `0xc8ee98` | - | the camera asks the lens again [I] |
| `0x3820000`-`0x383ffff` | list of those lenses, 0xa08 bytes | same | mark `0xabc123f9`; if wrong, an empty list | no |
| `0x3840000`-`0x3d5ffff` | **factory adjustments**, 2 MB used (to `0x3a3ffff`); `+0xc0000` probably the map of bad pixels [I] | factory, service, update (all 2 MB rewritten, `0x15cd358`, see below), probably pixel mapping `0x1677498` [I], first start of a new body `0xd0c778` [I] | only the mark `0xaa55` at +0x202. If wrong: defaults from the firmware, in RAM only | **yes, one copy** |
| `0x3d60000`-`0x3d9ffff` | error log, 16-byte entries | power-off | two halves, check byte | history |
| `0x3da0000`-`0x3ddffff` | counters, first use date, shutter count [I]; 0x60 bytes | every power-off | two halves, sum | history |
| `0x3de0000`-`0x3e1ffff` | **main settings**, 0x1000 bytes | power-off, standby, reset; only if a byte differs | two halves of 16, repairs one wrong bit, else the record before | yours |
| `0x3e20000`-`0x3e5ffff` | **C1-C7** and their names | **at once** when one is changed; reset | the same | yours |
| `0x3e60000`-`0x3edffff` | hang log, only if switched on | after a hang | - | no |
| `0x3ee0000`-`0x3f1ffff` | last GPS position | new position; reset erases it | two halves | no |
| `0x3f20000`-`0x3f5ffff` | Wi-Fi and computer names and keys | power-off, if changed | two halves, highest number, no sum | yours |
| `0x3f60000`-`0x3ffffff` | nobody found | - | - | unknown |

Not in flash: date and time, and the 16-byte head of the settings (registers `0x50`-`0x5f`) are in the power chip. Whether they survive a long time without battery is [A].
[OF] calls `0x3320000` calibration. The code that writes it is the lens task, with 20 places [R].

## Who can erase or write flash
- Only two functions send the commands: write `0xc5a63c` and erase `0xc5aedc` [R]. The controller (`0xfff14000`) is touched only at `0xc5b090`-`0xc5befc`.
- **Stored data:** write `0xce3da4`, erase `0xce3f28`. Both refuse blocks below `0x332`, the firmware [R]: they compare with `0x331` and give back `0xffffffe2` when the block is not above it (`0xce3dd0`-`0xce3dd8` in the first, `0xce3f48`-`0xce3f50` in the second; a search for the number `0x332` finds nothing). Everything in the table from `0x3320000` on goes through them.
- **Firmware blocks:** write `0xce3d40`, erase `0xce457c`. Reached only from the update (`0x16f9190`) and service commands (`0x15cc0f8`, `0x15e6e20`) [R].
- **The update can rewrite the adjustments** [R]. After the firmware's blocks are written the updater `0x16f9190` calls `0x15cd358`, and if bit 0 or 1 of the word at `0x1c75d08` is set that goes on: `0xce3960`, `0xce3934` with offset 0 and length `0x200000`, `0xce67f0` (adds the store's first block, `0x384`, from `0xf7ed34`), `0xce3e0c`, and there `0xce3da4`, the write function. There is no direct call from the updater's side to the write function, so a look at its callers alone misses it. It is made from the old content: the first `0x4a000` bytes are copied, defaults set, and listed ranges copied back. Who sets the two bits was not found, so whether every update does it is not known.
- **Full reset** `0xce92fc`: at start (cases above), the menu's reset, service commands, after an update, and at power-off if a flag is set (`0x14d9024`; this fits the "OFF resets in service mode" of [OF] [I]). It changes settings, C1-C7 and GPS, not the adjustments.
- Searched: direct calls, address words and address pairs in the three large segments, the kernel, the loader. The loader has its own driver; no erase or write with an address was seen in it.
- **Can be missed:** addresses worked out at run time, function pointers set in RAM, code not taken apart, the power chip's own program.

## What our changes store
| change | in the stored settings | at |
|---|---|---|
| `afmode/` | nine bytes, C's own AF mode | record +0x7d4 (settings +0x6e0) |
| `menu/` | one byte, choice of tracking. Its second byte (+0xd01) stays 0 in flash [E] | record +0xdf4 (settings +0xd00) |
| `menu/`, long file | one byte, ULTRATRACK (AF-S) chosen: 1 | record +0xdf6 (settings +0xd02) |
| `menu/page.S`, long file | one byte, AF-S ON RELEASE: 0, 2 or 4. `store/try_store.py release` | settings +0xd03 |
| `arm/` | nothing. Reads the choice; state in RAM `0x1aa9100` | - |

- Same keys, original against ours: the main record differs at settings +0x133 (ALL now belongs to S only, as meant), +0x6e0, +0x6e3, +0x6e6 and +0xd00, nowhere else [E].
- Both versions sent the same commands: 16 page writes at `0x3da0000` and 16 at `0x3de1000`. No erase, none to the firmware blocks [E].
- Adjustments, C1-C7, lens data, network and log were filled with test values and stayed the same [E].
- We don't change the record's size, its writer or its checks. The firmware makes the check values over our bytes too.

## The proof: stored, off, on again
**Way used:** the firmware's own power-off, by the power switch: playback, then the switch's bit in the power chip and its line. It runs `0x14d9024` (counters), `0x16f3ff8` -> `0xceaee4` -> `0xce8bb8` (settings), network, and lets go of its own power. Flash and chip registers are then put into a new camera (`store/kept.py`).

| start from the flash stored with our version | result [E] |
|---|---|
| our version | normal, no reset, nothing written; settings and C1-C7 the same; C 5, S 2, M 0, choice kept |
| our version, off again | second record at `0x3de2000`, good; only counters and settings changed |
| **original firmware** | normal, no reset, nothing written; it ignores our bytes (C has the mode of S) |
| original, a setting changed, off | second record good; our bytes still there |
| our version after that | normal; our choices still there |

| damage to the flash | with and without our patches: the same [E] |
|---|---|
| one bit of the newest settings record | repaired |
| newest settings record (two bits) | the record before is used |
| all settings records | full reset, C1-C7 too; new records written |
| C1-C7 records | full reset, ordinary settings too |

In every case the adjustments, lens data, network and log stayed the same.
Record store alone (`tests/test_stored_data.py`, firmware code in Unicorn): over 32 records the half with the newest one is never erased, and power lost at any command leaves the old record readable.

**Not shown:**
- A bad head in the power chip: the emulator always supplies a good one. The code then resets the settings [R].
- Power-off from the shooting view doesn't finish in the emulator, not in 90 s of its time either, and the same with Fujifilm's firmware: neither calls the writer, neither sends the flash a command. So it says nothing about ours; the runs switch off from playback. Standby was only read: the same writer.
- Real flash timing, and a battery failing in the middle of a write on a camera.
- C1-C7 saved by hand with our version: run in the emulator with the long build, good ([ultratrack-af-s.md](../ultratrack/docs/ultratrack-af-s.md), "Stored") [E].

## Again with the joined file from the card
`ALL_BUILT=work/all emulator/python.sh store/try_store.py make|control|starts|damaged|shooting`. The tables above are with our three patches put in one by one.
- `make`, `control`, `starts`, `damaged`: no failed check. Choices, C1 to C7 and all settings kept; Fujifilm's firmware starts normally afterwards and leaves our bytes; damage is handled the same with and without ours; nothing written to the firmware or the adjustments.
- A start like this puts one line into the camera's error log (code `0x50f01c`), Fujifilm's own firmware started the same way the identical one.
- The same on the flash of a used camera, whose next record goes to the other half of the store and erases it: no reset, the choice kept, adjustments and C1 to C7 the same byte for byte.
- Repeat it on each version that is to be used without the write lock.

## Memory only, for a first try
**Not built: it is more than a few lines.** The settings exist three times: in use `0x119287c`, as confirmed `0x1193fa0`, undo `0xffd0a0`. The firmware copies them as a whole, and our bytes go along. No free place that is copied but not stored was found: +0xe84 on holds other data, and the last 0xac bytes (+0x1678) are filled at start [R].

What it would take:
- 3 x 10 bytes in the page `arm/` uses for its state (up to `0x1aaa000`; the end must stay free in `arm/movement.ld`). Zero at start: the page is zero filling in the firmware [R].
- `afmode/`: `NEW` to that place, one row per copy.
- `menu/`: `choice` and `on_entry` there, no more `read_stored`/`write_stored`, and in `hook_leave` (`0xbbc924`) the copying of our row that the firmware now does for us.
- `arm/`: read the choice there (now `0x119357c`).
- Test: a power-off after which the record has zeros at +0x7d4..+0x7dc and +0xdf4.

What the user loses: at every power-on C starts with the AF mode of S, and tracking is Fuji's until chosen again. The mode of S and M is still stored, as always.

**Cheaper, with the present code:** settings are written only at power-off and standby [R]. With auto power-off OFF, and the **battery out instead of the switch**, nothing chosen in that session reaches flash, ours or the camera's. Don't change C1-C7 in it, as they are written at once. If our bytes are stored after all, the original ignores them [E], and a full reset clears them [R].

## Backup
**What is needed:** all 64 MB, `0x0000000`-`0x3ffffff`. If only part can be had: **`0x3840000`-`0x3d5ffff` first**, then `0x3d60000`-`0x3ffffff`, then `0x3320000`-`0x383ffff`. The firmware blocks are in Fujifilm's update.

**A good one:**
1. Two reads the same, with a restart between. Counters and settings (`0x3da0000`, `0x3de0000`) may differ if it was switched off in between.
2. Length exactly 67,108,864 bytes; not all 0x00 or 0xff, and no 512 KB piece equal to another unless erased.
3. `0xaaaa` at `0x331001e`; firmware blocks equal to the 4.41 update.
4. `0xaa55` at `0x3840202`, and `0x3840000` on **not** equal to the defaults at `0x0c0000`. There is no sum over it, so the two equal reads are the only proof.
5. Newest settings and C1-C7 records pass their checks (`store/records.py`), and your own settings are recognisable.

**Ways to read it, by the reference projects:**
| way | risk |
|---|---|
| USB in service mode, the firmware's own reader, 512 KB at a time [OF]. Done on an X-H1; its notes give 64 MB in 17 s. | needs a reset guard and a debug switch set in RAM first. **OFF there resets the settings**; battery out is the way out, "not yet been exercised". Don't store "debug mode": that writes to flash |
| code started from the card that copies flash to a card | none seen for the X-T2; it would be new code of ours, and card writing is a risk to the card |
| "USB RAW CONV./BACKUP RESTORE" | harmless, but only settings: **no adjustments**. Useful as well |

A backup is of use only with a way to write it back. None was found for the adjustments of an X-T2; the service code can (`0x15d4ffc`) [R], untried.

## Unknown
- What `0x3f60000`-`0x3ffffff` holds, and whether a used body has anything there.
- Whether the power chip loses the head after a long time without battery. If so the camera resets its settings, with or without us.
- Whether a used body has something at our ten places. The defaults and the emulator have zeros.
