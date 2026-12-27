# Which focus point is chosen at half press, and does the choice hop off the subject? (X-T2 4.41)

**Withdrawn:** an earlier version said that a follower 2 points off fits the camera's behaviour best. Those rows follow from the scene's geometry, not from the firmware, and the recordings point to the choice ([half-press.md](half-press.md)). The depth limit of the group is the camera's own formula (`0xd1e418`/`0xd1e4a4`) with 35 mm f/2 and an assumed position unit of 0.43 um.

Original code run: the whole tracker `0x18b8918` with the choice `0x18b14d4`, the box group `0x1768ebc`, and for the loop the follower
and its restart. Modelled: the subject, distances, the follower's point, which points have no valid measurement. **How often real points
are invalid is unknown**, so everything is a function of it.

## Answer
1. **With a follower on the subject the choice stays there until nearly all its points in the window are invalid.** Up to 60 % invalid points, each failing on its own: background in 0-0.3 % of the records. [M]
2. **It goes to the background when (almost) the whole subject gives no reading** (12 % of the records at 90 %, 39 % at 100 %), usually for 1-4 records. [M] Points that fail *together* do the same at a much smaller share of time ([half-press.md](half-press.md)).
3. **Valid but wrong distances don't move it off the subject** ([half-press.md](half-press.md)).
4. **The group's gap depends on the measuring rate.** At 33 ms the boxes mostly vanish before the new group appears; at 80 ms about half of the hops, at 150 ms none have a gap. [M]
   So hops without a gap don't rule out failed readings.
5. A follower that is off takes the choice along: this is geometry and says nothing about how often it happens.

Confidence: rules high (code run, one rule changed at a time). How often real points are invalid: unknown.

## Set-up and proof
- `ultratrack/sim/point_choice.py`: record +9 = 5, +4 = 6, 25 candidates, window centre kept 2 points from the edge. `ultratrack/tests/test_point_choice.py`:
  all points valid -> the follower's point; a single valid point -> the right index and grid point; weights as in [half-press.md](half-press.md);
  the score rebuilt in Python has the original's winner as its maximum in all 299 records with random input.
- **The tracker predicts in distances and converts back with the lens table** (`0xd21ce0`, `0xd21f48`). [R] With the constant distance of `ultratrack/sim/tracker.py`
  the distance weights silently do nothing; a thin lens (35 mm) stands in here. Older results of `ultratrack/sim/tracker.py` that depend on prediction may be affected (not checked).
- `ultratrack/sim/cup.py` [A]: subject 3.5 points at 1.4 m, background 15 depths of field behind, edge points anywhere in between, noise 0.5 depths, one measurement per 33 ms, hand-held camera with a turn every 1.5 s. 40 seeds x 200 records.
  A lost follower keeps its point, finds a subject hidden for less than 0.5 s again, and restarts at the reported point after longer.

## How often (stock) [M]
"back" = chosen point on the background, "edge" = less than half on the subject, "box back" = drawn there, ms = one stay on the background.

