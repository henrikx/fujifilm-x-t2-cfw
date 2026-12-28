# The ISO in use, with AUTO ISO (X-T2 4.41)

**[R]** read in the code, **[E]** seen in the emulated camera, **[U]** run in Unicorn, **[I]** inferred, **[A]** assumed. It is on **one** X-T2 since 28 December 2026, and its owner says that it works; what was tried there is at the end. Everything else on this page is from the code and the emulator.

With AUTO ISO the camera shows the upper limit, e.g. 6400, and not the sensitivity it would use; the real number comes only while the exposure is locked. With this change the number on the screen is the sensitivity the camera would use now, all the time. `mods/iso/`, in the ordinary build, the long file; `MODS= LONG_FILE=1 all/build.sh` leaves it out. Nothing to switch on.

## Answer
- **The value exists, also while nothing is locked.** About every 73 ms the automatic exposure hands its result over, sensitivity included, with a byte that says whether it is fixed. Fujifilm shows it only when it is fixed [R, E].
- So nothing is estimated: the text of the ISO item is made from that value.
- Only the text changes. Exposure, settings, the picture and the menus are not touched [R; the picture's ISO E].

## The path in the original
| step | where | task, core |
|---|---|---|
| a result of the automatic exposure (AE) arrives: 36 bytes at `0x1c21ac4` | handler `0x16058dc`, calls `0x16506fc(0x1c21ac4)` | 3, core 0 [E] |
| `+0` state, `+2` shutter time, `+4` aperture, `+0xb` 1: exposure fixed | | [E; aperture and time I] |
| **`+0xc`, `+0xe`, `+0x10`, `+0x12`: four signed 16 bit numbers, their sum is the sensitivity**, 1/100 stop, 600 is ISO 200 | `0x1650b88`: only if `+0xb` is 1 | [R, E] |
| sensitivity to number: tenths of a stop, a table at `0xf8a7f4`, thirds from ISO 25 to 51200 | `0xd02ad4` | [R, U] |
| stored as the number of the fixed exposure | `*(0x10c62b4) + 0x3bc` | |
| message `0x8033`: draw again | `0x1638a38(0x8033, 0)` | |
| **the text of the ISO item**, for the usual screen and the information screen | `0x24f9d5c`, from `0x25039c8` item 4, to `0x2262d54` | `0x2e`, core 0 [E] |
| ISO dial, property `0x264` (movie `0x26b`): 0 AUTO, 1 to 6 AUTO with limit 400 to 12800, above that a set number | `0x24ec730` | [R] |
| is it the fixed number that is shown? AE locked by the half press (only if SHUTTER AE is on for this focus mode, property `0xc0`/`0xc1`), or by AE-L | `0x2502250` | [R, E] |

- With SHUTTER AE off a half press sets the byte at `+0xb` all the same, and the number of the fixed exposure is stored and follows the light, but `0x2502250` says no and the limit is drawn. So with that setting the limit is there even half pressed [E, seen with the limit 800].
- `0x24f9d00`, which prints the fixed number, is the only reader in the ui [R].
- **The buffer `0x1c21ac4` is used for other messages of task 3 too**: at other moments there is something else in it. So it is read only inside this handler [E].

## Changed
| place | stock | ours |
|---|---|---|
| `0x16058e8` | `bl 0x16506fc` | `bl on_exposure`: notes the reading, calls the original, asks for a new drawing if the number changed |
| `0x24f9d5c`, two words | start of the text function | jump to `entry_text`: writes our number, or goes on with the original |

- 784 bytes of code, 20 of memory, three rows in the table of changes (`room.md`).
- Cost: 93 instructions more for each reading, 14 a second; 42 more for each text [U]. A drawing is asked for only when the number changes; the ui draws it twice a second anyway [E].

## What is shown when
| | ours | Fujifilm's |
|---|---|---|
| AUTO ISO, nothing pressed, half pressed, AF-ON held, AF-S and AF-C, SHUTTER AE on or off | the sensitivity now [E] | the limit |
| exposure fixed (half press with SHUTTER AE on, AE-L) | Fujifilm's number of the fixed exposure; until the first reading after the press ours, where the original shows for 70 ms the number of the last time or `----` [E, R] | the same number |
| the letters in front, ISOA1 to A3 | unchanged: still A1 while the exposure is free [E] | |
| a set ISO, also L and H | Fujifilm's text [U, E] | |
| shutter dial at A | as AUTO ISO above [E] | the limit |
| **the film screen** | the sensitivity instead of the word AUTO [E]. During a recording: not seen, the emulator can't record. If no readings come there, AUTO as before | AUTO |
| no reading, or older than 2 s, or outside of ISO 25 to 51200 | Fujifilm's text [U] | |
| menus, Q menu, playback, C1 to C7 | not touched: they don't use this text or only store the limit [R; playback and Q E] | |
| M with AUTO ISO | the same path [R], not tried: the emulated lens has no aperture ring | |
| exposure compensation, flash | what the automatic exposure makes of them is in the sum, as for the fixed number [I]; not tried | |

**Calm:** another number is shown with the second reading in a row that asks for one (0.07 s later), as one reading alone may be off: the emulated camera has such. If it lies less than 1/20 stop over the edge between two numbers, only after half a second. So the free number may differ by a third of a stop from the fixed one at such an edge for at most that long.

## Tests
- `mods/iso/test.c`: the logic on the PC.
- `tests/test_iso.py`: the hooks with the firmware's own functions and the camera's rights: every third step of the table against the original's own text, readings of 0, -1, too high, old ones, no reading at all, a reading pointer of 0, what is written where, cost, a wrong stock word, a reading that comes between the clock and the text. The other tests are words that `mods/hooks.py` may and may not run elsewhere.
- `emulator/iso.py stock|ours S|C|CON|MOVIE|PICTURE`: the whole camera from the start of the card, step by step, text and the points of the number on the screen.
- **Against the picture:** three pictures in AF-S with the firmware's own readings: 200, 200, 800 before the press and half pressed, and 200, 200, 800 in the camera's playback [E].
- `MODS= LONG_FILE=1 all/build.sh`: the same files as before, byte for byte.

## On a camera
- One X-T2, 28 December 2026: the owner says it works. Nothing was measured there.
- **Not tried:** bursts, flash, HDMI.

## Not known
- **How calm AE's readings are on the real camera** in steady light, under lamps that flicker, or while the aperture works. If the number jumps, `ISO_MARGIN` and `ISO_SETTLE` in `mods/iso/iso.h` are the places.
- Bursts with SHUTTER AE off: after the full press no readings came in the emulator, which stands still there with Fujifilm's firmware too. If the camera sends none, the limit is back after 2 s of a burst.
- Recording a film, flash, M, and HDMI (the same text by reading).
- The emulated meter gives 200 or the limit and little between, so the numbers between were given to the firmware at the hand-over.

## To try it out
1. AF-C, AUTO ISO: point at a lamp, then into a dark corner: the number follows, nothing pressed, half pressed, AF-ON held. The same in AF-S.
2. Take a picture and compare its ISO in playback with the number just before, in three different lights.
3. Look at the number for half a minute in steady light: does it stand still?
4. Set the dial to a number and back to A. Then the film screen, and during a recording.
5. A burst of 3 s: does the number stay?
