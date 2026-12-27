# Going nearer fast

Somebody goes quickly from 3 m to about 0.4 m from the subject: the focus didn't keep up, and the square didn't grow. The numbers are from `ultratrack/sim/rebuild/nearer.py`, not from a camera: a closed loop, the pictures blurred by where the lens is, the readings made from these pictures, a fast normal lens with 5 units a depth of field, and 43 % of the pictures left out. Depths = the camera's own depth of field.

## What failed first
**The tracker's knowledge of the subject, not the focus.** It compared looks at one size only. The square went white (not sure) when the subject was about 1.5 times as large, 0.4 to 0.5 s after the start.
- The readings are mostly right on the way. But while the follower is not sure, one that is farther than expected counts an eighth (`allowed()` in `ultratrack/follow/wait.c`). When the movement stops, Fuji's prediction has the focus 20 to 45 depths too near, and the right reading was refused for about 1.3 s.
- Less often: a small subject, Fuji's own hold on "outliers" and our refusals leave the lens so far behind that nothing can be read, and it stays there.
- The square's side was fixed at the press.

## The cure
**One source of size** (`ultratrack/follow/ultra_grown.c`, Python `ultratrack/sim/rebuild/grown.py`): a look of 24 x 20 samples whose window grows with the subject, tried in each picture at six sizes around the expected one. It goes to the
- **square:** as many times as large as at the press, with 1/16 of slack so that noise doesn't move it. 24 to 360 pixels of 640;
- **looks:** taken anew whenever it has changed by a ninth, larger or smaller; and if the subject no longer looks like itself because it has grown, it is still the subject;
- **focus** (`grew()`, `by_size()`, `as_large()` in `wait.c`): a nearer reading that is no nearer than the subject has grown is right at once; if Fuji holds the lens back or nothing can be read, the lens goes where the size says. **If it hasn't grown by an eighth, the focus rule is as before.**

`ultra_size.c`, which asks for the search at the side ([size-signal.md](size-signal.md)), keeps its own measurement: it is tuned for changes of 7 to 14 % at rest.

## Numbers
Seeds 300 to 323, not looked at before; "before" only the first 12. "Ready": in focus within 3 depths and staying so, ms after the movement stops.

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
- **At the outermost columns** the camera has only its contrast scans: in the emulator, a subject that becomes three times as large there is found 3.2 s after it stands, with the original firmware 3.3 s (`grows_at_side` in `ultratrack/emulator/guide.py`).
- **Going away fast from very near:** see "Going away" and "Step by step".
- **A small spot** (less than about 32 pixels wide): two birds that crossed looked like a larger one, so for it only a clear likeness counts, and its size is known less often.

## Traps found on the way
- **A plain or black picture counted as the subject grown.** A look's contrast is taken down to that of the picture, and with nothing in it any look fits. Now the picture needs 3 levels itself, else nothing fits.
- **The window for "nearer" stayed open** when the own point was silent after the growth: two wrong readings beside it moved the lens 10 depths. It shuts now as soon as the size is within an eighth of its mean over the last second.
- **The focus jumped back at the side** to the distance from before the growth. Now the new one is taken along.
- The size can lag behind right readings: while the subject has grown since the last reading a nearer one of the own point counts twice.

Tests: `ultratrack/tests/test_grown.py`, `ultratrack/tests/test_nearer_focus.py`.

## Going away
The subject becomes smaller: the size, the square and the focus go with it. Seeds 100 to 107, right colours; "ready" as above. "Before" is the version published first (`8e578eb` and older).

| 8 runs each | ready within 1 s: before | **now** | Fuji | never ready within 2 s: before | **now** | Fuji | sharp on the way: before | **now** |
|---|---|---|---|---|---|---|---|---|
| 0.4 to 3 m in 1 s | 0 | **0** | 0 | 8 | **8** | 8 | 3 % | **3 %** |
| 0.4 to 3 m in 2 s | 0 | **1** | 0 | 8 | **6** | 8 | 3 % | **11 %** |
| 0.4 to 1 m in 1 s | 0 | **3** | 4 | 8 | **5** | 3 | 7 % | **11 %** |
| 1 to 3 m in 1 s | 4 | **3** | 3 | 2 | **2** | 2 | 13 % | **20 %** |
| 3 to 0.4 to 3 m, 2 s each way | 0 | **3** | 0 | 7 | **5** | 7 | 27 % | **34 %** |

