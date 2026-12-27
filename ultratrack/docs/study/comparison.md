# Two ways to a better follower, on the same frames

An older comparison of two prototypes: **guard** = checks and movement prediction around the original follower (`ultratrack/sim/guard.py`, [guard.md](guard.md)); **rebuild** = an early follower from scratch (`ultratrack/sim/rebuild/anchor.py`, [from-scratch.md](from-scratch.md)).
`stock` = original, `movement` = original with movement prediction only. **Both have changed since:** the rebuild became UltraTrack, whose results are in [ultratrack.md](../ultratrack.md). In particular, the rebuild's weakness with birds below is that of the early version. Nothing was tuned here.

## Short answer
- **Recomposing (rendered turns, subject fixed in the scene): no difference.** Kept 236 of 240 (guard), 238 (rebuild), 234 (movement), 109 (stock).
- **Synthetic, subject fixed in the scene: rebuild clearly better**, 290 of 300 kept against 187. Guard's own movement prediction is right there; it
  loses by believing a similar place far from it.
- **Synthetic, subject really moving: rebuild better, by less**, 227 of 340 kept against 157. Guard is better for a walker who passes behind something and for
  plain walkers.
- **Birds: guard better up to 50 px, rebuild better at 90 and 130 px, but only at noise 2:** in a clean sky (noise 0.5) it loses all 48 birds. From 50 px on, stock is
  as good as or better than guard.
- So at the time: keep guard and add single rules from the rebuild (last section), not the rebuild as it was.

## What was compared
- Same frames and same start pixel for all, seeds 200 up (renders 100-104), 35 mm, hand version 2. The marks are those of `ultratrack/sim/score.py`; focus is left out.
- **Distances:** only guard gets any: the modelled readings of `ultratrack/sim/guard_bench.py` (20 % missing, one measurement per 33 ms; renders: from the depth
  map). Stock, movement and rebuild get pictures only. So guard has more information, and also the choice of focus points in its loop.
- **Rendered:** the group "Rendered" (Blender, flowers and fern). **Synthetic:** all others, birds are drawn. No camera images.
- *fixed*: the subject stays in the scene, only the camera moves (lookalike: it moves 25 px). *moving*: it moves against the scene. 30 frames/s unless the group says 60; birds
  always 60. The 60 frames/s runs repeat scenes of the 30 frames/s runs: no new evidence about scenes.
- "Rebuild" says "held by the scene" when it does not see the subject; that counts as lost.
- Cells: kept/back/lost/slip/drift, longest miss of all runs in ms, % of frames wrong, % reported lost, box jitter in px. *back* = right at the end, but lost or wrong on the way.
- In `walkhidden` a walker passes behind something fixed for 0.8 s. No version can get "kept": partly covered counts as visible. Compare back with the rest.

### Together

