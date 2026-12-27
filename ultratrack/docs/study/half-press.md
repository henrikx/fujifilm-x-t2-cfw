# Half press in AF-C, Wide/Tracking: why the boxes hop (X-T2 4.41)

**[F]** here: measured on recordings of a test camera's screen while half press was held on a plain, still subject. Marks: [README.md](README.md).
Run: the original point choice and box group, in a sequence of measurements (that script is not in this repository). Read only: how requests start and end. Not run: the AF task itself, lens, exposure.

## Answer
1. **The hop is most likely the point choice, not the follower.** While the subject is nearly still, no box is on it in 31 % of the frames that show boxes, and
   the furthest box is **never more than 3 points from the subject's centre**. [F: 226 frames, but only from about 17 separate moments] That is the reach of the 5x5 window around a follower that is still on the subject. [I]
2. **It needs moments in which the subject gives no valid distance at all, or nearly none.** Then the best background point in the window wins. [M]
   Whether the real subject fails like that has not been observed; it is an assumption that fits.
3. **Valid but wrong distances do not make it hop.** Up to 60 % wrong readings on the subject: boxes off the subject 0 % of the time. [M] The follower's point has 85 extra points and wins with any distance.
   They make the group change shape, and they can send the *focus* to the wrong distance while the box looks right.
4. **The sequence reproduces the recorded kind of hop, and roughly its numbers, but only with chosen inputs**: whole subject unreadable 60 % of the time, one measurement per 80 ms (table). It does not prove them.
5. No path was found that ignores the follower or the window during a held half press. The contrast fallback comes only after 60 measurements in a row (or 3 s) without a usable one.

Confidence: that the choice and not the follower makes the hops on the still subject: medium. That the cause is missing readings on the subject: medium. The 80 ms: low.

## Side by side
Hand-held camera (`ultratrack/scene/hand.py`: measured tremor, uneven turns with overshoot, a new turn every 1.5 s, peaks 8-33 degrees/s). Subject 3.4 x 2.8 points, background 40 depths of field behind,
follower right unless stated, 20 seeds of 12 s. Shares of time in %, rates per second with boxes. "Still" = subject moved under half a point in 0.25 s. "Off" = no box on the subject. Inputs were set beforehand on a coarse grid, not fitted.

