# Running changed code on the X-T2 (4.41): ways, checks, risks

A study from before the first start, kept as it was: what was known, and what was not. Since then the start from the card (way B) works on one X-T2 with the **rear** dial and Fn1 ([card-test.md](card-test.md)), and the boot ROM has been read ([boot-rom.md](../boot-rom/boot-rom.md)). The rest was not tried.
Marks: **[address]** read in our 4.41 image (`L:` = address in the boot loader, flash 0x20000, which runs at 0), **[run]** computed here from the official file, **[link]** stated by that source, **[assumed]** concluded or guessed, not shown.
Sources: [FX] [xt2-fx-secondary-menu](https://github.com/wyjyyayy/xt2-fx-secondary-menu), [OF] [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools), [XE3] [fuji-xe3-custom](https://github.com/nstarinsky/fuji-xe3-custom), [FM] [fujimod.com/safety](https://fujimod.com/safety/), [FH] [fujihack](https://github.com/fujihack/fujihack).

## Answer
- **It can't be called safe today.** No neutral source shows a changed X-T2 starting from a card, and nobody shows an X-T2 being recovered.
- **A changed update file should not be used at all.** The camera would accept it, it rewrites the boot blocks too, and if the result does not start, the updater is gone with it.
- **Starting from the card writes least**: no firmware in flash, gone when the battery and card are out. For the X-T2 this rests on one author's word. It is better supported on sister models.
- Even then **settings are still written to flash**, as in normal use, by firmware with changed code in it.

## The ways
| way | written permanently | what starts it | what ends it | checked first | shown on an X-T2? |
|---|---|---|---|---|---|
| **A. Changed update file** (FWUP0010.DAT) | all firmware blocks 0-0x331 including the boot blocks, and the settings store [0xce5edc, 0xf7ecc4, 0x15cd358] | the normal update menu | only another successful update; battery out does nothing | plain sums, model, version; **no signature** [0x14dab90, run] | no. Install not run by [OF]; patched updates are reported for older models [FH] |
| **B. Start from the card** (ffboot.bin + ffsys.bin, slot 1) | no firmware [FX]; settings as in normal use [0xce8bb8, 0xce6ffc] | a dial press + Fn1 held at power-on [FX] | power off, or battery and card out [FX] | nothing known on the content [assumed] | only the author's statement [FX]; [OF] lists it as not run on X-T2 |
| **C. USB in service mode**, code put in RAM | nothing in RAM mode; the "debug mode" setting would be saved in flash [OF] | Up + full shutter press + USB at power-on [OF] | battery out. **Not the OFF switch: that resets the camera to factory settings** [OF] | a debug switch in RAM must be opened [OF] | yes for reading memory, backing up flash and short code [OF]; not for shooting or AF |
| **D. Script on the card** (`A:\DCAA\auto_act.scr`) | can change settings values [0x1701b10 -> 0xce34fc] | not found: no direct caller of the reader [0x1700e14] | not known | size up to 1 MB [0x1700e14] | no. A factory test script (keys, modes, display); no command that loads code was seen, but not all were read |
| **E. Start-up stub in flash** that looks for a card | flash block 0 [XE3] | every power-on | rewriting block 0 | - | no; X-E3 only. Power loss while writing block 0 leaves only the card start [XE3] |

## Checks
**Update file** (official 4.41: 53,543,964 bytes, header 0x25c bytes)
- Type must be 4, sizes must fit [0x15cc294]. Model code must be in the list (+4) [0x14d7050]. Version at +0x204/+0x208: older is refused, **the same is accepted** [0x14d76c0]; [OF] reads it the same way. [FH] says an older model refused the same version.
- Three checksums (+0x20c, +0x24c, +0x258), each the complement of a sum of bytes. All three were reproduced, and the parts add up to exactly the file length, so there is no signature or hidden extra [run; 0x15cf89c, 0x15cf988]. They find damage, not alteration.
- Order: battery level, file read into RAM, sums, model, version, and only then writing [0x14dab90, 0x16f9190]. **A failed check gives a message (broken, old, other model, no file) and writes nothing.**
- Writing first erases the last block (0x3310000), which holds the "complete" mark, and writes it last [0xce457c, 0xce5edc]. Then settings are set to defaults, listed ranges copied back, and 2 MB of settings rewritten [0x15cd358, 0xce38b0, 0xce3960]. Everything unique to the body (0x3320000 on, factory adjustments at 0x3840000) is outside the firmware blocks [0xf7ecc4], map in `stored-data.md`.

**At normal power-on**
- The loader reads the mark 0xaaaa at flash 0x331001e. If it is missing, it sets the ports to defaults and loops for ever: dark camera, no menu, no updater [L:0x5e8-0x644, L:0x3a0].
- It also checks fixed header words and the flash maker (Micron or Macronix) [L:0xa890-0xa8d8, L:0x48c]. **No sum or signature over the code was found in the loader.** What the processor's ROM checks was not read.

**Card start**: files of other sizes and content start with an unchanged ffsys.bin on X-T2 [FX] and X-E3 [XE3]. If true, the ROM does not check the content of ffboot.bin [assumed]. With files missing, an X-Pro2 ROM in an emulator powered off and did not fall back to flash [OF]; X-T2 not shown.

## Way B: what the author did and what is evidence
- Body: an X-T2 with 4.41, no further details. How many starts, on how many bodies: not stated. One commit (2026-12-20), no issues, no logs, photos or reports by others [FX].
- A small ffboot.bin (200,704 bytes) and the stock ffsys.bin (memory settings). It tells the loader to start the camera's own firmware from flash, hooks the loader at `0x69c`, then changes parts in RAM as each one finishes loading, after comparing a hash. If one differs it is left as it was [FX].
- Checked here: its hook places `0xcf7514`, `0xcf757c`, `0xcf75bc` hold the original words it expects. One changed part (0x13d4000) is where our patch would go. That shows the design fits 4.41, **not that it ran**.
- Keys conflict: [FX] says **front** dial press + Fn1, "verified on real hardware", and that the listed **rear** dial press is wrong for his body. [OF] lists the rear dial for the X-T2, and [XE3] uses it on the X-E3.
- Way back after a freeze: battery and card out [FX].
- Version 34 is "hardware-approved" (2026-12-18). Version 35, the one that is built, has no separate camera report. Picture data, USB and saving to custom slots were not fully checked [FX].
- Reported failures: very slow storage in slot 2, and playback of the next picture may fail. Cause given: the cache routine `0xcf20d0` is switched off. Our image shows 22 callers of it, including the flash read `0xce3e50`. Our patch relies on `0xcf20a4`, a separate routine. He also advises not saving his films to C1-C7, going back to PROVIA before power-off, and auto power-off OFF, since waking brings back the original [FX].
- So something **can** be stored: settings chosen in a changed session are saved as usual.
- Better evidence on the same processor family: card start of stock and changed firmware passed on an X-T20, stock on an X100F [OF]; several changes, including an AF speed one with no measurable gain, on an X-E3 [XE3]. These are also the authors' own records.

## The way back
| state | way back | sure? |
|---|---|---|
| Changed code only in RAM, camera frozen | battery out, card out | likely: RAM is lost [assumed]; stated by [FX] |
| Stock firmware still starts | install 4.41 over 4.41 | code allows it [0x14d76c0]; not tried on an X-T2. Not a harmless test: it rewrites the boot blocks and settings |
| Firmware does not start (interrupted or bad update) | card start from ROM, then the stock updater from there. [OF] has all parts for X-T2 | **untested on an X-T2** [OF] |
| Boot blocks damaged | the same: the ROM start does not use block 0 [XE3] | X-E3 statement, not X-T2 |
| Calibration damaged (unique per body) | only a backup of this body's own flash | no recovery of it found |
| None of this works | Fujifilm service | may be refused after modified firmware ([Fujifilm notice](https://www.fujirumors.com/fujifilm-warns-against-modified-firmware-permanent-damage-possible/)) |

## Reports of harm
- **No first-hand report was found of an X-T2 or sister model killed by changed code, nor of a damaged lens, AF motor or overheating.** Few people do this and the search was small, so this is weak comfort. Two pages could not be opened (a fredmiranda.com thread, petapixel.com), nor the Fujihack wiki.
- "Numerous" cameras bricked by writing changed firmware **through the update** [FM]; no links, models or causes given.
- Fujifilm (2026-12-14) warns of cameras that no longer start, lost pictures and permanent damage ([newsshooter](https://www.newsshooter.com/2026/12/15/fujifilm-issues-warning-about-modified-firmware-my-thoughts-on-camera-hacking/)); no case described.
- Early start-up code is called a "brick guarantee if it doesn't work" when flashed [FH].
- Freezes in RAM or card sessions: X-H1 with a helper over 64 bytes (instruction cache not refreshed), X-S20 with USB attached at start, X100VI on for over 2 minutes after a failed card load [OF]; X-E3 on Q save during RAW conversion, that change was removed [XE3].

## What a wrong AF patch could do
- Our patch only moves where the follower starts to search. It does not send anything to the lens [0x189d91c, 0x1893c84]. The result is limited to one of the 91 points [0x17be594], and stock code then drives the lens.
- Likely worst cases: focus on the wrong place, hunting, or a frozen camera [assumed]. Hunting is something the original can do too. The one wild write the review found is fixed (`ultratrack/docs/study/arm-movement.md`).
- Freeze: in live view the shutter is already open, so the sensor stays exposed as in live view, but nothing would time out. The camera stays on and warm until the battery is out [assumed]. **A frozen camera must not be left alone or pointed at the sun.**
- Freeze or battery out while a picture or the settings are being written: lost pictures, a damaged card file system or damaged settings [assumed].
- Lens motor: [FM] says changed code "potentially" can crash a lens or burn out AF motors. That needs code that commands the lens; ours does not. What limits the lens itself (end stops, current) was not found.
- **No watchdog was found** by name in our code or in [OF]'s list for this processor. There is a hang log that only records, and only if a setting is on [0x170269c, 0x17023a0]. No heat cut-off was found by text search. Neither proves that there is none.

## Still unknown, and what would answer it
Descriptions only; the owner decides. Ordered from harmless to less so.
| unknown | reading or test | risk |
|---|---|---|
| Version of this body | power on holding DISP/BACK | none |
| What the X-T2's ROM checks, and what it does with missing or damaged files | read the ROM code or run it in an emulator; needs a lawful copy | none for the camera |
| All commands of the script, and what starts it | read on from `0x1700e14` and `0x17006d0` | none |
| Does our patch work with the real cache, DMA and frame time, and in movie, playback, USB and picture taking | more in the emulator first; cache and time only on a camera. Changing code at run time also needs the read-only code page and both cores' caches handled | none in the emulator |
| Which dial starts the card, and does an X-T2 start from it at all | the smallest **unchanged** start by others, e.g. stock 4.41 from [OF], full battery, spare card, no USB | low [assumed]: no flash firmware write intended, but settings may be |
| Does the way back work | see that the stock updater can be reached in that card session, **without** installing | as above |
| A backup of this body, with its calibration | read the flash over USB in service mode (done on an X-T2 by [OF]) | factory reset if switched off by the switch; leaving by battery has "not yet been exercised" [OF] |
| Watchdog, heat, time per frame | only in a changed session on the camera | the real risk; last |

**Before a changed start could even be considered**: the backup exists and has been read back twice the same; an unchanged card start works and ends cleanly; the stock updater has been reached from it; the patch checks version and hashes and leaves everything alone if one differs; the open points in `ultratrack/docs/study/arm-movement.md` are closed. Even then it is a risk to a camera out of warranty help, not a safe operation.