| pictures and subject | runs | stock | movement | guard | rebuild |
|---|---|---|---|---|---|
| Birds, moving | 168 | 43/58/38/4/25, 1583, 5, 20, 1.8 | 42/42/38/5/41, 1583, 9, 22, 1.9 | 29/43/95/1/0, 1583, 0, 39, 1.5 | 20/22/117/5/4, 1583, 1, 43, 1.5 |
| Birds, picture noise 0.5, moving | 48 | 17/14/9/2/6, 1583, 3, 16, 1.7 | 21/13/7/3/4, 567, 2, 14, 1.7 | 11/15/22/0/0, 1583, 0, 27, 1.4 | 0/0/48/0/0, 1583, 0, 91, 1.3 |
| Rendered, 60 frames/s, fixed | 80 | 68/2/0/4/6, 851, 12, 0, 1.4 | 78/1/0/1/0, 167, 1, 0, 1.4 | 80/0/0/0/0, 17, 0, 0, 1.1 | 78/2/0/0/0, 66, 0, 2, 0.7 |
| Rendered, fixed | 160 | 41/5/0/9/105, 933, 66, 0, 25.9 | 156/1/0/3/0, 200, 1, 0, 1.4 | 156/3/1/0/0, 334, 0, 1, 1.1 | 160/0/0/0/0, 67, 0, 2, 0.8 |
| Synthetic, 60 frames/s, fixed | 40 | 10/5/0/0/25, 1684, 41, 3, 4.9 | 12/6/1/0/21, 1684, 33, 2, 1.7 | 31/4/0/0/5, 1233, 7, 2, 1.1 | 40/0/0/0/0, 817, 0, 2, 0.8 |
| Synthetic, 60 frames/s, moving | 80 | 26/1/12/0/41, 1917, 28, 15, 2.2 | 26/2/12/0/40, 1917, 27, 15, 2.2 | 24/55/0/0/1, 1884, 1, 13, 1.1 | 26/35/9/4/6, 1750, 7, 20, 1.0 |
| Synthetic, fixed | 300 | 122/48/14/31/85, 1965, 27, 10, 1.5 | 175/43/5/30/47, 1965, 20, 5, 1.4 | 187/63/10/32/8, 1232, 12, 7, 1.2 | 290/6/1/3/0, 866, 0, 4, 0.8 |
| Synthetic, moving | 340 | 141/17/38/4/140, 1932, 21, 12, 1.5 | 148/8/34/1/149, 1932, 21, 11, 1.6 | 157/89/75/0/19, 1932, 4, 23, 1.2 | 227/59/39/5/10, 1865, 3, 15, 0.9 |

The tables of the single cases are left out here; `ultratrack/sim/rebuild/compare.py` makes them again.

### Which bird size works to the end (clear sky; kept, back of 12)

| px | stock | guard | rebuild | the same at noise 0.5: stock | guard | rebuild |
|---|---|---|---|---|---|---|
| 25 | 10, 2 | 12, 0 | 0, 0 | - | - | - |
| 35 | 7, 5 | 11, 1 | 0, 0 | 7, 4 | 9, 3 | 0, 0 |
| 50 | 8, 2 | 2, 8 | 0, 5 | 8, 2 | 2, 8 | 0, 0 |
| 70 | 2, 6 | 0, 5 | 2, 2 | - | - | - |
| 90 | 0, 5 | 0, 1 | 3, 1 | 0, 4 | 0, 1 | 0, 0 |
| 130 | 3, 4 | 0, 3 | 7, 2 | 2, 4 | 0, 3 | 0, 0 |
| 215 | 6, 3 | 4, 4 | 4, 5 | - | - | - |

Guard: 25 and 35 px are kept, 50 px mostly comes back, 70-130 px are mostly lost for good. Rebuild: only 130 and 215 px are mostly right at the end, and only at noise 2.
Clouds, trees, a branch or blue sky behind a 90 px bird: nobody keeps one (rebuild 4 of 12 when the bird is moved to the side).

## Where one beats the other, and why
Reasons come from the saved runs and from logging guard in up to 4 runs of each case; the counts are runs in which one ends better.

**Rebuild better**
| cases | runs | what guard does |
|---|---|---|
| plain subject before plain background (`same`, `nodetail`) | 36 of 40 | On the first frame the expected place is exact, and the original finds one 60-80 px away that looks as good (0.36 against 0.37). Guard accepts it. |
| similar one beside it | 9 of 40 | The expected place is 2 px off at most; the other one is 100-120 px away and accepted (or the right place refused at a difference of 0.47). |
| hidden by something in a turn | 15 of 40 | Expected place 3-7 px off. While hidden, the wide search accepts background 100-190 px away (difference 0.46-0.47, limit 0.5), some for good. |
| small, small and walking | 14 of 60, 46 of 120 | The right place is found and refused: guard's look is 32 px wide, on a subject of 16-24 px most of it is background, which changes. |
| gets larger, changes its texture | 11, 19 of 20 | The right place is refused, the look has changed too much (logged for `grows`; for `morphs` concluded from the case). The rebuild takes a second look. |
| birds of 90 and 130 px, noise 2 | 4 and 8 of 12 | Refused at the right place when the wings have moved; at the sharp turn it is lost for good. |
| there and back at once, missing frames | 15, 4 of 20 | Expected place right within 5 px, but the original finds nothing in the blurred picture, for more than two frames. Comes back. |
| fast runner, walks during a turn | 20 of 40, 7 of 20 | The prediction knows the scene's movement only and is one step of the subject (25-90 px) behind; a blurred right place is refused (0.54). Mostly comes back. |

