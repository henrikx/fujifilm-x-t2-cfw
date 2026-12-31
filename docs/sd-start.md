# Autostart: the start from the card without buttons

> **Thanks to [FujiMod](https://fujimod.com) for the work they have put into SD boot.** This builds on it: the idea, the way through block 0 of the flash, the reading of the card before any firmware runs, and the form of `FFAUTO.BIN` are theirs. Their public tools: [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools).

> **This part writes to the camera's flash, and it stays there.** It is the only part of this repository that does; everything else is gone when the battery and the card are out. An earlier version is in use on **one** X-T2 with firmware 4.41. This version has not run on a camera yet. The backup, the rescue card and the check below are there so that a camera that does not start can be brought back, but on a camera that has not been proven: it may fail, and the factory adjustments can't be written back from the backup. Read "Before installing" to the end. You do it at your own risk.

**What Autostart is for:** with our card in, the camera starts our file when it is switched on, without the dial and Fn1. Without the card, or with any doubt about it, it starts Fujifilm's firmware as before. It is a convenience: the start with the buttons does the same and writes nothing.

**State, 27 December 2026: this starter and these card programs have never run on a camera.** They were written anew and have run in the model and the emulator only. The earlier starter and its cards did run, on one camera: backup taken, rescue card started, check card good, installed, five starts without a card and starts with an ordinary 128 GB card as before, our card started by itself, Fn1 held gave Fujifilm's firmware. **Not tried on a camera with either:** `remove`, power lost while it writes, a repair, our files on a large exFAT card, a camera with another boot ROM.

**The [helper](../helper/README.md) can lead through all of this,** as an optional part of its own: the same cards, in the order below, each step opened only by the proof of the one before. That part has been through its tests and a pretend camera only, never a real one. What it does in its own way: it recommends a second memory card, so that the rescue card can be kept, but one is enough: then the next cards are written over the rescue card once it has started on this camera, and if the camera goes dark, the helper makes it again on the same card. Where 64 KB or more in a row of the adjustments are empty, `ff` or `00`, wherever that begins, or all 32 KB of one reading of the copy card, it asks for a second copy after the battery was out, and goes on only if all 2 MB of the adjustments are the same in both and the user says yes to what is left of doubt. (`backup.py`, ASK FIRST, counts whole 4 KB only.) That the battery was out it can't see: it relies on the user's word. After the lamp of `install` and `remove` it waits 30 s and has the user read the letters in the menu, because orange and green look alike to many. If the menu opens, nothing is being written: the program works in the task that opens the menu, and never while the menu is open. And it has one picture taken with each card, to know that it is the same camera. It has no way to Fujifilm's update.

**The source of all of it is here,** in `sdstart/`. To build it you need Fujifilm's update file, and for the tests the boot ROM (see Tests).

**What is different in ours:**
- One single bit of block 0 is changed, in another word, so that a write that is cut off leaves either the old start or the new one. Nothing is erased.
- The starter lies in the empty 64 KB behind the camera's loader. Fujifilm's own copy loop runs to its end first.
- The card is read word by word, without DMA, and no function of the boot ROM is called.
- Every wait has a limit, and the card slot is put back as it was before Fujifilm's firmware starts.
- `check` and `install` first compare the camera's boot ROM with the one we know, and refuse any other.

[E] run in the emulator or the ROM model, [R] read in the code, [C] seen on the camera, with the earlier starter and its cards, [A] assumed.

## Before installing
**All four, in this order. If one is missing, don't install.**
1. **A verified backup** of the whole flash: card `1-backup`, then `work/venv/bin/python sdstart/backup.py FLASH1.BIN FLASH2.BIN` says GOOD. With GOOD BUT ASK FIRST parts of the adjustments are empty, which may be right or a failed reading: understand it first. Keep the files in two places, and private. Nobody has shown how to write the factory adjustments back on an X-T2: the backup tells what was there, it is not a repair.
2. **The rescue card has started on this camera.** With English menus AF MODE is called RESCUE. With `FWUP0010.DAT` (4.41) on it too, and DISP/BACK held besides the other two, the screen says RESCUE UPGRADE. Don't press OK there. AF MODE or FIRMWARE UPGRADE means that the card has not started.
3. **The check card is good:** one green blink every 4 s, and `RESULT.TXT` has `FLASH: STOCK`, `BOOT ROM: KNOWN` and `CARD: FILE ACCEPTED`. Red, one second on and one off, is another boot ROM: stop, with that one the camera may stay dark after `install`, and `remove` does not help.
4. **A full battery,** no USB cable, and hands off while the lamp is orange.

**What can't be undone:** the written pages stay written. `remove` clears one more bit, and the camera then always starts as from Fujifilm, but the starter's bytes and the bit in block 0 remain, and `install` refuses to run again. Only Fujifilm's update brings the first blocks back, and it goes through **the factory adjustments, `0x3840000`-`0x3a3ffff`, which exist once, in this camera** (see "Fujifilm's update").

**Then:** `4-install`, started with the buttons. Orange, then steady green. No lamp after some seconds: press any button once, as the work begins when the screen has something to do. Off, and the check card must give two green blinks. Take it out afterwards: it starts by itself too now. Start five times without a card, then with an ordinary one, and only then with `6-daily`.

**Dark afterwards?** Wait 15 s. Battery out, card out, again. Then hold only Fn1 while switching on. Then the rescue card with the buttons. Don't try the update first.

**Another version of our files on the daily card:** always all three together. `FFAUTO.BIN` has the length and the sum of its own `ffboot.bin`; with that of another version the starter refuses our file and Fujifilm's firmware starts, without a word. So:
```sh
python3 card/folder.py make work/all-long NEW_FOLDER      # ffboot.bin, ffsys.bin and the FFAUTO.BIN that belongs to them
python3 card/folder.py check NEW_FOLDER                   # and once more with the folder of the card, after copying
```

**Never start Fujifilm's update with a card in the camera that has `FFAUTO.BIN` on it.**

## What changes in flash, in this order
| step | where | from | to |
|---|---|---|---|
| 1 | `0x30000`-`0x30dcf`, 14 pages, in 64 KB that are empty | `ff` | the starter |
| 2 | **one bit** in the word at `0x38` of block 0 | `e3a0e000`, `mov lr, #0` | `e1a0e000`, `mov lr, r0` |
| `remove` | one bit in the word at `0x30000` | `ea000010` | `ea000000` |

Each step is read back as right before the next. Bits are only cleared, **nothing is ever erased** by our programs, and they write nowhere else, also not among the factory adjustments [E].

**Why this bit:** block 0 copies the camera's loader from flash `0x20000`-`0x2ffff` to address 0, then `mov lr, #0` and `bx lr` go there. After the loop `r0` is where it stopped reading, `0xf0030000`: always, whatever memory held [E]. With the bit cleared the same `bx lr` goes to flash `0x30000`, the starter. The loop itself is unchanged and aligned. At the starter's first instruction processor, devices and all memory are as at a stock start's jump to the loader, but for `lr` [E].

**Core 1, the condition:** block 0 has a way for the second core too, `0x20` -> `0x34` -> `wfi` at `0x4c` -> `0x38`, with `r0` = 1. In stock it then goes to address 0; with the bit cleared to address 1, which is Thumb code and wrong: probably dark, and `remove` does not help [E]. **The ROM that we know never sends core 1 there:** it sleeps in the ROM at `0x28c` and, when woken, goes straight to address 0 (literal at `0x344`), without a look at flash [E]. So the bit is right only with that ROM, and `check` and `install` ask for it: the CRC-32 of the 32 KB at `0xfff00000`, `9aa8eacf`, computed twice, before the camera's loader has run. The ROM has jumped from these very addresses a moment before, MMU and data cache are off, and that is recorded and required too. Zeros, `ff`, one changed bit, a second reading that differs, an MMU that is on or a look that never ran: each means another ROM, nothing written [E]. `remove` does not ask.

**No half way in the model is dark:** until step 2 nobody runs step 1. In step 2 the bit reads as before or as cleared, and both start; the word is run once a start, so also a bit that reads differently each time gives one of two whole starts [E]. **What that does not cover:** the model tears only the bits being written. Macronix says that data may be corrupted if the power goes during a write. Step 2 is one write to page `0x000`, which also holds the first start code: damage there would be dark, and then only the button start helps. So: full battery, hands off. Such a write takes 0.25 ms (Macronix MX25L51245G, at most 0.75, in older sheets 4) or 0.12 ms (Micron MT25QL512, at most 1.8) by the data sheets. The camera tried has the Micron [C].

**How a start goes:** ROM, block 0, its copy loop, starter at `0x30000`. The starter reads `FFAUTO.BIN` (mark, length, CRC-32) and `ffboot.bin` from slot 1 and, if all fits, puts `ffboot.bin` over the loader at address 0. Otherwise it goes to the loader; if anything of a file was read to memory by then, it first copies the loader there once more, as the loop did, and clears the rest. After `remove` it goes to it at once. Fn1 or the rear dial held: always the camera's own start. No wait is without a limit: reading the card ends after 4 s. If the clock it counts by stops, the wait ends at once. The sum over the file, and after a refused file the clearing of what was loaded and a new copy of the loader, come on top; how fast the camera fetches code from flash is not known, perhaps 1-3 s more [A]. So wait 15 s before calling it dark.

## The search for the bit (`sdstart/search.py`)
99 words of block 0 are run and 11 more loaded as addresses or numbers, together 1,173 bits that are 1; 401 words are settings for memory and devices, 1,295 bits. Every one was cleared by itself, and the model went on from the ROM's jump into block 0 with all 64 MB of flash in place. Six lead to flash that is empty today, also with other contents of all memory and registers:

| word | cleared | goes to | |
|---|---|---|---|
| `0x38` | `e1a0e000` `mov lr, r0` | `0x30000` | **chosen**: loader copied, all devices set, the plainest instruction |
| `0x38` | `e380e000` `orr lr, r0, #0` | `0x30000` | as good |
| `0x38` | `e2a0e000` `adc lr, r0, #0` | `0x30000`, Thumb | depends on the carry flag too |
| `0x1d8` | `1a7ffffb` | `0x20001cc` | after the first 32 bytes of the loop; the starter would have to copy the rest; between Fujifilm's own data |
| `0x180`, `0x1b8` | `1a7ffffb`, `ea7ffff8` | `0x2000174`, `0x20001a0` | before memory and timer are set up: refused |

The literal at `0x20c` with `f0000000` copies flash 0 to address 0 and runs `ffffffff` there, the word the ROM needs as it is: refused. **Two bits in a row**, the first one changing nothing (459 bits): 638,010 pairs tried. The new ways they give either leave block 0 before memory is set up (to `0x2000xxx`), or need two writes to come to the same `0x30000` (`0x4c` and `0x30`). So no second write to block 0 is worth it.

| | bits in block 0 | pages of block 0 written | states between that are dark | else |
|---|---|---|---|---|
| **`0x38`, now** | 1 | 1 | none in the model | an earlier starter behind this bit worked on the camera [C]; this one has never been on one |
| `0x1c0` + `0x210`, before | 1 + 9 | 2 | none in the model | UNPREDICTABLE at every power-on: 16 loads over a 4 KB boundary, which ARM forbids with the MMU off |

## Facts, checked in our own files
- Block 0 of 4.41: `0xba0` bytes used, then empty to `0x20000`. Behind the loader `0x30000`-`0x5ffff` is empty in Fujifilm's file, and up to `0x3ffff` it was in the camera [C]; `check` says it for yours. Code and memory settings, **nothing of one single camera** seen in it; it is in the public update.
- **Nobody reads `0x38` or the starter's place as data:** ROM and block 0 with a hook on every read, normal start, button start, with and without a card [E]. The firmware reads only `0x0`-`0x17` and `0xa10`-`0xb9f`, also with menu, a picture, playback and switching off [E]. A wake from standby that resets the processor is the same start; whether it does is decided by the power chip [A].
- **No access that ARM leaves open** (ARM DDI 0406C, rules for Strongly-ordered memory: all aligned, no load or store of several words over a 4 KB boundary), from block 0's first instruction to the loader or our file [E]. The same test finds the 16 of the former way.
- After the starter, processor, devices and all 16 MB of the modelled memory are as after a stock start [E]. Only if a file from the card was read and refused, 1 MB behind the loader holds zeros. Left behind: rests in the processor's inner memory, `0xfff0d000`-`0xfff0d7ff`, our buffers and stack.
- Card slot: switch `0xa0004` (register `0xfff0c294`, bit 4) [R]. The lamp's pins are others: green `0xa000c`, red `0xa000b` [R].
- Writers in 4.41 [R]: `0xc5a63c` erases by itself when a bit would have to be set, so it is not used. We call the page loop below it, `0xc59ee4`, one page at a time, inside Fujifilm's own lock.

**Our daily card** started this way finds flash, memory and caches as the camera's own loader does; only the card's pins and clock differ [E]. It takes the rest of the firmware from flash.

## The cards (`sdstart/build.sh`; all in `work/sdstart/`)
| folder | start | writes to flash | lamp when done |
|---|---|---|---|
| `1-backup` | buttons | nothing | works: orange blinking. Done: green, 1 s on, 1 s off |
| `2-rescue` | buttons | nothing by itself | none; an ordinary camera |
| `3-check` | buttons | nothing | green blinks every 4 s: 1 stock, 2 installed, 3 removed, 4 half. Red, fast: not known. **Red, 1 s on, 1 s off: another boot ROM, stop.** Then `RESULT.TXT` on the card |
| `4-install` | buttons | **starter, then the one bit** | orange, then steady green |
| `6-daily` | by itself | nothing | none; the AF MODE list has our name |
| `7-remove` | buttons | **one bit** | green with a short gap every 2 s |

Errors in 4 and 7: red steady = refused, nothing written. Red blinking = failed after a write was tried. Green and red in turn = battery too low, nothing written (the test of Fujifilm's own update). **Orange that stays more than 30 s: Fujifilm's page writer hangs; don't switch off.** Backup: red blinking = the card is full or does not answer. AF MODE in the English menu shows the same in letters (`C:`, `I:`, `R:`, `B:`). A text file on each card has its name.

| `check` | when |
|---|---|
| stock | no step begun, or a write that changed no bit |
| half (4 blinks) | any step half done, or a bit of ours that reads differently each time. The camera starts; `install` finishes all of them [E] |
| installed, removed | as it says |
| not known (red) | anything else, also a byte of Fujifilm's that reads differently |

- **`RESULT.TXT`**, written by `check` when the lamp has its answer, with the function that `1-backup` uses:
  - what is in flash, and the two sums of the ROM;
  - **a dry run of the starter:** the same bytes as go to flash read the card in slot 1, from memory, before the camera's loader has run. `FILE ACCEPTED` or not, and the time in ms by the ROM's own time limit. Nothing is started, and no flash command is sent [E]. The card has an `FFAUTO.BIN` for this. **Not the same as a real start:** the ROM has had the card on already, the code comes from memory and not from flash, and the two keys are not asked;
  - the maker of the flash chip, `20` Micron or `C2` Macronix, as the loader read it. The protection bits are nowhere in memory, so they are not shown; we don't ask the chip ourselves.
- **`install`** finishes an interrupted one. It refuses anything unknown, also another change of block 0 or a starter in another place, another boot ROM (steady red, `I:ROM?`), and `removed`: that would need an erase.
- **`remove`** also works on `half`, e.g. if a bit of the starter has become weak. Then only four words of ours are run: `0x38` and the first, third and fourth at `0x30000`. The bit at `0x38` stays cleared, **so `remove` does not help if code at `0x30000` can't be read or run at all**, or if core 1 comes through block 0. Then only Fujifilm's update is left, and that goes through the factory adjustments (below).
- **Rescue:** all of Fujifilm's 4.41 from the card, five words changed so that it does not fetch itself from flash. **Its mark:** with English menus AF MODE is called **RESCUE**, and the update screen says **RESCUE UPGRADE** [E, seen]. For that, one instruction leads to a short piece of ours, which changes these texts in memory only. It has started on the camera, up to RESCUE UPGRADE [C]. Starts with flash `0x0`-`0xbffff` gone, or `0x110000`-`0x22ffff`; without the part between them the screen stays dark [E].
- **Backup:** the running firmware reads all 64 MB twice and writes `FLASH1.BIN` and `FLASH2.BIN` with its own file functions; `sdstart/backup.py` compares them. Took a few minutes on the camera [C]. It is **private**: the camera's own data. Nobody has shown a way to write the adjustments back on an X-T2.

## Proven in the emulator
- **Power-on** (`sdstart/start.py`): 50 cards and faults, among them no card, no or wrong `FFAUTO.BIN`, cut file, one wrong bit, read errors, a card that stops answering. Each doubt ends in the camera's own start. 400 cards changed at random: our file whole, or the camera's own start.
- **Power cut** behind and in the middle of each step, 456 starts with and without a card: **none dark in the model**.
- **Programs** (`sdstart/try_sdstart.py`): on stock, installed, removed, half and unknown states; with another boot ROM; after a power cut in every step; bits that read differently each time; what other methods leave; low battery; writing or reading that fails. The list of all flash commands is exactly the pages above, and no erase.
- **Backup** (`sdstart/try_backup.py`): both files are all of flash; a full card is reported, and so is a reading that says it failed. `backup.py` says it aloud if 64 KB or more of the adjustments are empty.
- **Fujifilm's update** (`sdstart/try_update.py`), 4.41 over 4.41: the first 256 KB are stock again, with the starter in place, and also from the rescue card with the first 768 KB of flash gone.

## Fujifilm's update: only as repair
**Every update of Fujifilm goes through all 2 MB of the factory adjustments, `0x3840000`-`0x3a3ffff`, of which the camera has the only copy,** and erases and writes again each 64 KB that comes out different [E, R]. How much depends on the camera's data: always `0x3840000` and most from `0x3910000` on; in one of our runs also `0x3850000`-`0x388ffff`, and with nonsense in place of the adjustments everything. Test marks we had put in there were gone afterwards. If the power goes there, they can be lost, and nobody has shown how to write them back. So: only if the camera does not start otherwise, with a full battery and a good backup. **Never to tidy up after `remove`**, and not to be able to install again.

## Cards larger than 32 GB
**One exFAT card, as the camera formats it, is enough** for Autostart: the starter reads exFAT, and our version takes pictures on it [E]. Two partitions work for the starter and the buttons if the FAT32 one is first [E], but no use of the second one by the firmware has been shown. The ROM's button start reads only FAT, so keep a small FAT32 card for the other programs. On a camera, the automatic start has worked with a 4 GB FAT32 card and, since 29 December 2026, with a 128 GB exFAT card (one camera, with the earlier starter). Formatting in the camera removes the start files; then it starts as from Fujifilm.

## Risks, by weight
1. **Something in real electronics the model does not have**, at every power-on from then on, also without a card: timing of the slot's switch, supply and lines, cards that behave oddly. Expected at worst: 4 s more. A fault in the starter itself would show as a dark camera; then the button start should help: with block 0 all `00` or all `ff` the ROM starts from the card without reading it, **in the model only**; the camera tried has started by the buttons with healthy flash.
2. **The button start fails when it is needed**, by a worn button, slot or card. So the rescue card, with its mark, must have started first.
3. A bit of the starter that reads right today and wrong in the cold. Read back 8 times, but that is no proof. `install` and `remove` can both mend it if the button start works. Not the last bit: both answers start.
4. **An update started with our daily card in the camera.** With the locked build the updater writes nothing and still ends with the usual "done" screen [E]; with the unlocked one it was never run. `check` tells the truth. Update only from a card without `FFAUTO.BIN`.

## Still open on a camera
Real page writing cut off by a power loss; the button start with a broken block 0; a real repair by the update; `remove`; large exFAT cards with our files; the start after a night, in the cold and after standby. And all of this starter and these card programs: what was seen was the earlier one. Seen with that, on the one camera: the flash chip takes the second write to page `0x000`; the starter reads and checks a file of 200,704 bytes in 0.49 s (the check card's dry run), and the longer file of 262,144 bytes starts too, about 0.2 s later by feel.

Where each address in the starter was read: [starter-sources.md](starter-sources.md).

## Tests
`sdstart/build.sh` needs the official update file, the tests also the boot ROM. Neither is in the repository.
```sh
LONG_FILE=0 card/build.sh; LONG_FILE=1 card/build.sh; LONG_FILE=1 all/build.sh     # 6-daily takes work/all-long/, or work/$BUILD/
sdstart/build.sh
work/venv/bin/python -m pytest -q sdstart                              # needs the boot ROM too, see boot-rom/README.md
work/venv/bin/python sdstart/start.py                                  # the table of all cards and faults; last line `bad: 0`
emulator/python.sh sdstart/try_sdstart.py                              # the programs in the emulated camera; also try_backup.py, try_update.py
```