- **The size stood still when it became smaller.** Smaller sizes were read in a finer picture than the look (a jump of 20 to 40 in the difference), and "it moves" was only asked upwards (`rate < MOVING`). In `ultratrack/follow/ultra_grown.c`: `window()`, `size_known()`.
- **Square:** goes down evenly to its least, 24 pixels (30 at an ordinary press). In drawn, sharp pictures the size is right within 12 % all the way, down to 0.15 times, and it stays green.
- **Focus:** a farther reading of the follower's own point is right at once if it has become smaller by a ninth since its distance was read, and is no more than an eighth farther than that says. The points beside it are not believed for it: they see what is behind something small. The lens is sent only to a distance that its own point has read (`goes()` in `wait.c`), never by the size alone.
- **What was left was the start** (cured in the next part). From 0.4 m the distance changes by 40 depths in the first 0.25 s, and the size can only be told after 10 to 15 % of change. By then the lens is behind, and the blur hides the change; past 60 depths nothing can be read. Then only the camera's own scan helps.
- **Blur looks like growth.** With the lens far behind, two boxes from 0.4 to 1 m seemed to become 1.4 and 2.2 times larger. For one of them (seed 107) the rule for going nearer then sent the lens even nearer: 145 depths off instead of about 106. The same in the version before.

## Step by step
**Why Fujifilm was better from 0.4 to 1 m, run by run (seeds 100 to 107).** For the first 0.3 s the readings were right in every run: nine points, each time 5 to 8 depths farther. Nobody used them:
- Fujifilm takes each of them for an outlier and leaves the lens where it is, for about 0.8 s. By then it is 60 to 100 depths off.
- We refused the first four (160 ms until a farther one is believed), then believed them, but the lens is Fujifilm's, and we send it only when the size speaks. The size said 1.00 the whole time: the picture was blurred before it had become smaller by a ninth.
- Then nothing on the subject could be read. Fujifilm took **what is behind it**, by that the lens came near enough to read the subject again (4 of the 5 runs in question). We refuse the background, rightly, and stood still.

**The cure** (`Wait.allowed()`, `leaves()`; in `wait.c` the same): readings that go away **step by step** are the subject's, and the lens is sent there at once, for 500 ms after the last of them.
- Three in a row, each at least a depth farther than the one before, and at most a quarter of the way to infinity (half, once it is under way). All three together 12 depths, four 6, five 4.
- None of the points beside it may still read where that began. Something behind a subject at rest comes as one leap, or up and down (seen in readings from a camera), and the subject is still read beside it.
- Only its own point can begin it. When that falls silent on the way, the nearest reading beside it goes on with it. (In an earlier form those beside it could begin it too: a wall or hedge that slopes away beside a subject at rest, while the camera swings, then led the lens 13 to 33 depths away. Now 4 at most, as before the rule.)
- Once it is under way the follower need not be sure: the size is late for the looks too.

Tried and dropped: two steps more freely (one of 24 still subjects over 10 depths off); four steps always (0.4 to 3 m in 1 s: 8 of 8 lost); beside its own point only after 200 ms of silence (two of 8 lost).

**The lens sent by the size alone is not built.** After this no run of seeds 100 to 107 was left in which it could help (none more than 10 depths off), so nothing would pay for the danger of a wrong size at rest.

**The hold that never ended** (seed 320): when the subject's distance is not known, points farther than one from its own no longer renew the hold on the camera's own scan. It comes 1 s after the last reading near it and Fujifilm's own 2 s. With a known distance nothing changes.

**On seeds nobody had looked at** ("before" as above; "ready": in focus within 3 depths and staying so, after the movement stops):

