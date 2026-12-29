# Choosing the tracking in the AF MODE menu

Firmware 4.41. The results are from the emulator; the builds with and without the write lock have been tried on one X-T2 with 4.41. [R] read from code, [E] measured in the emulated firmware, [A] assumed.

**Result:** a second tracking entry, "ULTRATRACK", in every AF MODE list, between WIDE/TRACKING and ALL, only while the focus switch is at C: the MENU button's list, the function
button's list and the Q menu. The rest of the firmware still gets plain Wide/Tracking; one spare byte of the stored settings says which tracking was chosen, and changes only when an entry is confirmed.
**ULTRATRACK is the default:** a camera set to Wide/Tracking by the original firmware has 0 there and comes up on ULTRATRACK in C. WIDE/TRACKING chosen by hand in C is 1 and is remembered.
The patch is 628 bytes of code and tables, 6 changed instructions, 4 changed pointers and 3 tables of the original with a row put in between. It works alone and together with `afmode/` and `arm/`.

**In AF-S, only with the long file: ULTRATRACK (AF-S)**, in the same lists while the switch is at S. It is stored as single point and a byte of its own, settings +0xd02 = 1; anything else is plain single point, so it is off until chosen, and AF-C's choice stays apart. `#if SINGLE` in `menu.S`, tests in `tests/test_menu_single.py`, what it does in [ultratrack-af-s.md](../ultratrack/docs/ultratrack-af-s.md). The table below is about C.

- `menu/menu.S`, `menu.ld`, `build.sh`, `patches.py`: the patch. `tests/test_menu.py`: each hook against the original (110 tests, Unicorn).
- `menu/try_menu.py [--stock]`, `menu/try_restart.py`: the MENU button's list, half press, playback and a start with a stored choice, in the whole firmware.
- `menu/try_together.py [--menu-only]`: the rules below with menu, function button, Q menu, dial, keys and focus switch, all three patches or this one alone; 87 checks with all patches.
- Pictures: `work/emu-out/together-*.png`, `alone-*.png` (01-11 MENU, 12-15 function button, 16-18 Q menu, 19 ALL); `menu-*.png`, `menu-stock-*.png`.

## Every way to change the AF mode
| Way | ULTRATRACK there | What it does to the choice |
|---|---|---|
| MENU button, AF MODE (`0xea7884`; `0xea72c4` is a twin) [E] | yes, in C | confirming WIDE/TRACKING or ULTRATRACK in C sets it |
| Function button ("up" in the shooting view), `0xee5a10` [E] | yes, in C | the same; OK or half press confirms, BACK does not |
| Q menu, rear dial on the field AF MODE, `0xeb1844` [E] | yes, in C; the dial passes over it in S | the same, set when the Q menu is left. **Every way out confirms there, BACK too, as in the original** |
| MY MENU [R] | yes: it copies the pointers of the list, so ours | the same |
| ALL with the rear dial, on the screen for the AF area [E] | no, has only one Wide/Tracking | none: uses the last confirmed tracking |
| AF mode by orientation [R, Unicorn] | the lists are the same, the mode is kept per orientation | one choice for all three |
| Focus switch [E] | | none |
| Remote control (`0x15057a8`, `0x1514a3c`) [R, Unicorn] | no, sends the original's values only | none |
| RESET of the shooting menu [R] | | none: the mode goes to single point |

"In C": in S and M nothing changes the choice.

