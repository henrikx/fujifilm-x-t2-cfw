# A short contrast search from Fuji's own scan (X-T2 4.41)

Marks: [README.md](README.md); [E] here is with Fuji's own code. Nothing here was measured on a camera. The first part, "As built", is the code in the firmware; the rest is how the design was found, where the debugger wrote what a hook would write (`ultratrack/emulator/short_search.py`).

**Answer: it can be done, with one change of Fuji's plan before it is used and one look at the result.** The lens goes from its present place the way it is told, 10 depths of field at most, in 4 to 6 pictures, and finds the subject within 1 depth of field. What is left to prove is the way back to phase detection afterwards, see "Not proven".

## As built (`ultratrack/follow/wait.c`, `ultratrack/follow/hooks.S`)
Two rows: `0x17b72f0` `on_plan()`, `0x176db0c` `on_result()` (the same as at `0x17728a4`). `ultratrack/sim/short_search.py` is the reference, `ultratrack/tests/test_short_search.py` compares.

**Start**, in `on_track()`: the record is held at the side, the lens is at the goal, the follower is sure, no burst, the ask is of this press, 3 s since the last search of this press. Anything else: the ask is dropped. The wish holds for the very next request only, and only if it is AF-C's own (kind 8); any other kind takes it away, and with it all that is left of a search (another way to focus gives the follower no new press: a search let go in the middle sent the lens of the next AF-S press to the old distance).

**Over:** `shared.searched` counts a search that had a result, once the lens is within 1 depth of the goal, or 1 s after it was decided. The follower takes its new look at the subject's size then, not before, as the picture is unsharp. `shared.held`, which lets the follower take the size, is set once the lens has been at the goal, and then stays as long as the subject is held; before, it was set while the lens was still on its way back. An ask that was dropped and a search that was broken off are not counted: the follower keeps the size it knows and asks again 3 s after the last time.