| case (share of subject points invalid) | back % | edge % | box back % | no box % | median / 90 % / longest ms |
|---|---|---|---|---|---|
| 0 % | 0.0 | 0.0 | 0.0 | 0.1 | - |
| 50 % | 0.1 | 3.1 | 0.0 | 7.5 | 33 / 33 / 33 |
| 60 % | 0.3 | 7.1 | 0.1 | 15 | 33 / 90 / 300 |
| 70 %, 10 records at a time | 0.8 | 13 | 0.1 | 31 | 33 / 67 / 133 |
| 70 %, background 40 depths behind | 4.1 | 8.6 | 1.2 | 29 | 33 / 100 / 666 |
| 70 %, background 80 % invalid too | 1.4 | 4.9 | 0.0 | 27 | 33 / 67 / 166 |
| 80 % | 2.8 | 26 | 0.4 | 65 | 33 / 67 / 333 |
| 90 % | 13 | 46 | 4.4 | 92 | 33 / 133 / 699 |
| 100 % | 39 | 61 | 25 | 66 | 67 / 366 / 1498 |
| plain subject: only its edges measure | 0.0 | 49 | 0.1 | 92 | - |
| the same, edges 50 % invalid | 3.5 | 58 | 1.9 | 90 | 33 / 266 / 666 |
| follower 1 off, 0 % | 0.0 | 0.0 | 0.0 | 1.1 | - |
| follower 1 off, 70 % | 2.8 | 12 | 1.2 | 35 | 33 / 100 / 300 |
| follower 2 off, 0 % (geometry) | 26 | 45 | 27 | 5.1 | 67 / 333 / 1332 |
| follower lost, 0 % | 0.0 | 0.9 | 0.0 | 0.6 | - |
| follower lost, 70 % | 8.2 | 16 | 6.6 | 33 | 67 / 230 / 1332 |
| control: fixed camera, 70 % | 0.6 | 12 | 0.4 | 26 | 33 / 67 / 266 |
| control: even turning, 70 % | 0.9 | 15 | 0.1 | 37 | 33 / 67 / 233 |

Time between measurements, 90 % invalid: background 13 / 13 / 13 / 17 % at 17 / 33 / 100 / 300 ms; drawn there 3 / 4 / 10 / 16 %; no box 97 / 93 / 56 / 0 %.

## The rules behind it (one changed at a time) [R + M]
- **Follower off:** its weight 85 (0x506d) and its neighbours' 48 (0x506c). At 0: with the follower 2 off, background 26 -> 20 %, edge 45 -> 6 %; 70 % case 0.8 -> 3.4.
- **Subject invalid:** a point without a valid measurement gets no flag in `0x18b5118` and is skipped in `0x18b14d4`; any valid point starts at 200. If the follower's
  invalid point is let in, hops go to 0, but then 50-90 % of the records have no measurement.
- **Background preferred among what is left:** 20/15 for 3+/2 points within 2 depths of it (0x5068, 0x5067), 10 for the nearest such group (0x5066). At 0: 70 % case 0.8 -> 0.2, 90 % case 13 -> 6, but with a far background 4.1 -> 6.3.
  The distance weights (0x5060-5) pull the other way: without them 0.8 -> 2.4, and 4.1 -> 8.2 with a far background.
- The neighbour bonus needs a valid follower's point, which then has 85 itself. In the random test no neighbour won by it.

**Flags:** 0x10 / 0x20: two / three or more window points within 2 depths of field; 0x100: near the nearest such group; 0x400 / 0x1000: within 2 / 4 depths of the last used distance.
This answers "meaning not traced" in [half-press.md](half-press.md). In the score there is also -2 per row from the window centre (0x506f).

**Invalid (quality 2):** `0x18a5b54` sets it, together with flag 0x200, before the choice. [R] A point has 12 part measurements; it is invalid when too few of them are usable
(outcome 2), or they agree too little (outcomes 5 and 8, exact meaning not traced). A part is rejected for no signal, a value over or under a tuned limit, or a brightness difference between its two images. So low contrast in dim light is a plausible cause [I].
Within one request a point that turns invalid keeps its earlier value (`0x1770040`) [R]; not modelled.

**Boxes:** up to 5 points nearest to the chosen distance, at most 1 point from the chosen one, that were in the group in half of the last 300 or 500 ms (`0x1766f50`, on by 0x5c43 = 1). [R]
[A]: this filter is active; it is skipped if the measurement's combined area is valid and was its pick.
- After a hop the boxes vanish until the new points have been in the group for half of 300 ms, then the new group. With 150 ms or more between measurements, no gap. With the filter off, boxes follow every hop.
- **Empty group:** the filter leaves nothing; or the chosen point is invalid (none in the window is valid); or no usable result for 3 records in a row (0x4f6f = 2; until then the old boxes stay). [R]