## How the menu works
- **A list** is a node of 24 bytes: property number at +2, layout +0xc, values +0x10, rows +0x14. AF MODE is property **0x232**, with four nodes and no more [R, test]: see the table above. The list on screen: pointer at `0x11802c0`; it stays after the list is closed [E].
- **Values** `0xec94e0`: (2,0) (3,0) (0,0) (7,0), end 0x7ffffffe. 2 single point, 3 zone, 0 wide/tracking, 7 ALL [E].
- **Rows** `0xebdcb4`, 48 bytes each: 0, icon `0xff0006f6`..`f9`, message `0x748`, `0x749`, `0x74a`, `0xbc6`; end 0xffffffff x 12 [R]. The end row is never read, the number of rows comes from the values [R]; ALL is moved into it and the new row takes its old place. The function button's rows (`0xe8dac8`) have the title at +0, the text at +8 and the icon at +0x10; the Q menu's (`0xec286c`) only an icon at +0. The frame picture in the list is a character of the font in the text itself (0xf2dc for Wide/Tracking) [E].
- **Texts:** message number -> table of the current language (pointer `0x2a1cd74`, 8 bytes a message) -> UTF-16 text and width in per cent. Text getter `0x2759098` [R, E].
- **Available:** `0x15579ec(property, value)`; per value and exposure mode the table at `0xe7b6b4`. Value 8 is not free: it asks about the whole list [R, E].
- **Where the cursor starts:** `0x15568d8`, which gets it from `0x1552764` [E].
- **A choice:** moving the cursor already chooses. `0x154b700(property, value)` -> `0x154d2fc` (7 = ALL: property 0x23e = 1, the mode itself stays) -> `0xc27440` -> property setter `0xbbd728` [E].
- **To +0xa5:** property -> `0xc1cd5c` -> focus and AF mode in one, `0x119f2bc` (1-4, 9 in AF-S; 5-8 in AF-C) -> `0xd09450`, `0xd06290` -> message to the recording side -> `0xd3444c` -> `0xd36fdc` writes +0xa5 [E]. The two records at `0x10cd5e0` are not copies of each other: they take turns, `0x10c2fe0` says which one counts [R, E].
- **OK** copies the settings in use over the confirmed ones, **BACK** copies the confirmed ones back [E]. Both are `0xbbc924` (r0 = 0 or 1), the only code that does it [R]. A half press and the playback button with the list open confirm like OK [E]; so does turning to M, which closes the list [E].
- **Rows left out:** `0x15579ec` answers 0 or 1 for a row that can be chosen, 2 for a grey one, 3 for one that is not shown: not drawn, not counted, skipped by the cursor (`0x13dded4`, `0x13de200`) [R, E]. The firmware's own menus use 3 as well [E].
- **Turning the switch with the list open:** the firmware sends the mode of the new position as if it were chosen (message sender `0xf002` at `0x1217d78`; the cursor sends `0xf000`), then asks for all rows and the cursor again and draws the list anew [E].
- **M:** AF MODE is grey and shows MF; there is no list, and the cursor goes on to the next line [E].
- **The function button** opens its list by sending the present value as if it were chosen (`0xf000`). With a value that is not in the list the first row is taken: that was the jump to SINGLE POINT [E].
- **The Q menu** is one list of 16 fields, node `0xf9c4e0`; each field is a copy of a node such as `0xeb1844`. The dial sends the next value with `0xf000`. What is drawn for a value comes from `0x13db7bc` [E].
- **Keys in the emulator:** Q is on the same input as the selector, bounds at 14332 of the configuration; rear dial GPIO bank 1 pins 2 and 3. The earlier stop with "Unsupported sensor readout geometry" did not come up with these keys.

