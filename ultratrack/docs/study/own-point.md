# The follower's own point in a contrast scan (X-T2 4.41)

Idea 1 of [ideas-away.md](ideas-away.md): Fuji's contrast scan measures each of the 25 points by itself, so ask the follower's own point and not Fuji's pick. The marks: [README.md](README.md). Nothing here was measured on a camera; in particular the noise of a single point is not known, and it decides. The scene scripts' colours: see the note there.

## What the record says about each point
- The 25 places are cleared when the request begins (`0x176b84c`), written when the scan is over (`0x176b530`), and then the tracker is called with the record (`0x176cd24`) [R, E]. Fuji itself takes "+0 not 0" as "there is one" (`0x176a9b0`) [R]. A request that scans twice leaves a point's first place if the second gives none [R].
- **A place is no proof of a peak.** A point whose contrast only rises or falls through the scan has its place at that end of it [E].
- +0 is a kind: 1, or 4 for some points in Fuji's long scans [E]; what decides was not read.

## Does it solve "goes away at the side"? (study on the computer)
**One scan straight away: no, dead. A small look to both sides first and then the scan: just alive, for a subject that doesn't turn, if a single point's noise is 15 % or less. That noise is not known.** The second one is built ([short-search.md](short-search.md), "A look to both sides first").

### How
- Rendered busy scenes, the follower's real square and its real "sure", the movement during the scan [C]. Subject's and background's share of each of the 25 points from the masks. Contrast against focus: a curve 2 to 8 depths wide, background 3 to 12 depths behind, noise per point and picture 5, 15, 30 % [A]. Then **Fuji's own evaluation**, scan's end and records in the emulator [E], five pictures as in our short search.
- Three truths for each ask: not moved, 3 to 12 depths away, 3 to 12 nearer. Wrong: more than 3 depths off.
- **Chosen on used seeds** (busy 7000-7059; far:2, far:4 5000-5011: 218 asks with the follower sure), frozen. **Then fresh: busy 9500-9519, far:2 and far:4 9500-9509**, 40 scenes, 38 with an ask, 127 sure asks in 29 of them, 41 not sure. Many asks are from the same scene: the real uncertainty is larger than n says.
- (a) keeps the same side towards the camera (turns at most 25 degrees), (b) turns.

### Rules
- **own**: the peak of the follower's point. **own, not where the background is**: refused if at least half of the points beside the subject (3 or more with a peak) are within 2 depths of it.
- **front**: of the 3 x 3 points about the own one, the nearest place that two agree on within 1.5 depths; refused by the background in the same way. The one chosen for building.
- **fits the size**: also within 3 depths of what the size says, with 3 % error [A]. **both**: own with both conditions.

### Fresh scenes, straight away, sure
Background taken though the subject had **not moved**, of 127; limit 5 % = 6:

| rule | farther, noise 5 / 15 / 30 % | nearer | farther, only (b), of 32 |
|---|---|---|---|
| Fuji's pick | 56 / 64 / 72 | 2 / 15 / 50 | 14 / 19 / 17 |
| own | 17 / 19 / 21 | 0 / 1 / 5 | 5 / 6 / 6 |
| own, not where the background is | 1 / 3 / 7 | 0 / 1 / 5 | 1 / 3 / 2 |
| **front** | **1 / 8 / 13** | 1 / 2 / 9 | 0 / 4 / 1 |
| front, fits the size | 0 / 3 / 9 | 0 / 2 / 6 | 0 / 1 / 1 |
| both | 0 / 2 / 4 | 0 / 1 / 3 | 0 / 2 / 1 |

On the used ones front had 5 / 4 / 9 of 218: it did not hold. `both` stays under the limit on either set, but finds the fewest, and to name it the winner now would be choosing on the fresh scenes; its size is assumed.

Found of those that **moved** and don't turn (a), of 95 (and wrong), then those that turn (b), of 32:

| rule | farther (a) | farther (b) | nearer (a) | nearer (b) |
|---|---|---|---|---|
| Fuji's pick | 92 / 83 / 78 (2 / 11 / 17) | 24 / 26 / 26 | 69 / 77 / 83 (0 / 3 / 6) | 21 / 21 / 21 |
| own | 80 / 70 / 50 (8 / 10 / 6) | 28 / 23 / 16 | 73 / 67 / 48 (4 / 5 / 7) | 21 / 18 / 12 |
| own, not where the background is | 59 / 52 / 41 (0 / 2 / 2) | 16 / 12 / 8 | 71 / 64 / 45 (0 / 0 / 3) | 21 / 15 / 11 |
| front | 63 / 60 / 57 (1 / 3 / 10) | 18 / 18 / 16 | 71 / 69 / 67 (3 / 3 / 9) | 23 / 24 / 21 |
| both | 53 / 43 / 36 (0 / 0 / 0) | 12 / 7 / 7 | 63 / 56 / 40 (0 / 0 / 2) | 18 / 15 / 7 |