| request | what happens |
|---|---|
| the search | `on_window()` lets Fuji's window through, so the request is made by contrast; `on_plan()` makes the plan 10 depths nearer, Fuji's step divided until it is 2.5 depths or less, the speed with it (not below the lens's slowest, `0xd1d608`); a second plan in the same request gets kind 3 |
| its record | a peak (+0x8c = 0 and +0x160 = 1) while the follower is sure: +0x4b2, Fuji's own conversion, is the new `w.goal`. Else the old one stays. The lens is sent to the goal in every case |
| the next | asks for phase detection again, see below. The record's reading of the subject at the side begins anew |

**Back to phase detection: the original does not do it by itself** [R, E]. After a contrast scan it stays with contrast until several scans in a row had their peak at one place (`0x1767f9c`; `0x176ec64` then sets byte `0x1c27830`, which `0x1767f24` acts on, only for kind 8). So `on_result()` sets that byte after a search. The phase module then asks `0x176874c` afresh, as always.

**The guard lasts as long as the hold, not 1 s.** If phase detection is not allowed (dark), the request falls back to contrast, and `on_plan()` gives it a plan of one unit at the subject's place ("stay"): about 145 emulator ms each, "in focus" as the hold says, and the next one asks for phase detection again. It ends with the hold: release, new press, the subject lost for 1 s, the lens not there for 1 s, back in the middle (1 s later at most). After that Fuji's scan is Fuji's. No request is left without an end, as each of these is an ordinary scan with a result.

**Units:** plan and lens in the lens's own units. The place for "stay" is the result's +4, which Fuji has converted (`0xd1f0b0`, `0xd1d598`; `0xd1f98c` is identity). The way is 10 of the record's own depths; the step is Fuji's own in depths (+0x16), so it is right at every aperture [U: 19 apertures, a third of a stop apart].

**Number of pictures** (+0xc): counted anew as `0x1806708` does when +0 is not 1 (another way to drive the lens); with 1 it is no limit.

**Not done, `0x1b31788`:** `0x176ec64` clears it together with setting `0x1c27830`. It is the address of a copy of the last scan's log (0x1ea9d8 bytes, `0x3fdb7140`), made only when a service setting asks for it (`0x176ab0c`: 0xa8 bit 7 and 0x5c03). `0x176dda4`, the result of a request by contrast that did not scan, copies it into the present log. Nothing for the focus is read from it, and it can't be cleared in `on_result()`: the caller of `0x176db0c` sets it right after that call. Left alone it is a log of the search before, in valid memory [R].

**Left as Fuji made it:** no wish and no guard, the follower stopped or old, a plan that says "no more" already. Kind 3 is never given to a first plan.

### Why only nearer
This was the first version. With `BOTH_SIDES`, the default now, the search also goes farther: see "A look to both sides first".

Why [E]: subject not moved, 70 % of the window background 6 or 8 depths behind, a wrong ask to go farther: the background's peak became the goal, "in focus".

The scan can't tell. `ultratrack/sim/wrong_ask.py`, background 3 to 10 depths behind with 30 to 90 % of the window, peaks 2 to 8 depths wide, against real moves of 3 to 8 depths [model]:

| kept out by | wrong ones, of 135 with a peak | right ones lost, of 305 |
|---|---|---|
| second sample lower than the first | 29 | 0 |
| a valley of 3 % before the peak | 26 | 0 |
| any valley, contrast at the start known exactly | 38 | 0 |
| a rise from the start larger than any wrong one's (4 times) | 135 | 275 |

With much background the contrast rises from the start although the subject is there: its own peak is only a shoulder on the slope of the other one. Fuji's scan also takes no sample at the start, the first lies half a step on. So the follower asks only for nearer, and what it sees as smaller says nothing; the focus stays where it was, as without a search. Nearer the same can happen only if something in front of the subject is in the window and the ask is wrong; that is left.
Nearer, with the background behind, the subject's peak is found in 334 of 384 cases.

### What was run with our firmware in the emulator [E]
`ultratrack/emulator/ours_short_search.py WHAT`, the firmware from the card file, priority FOCUS. The camera there has no phase readings: a stand-in writes them into the record and moves the lens where the record says; everything by contrast is Fuji's and ours.

| | |
|---|---|
| `found`: subject 3000 -> 3200 (5 depths) | asked at 1200 ms, plan 1292, end 1405, peak 3191, next request by phase, in focus there at 1482 |
| `nothing`, `none` | lens back at 3000, in focus after 2 records by phase |
| `released` in the middle | Fuji breaks it off, lens back at 3000; the next press is as usual |
| `wall`: subject not moved, 70 % of the window is background 6 depths behind | asked farther (as the first version could): nothing. Asked wrongly to go nearer: once out, back at 3000. The subject then 5 depths nearer: found, 1 depth short, as the background pulls |
| `full_press` in the middle | Fuji breaks it off within 12 ms, lens back at 3000, "in focus"; 340 ms later the request that follows a picture, then held again. The picture itself was not seen in the emulator. `full_press_held`, the same without a search, goes on in the same way: the lens stays through the request of kind 9 ([focus-jump.md](focus-jump.md)), and the hold ends 1 s after the press, as the emulator gives the follower no more frames |
| `dark`: phase detection refused after it | "stay" again and again, in focus, the shutter is not blocked; subject lost: not in focus, after 1 s Fuji's own scan |

## A look to both sides first (`BOTH_SIDES=1`, the default)
`BOTH_SIDES=0 all/build.sh [what]` leaves it out and writes to `work/all[-what]-near`; `ultratrack/follow/build.sh` makes `near` and `near-plain` that way for the tests.

**One request, two plans.** At the end of every scan Fuji calls `0x17b72f0` again, still in the same request; any plan but kind 3 is carried out [E, `ultratrack/emulator/both_ways.py`]. So `on_plan()` gives:
1. **the look:** from 1.5 steps farther to 1.5 steps nearer. The motor goes to the start by itself; the pictures lie half a step on, so at -1, 0 and +1 step. A step is Fuji's own, divided by a whole number to 2.5 depths or less, so 1.25 to 2.5 depths.
2. `sharper_side()`: the contrast of the follower's own point in the three pictures. One side 10 % better than the middle and than the other side: **the search**, from the old distance 10 depths that way. Otherwise kind 3, and the lens goes back.

Its record: `find_front()`, the rule `front` of [own-point.md](own-point.md), from the scan's 25 points, for both directions; Fuji's own pick is not used. No place: the old distance.

**A place must have been seen to fall on both sides** (`falls()`). The record can't say it: a point whose contrast only rises has the scan's end as its place, with the same kind 1 as a peak. So Fuji's log is asked: the point's contrast in each picture (the same as in the look), the number of pictures at the scan's end, and the lens's place in each (`0x1cf5b5c`, 16 bits each, written by the motor driver in `0x183ebf8`). The best picture may not be the first, nor the last, nor one taken within 1 depth of where the lens was in the last: at the end of its way it stands still for some pictures. Asked of the one or two points whose place `front` gives (the median); it only refuses, no other place is tried.

- **The ask** (`ultra_size.c`) is given for smaller as for nearer, by the same limits. It only says "the size has changed"; the look decides which way.
- **The own point** is the one under the follower's square when the request begins.
- **Second plan:** Fuji may leave it empty (+0 = 0), and the motor driver then ends the request with error 0xa2 (`0x183d008`). So the first plan's body is kept and copied back.
- **The 25 points** (record +0xdc, 20 bytes each) are cleared between the two scans: a point without a peak would keep its place from the look.
- **The contrast** is read from Fuji's log, `*(0x1c2794c) + 4 + 0x3f0 * block + 4 * picture`, 7 x 7 blocks. That this is the filter wanted was seen in the emulator only.
- **At the end of the lens's range**, where the look would be cut off: no search.
- **How wide the subject is** comes from the lens's own unit ([size-signal.md](size-signal.md), "The lens's unit"). Before that it was taken for 0.43 um with every lens; with 5 units in a depth, as one real lens gave, the subject's own columns were then its background and no place was ever taken. A lens that doesn't say its unit or focal length: every point beside the own column is background.
- **A place only from a scan that was run.** In a request without one `0x1c27840` is 0 and the record has an earlier scan's points: no place, and nothing is counted in `shared.searched`; the follower asks again after 3 s.
- **The own point** is never beside the window: in 1:1 the window's centre stays in columns 4 to 8 (`0x17be840`) and the follower can be in 0 or 1.
- Known limit, without the switch: an ask whose request doesn't scan is counted as a search all the same (nothing is found, the lens stays; only a new look at the size is taken).
- Everything else (start, way back, "stay", broken off) is the short search's code.

### Run with our firmware [E]
`ultratrack/emulator/ours_both_ways.py WHAT [BUILD]`. Old distance 3000, a depth is 40 units; the background is 6 depths behind the subject. With `LENS_DEPTH=5` (everything in units is an eighth, one unit 3.44 um) the same: `farther` 353 for 350, `farther_narrow` 353, `nearer` 396 for 400, `nearer_narrow` and `still` back at 375. Before the unit was read: 375 each time, nothing found.

| | |
|---|---|
| `farther`, 5 depths (2800) | look, then farther: 2821, in focus. `farther_narrow`, the subject in 2 of 5 columns: 2819. |
| `nearer`, 5 depths (3200) | 3180, in focus |
| `nearer_narrow`, the subject in 2 of 5 columns | back at 3000: the subject is not found. Fuji ends the scan after three pictures, before the own points have been seen to fall, and the background's points have their place at its start. `falls()` refuses that; before, it was taken, 0.8 depths off (3031). A missed find |
| `still`, a needless ask | the look says nothing: back at 3000 (Fuji's pick was 2.75 depths off) |
| `deceived`, the subject's contrast rises all the way farther | back at 3000. Before `falls()`: 2601, the scan's end, 10 depths off and "in focus" |
| `flat` | back at 3000 |
| `dark` | "stay", in focus, the shutter not blocked; subject lost: not in focus, as with today's search |
| `full_look`, `full_search`: full press | broken off within 12 ms, lens at 3000 |
| `off_look`, `off_search`: let go | in the look: back at 3000. In the search, let go as the peak had just been passed: the place found, 2821, is kept; today's search does the same (let go 70 to 110 ms after its plan). The next press is as usual |
| `af_s`, `af_s_search`: broken off, then AF-S | Fuji's own request, to Fuji's own place, nothing of ours |
| `then_burst`, `burst_in_look` | 4 pictures, at the distance found; broken off in the look, 4 at 3000 |

- **Time:** 270 to 350 emulator ms from the ask to the result, today's search 205. **What is seen:** the lens goes up to 3.75 depths to each side and back, at every ask, also a needless one.
- A press in the middle stops the emulator where Fuji's own scan begins ("Unsupported sensor readout geometry"), without our changes to it too; so in these scenes phase detection finds the subject.
- **Speed:** the tracker's later frames 6.49 ms with and without; improved Wide/Tracking's dearest frame 16.0 instead of 15.9 million instructions. **Room:** 49082 of 49088 bytes, 6 free, after compiler options for twelve files (`ultratrack/follow/link.sh`, only with the switch). There are no more of them to be had.

## The model
`emulator/lens.py`: a made-up 35 mm f/2 (40 units a depth of field), a motor (the orders to the lens's task are answered there) and a contrast curve for the AF window. Everything above it is Fuji's: plan, orders, samples, evaluation, result. The shape of the curve (half height 3.5 to 20 depths to one side) and the level of the contrast (the sums and thresholds are absolute numbers) are made up [A].

Time: the emulator makes a picture every 18.3 ms, Fuji's plan counts with 10.0 ms (`0x1b48178`). The lens is slowed down by as much, so the steps are right and the times below are too long for the camera.

## Fuji's own scan at the same place [E]
In AF-C it goes on without end: back 25 to 37 depths of field, then 8 depths a picture past the peak, result, and the next one the other way round. Nothing found: the next request scans the whole range with double steps. This is what is seen on a camera ([focus-jump.md](focus-jump.md)), and what must not follow after ours.

## The change, as first designed
All plans are made by one call, `0x17b72f0` (`bl 0x1808f58`, plan at `0x1b31870`), and used only after it returns: `0x176ea1c` copies it to the running scan (pointer `0x1c27840`) and to the motor's order. The plan is cleared and made anew each time [R]. So nothing has to be put back: **Fuji's limits and steps are never touched.**

`on_plan()` in place of that `bl`, after Fuji's function. Kind of the scan before (first argument +1) is 0: a new request.
- New request and armed: disarm, note "running", and write into the plan: +1 kind 9; +2, +3 direction (0 nearer, 1 farther); +4 0; +6, +8 the present position (`0xd489e8`); +0xa the end; +0xe the step with its sign; +0x14 ten times the step; +0x16 in proportion; +0x10, +0x1c, +0x20, +0x24 the speed (step * 1000000 / `0x1b48178`). Then `0x18013a4(plan, speed, 0)`, Fuji's own model of the movement, from which the place of each picture is calculated.
- New request, not armed: not "running", the plan stays Fuji's (within 1 s after a search: the guard, see "Not proven").
- A plan that follows within the same request, while "running": kind 3, "no more" (as Fuji's code says it). Seen for a request at half press: kind 12, the whole range.

`on_scan()` in place of `bl 0x1769a44` at `0x176db0c`, the result of every finished scan. While "running": found is +0x8c = 0 **and** +0x160 = 1 of the running scan, that is a peak with lower contrast on both sides. Then `w.goal` is the peak (+0x8e, converted as `0x176cd24` does for the record's +0x3c: `0xd1f98c`, `0xd1f0b0`). Otherwise `w.goal` stays. The result's +2 and +3 are set to 2, "not in focus", in both cases: the lens is still up to 5 depths past the peak, and Fuji's code says "in focus" also for the end of the range.

To start it: `on_window()` lets Fuji's window through while armed, so `0x176874c` refuses phase detection and the request is made by contrast. Not armed any more: the window is in the columns 3 to 9 again and the next request measures by phase; its record sends the lens to `w.goal` as today.

## What was run [E]
10 depths, step 2.5. Times in emulator ms from the request; the plan comes at 81, the first picture at 113.

| change (+ nearer) | told | contrast | result | off by (depths) | pictures | ms |
|---|---|---|---|---|---|---|
| +5 | nearer | 3.5, 8, 20 wide; 3 % noise; low (60 % left far away) | found | 0.1 to 1.0 | 6 | 228-231 |
| +3, +8 | nearer | 8 wide | found | 0.0, 0.7 | 6 | 229 |
| -5, -3 | farther | 3.5 and 8 wide, 3 % noise | found | 0.2 to 0.4 | 3-4 | 155-177 |
| +5, -5 | right | a second, equal peak 9 or 6 depths behind | found, the first one | 0.2, 0.4 | 6, 3 | 228, 156 |
| +12 | nearer, reach 16, step 3 | | found | 0.3 | 7 | 248 |
| 0 | either | 3.5 and 8 wide | **not found**: goal stays | | 6, 3 | 226, 155 |
| +5 | **wrong way** | | **not found** | | 3 | 155 |
| +15, -15 | right | | **not found** (Fuji's result says "in focus" at the end of the range) | | 6 | 226 |
| 0 | nearer | flat | **not found**, "not in focus" | | 6 | 225 |
| 0 | nearer | flat with 2 % noise | **"found" by chance** | +2.1 | 6 | 227 |

- Step 1.5 costs 2 more pictures, step 3 saves one; both find it. A peak needs lower contrast before and after it, so the reach must be 3 to 5 depths more than the change.
- Farther, it stops one or two pictures after the peak. Nearer, Fuji's rule goes on for some pictures, here to the end.
- **How far the lens goes out of focus:** never more than the 10 depths. Wrongly started, that is the price: once out and back.
- **On the camera** [A]: 4 to 6 pictures of 10 ms, before them about 110 emulator ms (6 pictures) of preparation, after them the way back with the next record: 0.15 to 0.3 s in all. Fuji's own scan on a test camera: 2.4 s.

## Broken off in the middle [E]
| | |
|---|---|
| AF-ON released | Fuji stops the motor within 40 ms and drives the lens back to where the search began; no result |
| pressed again | plan, limits and step are Fuji's (4351 to 173, step 327) |
| full press, priority RELEASE | broken off at once, lens back to where it began: the picture has the old distance, as without a search |
| full press, priority FOCUS | without our firmware the scan was finished and the picture waited; with it Fuji breaks it off as with RELEASE, see "As built" |
| nothing found and the next request made by contrast | the whole range with double steps: so `on_window()` must have taken the phase columns back by then |

[R], to be covered by the tests: "armed" and "running" hold the number of the press, so a new press ends them. Subject back in the middle or lost while it runs: it runs to its end (under 0.3 s); lost, the result is not taken. A movie or another mode starts with a new press; movies make their plans elsewhere (`0x17aa96c`).

## Words written, and who else has them [R]
| | |
|---|---|
| plan `0x1b31870` | AF task only, between Fuji's writing and its first reader; made anew for every scan |
| `w.goal`, armed, running, direction | ours, AF task (`on_choose`, `on_track`, `on_window`, `on_plan`, `on_scan`); the wish itself comes from the tracker's task and must be one aligned word: number of the press, direction |
| result +2, +3 | on the AF task's stack, before it is used |

Two rows in the table of changes; 544 bytes of code as built.

If something unexpected comes: no plan is made (request ended early): "armed" is dropped with the next request; no result: goal unchanged; plan already has kind 3, or the speed or the way comes out as 0: it is left as Fuji made it.

## Not proven
- **Real readings after the way back to phase detection:** the way back itself has been run ("As built"), the readings there are made up. The first form of the guard [E]: for 1 s after a search, a new request that comes to `on_plan()` gets a plan of one unit from the present position (1/40 depth), "running", the same writes as above. Each such request ends in order after about 70 ms with "not in focus", the lens stays, and the next request asks again whether phase detection may be used. After 1 s it is Fuji's again.
- **Never kind 3 for the first plan of a request:** the AF task then waits for ever for a motor that was not started (state 7, watched for 0.7 s) [E].
- The first contrast request after phase detection (here it always followed a contrast scan): it passes the same call [R], but the reason and the preparation differ.
- The level of a real scene's contrast against Fuji's thresholds; at the edge the window has half of its points outside of the subject. The background can win if it is within the reach.
- Backlash and slow lenses: a lens that can't go slowly takes longer steps (its limit is kept [U]), and then a peak can be missed.
- A flat subject with noise gives a peak by chance, inside the reach.

## Reference
`ultratrack/sim/short_search.py` (class `Search`), `ultratrack/tests/test_short_search.py`. It is built on class `Wait`.
