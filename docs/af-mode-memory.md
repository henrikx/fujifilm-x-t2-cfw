# AF-S and AF-C each with their own AF mode (X-T2 4.41)

The builds with and without the write lock have been tried on one X-T2 with 4.41; everything on this page is from the emulator. It works there, chosen with the camera's own menu and focus switch. It is in the builds of `all/`.
Marks: [R] read from the code, [E] measured in the whole firmware in the emulator, [U] the firmware's own functions in Unicorn, [I] assumed.

## How it is today
- **One AF mode for S and C.** Setting 0x232 (`UI_SETP_FOCUS`): 2 single point, 3 zone, 0 Wide/Tracking [E]; the code also knows 1 and 6, which the menu does not offer [R, E].
- **ALL is a flag of its own**, setting 0x23e (`AFALL_FLG`). Which mode is active inside ALL is a third setting, 0x235 (`AFALL_FOCUS`), so ALL itself does not write 0x232 [R]. But the cursor writes every mode it passes: from single point down to ALL leaves 0x232 at 0, as in the original firmware [E].
- Each of the three exists three times: camera level, 90 and 270 degrees. The last two are for STORE AF MODE BY ORIENTATION [R].
- Sizes: 0x340 and 0x346 (zone), within ALL 0x343 and 0x349. Point: 0x338, 0x339. All shared by S and C [R].
- Movie has its own AF mode, 0x238 [R]. It stays shared and is not touched.
- The recording side gets switch and mode as one number, `eFocusMode` at `0x119f2bc`, made by `0xc1cd5c` from the switch and the three settings [R, E]:

| | Wide/Tracking | single point | zone |
|---|---|---|---|
| S | 1 | 2 | 3 |
| C | 5 | 6 | 7 |

  M is 0. The same number ends up at +0xa5 of the settings records at `0x10cd5e0` [E]. So "Wide/Tracking" is one entry in the menu, but 1 (Wide) in S and 5 (Tracking) in C. The follower ran in a press at 5 and not in S with ALL [E]. All four menu entries can be chosen in S; single point, zone and Wide/Tracking were chosen in C [E].
- Those two records are not two settings but the newest and the one before, written in turn [E].

## What happens when the switch is turned
- **The firmware does react while on** [E]. The comment in `emulator/camera.py` ("reads them once, at power-on") is wrong: change GPIO bank 10 pins 9 and 10 and everything follows within the 1 s looked at.
- The switch is three keys, 0x17 S, 0x18 C, 0x19 M. `0xc1b8c8` gives the present one, and also handles the focus lock setting and remote control [R]. After a change, task 1 runs `0xc1dc08`, which works out mode, sizes and the rest anew from the settings [R, E].
- Read: `0xb510b8`, table of code addresses at `0xbeb9c4`. Write: `0xb51098`, table at `0xbbd764`. No other code touching these nine bytes was found [R].

## Recommended: choose the byte when it is read or written
There is nothing to save or restore on a turn. Reading or writing one of the nine settings looks at the switch: in C it uses a byte of its own, in S and M the byte the firmware always had. Because the firmware works everything out anew on a turn, screen, menu and AF task follow by themselves.

Better than copying values at the turn: no moment with the wrong value, nothing to do at power-on if the switch was turned while the camera was off, and no second place that must know about the change.

What the user would notice:
- Before the first choice, both have the mode the camera had. The first change in S leaves C with the old one.
- M has the mode of S, also when coming from C. Today M keeps whatever was chosen last.
- Reset of the shooting menu sets both to single point [U for the settings; the menu entry itself was not used].
- With the original firmware back on the camera, the mode of S counts for both; the extra bytes are ignored [R].

**The patch** (`afmode/`): 542 bytes of code at `0xbce864` (676 there), in place of the firmware's own code that writes 0x232 to 0x234, plus 18 words in the two tables. Lost: the debug log lines "[BACKUP]" for the nine settings.
It uses **no** free code space, so it does not collide with `arm/` or a menu change. The code must be in the main segment: the settings are read from 131 ms on, and a first try at `0x13d4d00` was overwritten when it was put there at 130.7 ms. On a real camera, code there might not be loaded in time [I].

## Where the value is
- **Nine bytes at +0x6e0 to +0x6e8 of the stored settings** (working copy `0x119287c`, stored copy `0x122064c`), as value + 1; 0 means never chosen. Taken by this change. The menu change (`menu/`) uses +0xd00, +0xd01 and code at `0x13d4c80`: no overlap. All three patches run together in `menu/try_together.py` (`docs/menu.md`).
- Free: settings with a byte of their own end at +0x6bc, a text field at +0x6c1. From +0x6c2 to +0xe43 no access and no address was found in the three large segments, and the defaults and a running camera have zeros there [R, E]. Not seen: an address worked out at run time. A used camera could hold something else there; a value over 7 counts as never chosen, but 1 to 7 would be believed.
- Stored: everything below +0xe84 goes to the stored copy on each change [R, E], and the flash writer `0xce8bb8` copies that block whole, 0xe74 bytes [R]. The flash check value is made by the writer over the block [I, from the catalogue's description]. Written at power-off and read back after a restart [E]: `stored-data.md`.
- **Settings restored from a computer** (`0xbf5564`) end at +0x6c4, before our nine bytes: S gets its mode from the backup, C keeps the one it had [R].
- Defaults: a full reset copies the block at `0xf98000`, zeros at our place, so "never chosen" [R].
- C1 to C7: not affected. Their values are chosen by a bank number that the code for these settings does not look at [R].

**Memory only instead:** the same code with the nine bytes elsewhere. Then after each power-on C starts with the mode of S, and the user would have to choose Tracking again. It avoids any trace in the stored settings, so it is the safer one for a first try on a camera. The stored one adds little risk by itself: same writer, same block, same moments, only bytes that were zero.

## AF point and zone size
Left shared. To remember them too: 18 more bytes (0x338, 0x339, 0x340, 0x343, 0x346, 0x349, each for three orientations) in the same way. The point is also moved by the stick and touch and may be kept elsewhere for that; this was not looked into. Sharing the point is probably what one wants: turning the switch does not move the frame.

## Shown in the emulator
`afmode/run.py turn`: ALL chosen in S and Wide/Tracking in C, turned back and forth three times, through M, list left with BACK, zone chosen in C: 17 of 17 checks (mode number and the newest settings record, number `[0x10c2fe0]`). The original with the same keys fails 5: S has lost ALL.
`afmode/run.py power-on`: started with both stored and the switch in S, C and M: 5 of 5. The bytes were put into the stored copy in memory before it is first read, not into flash.
Turned while the list of AF modes is open: the mode follows, and the choice goes to the new position; the list is drawn anew with the cursor on its mode (`menu/try_together.py`).
Pictures: `work/emu-out/afmode-5-S-menu.png` (ALL), `afmode-7-C-menu.png` (Wide/Tracking), the same with `original-`, `afmode-power-on-*.png`.
Tests: `work/venv/bin/python -m pytest -q afmode` after `afmode/build.sh`, 11 passed.

## Not checked
- STORE AF MODE BY ORIENTATION on (only the settings, in Unicorn); the Q menu, a function button for AF mode, movie, playback, focus lock, remote control over USB or Wi-Fi, saving settings to a computer.
- Turning the switch during a half press or a series.
- At power-on in C the first readings come before the keys are known and give the mode of S; it was right once the screen was up. Nothing was seen to be written in that time.