Front, noise 15 %, farther (a):
- by movement: 3 to 5 depths 26 of 41, 5 to 8 7 of 9, 8 to 10 25 of 42, 10 to 12 2 of 3
- by distance: under 1.5 m 32 of 35, 1.5 to 3 m 17 of 29, 3 to 6 m 10 of 21, over 6 m 1 of 10
- by the head in the picture of 640: under 40 pixels 11 of 31, 40 to 70 7 of 14, 70 to 120 8 of 9, more 34 of 41

**No peak:** back to the old distance, as today: no harm, no gain. Farther (a): the own point has none in 7 / 15 / 39 of 95; front gives none, or refuses, in 31 / 32 / 28.

### Fresh scenes, a look to both sides first
The own point's contrast at -2.5, 0 and +2.5 depths; on only to the side that is 10 % better than the middle and than the other one, otherwise back. Then the scan that way with the rule. The look in this table is calculated [C]; it has since been built and run in the emulator with Fuji's scan code, see [short-search.md](short-search.md), "A look to both sides first". `ultratrack/sim/points/both_sides.py work/fresh` makes the row `front` again with the whole numbers of the camera's code: the same in all 1143 cases (on the used scenes 1 of 1962 differs).

| rule | not moved: background taken, of 127 | farther found (a) of 95, (b) of 32 | wrong (a), (b) | nearer found (a), (b) | wrong (a), (b) |
|---|---|---|---|---|---|
| own, not where the background is | 0 / 1 / 2 | 58 / 42 / 28, 16 / 9 / 7 | 0 / 2 / 3, 0 / 1 / 0 | 55 / 45 / 25, 16 / 9 / 4 | 0 / 1 / 4, 1 / 2 / 1 |
| **front** | **0 / 2 / 4** (3 %) | **61 / 49 / 35, 16 / 15 / 12** | 2 / 3 / 9, 1 / 1 / 0 | 56 / 50 / 43, 17 / 15 / 13 | 2 / 3 / 8, 1 / 1 / 1 |
| front, fits the size | 0 / 1 / 3 | 57 / 44 / 27, 13 / 11 / 12 | 0 / 0 / 1, 0 / 0 / 0 | 51 / 44 / 39, 15 / 15 / 11 | 1 / 0 / 0, 0 / 0 / 0 |

- Under the limit on the used scenes too (front 3 / 0 / 4 of 218). At 30 % the 4 of 127 could be 8 % in truth (95 %).
- Farther, (a): 64 / 52 / 37 % found; (b) 50 / 47 / 38 %, with 1 / 1 / 0 wrong of 32: turning makes it no worse here, as the scan doesn't look at the outline.
- A wrong place after a real movement: the picture was unsharp already and stays so.
- Most who have not moved are not sent anywhere: the look says "stay" in 116 / 101 / 80 of 127.

### Seen to fall on both sides
The end of a scan counted as a place: contrast that rose all the way sent the lens 10 depths off, "in focus". Now the points whose place it is must have a worse picture before their best one and after it, from another place of the lens ([short-search.md](short-search.md)). Nothing else was changed, and it can only refuse. `front` after a look, before -> after (`ultratrack/sim/points/both_sides.py work/fresh`), noise 5 / 15 / 30 %:

| | not moved: background, of 127 | found (a) of 95 | found (b) of 32 | wrong (a) | wrong (b) |
|---|---|---|---|---|---|
| farther | 0 / 2 / 4 -> 0 / 2 / 3 | 61 / 49 / 35 -> 60 / 48 / 34 | 16 / 15 / 12 -> 15 / 14 / 12 | 2 / 3 / 9 -> 0 / 1 / 6 | 1 / 1 / 0 -> 0 / 0 / 0 |
| nearer | | 56 / 50 / 43 -> 45 / 41 / 30 | 17 / 15 / 13 -> 13 / 11 / 10 | 2 / 3 / 8 -> 0 / 1 / 0 | 1 / 1 / 1 -> 0 / 0 / 0 |

