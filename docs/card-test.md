# The start from the memory card

The files of `card/` alone: they change one text in the menu and nothing else. They were made to try the start before anything of the tracking. Tried on one X-T2 with 4.41: AF TEST appeared, all settings as before.
Sources: [FX] [xt2-fx-secondary-menu](https://github.com/wyjyyayy/xt2-fx-secondary-menu), [OF] [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools), [XE3] [fuji-xe3-custom](https://github.com/nstarinsky/fuji-xe3-custom). [E] seen in the emulator, [T] shown by a test, [R] read in the code or in that source, [A] assumed.

## What the files do
Two folders, each with `ffboot.bin` (200,704 bytes), `ffsys.bin` (2,048 bytes, the same in both) and `SHA256SUMS`:
- **`work/card/first/`, the stop file, for test 1.** Both cores switch interrupts off and wait for ever. The camera's loader is not in it and no firmware is loaded, no register of a device is written, so no flash command is possible. A step between the keys alone (test 0b) and real firmware: a card and our file are in the camera, but nothing runs.
- **`work/card/`, AF TEST, for test 2.** The rest of this page is about this one.

Started from slot 1 with a dial press and Fn1, the processor should load `ffboot.bin` into memory instead of the start code in flash. The file holds the camera's own loader, which then loads the camera's own firmware from its flash as always.
One text in memory is changed: in the English menu **AF MODE** reads **AF TEST**. Nothing else differs. Battery out, and it is gone.

**Is this "dual booting"?** The same door, a smaller step. [OF] can put a whole second firmware on the card. We take the way of [FX]: the camera's own firmware from its own flash, with a small change in memory. It is the safer one: 200 KB of file instead of 46 MB, no second firmware that could disagree with the one in flash.

## What is proven, and what is not
| | |
|---|---|
| The whole start from the moment the file is in memory: loader, firmware, shooting screen, with memory full of rubbish before | [E] |
| AF TEST in the menu, also after playback; shooting screen, half press, focus switch S/M/C, playback the same as a normal start, pixel for pixel. One exception: right after the start the brightness of the empty picture goes up and down in both, and ours is about 20 ms later | [E] |
| No erase and no write command reached the emulated flash, its contents unchanged; the same in a normal start | [E], 1 minute of use, 2.5 minutes idle. The report does catch writes: with the earlier build and core 1 too early it listed 20 commands. It does not see writes to the flash chip's own settings registers; only unchanged Fujifilm code makes those |
| **The second core let go too early:** a normal start at each of 24 moments, from both cores at once to 100 ms late; AF TEST, start reason 0x10, no flash command. The earlier build fails 11 of them: 6 with a settings reset in flash, 5 with a dark screen | [E] `early` |
| The stop file: both cores in the loop, all 64 MB of memory unchanged, no flash command; a normal start (a new emulated camera) is normal | [E, T] |
| A normal start afterwards shows AF MODE | [E], a new start with the original loader |
| Another firmware version in flash, or the main part misread (single changed bits, 64 KB empty, all empty): not started. Dark, core 0 in our loop, core 1 in the loader's, no instruction of the firmware run, no flash command | [E, T] `other` |
| `ffboot.bin` with a changed bit or cut short: stops, dark screen, no write | [E, T]; not for the few bytes that do the checking |
| **The processor's ROM** (a public copy was read and run): it holds the second core until the loader calls it; loads both files with no check of their content; missing file or exFAT: power off, no fall back to flash; no card in the slot: dark for ever; no flash write found | [R, E] with our model of the card and keys. Whether every X-T2 has this same ROM is not known |
| Real caches, real memory chips, real timing | not shown: the emulator has no caches |
| **Switching off, sleep, waking up** | **Switching off was shown later**, from playback: in the emulator with the joined file ([stored-data.md](stored-data.md)), and on one X-T2. From the shooting view it doesn't finish in the emulator, with Fujifilm's firmware neither. Sleep and waking up: not shown |
| Taking a picture, movie, Wi-Fi, USB, slot 2 | not tried. Don't |
| **PIXEL MAPPING, a firmware update** | not tried. Never with this card in: both may write data that exist only once |

**Which dial:** the **rear** one with Fn1, on the camera tried; with the front one it started normally. [FX] says the front dial for his X-T2, [OF] lists the rear one, [XE3] uses the rear one on the X-E3. With the wrong keys the camera should just start normally.

## Everything our code touches
This is about the AF TEST file. Source `card/starter.S`, 0x200 bytes at 0x24000, five instructions at 0xf0. No call to any function, no register of a device, nothing in the flash window. The complete list of instructions that change something, from the listing [T]:

| when | what | where |
|---|---|---|
| before the loader | one word, "checked already" | our own part, 0x24120 |
| | that cache line written back | |
| loader finished, firmware not yet running | one instruction, the smallest hook that works | `0xce515c`, last instruction of the function that loads the texts of a language |
| | that cache line written back | |
| each time texts are loaded | the 16 bytes of "AF MODE" | `0x64fbd4` |
| | (reads: the whole file in memory, the unpacked main part, those 16 bytes; the loader's word 0xe974; the processor's core number) | |

- In the loader 7 words differ from the original: the reset vector's target, five words at 0xf0 to 0x100 (four were unused) and the call at 0x69c [T]. Its code for reading flash and starting the hardware is the original's.
- **The second core**: the loader relies on the ROM to hold core 1 back. If it came in early, core 0 would wipe the start reason core 1 had read, and the firmware would reset the settings in flash. Now core 1 waits at our first instructions until the loader's word `0xe974` is 0.
  - It is 1 in the file. Core 0 sets it to 0 at `0x550`, the only place that writes it and on every way through [T]: after the wiping (`0x144`), before it wakes core 1 (`0x584`). The loader has a wait of its own for core 1 on the same word (`0x35c`), used at another kind of start [R].
  - A core the ROM holds until `0x584` finds 0 already and doesn't wait. Core 0 doesn't wait for core 1 before `0x724`, so they can't wait for each other [R].
  - Caches: nothing in the loader switches the MMU on [R], and without it data is not cached. Were it on from the ROM, the loader's own handshakes (`0x744`, `0xa74`), plain reads of a word in the same way, would need the same to work. So we rely on nothing new.
  - If this ever failed the other way, core 1 would wait for ever: dark camera, nothing written.
- **Interrupts** are switched off as our first act, on both cores. The loader does it too, but behind our sum, which may take a second.
- **Checks:** the end of our code is there (cut file); a sum over the whole file; a sum over the unpacked main part, 4.5 MB, which fits 4.41 only; the 16 bytes of the text. The sum over the file is kept, though it makes the start longer: it is what stops a damaged file, and with core 1 waiting its length no longer matters for that core. If one of the first two fails, the camera stays dark until the battery is out. The same if the third fails: the firmware is not started. If only the text differs, nothing is changed and the start goes on.
- **Another version in flash, or a misread main part, is not started**. At that moment (`0x69c`) core 1 is still in the loader. Its part ends in a wait (`0xa74`) for a word that core 0 changes only behind our check (`0x720`), with interrupts off, and none of its calls leads to the loader's flash code [R, E]. The part at `0x40000` has no sum.
- **If only the 16 bytes of the text differ**, nothing is written and the camera goes on. That is safe: the code has passed its sum by then, the bytes are data for the screen, and other bytes simply mean another language [T].
- **The text and the second load:** in a normal start order the ui segment (`0x24b7000`) is loaded once, at 5.5 s; the emulator's usual shortcut has it in memory before, so it looked like a second time. The text is not in it, but in the block of the chosen language (`0x630000`), loaded at 5.4 s and again when the language is changed. Our hook is behind that load, so it runs every time [E, T].
- **Caches:** at its first instructions each core empties its instruction cache and throws away its data cache (`0x49004`) [R]. So the changed instruction is written back to memory before. The text is ordinary data, read by the same cores.
- **Our part of memory** is where [FX] has its code. Compared after a minute of use: unchanged [E]. With every access recorded for the first 12 s, nobody else read or wrote it [E].
- **`ffsys.bin`** is the memory setup of the processor: bytes 0x210 to 0xa0f of the camera's flash, taken from the official update file (offset 0x46c, inverted). Block 0 uses the same bytes at every normal start (code at flash 0x164), and there is only this one set in 4.41 [R]. The sum is the one both [FX] and [OF] state for the X-T2.

## What can go wrong
- **Most likely: nothing happens**, the camera starts normally. Then the keys, the card or the battery step were not right.
- **START MENU, a language or a date question:** the settings have probably been reset, by the camera's own code. The way found to this is closed (second core, above); shown in the emulator only.
- **Dark screen or frozen picture.** Battery out, card out. Nothing of ours is in flash, so the next start should be the normal one [A; stated by FX].
- **Settings are still saved by the camera's own firmware**, as on any other day. The battery taken out just while it saves could damage them [A]; in the worst case a reset of the settings.
- **Permanent damage:** no way was found in which our code leads to it. It has no instruction that writes to flash, and all it changes is in memory. What remains: rubbish being run as code if the file is damaged in one of the few unchecked bytes; something the ROM does that nobody here has read; a hardware state at a card start that the camera's own loader does not expect. Each looks very unlikely, none is excluded. **Fairly sure, not certain.** Fujifilm may refuse service after changed firmware.
- A frozen camera keeps the shutter open and the sensor on. Not towards the sun, not left alone.

**A backup of the camera's own flash** would not make this test safer, as nothing is written by us. It would hold the calibration of this one body, which nobody can supply again if flash were ever damaged. Reading it uses the service mode, with a risk of its own.

## Tools
- `card/build.sh`: builds both folders from `card/starter.S` and the update file, refuses if any original byte is not as expected. Same sums each time.
- `tests/test_card.py`: our code instruction by instruction, damaged files, all 35 languages, the stop file, the second core's wait.
- `try_card.py other` damages the firmware's main part in memory and fails if any of it is started.
- `emulator/python.sh card/try_card.py stock | card | idle | broken | other | watch | first | early`; pictures `work/emu-out/card-*.png`.
- `try_card.py early` lets the second core go at 24 moments and fails if one start is not normal. `early FOLDER` does it with the files (and `starter.sym`) of another folder in `work/`, an older build for example. The camera's original loader needs core 1 held until `0x584`; started together with core 0 it resets the settings.

## Not built, but simpler still
Pointing that menu row at another existing text would need one changed number before the firmware runs, no hook, and works in every language. It would then show some other text of the camera's own instead of AF TEST.