**Guard better**
| cases | runs | what the rebuild does |
|---|---|---|
| plain walker with hardly any detail | 11 of 20 (60 frames/s: 7 of 10) | Stays where the scene puts it and says "locked" while the subject walks away, 3 px per frame. |
| walker hidden 0.8 s | 6 of 40 (60 frames/s: 9 of 40) | Its place stays with the scene; it finds the walker later or not at all. Guard finds it again at once. |
| fastest runner (90 px) | 7 of 20 | Blurred, not accepted; then it waits where the scene is, 325 px from where the subject stopped. |
| birds up to 50 px, all birds in a clean sky | most | Refuses small ones; in a clean sky its scene movement jumps. |

## Which parts of the rebuild would help guard
Guard already has background motion as a prediction. Added up over 0.8 s it is 6-11 px off in the median, 22 at most (rebuild's: 1-5, at most 16), measured on
hidden, crossing and rendered scenes: good enough, except when the whole view is covered (90 % value 178 px, rebuild 2) and before a plain background of the subject's
colour (73 px, rebuild 277). Costs are estimates, for the firmware; guard now: about 0.2 million instructions per frame, 4 KB.

| part | would address | cost | remarks |
|---|---|---|---|
| **1. Cost for the distance from the predicted place**: a far place must look clearly better than the predicted one, also in the wide search and while hidden | lookalike, hidden, plain on plain: up to 60 of the runs above | about 0.3 KB code, no memory, under 0.05 million (the predicted place is compared already) | Take the cost only. **Not** the rule "stay if nothing says otherwise": it leaves plain walkers behind. Test with `dullwalk` and `runner`. |
| **2. "Not seen", held at the predicted place**: while lost, report and search from the prediction; accept a far place only after some time, or if it returns clearly alike | hidden, returning; the box and the focus point window no longer run off (up to 200 px now) | about 0.2 KB, no memory, nothing per frame | Limit the place to the picture. For a walker add part 3, or it is searched in the wrong place. |
| **3. The subject's own speed** added to the prediction | runner, walks in a turn, walker behind something: up to 27 runs | about 0.1 KB, 8 bytes | The rebuild halves it on each unseen frame, so it does not help it when hidden. |
| **4. Parts of the look may be background** (they stayed with the scene) | small and walking: up to 60 runs | about 0.7 KB, 0.2 KB, 0.1 million | Not with the rebuild's fixed areas and limits: they refuse small birds. Needs a size or contrast measured on the subject. Uncertain. |
| 5. A second look after gradual change | grows, morphs: up to 30 runs | about 0.1 KB, no memory (replaces one) | A later guard does part of it by distance. |
| Not: the rebuild's search for scene movement | almost nothing left to gain | 1 million or more, 120 KB as written | It jumps in a clean sky. |

**Most of the gain for the least: parts 1 and 2, then 3.** The runs are upper limits: none of these parts was built or tested, and they overlap. Parts 1-3 together are about 0.6 KB of
code and next to no memory. They do nothing for birds of 50 px and up: there guard's look refuses a bird whose wings have moved (the box is within 3 px while it says "lost"), which stock follows.

## How sure
High: rendered turns are equal; the reasons for lookalike, hidden and plain subjects (exact prediction, wrong place accepted). Medium: the sizes of the differences, since all cases but the turns are drawn, and made by the
same hand as the rebuild. Low: costs, and how much of the "up to" numbers would really be gained.