**The price is nearer.** Of the 33 lost there without a turn 32 were subjects 8.9 to 11.6 depths away, beyond the last picture before the scan's end at 10: their place was mostly that end, and within 3 depths of the truth. A longer way would find them; not tried. The used scenes say the same: farther (a) 81 / 70 / 56 unchanged, nearer (a) 77 / 67 / 49 -> 63 / 52 / 33.

### A look that is seen less (study only, not built)
**Not worth it as far as tried: half the step halves the look, but costs a quarter of the finds, and more needless looks then go on to a scan of 10 depths.** `ultratrack/sim/points/looks.py`; scans, `front` and "seen to fall" as above, only the look differs. Its noise is drawn 40 times for each ask, so the numbers are means. Scenes of `work/fresh`, by now used for choosing; noise 5 / 15 / 30 % [C]. Not moved: of 127; found and wrong: of 95 (a) and 32 (b).

| look | background, asked farther | asked nearer | farther found (a) | (b) | wrong (a + b) | nearer found (a) | (b) | wrong (a + b) | largest way against / with | needless: sent on | needless: way, mean | look, ms [E] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **both ways, 2.5 (built)** | 0 / 0.8 / 3.2 | the same | 60 / 49 / 38 | 15 / 13 / 11 | 0 / 1.8 / 4.9 | 46 / 39 / 27 | 12 / 10 / 9 | 0 / 0.4 / 2.2 | 3.75 / 3.75 | 12 / 23 / 40 | 4.3 / 4.9 / 5.7 | 109 |
| **both ways, 1.25** | 0 / 0.8 / 3.8 | the same | 50 / 34 / 26 | 12 / 9 / 7 | 0.2 / 1.6 / 4.5 | 37 / 27 / 20 | 10 / 7 / 7 | 0 / 0.4 / 2.2 | 1.9 / 1.9 | 13 / 35 / 53 | 2.7 / 4.1 / 5.3 | 91 |
| one way, 2.5 | 0 / 2.5 / 3.0 | 1.0 / 1.9 / 3.8 | 61 / 49 / 41 | 16 / 14 / 12 | 0 / 1.7 / 4.7 | 50 / 43 / 30 | 14 / 12 / 10 | 0 / 0 / 1.9 | 1.25 / 3.75 | 13 / 23 / 37 | 4.4 / 4.9 / 5.6 | 109 |
| one way, 1.25 | 0 / 3.0 / 3.9 | 1.0 / 1.9 / 4.5 | 50 / 38 / 33 | 14 / 11 / 10 | 0 / 1.1 / 3.9 | 38 / 33 / 24 | 12 / 10 / 8 | 0 / 0 / 1.7 | 0.6 / 1.9 | 14 / 37 / 49 | 2.7 / 4.2 / 5.0 | not run |
| one way from 0, 2.5 | 0 / 2.0 / 2.3 | 1.0 / 1.8 / 3.3 | 60 / 49 / 41 | 15 / 14 / 12 | 0 / 1.6 / 4.8 | 52 / 45 / 31 | 14 / 12 / 10 | 0 / 0 / 1.9 | 0 / 5 | 10 / 17 / 31 | 5.4 / 5.7 / 6.2 | 109 |
| one way from 0, 1.25 | 0 / 2.7 / 3.5 | 1.0 / 1.9 / 4.3 | 50 / 38 / 33 | 14 / 12 / 10 | 0 / 1.1 / 3.9 | 40 / 34 / 25 | 12 / 10 / 9 | 0 / 0 / 1.7 | 0 / 2.5 | 10 / 29 / 44 | 3.1 / 4.2 / 5.1 | not run |

- Way in depths from the held place. "Sent on": of 127 needless asks, those after which a scan of 10 depths follows (one way: asked farther). "Way, mean" counts 10 for those and the look's largest way for the others (one way: asked farther).
- **One way** (the way the size says; the scenes take that to be right for a real change): pictures at the held place and 2.5 towards. **From 0:** the lens starts where it is, pictures at 1.25 and 3.75 (0.6 and 1.9), the second 10 % better than the first. They find as many or more, but a needless ask takes the background more often than the limit (0 / 2 / 4 of 127): no look the other way speaks against it. From 0 with 2.5 keeps the limit when asked farther, not nearer, and goes farther out.
- **Frozen:** both ways, 1.25, the only smaller one within the limit. **Then once on fresh scenes** (busy 9600-9619, far:2 and far:4 9600-9609; 113 sure asks, 89 (a) and 24 (b)):