| 16 runs each, seeds 400 to 415: before / **now** / Fuji | ready within 1 s | never within 2 s | ready, median ms | more than 10 depths off at the end | sharp on the way |
|---|---|---|---|---|---|
| 0.4 to 3 m in 1 s | 0 / **12** / 0 | 16 / **2** / 16 | - / **0** / - | 16 / **1** / 16 | 3 % / **23 %** / 3 % |
| 0.4 to 3 m in 2 s | 0 / **12** / 0 | 16 / **1** / 14 | - / **0** / - | 16 / **0** / 14 | 3 % / **37 %** / 4 % |
| 0.4 to 1 m in 1 s | 0 / **16** / 5 | 16 / **0** / 7 | - / **0** / 1666 | 16 / **0** / 7 | 7 % / **18 %** / 7 % |
| 1 to 3 m in 1 s | 9 / **12** / 9 | 3 / **2** / 5 | 166 / **50** / 192 | 0 / **0** / 0 | 13 % / **39 %** / 12 % |
| 3 to 0.4 to 3 m, 2 s each way | 0 / **12** / 1 | 16 / **1** / 15 | - / **0** / - | 16 / **1** / 15 | 29 % / **45 %** / 28 % |
| 3 to 0.4 m in 1 s | 15 / **15** / 16 | 0 / **0** / 0 | 300 / **300** / 650 | 0 / **0** / 0 | 35 % / **35 %** / 37 % |
| 3 to 1 m in 1 s | 15 / **15** / 13 | 0 / **0** / 1 | 242 / **242** / 366 | 0 / **0** / 0 | 44 % / **44 %** / 41 % |
| 1 to 0.4 m in 1 s | 16 / **16** / 16 | 0 / **0** / 0 | 233 / **508** / 533 | 0 / **0** / 0 | 20 % / **20 %** / 22 % |
| still at 1 m | 16 / **16** / 15 | 0 / **0** / 0 | 0 / **0** / 0 | 0 / **0** / 0 | 100 % / **100 %** / 98 % |

- Still (1 m, 3 m) and something passing in front (at 1 and 0.5 m), seeds 300 to 323, 96 runs: frame by frame the same as without this rule. `ultratrack/sim/versus.py quick`, 185 runs: the same table.
- **With only its own point beginning it** (the table is from before that; the same 16 seeds, 400 to 415, each done again with the present version, before / now):

  | | never within 2 s | ready within 1 s | ready, median ms | sharp on the way |
  |---|---|---|---|---|
  | 0.4 to 3 m in 1 s | 1 / **4** | 13 / **11** | 0 / 0 | 25 / 21 % |
  | 0.4 to 1 m in 1 s | 0 / **2** | 16 / **14** | 0 / 0 | 18 / 17 % |
  | 3 to 0.4 to 3 m, 2 s each way | 1 / **1** | 12 / **12** | 0 / 0 | 45 / 45 % |
  | 1 to 0.4 m in 1 s | 0 / **0** | 16 / **16** | 533 / 533 | 20 / 20 % |

  The price is seeds 407, 410 and 413: their own point reads nothing right from the press on, only those beside it do, and that looks the same as the wall. Letting them go on after one or two steps of its own point instead of three does not help these.
- **Worse than before:** 1 to 0.4 m in 1 s, seeds 412 and 415: ready after 550 instead of about 220 ms. That comes from becoming smaller (the size, `ultra_grown.c`), not from this rule; Fujifilm has 533 in the median.
- **Not solved:** seed 401 (a narrow box), 0.4 to 3 m in 1 s: lost for good. 400 from 1 to 3 m and 411 there and back: the place had slipped off the subject, 8 to 10 depths off at the end. At 3 m the focus wanders 3 to 4 depths now and then when a point reads half of the background, as before.
- The size is still mostly not known after a start from 0.4 m, so the square stays too large (1.0 to 1.25 times its least size). The distance could tell it.
- The rule needs readings at 30 a second about: at 7 a second the steps are too large and all is as before.

## The camera's own limits
- **Range of phase detection** [R]: up to 50 shifts over 275 samples a line (`0x18a4bec`, `0x18a4adc`). The samples' distance isn't known, so 40 to 170 depths [A]; the model has 60. 3 m to 0.4 m is 155.
- **Contrast scan** [R]: after about 60 records, 2 s, without a reading; our rule holds it off for 1 s after a refusal.
- **Lens** [A]: 600 depths a second. With 200 nobody keeps up on the way (57 to 71 behind at most), and it was ready within a second in 2 of 4 runs, the original in 3 of 4.

Only a camera can show the lens's speed, how far the readings reach, and whether blur in a real picture hides more than here.