| | still, off | furthest box when still | an off spell, frames | off spells/s | gap first | no box | set lasts 10/50/90 %, frames | shape/s | single box jumps 1 / 2+ points, per s |
|---|---|---|---|---|---|---|---|---|---|
| **recorded** [F] | **31** | **3.0** | **4** | **2.4** | **30** | **41** | **2 / 5 / 10** | **3.5** | **0.9 / 0.6** |
| good readings | 0 | 1.5 | - | 0.0 | - | 0 | 2 / 2 / 10 | 8.8 | 0.0 / 0.0 |
| 60 % wrong (background's distance) | 0 | 1.5 | - | 0.0 | - | 1 | 2 / 4 / 10 | 12.6 | 0.0 / 0.0 |
| 60 % wrong (any distance) | 0 | 1.5 | 1 | 0.2 | 3 | 4 | 2 / 8 / 40 | 2.9 | 0.3 / 0.0 |
| whole subject invalid 60 %, every 33 ms | 12 | 2.5 | 2 | 2.3 | 82 | 66 | 2 / 2 / 4 | 11.3 | 0.4 / 0.2 |
| **whole subject invalid 60 %, every 83 ms** | **25** | **3.2** | **5** | **2.4** | **53** | **30** | **3 / 5 / 6** | **6.5** | **0.5 / 0.5** |
| the same, every 150 ms | 28 | 3.5 | 9 | 1.5 | 0 | 0 | 3 / 9 / 9 | 5.5 | 0.2 / 0.2 |
| the same, 83 ms, group vote off | 55 | 2.5 | 5 | 3.7 | 0 | 0 | 3 / 5 / 6 | 8.3 | 1.1 / 1.8 |
| follower strays 1 point | 13 | 4.0 | 2 | 2.1 | 32 | 27 | 2 / 4 / 12 | 6.6 | 0.2 / 0.0 |
| follower strays 1.5 points | 47 | 5.3 | 3 | 5.1 | 57 | 54 | 2 / 4 / 10 | 4.8 | 0.2 / 0.1 |
| held still, even tremor: good readings | 0 | 1.5 | - | 0.0 | - | 0 | 2 / 2 / 6 | 6.0 | 0.0 / 0.0 |
| held still, jolts: good readings | 0 | 1.5 | - | 0.0 | - | 0 | 2 / 2 / 12 | 6.5 | 0.0 / 0.0 |
| control, fixed camera: good readings | 0 | 1.2 | - | 0.0 | - | 0 | 2 / 2 / 4 | 6.8 | 0.0 / 0.0 |
| held still, even tremor: 60 % wrong (any) | 0 | 1.5 | 1 | 0.1 | 0 | 1 | 2 / 8 / 46 | 2.2 | 0.4 / 0.0 |
| held still, jolts: 60 % wrong (any) | 0 | 1.5 | 1 | 0.1 | 3 | 1 | 2 / 6 / 40 | 2.7 | 0.5 / 0.0 |
| control, fixed camera: 60 % wrong (any) | 0 | 1.5 | - | 0.0 | - | 0 | 2 / 6 / 156 | 1.0 | 0.0 / 0.0 |
| held still, even tremor: subject invalid 60 %, 83 ms | 28 | 3.5 | 5 | 2.5 | 50 | 27 | 3 / 5 / 10 | 6.4 | 0.6 / 0.4 |
| held still, jolts: subject invalid 60 %, 83 ms | 27 | 3.5 | 5 | 2.5 | 51 | 29 | 3 / 5 / 7 | 6.4 | 0.5 / 0.4 |
| control, fixed camera: subject invalid 60 %, 83 ms | 33 | 2.5 | 5 | 2.1 | 51 | 22 | 5 / 5 / 10 | 6.7 | 0.1 / 0.4 |

- Hand: all rows use the even tremor (`Hand.even`, the same as version 1 of `ultratrack/scene/hand.py`), the closest to the calm part of the recording; "jolts" is version 2 (`Hand.tremor`), about twice as rough as holding still there.
- **The hand's shake is not the cause, even, with jolts or none.** With good readings no box leaves the still subject. With an unreadable subject it is 28, 27 and 33 % off, with 0.4 single jumps of 2 points or more per second in all three.
  Shake adds 1 point shifts (0.5-0.6/s against 0.1/s), where the subject's centre lies near the border between two points. Turning with jolts gives the same picture as turning without. [M]
  Not included: motion blur making the readings fail, and the follower losing the subject in a jolt (it is assumed right). So shake could still be what makes the subject unreadable.
- The recorded 41 % without boxes includes boxes hidden by blur of the recording, so "no box" and "gap first" are upper limits there.
- **Straying follower against missing readings:** a follower that strays enough also takes boxes 4-5 points away (the choice alone: 2.5-3.5) and hardly ever gives a single box a clean 2 point jump. The recording has jumps, and nothing beyond 3.
- Boxes that lag the picture don't explain it: hops are most frequent when the subject is still, and comparing with the subject's earlier place doesn't bring the boxes closer. [F]
- Not reproduced: the recorded few shape changes (3.5/s; the simulator mostly gives 5-13 with the vote on). A real group probably changes less, because real distances of neighbours are not independent [I].

## The sequence
1. Press: the first request (kind 0 or similar) measures in the 5x5 window around the point **the user chose** (`0x1769fc8` stores it). [R] The first record alone keeps the previous point if valid.
2. It ends: `0x17338ec` (param 0) turns the same request into **kind 8** if the "continue" flag is set, calls the result function, and AF goes on. [R]
3. Every kind 8 request: `0x175a10c` starts it, `0x1769fc8` -> `0x17aed0c` copies the follower's latest point, `0x17aed68` centres the window there. Record mode 6. [R]
4. **One sensor reading per result** in kind 8 (`0x18af5d4` = 1; the first scan may repeat and combine several). [R]
5. `0x177081c` fills the record, runs the tracker and choice, reports the point (`0x17b0734`), and decides: lens moves, lens holds (no usable result), or contrast. [R]
   Contrast only if record +0x158c is 0: 58-60 records in a row without a usable reading, or 3 s. [R, run] Then the whole subject *and* the window must be blank, so it can't be the cause of short hops.
6. The group is stored and redrawn ("The boxes" below).

**What gives about 80 ms?** Not found. No timer or constant of that size was seen; a new request starts when the last one has ended, so it is exposure + evaluation + possibly lens movement [I].
The recorded 80 ms is how long a set *lasts*, not the cycle: 10 % of the sets last 33 ms. Model cycles of 33 and 83 ms give medians of 2-5 frames. [M]

The full press and bursts: [port.md](../../../docs/port.md).

## Other paths
- **Area mode 5 is Wide/Tracking: confirmed.** The picture's maker note 0x1022 is written as 0x200 for mode 5, 0x100 for 3 and 7, and 1 for 2, 4, 6 and 8 (`0x16c9640`); its public meaning is 0x200 Wide/Tracking, 0x100 Zone, 1 Single point. [R; that this field is the same mode number: I]
- **Weight sets:** 0x504x is used for area modes 6 and 8, 0x505x for 7 (zone), 0x506x for the rest (`0x18af684`). [R] So 504x/505x play no part here.
- **Combined area:** a 26th area over the whole window is measured too. It is never a candidate for the choice, but if it is the sensor stage's own pick (`0x18a552c`: the nearest valid one, allowed only if option +0x1a is set), the group's vote is skipped. [R]
  The option's value was not traced, hence "vote on / off" above. The recorded hops without a gap (70 % at least) fit a slow cycle or a vote that is sometimes skipped.
- **16:9:** the window's clamp has cases that narrow the columns for some picture shapes (which ones: not traced), never the rows; so the window may include rows 0 and 6, which lie partly outside the picture. [R] They matter only with the subject near the top or bottom.

## Dim light: what the camera does
- A point has 12 part readings. Too few usable, or too little agreement -> invalid (2), no candidate. Low quality (1) counts exactly like good in the choice. [R, run]
- Nothing usable in the window: old boxes stay for two records, then vanish; focus stays. [R, run]
- The subject unreadable but the background readable: **the background is taken at once, without a check that it is the subject.** [R, run] The distance prediction (48 at most) only ranks what is left.
- Noise of 5 depths of field: no hops, but 83 % single boxes. [M] The recorded 55 % single boxes fit noisy or disagreeing distances.
- Likely ways to get a valid but wrong distance [I]: a point that covers the edge and the background, a repeating pattern, a strongly blurred background. Effect: wrong focus, not a wrong box.

## A tracker of our own: which causes go away?
| cause | avoided by not using Fujifilm's choice? |
|---|---|
| box and focus jump to the background when the subject is unreadable for a moment | **yes**: draw the box from the follower, hold the last distance, take a new one only if it fits |
| group changes shape although nothing moved | **yes**: the box need not come from the distances |
| restart on the background after a loss, because the AF task reports the chosen point | **yes** |
| the subject gives no valid distance | **no**. Focus can only be held or predicted; if the subject moves in depth meanwhile it gets soft |
| valid but wrong distance at the subject | **partly**: a jump can be rejected, a small or lasting error can't |
| time between measurements | **no** |
| follower wanders on a plain subject or slips on a background of its colour | not by a new choice; needs a better follower ([follower-slip.md](follower-slip.md)) |

## Does the window follow? (question e)
- **Who sets kind 8:** `0x17338ec`, when a request finishes. If the "continue" flag is set and the request was not kind 1, the same request goes on as kind 8. [R]
- **The continue flag** comes from `0x17afe6c` (written in `0x175a10c`). In area mode 5, outside a burst, it is true for kinds 3, 8 and 10 always, and for kinds 0, 6 and 9 if setting +0xe0 (`0xd32280`) is 1 or flag `0xd2de50` is 1.
  It also needs `0xd248a4` != 1 and `0xd34158` != 1. [R] That these stand for AF-C and a held button is [I]; the switch was not traced.
- Each new request resets the follower's stored point to the user's point unless it is kind 7 or 8 or a "button held" flag is set (`0x1769fc8`). [R]

## How the point is chosen (`0x18b14d4`, weights loaded in `0x18b5118`)
Weight set by record +9: 3 -> 0x504x, 4 -> 0x505x, anything else, so also 5 -> **0x506x**. [R]

| part of the score | points |
|---|---|
| valid measurement, below the limit at record +0x32 | 200 |
| valid, at or beyond that limit | 110 |
| **no valid measurement** | **not a candidate** |
| the follower's point (0x506d) | 85 |
| within 1 point of it and at a similar distance (0x506c), only if the follower's point itself is valid and below the limit | 48 |
| distance close to the prediction: one step of 48 39 28 25 18 15 | 48 at most |
| other points at the same distance (0x5066-0x5068, [point-choice.md](point-choice.md)) | 10, 15, 20 |
| nearness to the window centre | 1 per step |

- Most weights are lower when the previous distance was close to the prediction (x 0.69-0.38, ids 0x5073-0x5078), and are halved after a frame without a usable result (record +0x1538). [R: arithmetic; I: meaning]
- "Valid" is the quality byte at candidate +0 (0 or 1 of 0-2), written before this code. What makes it 2: [point-choice.md](point-choice.md), "Invalid".
- In the first record only (count below `0x1b5647e`, which is 1) a separate rule applies: keep the previous point if it is valid, otherwise score without the prediction. [R]

## The boxes
- `0x1769a44` stores the group when a measurement ends: count at +0x1c of its result, points from +0x20. [R]
- `0x17af6f8` redraws between measurements, at most every 20 ms (0x1650b), in Wide/Tracking and with the follower running. `0x17af570` shifts the whole group by (follower's point - group's anchor). [R]
- **No boxes:** the measurement returned a group of 0 points, or the shift puts every point outside the grid. [R] When it returns 0: [point-choice.md](point-choice.md), "Boxes".
- A loss by the follower does not remove boxes. [R]

## Open
- Not observed: the share of invalid points on a real plain subject. A recording of the screen can't show it; a log of the quality bytes on the camera would.
- The time from one request to the next, the option for the combined area (request +0x26), and whether the lens must stop first.
- The 3 point limit rests on one recording with the subject still in few moments, and on where the subject was found by matching.
- After a scan that moved the focus far enough, the follower is started again at the point the user chose, even if the camera has turned since. [R: 0x175e990 -> 0x175eb5c -> 0x17b05e4] Not run.

## What a second recording showed
A second recording of the screen, 127 s of AF-C Wide/Tracking on a small subject with recomposing at up to 56 deg/s, 3243 frames with boxes [F]:
- No box touched the subject in 31 % of the time with boxes: 52 % in swings, 27-38 % when the camera was nearly held.
- **In swings most of it is lag:** the boxes lie where the subject was 0.4-0.5 s before. Shifted back by that time, 12 % instead of 52 % are off in swings, 23 % instead of 31 % over all. The cause was not proven; [square.md](square.md) has the parts that were found.
- **The rest is boxes 1-2 points beside it for up to 5 s.** In 87 % of these frames the nearest box is inside the 5x5 points the camera may choose from, and the original follower, fed with the recording, was on the subject in 81-90 % of them. So the choice of the point is the likelier cause (medium). The recording can't show where the camera's own follower was.
- The simulator doesn't repeat it by itself: 4 % off. It reaches that size only when all points on the subject are made unreadable for part of the time (44 % off at 40 % unreadable). That they are is a guess.
- Boxes: 4 in the median, 3.0 changes a second; their middle moves over 1 point 0.39 times a second. Changes of brightness (0.3-0.8 stops at 3-7 stops/s) were too few to be the main cause.

The recordings and the scripts for them are not in this repository.
