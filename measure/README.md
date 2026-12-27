# The build that measures

**A test build, never for daily use.** It shows what the camera code does while it runs: the time per frame, whether all our changes are in and our memory is untouched, and why the focus left the subject. The numbers stand in the camera's own AF MODE list, and go to a text file on the card; nothing is stored in the camera. Used on the camera; the times that count are those from there.

- `measure.c`: the times and checks. `focus_log.c`: the changes of the focus, and what every single focus point said in the last contrast scans. `card_log.c`: all pages as text on the card. They are called from places in `ultratrack/follow/` that are only there with `MEASURE=1`; without it the build is the same to the byte.
- `try_measure.py`, `single_points.py`: the pages in the emulator of the whole camera. `try_card_log.py`, with the cards of `card_images.sh` (needs `mtools`, `mkfs.vfat` and `sfdisk`): the file on the card. `typed.py`: reads `XT2LOG.TXT`, or draws the points from rows typed off the screen.

```sh
all/build.sh measure                    # work/all-measure/; measure-locked: with the write lock
ultratrack/follow/build.sh; work/venv/bin/python -m pytest -q measure
emulator/python.sh measure/try_card_log.py new measure      # and: fat, full, none, out
emulator/python.sh measure/try_measure.py measure           # needs the emulator, see docs/testing.md
```

## The pages
UltraTrack is ours here and WIDE/TRACKING Fujifilm's untouched tracking, as there is no room for both beside the measuring. The first four rows of the MENU button's AF MODE list (AF-C) show numbers instead of their names; they still choose what they always did. Each time the list is opened it shows the next page, after a press the first again. From one to the next: left, right.

| page, row | example | what |
|---|---|---|
| 1, 1 | `AV 8.1 MAX 17.2` | ms a frame takes the follower, average and most |
| 1, 2 | `PRESS 8.5 MISS 1` | ms for the start at the press (its first; a start after a focus scan is not counted); pictures that came meanwhile and were left out, without the one the start itself looks at |
| 1, 3 | `WT 412 DROP 7 OURS` | frames handled; frames that came while the follower was still busy and were left out; whose tracking it was, OURS or FUJI |
| 1, 4 | `OK 13/S R512 H41` | all changed words, the sum of our code and our memory are good. Records per second at the last half press. **R**: records in which there were readings and ours refused them all; **H**: records in which that kept the camera from a contrast scan. Both since the camera was switched on, 9999 at most |
| 1, 4 if not | `UT 82/83 UNDONE` | changed words that are as they should be, of all; then `NOT RUN` (no follower yet), `CODE BAD` (the sum of our code), `MEM BAD` (a mark at the end of one of the four parts of our memory), `UNDONE` (a segment was not as expected, all taken back), `CHANGED` (a word is not ours any more) |
| 2, 1 | `BEFORE 3.1 MAX 4.4` | ms from the message to our first instruction: the firmware's own work, with copying the picture and emptying the caches |
| 2, 2 | `SCENE 2.6 MAX 3.0` | UltraTrack: how the scene moved |
| 2, 3 | `SPOT 3.0 MAX 6.1` | the subject as a spot, its tones |
| 2, 4 | `LOOKS 4.1 MAX 11.0` | by its looks |
| 3, 1 | `REST 0.6 OTHERS 7.5` | ms for all else in a frame. **OTHERS**: percent of the time that other tasks and interrupts took from us, in 128 loops of 50 us between frames |
| 3, 2 | `MHZ 600 L1 13 NS` | the processor's clock, from the fastest of these loops (2 % too low or high). Then, as in the next two rows, ns for one word in every line of 64 bytes, instructions included: lines that are in the first-level cache |
| 3, 3 | `WAIT 160 AHEAD 45 NS` | lines of our memory that are not in the cache: in a jumping order, and one after the other so that the prefetcher helps |
| 3, 4 | `PIC 45 WRITE 60 NS` | the live picture 320 wide, one after the other; writing to lines of our memory that are not in the cache |
| 4 | `NEARER 3` ... | the size signal, since the camera was switched on: short searches asked for; those with a peak that was taken; the last size in percent; those that are over |
| 5, 6 | `C 1  1234 158 -1234 -12` | the last eight changes of the focus: C over to contrast, P back to phase detection, D another distance, S a short search begins, E it has ended, N the subject has grown by a half, R the first request after a short search; then a code (0 phase detection, else why not), ms since the press, the square's column, the lens, depths of field from the subject's distance (100: no reading) |
| behind them | `A1  -4  -4 -43 -43   -` | two pages for each of the last three contrast scans, A the last |

Rows 1 to 5 of a scan are the 5 x 5 points of the window as they lie in the picture, each the place of its best contrast against Fujifilm's pick in tenths of a depth of field; larger is nearer, `-` no peak. A point whose contrast only rises or falls has its place at that end of the scan. Rows 6 to 8: flags (1 a peak, 2 our search), where Fujifilm's tracker would send the lens, its pick and the square's point (0 to 24), start and end of the scan; the pick's place, the subject's before, one depth of field; 1/100 s since the press, the window's middle, the scan's number, and two numbers with a bit for each point of kind 4.

## The file on the card: `card_log.c`
**State:** used on the camera on 26 and 27 December 2026: the file was there afterwards, with all pages. The one thing not checked there is a picture taken right behind it.

The first time the list is opened after a press, all these pages go to the end of `XT2LOG.TXT` on the card in slot 1, as text, and row 1 of page 1 ends with `FILE 3` (the third text since the start of the camera) or `NO FILE`. `work/venv/bin/python -I measure/typed.py XT2LOG.TXT` reads it.

[R] read in the code, [E] seen in the emulator, [U] run in Unicorn.
- **One file that grows,** because the firmware can add to a file itself (open, how 2): no number has to be looked for, and nothing that is there is ever overwritten. If there is no such file (error 6) it is made as a picture's file is (how 1), through the table at `0x11892a4`. Not through `0xced3e0`: that takes the number and folder of the next picture from the name of every new file (`0xcebf50`, `0xceab28`) [R].
- **Who writes:** the menu's task makes the text and sends one message; the original's file task opens, writes and closes, each step asked for in the answer to the one before, as for a picture (`0x951958`, `0x9519ec`) [R, E]. All files, pictures too, go through that one queue, so nothing is written at the same time.
- **Not while pictures wait to be saved:** the ring at `0x9ae7c0` (first, last) must be empty. The menu waits 0.7 s at most, for that and for the card, then shows `NO FILE`; if the text was not sent, or failed, the next opening tries again, and shows page 1 again if that went well.
- [E] `try_card_log.py`, the firmware's own file system: an empty 8 GB card, a FAT32 card with a picture and an older `XT2LOG.TXT`, full, no card, taken out; the list opened with 3 and with 25 pictures of 1.9 MB being saved, 3 more coming right after the file was asked for. All pictures and older files whole, the next picture's number follows. [U] `test_card_log.py`.
- Not shown there: a real burst (the emulator has none), RAW and two slots, a card with the write protect tab on (the emulator doesn't tell the firmware), how long a real card takes, switching off while it writes.
