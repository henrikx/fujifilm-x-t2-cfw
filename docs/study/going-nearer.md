# Going nearer fast

Somebody goes quickly from 3 m to about 0.4 m from the subject: the focus didn't keep up, and the square didn't grow. The numbers are from `sim/rebuild/nearer.py`, not from a camera: a closed loop, the pictures blurred by where the lens is, the readings made from these pictures, a fast normal lens with 5 units a depth of field, and 43 % of the pictures left out. Depths = the camera's own depth of field.

## What failed first
**The tracker's knowledge of the subject, not the focus.** It compared looks at one size only. The square went white (not sure) when the subject was about 1.5 times as large, 0.4 to 0.5 s after the start.
- The readings are mostly right on the way. But while the follower is not sure, one that is farther than expected counts an eighth (`allowed()` in `follow/wait.c`). When the movement stops, Fuji's prediction has the focus 20 to 45 depths too near, and the right reading was refused for about 1.3 s.
- Less often: a small subject, Fuji's own hold on "outliers" and our refusals leave the lens so far behind that nothing can be read, and it stays there.
- The square's side was fixed at the press.

## The cure
**One source of size** (`follow/ultra_grown.c`, Python `sim/rebuild/grown.py`): a look of 24 x 20 samples whose window grows with the subject, tried in each picture at six sizes around the expected one. It goes to the
- **square:** as many times as large as at the press, with 1/16 of slack so that noise doesn't move it. 24 to 360 pixels of 640;
- **looks:** taken anew whenever it has changed by an eighth; and if the subject no longer looks like itself because it has grown, it is still the subject;
- **focus** (`grew()`, `by_size()`, `as_large()` in `wait.c`): a nearer reading that is no nearer than the subject has grown is right at once; if Fuji holds the lens back or nothing can be read, the lens goes where the size says. **If it hasn't grown by an eighth, the focus rule is as before.**

`ultra_size.c`, which asks for the search at the side ([size-signal.md](size-signal.md)), keeps its own measurement: it is tuned for changes of 7 to 14 % at rest.

## Numbers
**Made with corrected scripts:** `nearer.py` in this repository still hands the tracker red, green and blue where it expects brightness, Cb and Cr, and gives other numbers. Seeds 300 to 323, not looked at before; "before" only the first 12. "Ready": in focus within 3 depths and staying so, ms after the movement stops.

| | ready, median: before | **now** | never ready: before | **now** |
|---|---|---|---|---|
| 3 to 0.4 m in 1 s | 658 | **300** | 2 of 12 | 3 of 24 |
| 3 to 0.4 m in 2 s | 625 | **242** | 1 of 12 | 1 of 24 |
| 3 to 0.4 m in 3 s | - | **192** | - | 0 of 24 |
| 3 to 1 m in 1 s | 300 | **217** | 2 of 12 | 0 of 24 |
| 1 to 0.4 m in 1 s | 750 | **533** | 2 of 12 | 2 of 24 |

- **Withdrawn:** a first table showed a much larger gain. It was made with red, green and blue where the tracker takes brightness, Cb and Cr. The section "What failed first" and the points below come from those first runs and were not all repeated.
- Standing still, and something passing in front: the same as before.
- **During the movement nothing is better:** about 5 depths behind or ahead with all of them in 1 s, sharp a third of the way. That is Fuji's prediction and the lens.
- Left: a green square with the focus far off for good in 3 of 120.

## What is not solved
- **Very soft detail:** where the look differs by less than 4 levels from its mean the size is not known. Square, looks and focus are then as before.
- **A point on the subject's edge** from the press on, that reads half of the background: the size says less than it could, and the focus can end wrong with a green square. When the own point reads more than a quarter farther than the subject can be by its size, and a point beside it reads what can be, that now counts as no reading.
- **The place slips and the subject no longer looks like itself:** white, and while the follower is not sure a farther reading counts an eighth.
- **Nothing can be read any more** when the lens is more than about 60 depths behind: only the camera's own contrast scan helps, after about 2 s.
- **At the outermost columns** the camera has only its contrast scans: in the emulator, a subject that becomes three times as large there is found 3.2 s after it stands, with the original firmware 3.3 s (`grows_at_side` in `emulator/guide.py`).
- **Going away fast** (0.5 to 3 m in 2 s): nobody follows in this version, as before.
- **A small spot** (less than about 32 pixels wide): two birds that crossed looked like a larger one, so for it only a clear likeness counts, and its size is known less often.

## Traps found on the way
- **A plain or black picture counted as the subject grown.** A look's contrast is taken down to that of the picture, and with nothing in it any look fits. Now the picture needs 3 levels itself, else nothing fits.
- **The window for "nearer" stayed open** when the own point was silent after the growth: two wrong readings beside it moved the lens 10 depths. It shuts now as soon as the size is within an eighth of its mean over the last second.
- **The focus jumped back at the side** to the distance from before the growth. Now the new one is taken along.
- The size can lag behind right readings: while the subject has grown since the last reading a nearer one of the own point counts twice.

Tests: `tests/test_grown.py`, `tests/test_nearer_focus.py`.

## The camera's own limits
- **Range of phase detection** [R]: up to 50 shifts over 275 samples a line (`0x18a4bec`, `0x18a4adc`). The samples' distance isn't known, so 40 to 170 depths [A]; the model has 60. 3 m to 0.4 m is 155.
- **Contrast scan** [R]: after about 60 records, 2 s, without a reading; our rule holds it off for 1 s after a refusal.
- **Lens** [A]: 600 depths a second. With 200 nobody keeps up on the way (57 to 71 behind at most), and it was ready within a second in 2 of 4 runs, the original in 3 of 4.

Only a camera can show the lens's speed, how far the readings reach, and whether blur in a real picture hides more than here.