## The rules, and how they are kept
- **ULTRATRACK only in C:** `hook_available` answers 3 for it unless `0xc1b8c8` (the firmware's own reading of the switch) says C.
- **Only a list notes an entry:** who sent the value is at `0x1217d78`. Remote control (`0xf001`), a turn of the switch (`0xf002`) and the dial in ALL (0) are no choice.
- **Moving the cursor only notes the entry:** `hook_choose` writes 1 (WIDE/TRACKING), 2 (ULTRATRACK) or 0 (any other entry, not in C, or not from a list) to a second byte, +0xd01 of the *confirmed* settings. That one never goes to flash, but is loaded from it at power-on; anything but 1 and 2 counts as no note. The AF mode itself still follows the cursor, as in the original.
- **Confirming makes it the choice:** `hook_leave`, in front of `0xbbc924`, changes +0xd00 only if the menu is kept, the note is 1 or 2, and the switch is at C. It clears the note in any case.
- **Where the cursor stands** (`hook_current`): in C with Wide/Tracking on the noted entry, or without a note on the choice; otherwise what the original says.
- A turn drops the note: back in C the cursor is on the confirmed tracking.
- **Our value 9 stays in the lists:** `hook_current` gives it for property 0x232 only, and all four lists of that property have it. Its three callers are the two list functions and `0x153dcdc`, which only asks `0x1551584` (hooked). In all runs it never reached the conversion `0xbf5e44` or the setter `0xb51098` [E].
- The grey mark at the confirmed row and the icon behind AF MODE are right too [E, pictures]. The icon is the same for both trackings.

## Ways to offer it
| Way | Cost | Risk |
|---|---|---|
| **Another entry in the lists (recommended, built)** | 628 bytes | low: other code never sees a new value |
| Second page or switch behind WIDE/TRACKING | more: a new property with getter, setter, texts and layout. The list format has a place for a submenu [R] | middling, not tried |
| Reuse another setting, e.g. AF-C custom set 6 | least | takes something away, and the name in the menu is wrong |

**Why another entry:** it is one step like the other modes, and the choice is on screen.

**Text and icon:** the icon of Wide/Tracking is reused in all lists. The text takes the place of message `0xc61`, "LARGE INDICATORS MODE(EVF/OVF)": only a function that lists all message names has that number [R], so it looks unused on this camera [A]. The text getter returns ours for every language; the width comes from that language's own entry and is 100 % in all 35 [R], so the name is never narrowed.
In the function button's list the picture in front of the name is left out, as for the other entries there. "TRACKING (NEW)" just fits while the list slides in. A message number past the end (0xc94) crashed the firmware [E]: six more functions read the table directly.

**The Q menu has no names, only icons** (vector pictures, `0x337a90`), so a picture of our own would be needed to tell the two apart in the field. Instead the title line says ULTRATRACK in place of AF MODE (message `0x3b4`, changed only while the Q menu is the list on screen) while the cursor is on the field and it is chosen. With the cursor on another field both trackings look the same, as in the shooting view and in the MENU line.

## Where the choice is kept
**Byte +0xd00 of the settings:** 1 is WIDE/TRACKING (Fuji's tracking with our fixes) chosen by hand, anything else ULTRATRACK. We only write 0 and 1; the original leaves 0, so "nothing chosen" and "ULTRATRACK chosen" are the same. `0x119357c` in use, `0x1194ca0` confirmed, `0x122134c` the copy that goes to flash.

- **Free:** the settings are 0xe74 bytes from +0x10. All 0x47c properties were called in Unicorn: they stop at +0x6c1. Behind that is zero filling, apart from +0xe44, +0xe45 and +0xe80. At +0xd00 only the copying of the whole block touched it, during a half press [E]. Not watched in movie, Q menu, reset and Wi-Fi.
- **Written to flash:** `0xce8bb8` compares the whole page with the last one and writes if any byte differs, so the choice is included [R]. Written at power-off and read back after a restart in the emulator [E]: `stored-data.md`.
- **Power-on:** the page is copied as it is. The only checksum here covers the 16 bytes in front of the settings (`0xce9424`) [R]. With Wide/Tracking put into the page just after it was read, as the original firmware leaves it, the camera comes up on ULTRATRACK in C and follows with one square; the same after a turn from S to C, where `afmode/` takes the mode of S as long as none was chosen in C [E, `all/default.py`].
- A restart from the flash of an earlier run: `store/kept.py`.
- **Reset** copies the defaults at `0xf98000`: the byte is 0 there, so ULTRATRACK, once Wide/Tracking is chosen again [R].
- **C1-C7** are seven separate blocks of 0x100 bytes; AF mode is not in them, nor is the choice [R].
- **Stock firmware afterwards** sees Wide/Tracking and ignores the byte [R]. An update can overwrite it if it adds settings: new ones are appended after +0x6c3 [R].
- **Settings restored from a computer** (`0xbf5564`) stop before our byte [R].

**A spare value of +0xa5 is the worse way.** `0xd06290` turns anything but 1-9 into 0, 1-9 are all taken, the conversion table of the property (`0xe89294`) has 8 rows, and more than 100 functions read the mode (`0xd25f1c`). What each does with an unknown value was not gone through.

## For the follower (task 0x50)
One byte: `ldrb` from `0x119357c`, in `hook_start`, and kept for that press. Only when the AF area mode is 5. **The test must be "is 1" for WIDE/TRACKING, not "is not 0"**: with any other value the lists show ULTRATRACK. It is an ordinary address, readable by all tasks [R]; the value was right before and after a half press [E]. With the list open, a half press on an entry confirms it about 150 ms before the follower's start, and the byte was right there [E]. Reading it in task 0x50 was not built.

## Behaviour seen
- Single point, zone, wide/tracking and ALL give the same property, flag and +0xa5 as in the unchanged firmware; so does leaving with BACK [E].
- New entry confirmed in C: +0xa5 = 5, byte 0. WIDE/TRACKING confirmed in C: byte 1. Everything else leaves the choice alone: passing over, BACK, the other entries, S and M [E, test].
- **ALL** changes modes with the dial and has only one Wide/Tracking: it uses the last confirmed choice, and going through Wide/Tracking with the dial leaves it [E].
- **S and M:** the choice is kept for the next time in C. In S the entry is not in the list. Without `afmode/`, AF mode is shared by S and C, so Wide/Tracking confirmed in S is ULTRATRACK again in C if that was the last choice there.
- **RESET of the shooting menu** should set the mode to single point and leave the choice [R, not tried].

## A page of our own (2026-12-29)
`menu/page.S`, only with the long file: **ULTRATRACK**, last under AF/MF SETTING, with the row **AF-S ON RELEASE**. The value is settings +0xd03 (`0x119357f` in use): 0 MOVE POINT, 2 MOVE + FOCUS, 4 FOCUS + RETURN; 1 (STAY until version 36), 3 and the rest are MOVE POINT; what each does is in `ultratrack-af-s.md`. `HIGHEST` 2 here leaves FOCUS + RETURN out, 0, with `FOCUS_AT_RELEASE` 0 in `ultratrack/follow/single.c`, MOVE + FOCUS too: a stored value that is left out is MOVE POINT. MOVE + FOCUS + SHUTTER isn't built (`handover-on-release.md`). Beside the row the names are MOVE+FOCUS and FOCUS+RET, as there is room for ten letters.
- A list is 24 bytes: kind and property (two half words), rows on the screen, 0, the list it is in, its values, its rows. AF/MF SETTING points to tables of ours, a copy of the firmware's 16 rows and one more.
- **The ui only draws numbers it knows.** Ours has USER SETTING's, 0x44, and property 6 as that has; others didn't open or broke at OK. The shooting menu never has that number, so three places need a hook:
  - `0xbf6014` (`hook_list`), the list of a number;
  - `0x13dd5ec` (`hook_shown`): the value beside a row, which the ui asks for by the property;
  - `0x1534050` (`hook_from`): every change of what is shown passes it. BACK went out of the menu, and is turned to the tab here. **PLAY from our page hung the camera's menus until the battery is out** [E]: for 0x44 they don't ask the recording side to be ready. Out of the menu we say 0x30, as every list of AF/MF SETTING.
- After leaving the page itself with a half press the menu opens in the first row of the tab; from a list in the row it was left at.
- Pictures: `emulator/guide.py af_s_page` (`single-page-*.png`).

## Not checked
In the emulator: MY MENU, STORE AF MODE BY ORIENTATION, the first node, remote control, RESET, movie (its AF mode is property 0x238, not touched), other languages (the title of the Q menu takes the width of that language's "AF MODE"), the screen for arranging the Q menu. Writing to flash, a real camera. Focus lock and real remote control: only that the switch is read with the firmware's own function.

## Pitfalls
- The ui segment (`0x24b7000`) is loaded a second time after about 5.5 s; patches made at 0.3 s are lost there. `try_menu.py` patches at 8 s.
- A setting must be changed as `0xbeb938` does it: fetch (`0xbbc870`), change, keep (`0xbbc700`). A byte only written to the settings in use is gone at the next change of any setting.
- Our code is at `0x13d4c80`, in the page `arm/` uses. `arm/` can grow to there, no further; 268 bytes are left behind ours (`0x13d4ef4` to `0x13d5000`). No larger free space for code came up in this work.
- Pictures: after OK the original too shows the list for more than 2 s with the entry blinking, so a picture taken early looks as if the list were still open.

## For "AF mode separately for AF-S and AF-C"
- Property 0x232 is at +0x131, its ALL flag 0x23e at +0x133. With STORE AF MODE BY ORIENTATION there are three of each: `0xb52d04` picks 0x232, 0x233 or 0x234 (+0x131, +0x61b, +0x61c).
- All readers and the menu's writer in this path get the number from `0xc19d38`, so that is a natural place to pick by focus mode as well. The spare part of the settings has room for the second set.
- `0xb529cc(focus mode, AF mode)` is where the two are combined.