## The loop: does one wrong choice become permanent? (`ultratrack/sim/loop.py`, 16 seeds a case, hand-held)
- **Without a loss: no.** The next choice starts from the follower again. A lasting turn of 2 points: 16 of 16 stay on the subject, also at 90 % invalid.
- **With a loss: often, if the restart comes before the subject is back.** Turned aside by 300 px for 0.8 s: 8 of 16 runs lost the subject and restarted; 5 (0 % invalid) and 6 (90 %) of those 8
  restarts were on the background, and every one of them stayed there although the subject returned. A lasting turn of 5 points: 4 of 16 lost it, all 4 restarted on the background.
  Subject back before the restart (30 frames): 16 of 16 on the subject. (The first version said 8 of 8 on the background; that was without tremor.)
- After the hold time (0.7 s at the default sensitivity) the tracker accepts the background's distance too.
- Rejecting points by distance does not change this: with nothing left, the window centre is reported, which is background by then. The restart itself would have to wait.

## Preventions, same input as stock, 40 seeds [M]
Background % (first five columns); share of records with the right distance (next two); ms until right again, median / worst.

| | 70 % | 70 %, far back | 90 % | 100 % | follower 2 off | approach 50 depths/s | hidden 0.3 s | new subject | first point on back |
|---|---|---|---|---|---|---|---|---|---|
| stock | 0.8 | 4.1 | 13 | 39 | 26 | 98 | 87 | 699 / 699 | 50 / 1066 |
| (a) hold the last place | 0 | 0 | 0 | 0 | 26 | **67** | **60** | 699 / 699 | 50 / 1632 |
| (a) for 700 ms at most | 0.2 | 0.4 | 1.5 | 30 | 26 | **68** | **61** | 699 / 699 | 50 / 1199 |
| (b) within 8 depths | 1.7 | 2.1 | 15 | 34 | **14** | 92 | **94** | 733 / **3030** | **916 / 2831** |
| (b) 8, only if follower's point invalid | 0.1 | 1.5 | **2.6** | 34 | 26 | 97 | 86 | 699 / 699 | 0 / 866 |
| (c) 0x5069 = 40 (near centre) | 1.6 | 3.6 | 16 | **61** | 27 | 99 | 86 | 699 / **1832** | 0 / 133 |

Not rerun: (b) 4 depths, 0x506c/d = 255, distance weights x 5; the first version showed no clear gain for them. Hidden for 1 s: 7 of 40 runs never get the right distance again (stock); 5-8 with (a) and (b), 0 with (c), which sees less background at the restart.

- **(a) hurts:** a third to a half of all records lose their measurement although neighbours have one.
- **(b) checking against the known distance:** the only code change that helps when the follower is off, and when something passes briefly in front. But one wrong start or a
  new subject in the same half press is held for seconds. Applied only while the follower's point is invalid, it does no visible harm, and does not help against a wrong follower.
- **(c)** Bytes alone don't solve it. 0x5069 = 40 makes boxes a little steadier (no box 31 -> 25 % at 70 %) but hops no rarer, and is worse if the whole subject is invalid.
- (b, only if invalid) with 0x5069 = 40, other seeds: 70 % 0.6 -> 0.4, far back 2.9 -> 1.4, 90 % 9.4 -> 4.2, 100 % **25 -> 48**, hidden for 1 s: 5 -> 0 of 40 runs never right again, other cases as stock.
- Nothing is worth porting before it is known whether the camera's subject points are invalid at all. A log of the candidates' quality bytes (+0xc4 + k x 0x68) on the camera would settle it.

## Open
- Time between measurements at half press, and the share of quality 2, on the camera.
- Is the group filter active in this mode? It is skipped when the sensor stage picks its combined area ([half-press.md](half-press.md), "Combined area").
- Preventions were not run with a restart that waits.

Run: `ultratrack/sim/cup.py [cases|causes|slow|compare|combined]`, `ultratrack/sim/loop.py`. Tests: `ultratrack/tests/test_point_choice.py`.
