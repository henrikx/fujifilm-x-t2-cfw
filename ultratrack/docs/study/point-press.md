# A half press just after the focus point has moved (X-T2 4.41, 2026-12-28)

**[R]** read, **[E]** run in the full emulator, **[I]** concluded. Nothing of it was tried on a camera.

## Answer
- **The stop for good was the emulator's**: its lens never answered an order to the iris [E, R]. With an iris that answers, the same presses go on, with Fujifilm's firmware and with ours. A camera can only stop like this if its lens leaves such an order unanswered; that no X lens does is [I].
- **Something smaller is the firmware's own** [E]: a half press within some 15 ms of the move is dropped. Nothing happens until the button is let go and pressed again. The lever does the same.
- Nothing in `ultratrack/follow/single.c` was changed (last section).

## What happens, press 20 to 40 ms after the lever's event
| ms after the event | |
|---|---|
| 0 to 17 | `A_REC_SETPARAM`: the new point is taken, at the next picture. A press in this time reaches the menus' task (1) and goes no further: no `A_REC_S1` |
| 36 | `A_REC_S1`, then the still task (56) measures the exposure anew (0x1591, `0x1764ca4`) [E], as live view has not settled after the move [I]; a press that comes later skips this [E] |
| 48 | lens task (64), 0x1679: **iris order 1** (`0xd504b4`): 0xa0 with 4, "the ready line shows the iris", then 0x61 and 0x62, the iris itself. Then it waits for the ready line to rise (`0xc86558`, called back at `0xd4c65c`) |
| 108 | the line rises: done |
| 167 | focus request, result, and **iris order 2**, back to the ordinary kind. 0xa0 has not changed, so it is not sent again (`0xc8691c`); only 0x61 and 0x62 are |
| | **the line never rises.** `0x122ea28` stays 2, there is no time limit, and the focus order behind it (0x1671) and everything after it wait in the lens task's queue |

With 50 ms there is no second measuring, hence no iris order: "IRIS same pos." Raising the ready line once by hand brought the stuck camera back at once [E].

**Why the emulator's lens was silent**, two things together:
1. The firmware sends a lens only the commands its data allow (bits at `0x122eab6`). The emulator's lens has no data, so the firmware's stand-in for an unknown lens is used, and that allows none from 0x00 to 0x7f. 0x61 and 0x62 were dropped, but waited for.
2. The lens in `lens.rs` let the ready line go down and up for 0xa0, which only is a setting. So the first order seemed to work, the second not.

That the real lens answers 0x62: the emulator's other lens model, made after captured lenses, moves the iris at 0x62 and holds the ready line meanwhile, also if it is there already, and has 0xa0 as a mere setting [R].

## Changed
- `emulator/patches/lens-iris.patch`: 0x62 holds the ready line, 60 ms as the other drives. **Run `emulator/build-python.sh` once.**
- `emulator/camera.py`: `iris()` allows 0x60 to 0x62, before each `run()`.
- `ultratrack/emulator/point_press.py`: Fujifilm's firmware, lever and press. `af_s_again` in `ultratrack/emulator/single.py`: ours.

| | before | now |
|---|---|---|
| Fujifilm's, 10 delays from 0 to 60 ms | stuck at 18, 20, 22, 25 | none stuck; dropped at 0, 10, 15 |
| ours, 9 delays from 0 to 60 ms | stuck at 15 | none stuck; dropped at 0, 10 |

All 20 scenes `af_s_*` are good with it (build locked-long), `on_first` and `on_burst` of AF-C too. **It also ended another stop**: AF-ON after 1.5 s with nothing but the half press held focuses again, with Fujifilm's firmware; before, the emulator took nothing more after 0.4 s. The rest of `guide.sh` was not run then.

Focus orders (0x54 to 0x56) are left out by the same stand-in and end only because 0xa9 also moves the line. A scene that hangs with `0x122ea28` = 2 and another callback than `0xd4c65c` may be that. Not changed.

## Why ours stays as it is
The move can't know of a press that comes 5 to 40 ms later. It could be prevented only by keeping the press itself back, in the path of the shutter button, for something the camera most likely can't do.
If a camera does stop there: end the wait after half a second, as the lens's ISR does (`0xc86878`), from `single_tick()`.
The dropped press: a window of some 15 ms after each move, 0.16 to 0.38 s after letting go. To take it anyway, the press would have to be sent again when the button is still down and `HALF` was never set. Not built.