| look | not moved: background, of 113 | farther found (a), (b) | wrong (a + b) | nearer found (a), (b) | wrong (a + b) | needless: sent on | way, mean |
|---|---|---|---|---|---|---|---|
| both ways, 2.5 (built) | 0 / 1.2 / 4.1 | 61 / 48 / 39, 14 / 13 / 10 | 0.9 / 0.8 / 2.3 | 47 / 41 / 30, 12 / 9 / 7 | 2.0 / 2.0 / 2.0 | 9 / 21 / 39 | 4.2 / 4.9 / 5.9 |
| both ways, 1.25 | 0 / 1.1 / 4.4 | 48 / 35 / 29, 12 / 9 / 7 | 0.2 / 0.7 / 2.9 | 36 / 29 / 21, 9 / 6 / 5 | 2.0 / 1.9 / 1.9 | 14 / 35 / 51 | 2.9 / 4.4 / 5.6 |

  The same picture. At 30 % noise both are a little over the limit here (3.6 and 3.9 % of the asks, the limit is 3.1 %).
- **The run-up is a third of the way:** 1.25 of the 3.75 depths. Each picture is taken while the lens goes one step, and Fuji counts it half a step on, so a picture at -2.5 begins at -3.75 and one at +2.5 ends at +3.75. It is no slack before the first picture: the first place that the motor driver notes is the plan's `from` itself. A plan may start anywhere, also where the lens is [E, `both_ways.py from0`]; what then changes is where the pictures lie. Less run-up needs smaller steps. That a picture lies half a step on is Fuji's own count [R] and the emulator's assumption, not measured on a camera.
- **Time:** the look takes 91 to 109 emulator ms in any form, two pictures as long as three: most of it is Fuji's preparation and evaluation.

**How often it asks without a reason**, smaller included: the distance unchanged, the subject held at the side (`size_signal.py FOLDER both=1`).

| | minutes | nearer only | smaller too |
|---|---|---|---|
| 3000- (the size rule was chosen on them) | 50 | 1 | 2 |
| 4000- | 15 | 1 | 1 |
| turns | 3 | 0 | 0 |
| busy | 5 | 0 | 0 |
| together | 73 | 2 | **3: 0.04 a minute, one in 24 minutes** |

Three are few: up to 0.12 a minute is possible (95 %), and real people move more than drawn ones. Real changes of 2 and 4 half depths of field are noticed more often, as going away is now noticed too: 54 instead of 30 of 128, and 42 instead of 29 of 96. **So nearly every look a user sees should follow a real change;** the pumping at needless asks is rare as long as this holds on the camera.

### Together with the size
A scan farther only when the size speaks, and its place within 3 depths of the size's. **Here it takes the background in 0 of 127, but that is assumed, not measured:** the size study had no wrong step, so a needless ask never starts a scan in this trial. Of those that moved front then finds 63 / 60 / 56 of 95 (a), with 0 / 0 / 2 wrong, **if** the size speaks. In busy scenes it spoke in 0 of 22, and where it speaks its step is right within 2 depths mostly. The scan would only make a good step better: not worth its room.

### What is not known
- The noise of a real single point [A]: it decides. Below 15 % yes, at 30 % a third is found and a tenth goes wrong.
- Nothing stands in front of the subject here. **Front would take a branch or a shoulder before it** as the subject.
- The background is one plane [A]. The pictures are 18.3 ms apart, from the emulator.
- How long the look takes in a real camera (emulator: the ask to the result 270 to 350 ms), and how much the pumping disturbs: up to 3.75 depths to each side. The step is Fuji's divided by a whole number, so the look is 1.25 to 2.5 depths to each side, not always 2.5 as here.
- **So near that no column is beside the subject** (1.1 m) nothing refuses the background. With the subject in 2 of 5 columns and 5 depths nearer, the lens ended 0.8 depths from the held distance; with "seen to fall" (below) it ends at it (`nearer_narrow` in [short-search.md](short-search.md)). That is a missed find, not a new fault.
- All this only helps while the follower is on the subject.

Scripts: `ultratrack/sim/points/scenes.py`, `trial.py`, `rules.py` (rules and limits), `both_sides.py`, `looks.py`; `ultratrack/emulator/block_scans.py`. Tests: `ultratrack/tests/test_both_sides.py`, `ultratrack/tests/test_both_ways.py`.
