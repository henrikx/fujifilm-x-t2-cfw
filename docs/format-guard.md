# FORMAT stops once at the card the camera was started from (mods/formatguard/)

Firmware 4.41. [E] seen in the emulated camera with the image of a card, [R] only read in the code, [U] run in Unicorn, [I] concluded. It works on one X-T2 (30 December 2026); what is said below about single ways of formatting is as marked.

**What it does:** the first press on SLOT 1 formats nothing and opens nothing. Over the list stands THIS CARD STARTS OUR PROGRAM. / FORMAT TAKES IT AWAY. / PRESS AGAIN TO FORMAT ANYWAY. A second press, 0.4 s or more after the first and with the text drawn in between, opens Fujifilm's own question, and all goes on as ever. BACK, a half press, another row, the menu closed: the first press is forgotten. After CANCEL or BACK in the question it takes two presses again. SLOT 2 is untouched.

## The ways to format

| way | what the firmware does | with us |
|---|---|---|
| menu, USER SETTING, FORMAT, by RIGHT or MENU/OK | list `0xebbf60` (SLOT 1, SLOT 2; property 0x47), event 0x31 of the menus, `0x14a8edc` opens the question [E] | stopped in front of the question [E] |
| delete held, front dial pressed (pin 0-13) | opens the same list [E] | the same [E] |
| a computer's FormatStore over USB (`0x1595eac`, `0x1587124`): formats both cards | `0xced7e8` [R] | slot 1 refused at the order, with an error as answer; slot 2 formatted [the order by itself E, the rest R] |
| a program that steers the camera (property 0xd17f, `0x14c6ea4`) | the menus' order without a question [R] | refused; the program is told that it is done, as the firmware passes no error on there [R] |
| a service command over USB (`0x15d5788`) | `0xced7e8` [R] | refused, and it too is told that it is done [R] |

- **All orders meet in `0xced7e8`(then(error), drive)**, the only caller of the driver's function for it (+0xb8 of its table, `0x966124`) [R]. The menu's order comes there 1.4 s after OK, and before anything is written [E]. Our hook lets it through only while a question that was opened by a second press is being answered. The refusal calls `then(1)` at once, as the driver itself does when it can't begin [R].
- **MY MENU is not a way:** USER SETTING, where FORMAT is, is greyed out when choosing its items [E].
- There is no override from a computer: it has the files at hand anyway.
- **A card that is not formatted:** the camera only says CARD NOT INITIALIZED and asks nothing by itself [E]. That one then formats it with the menu, and that the guard lets it through, is read, not seen: the message took the menu key in the emulated camera [R]. Such a card is another card, so nothing is stopped.

## Which card is ours
Each card has a number from its maker (CID). The firmware reads it into `0xff9140` (slot 2: `0xff9340`) with command 2 each time a card is taken into use (`0xc68750`), the only place that sends this command to a memory card [R]; no card can be used without it. We note it at the first drawings after the start and compare at each press and order.
- Why this and not an event "card changed": the same card out and in again is still ours, another one never is, and a change while the camera sleeps is seen too. Why not look for our files: that has to be asked of the task for files, and waited for.
- **Not ours any more** once an order for slot 1 went through: our files are gone, and FORMAT is as Fuji's until the next start. That also holds if the format failed.
- If our files were deleted in a computer meanwhile, the stop still comes once. Two cards with the same number (some false ones) count as one. A card without any number is never stopped.
- A card changed within the first half second or so after the start, before the first drawing, would be taken for ours [I].

## After the override
The camera goes on until it is switched off: a photo on the empty card, and the log (`mods/log/`) makes its file anew [E]. The log is the only part of the usual build that uses the card after the start; it opens its file by name each time, and drops it after an error (`card-log.md`). At the next start the camera has only Fuji's functions, or doesn't start if it is told to start from the card.

## The mod
- `formatguard.c`: when to stop, when to forget; `test.c` was written first. `ours.c`: all on core 0. `on_question` in the menus' task, by the pointer at `0x1954af0`; `on_drawn` in the ui's task; `on_order` in the task that formats. Each word of the state has one writer. Nothing waits, nothing of the firmware's is written.
- What is on the screen comes from the menus' state (`0x1c2c4b0`: 3 a list, 10 the question, 11 at work), not from the number of the screen: the same on the screen and in the viewfinder.
- `0x24bbf4c`, with which `mods/startwarn/` asks for a new drawing, does nothing in the menus [E]; `0x152ce24`(0x407) does, as after CANCEL.
- The end of a drawing is `mods/startwarn/`'s hook. Ours stands in for it and calls its function first, so this mod needs that one.
- **Room:** 1,088 bytes at `0x21cc0`-`0x22100`, in front of `menu/page.S`, 1,020 of code used and 40 of memory; three rows more in the table of changes (1,776 bytes, 1,824 locked, of 2,048). It takes nothing from the follower. 3,104 bytes to the loader's stacks stay empty (`room.md`).
- **Building:** `LONG_FILE=1 MODS="iso highlight zebra log startwarn formatguard" all/build.sh`, and ` wifi` behind it for the Wi-Fi mod too. Without the word every byte of the file is as before.
- **Tests:** `tests/test_formatguard.py`; `emulator/formatguard.py` with its cases.

## Not known
- [R] only: a card changed while the camera is on. The emulated camera doesn't notice when a card is taken out or put in; another card was tried by changing its number in memory. Its slot 2 doesn't exist either.
- HDMI, the orders over USB and Wi-Fi from their beginning, waking from sleep.
