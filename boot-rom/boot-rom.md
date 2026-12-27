# The X-T2's boot ROM and the start from the card

Read: the first 32 KiB of `firmware/xt2-bootrom/rom-64k.bin` (sha256 632445259ac6..., names itself "Agate Ver1.3"), a copy that others have published; that a given X-T2 has the same ROM is assumed. The file is not here, and neither is any code from it.
**[R]** read in the ROM or in 4.41, **[E]** run with `bootrom.py`, **[A]** assumed. [OF]: [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools), [FX]: [xt2-fx-secondary-menu](https://github.com/wyjyyayy/xt2-fx-secondary-menu), [XE3]: [fuji-xe3-custom](https://github.com/nstarinsky/fuji-xe3-custom). Only what says so was seen on a camera.

## Answer
- **The wait for core 1 in `card/starter.S` fits and can't hang because of the ROM.** The ROM holds core 1 until core 0 calls it; the loader does that at `0x584`, after the word we wait for is 0 (`0x550`). [R, E]
- **Keys: rear dial press + Fn1** (on the X-T2 tried), down before the switch is turned. Two lines, read once, very early. One key alone is a normal start. [R, E]; the rear dial: shown on the camera, see 2.
- **The ROM checks nothing in the two files.** A cut or empty `ffboot.bin` is started all the same. A missing file, or a card it can't read, switches the camera off; it never falls back to flash. [R, E]
- **It has no code that erases or programs flash or fuses**, and on the card way it does not touch the flash controller. One exception by content: `ffsys.bin` holds a list of writes to any address, and nothing checks it. So that file must be exact. [R, E]
- **The card start needs nothing from the flash.** With an empty flash the ROM starts `ffboot.bin` in the same way. [R, E]

## 1. Core 1
- From reset it goes to `0x240`, switches on the interrupts by which cores call each other (`0xffff1000`, `0xffff2000`, `0xffff2004`) and sleeps in one `wfi` at `0x28c`. No other device, no key, no card. [R, E]
- Woken, it clears the call (`0xffff1f10`) and jumps to address 0. There is **no second check and no loop**: whatever wakes it, it goes. [R]
- What can wake it: only calls between cores are let through after a reset; the ROM sends none (`0xffff1f00` is never written), nor does our code. In the loader there is one place, `0x584`. [R, E] An architecture allows a `wfi` to end without reason, though; that is what our wait covers. [A]
- Tried: core 1 woken with our file in memory and `0xe974` = 1 stays in our wait; with 0 it goes on to the loader. [E]
- It is the same for a start from flash: core 1 sleeps in the same place. The fear of both cores at once, from before this was read, does not come from the ROM. [R]
- The wait hangs only if core 0 stops before `0x550`: then a dark camera is wanted.

## 2. Keys
- Register `0xfff0a000`, read **once** (`0x3b0`), right after the clocks run, before anything else. Bits 3 and 4 **both low** = card. Otherwise bits 0-2 choose: 0 = flash; other values are other kinds of memory, not wired by keys as far as we know. [R, E: one line low = flash]
- No waiting and no second look, so holding longer changes nothing for the ROM. Whether the chip notes the lines when reset ends or shows them live is not in the ROM. Either way the keys must be down when power comes. The time from the switch to that moment is unknown: hold first, then switch, let go after 1-2 seconds. [A]
- The copy has `0x18` there: both lines high, no key, as it should be in a running camera. [R]
- **Which dial: the rear one, on the X-T2 tried (both slots empty: rear dial + Fn1 stays dark, front dial + Fn1 starts normally).** So pin 0-13 is the rear dial, as on the X-T3. What follows was written before. 4.41's key table (`0xfa4d00`, 28 bytes a row) has pin 0-13 (row 10), pin 0-14 (row 28, Fn1) and pin 2-2 (row 101). [R] [OF] gives 0-13 to the **front** dial press and 2-2 to the rear one. On the X-T3 the pair 0-13 and 0-14 starts the card, and there 0-13 is the *rear* dial. [OF] So the pair is probably the same on all, and the dial on it differs by body. That fits [FX], who tried it on an X-T2: front works, rear doesn't. [OF]'s own "rear" for the X-T2 contradicts its own pin list. The step from bits 3 and 4 to pins 0-13 and 0-14 is [A].
- The wrong dial does no harm: normal start. [E]

## 3. What it does with the card
Card controller 0 (`0xfff92000`); that this is **slot 1** is from [FX]. Slot 2 and USB are never looked at. [R]
1. Fixed wait of 125 million clock cycles, start of the card (up to about 476 million cycles, probably 1 s). SDSC and SDHC. [R]
2. File system: FAT12/16/32. Either from sector 0, or in the **first** entry of an MBR partition table; its type is not looked at. **No exFAT, no GPT.** Large cards are fine if formatted as FAT32. [R; both layouts and exFAT E]
3. `ffsys.bin` from the root: at most 2,048 bytes to `0xfff0d000`. A shorter one is taken without complaint; the rest is rubbish. Then the list in it (count at 0x3c, pairs of address and value; ours has 8), then the memory settings. The normal start stops at 56 pairs, the ROM has **no limit**. [R, E]
4. `ffboot.bin`: as long as the directory says, no limit, to `0x40000000`, which is address 0 after the switch at `0xff000000`. Then a jump to 0. No sum, no signature, no mark, no length check. [R, E]

| tried | result [E] |
|---|---|
| right files; card with and without partition table | memory equal to `ffboot.bin`, all 200,704 bytes, jump to 0 |
| no key, one key | flash, card not touched |
| `ffsys.bin` or `ffboot.bin` missing, empty card, exFAT, broken cluster chain | 4 tries, then power off (`0xfff10004` = 0) |
| `ffboot.bin` cut to half | started, rubbish behind the cut: our own check at the start is needed |
| `ffboot.bin` with 0 bytes | started: **jumps into rubbish**, none of our checks is there |
| `ffsys.bin` cut to half | started with rubbish as memory settings |
| **no card in the slot** | waits for ever, power held on: dark until the battery is out |
| flash empty | keys: starts from the card; no keys: power off |

A read error is tried 4 times in all, then power off; a card that stops answering in the middle: waits for ever, dark. [R]

## 4. State at the jump
- The same from card and flash: supervisor mode, interrupts off, MMU, data and instruction cache off, stack `0xfff0de00`. [E] Memory at `0x40000000` is not cached while the file is loaded, so nothing is left behind in a cache. [R]
- No watchdog is started or fed on the card way. [R] The power is held on by `0xfff10004` = 1, on both ways. [R]
- **Differences from a start from flash** [R], where block 0 does the same work as the ROM here:
  - `0xfff0e684` of the memory controller: block 0 ends with 0x1392b, the ROM leaves the 0x1192b of `ffsys.bin` (bit 13). No later write was found, by a rough search. The copy, from a running camera, has 0x1392b. Meaning unknown.
  - If memory does not get ready, block 0 tries again with a timer (`0xfff1a000`); the ROM waits for ever, dark.
  - Pins and controller of the flash chip (`0xfff0b004`, `0xfff0c08c`, `0xfff0c090`, `0xfff14000`-) are set by the ROM only for a start from flash. After a card start the unchanged loader sets them itself. The pins: function `0xef4`, called at `0x150`, before its first use of the flash, ends with 0x02665554, 0xffff5445 and 0xffff0001, whether the registers were all zeros or all ones before. [R, E] The controller: `0xb41c`.
  - The card controller and its pins are already on.
  - A camera works all the same: ours from the card, and the reports of [FX] (X-T2), [OF] and [XE3]. Our starter itself needs none of it.
- **Nothing tells the loader** where it came from: no register, no mark. Its own word `boot_source` comes with the file, 1 in both. [R]

## 5. Lasting changes
None found on any way through the ROM: flash is read only, with read commands; the NAND and eMMC ways only read too. [R] What `ffsys.bin` can do: its list went to the flash controller in a run where we put that address in. [E] Our `ffsys.bin` is flash `0x210`-`0xa0f`, and its 8 writes are the ones of every normal start.

## 6. Wake from sleep
The ROM has one way in and no check for a wake: every reset of the processor reads the keys again, without keys it starts from flash. [R] Whether a wake is a reset, is decided outside the ROM. [OF] saw an X70 that woke without one, so the keys did nothing; hence **battery out and in before a card start**. [FX]: after sleep the X-T2 is back at the normal firmware, which fits a reset.

## 7. The way back
With block 0 or the loader broken, a card start is not affected: the ROM reads no flash before the jump. [E] Without the keys and with the mark at flash 0 broken: power off; with the mark good but the code behind it broken: whatever that code does. [R, E]
**Our `ffboot.bin` is no rescue:** its loader takes the firmware, the flash checks and the settings from flash. It helps only if nothing but the first 192 KiB is damaged. A rescue needs a file with the whole firmware, like [OF]'s; untested on an X-T2.

## For the guide
- Compare **both** files on the card with `SHA256SUMS`, after taking the card out and in. `ffsys.bin` counts as much as the other: it is used before any check of ours.
- FAT32 with an MBR or none; the files in the root; card in slot 1 **before** switching on.
- Dark does not prove that the file ran: no card, a bad card or a missing file is dark too. Off (nothing drawn, starts normally at the next try without taking the battery out) points to the ROM giving up; our stop file and "no card" need the battery out. [A for what one sees]

## Still unknown
Whether the lines are noted at reset or live, and how long after the switch; what bit 13 of `0xfff0e684` does; whether every X-T2 has this ROM.

## The runs
`work/venv/bin/python boot-rom/bootrom.py` prints the table, `boot-rom/test_bootrom.py` checks it (8 tests, skipped without the ROM). The real ROM code runs, file system and card commands included. **Our model**, made from what the ROM reads: the card controller and card (always good, at once), clocks and memory ready at once, the strap, the flash chip's own table, the core number, the cycle counter. No time, no caches, and memory works with any settings.
