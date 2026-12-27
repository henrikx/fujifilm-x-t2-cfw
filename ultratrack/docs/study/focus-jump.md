# The focus leaves a subject that is still followed (X-T2 4.41)

**[F]** here: measured on a recording of a test camera's screen. Marks: [README.md](README.md). The numbers are from Unicorn and the emulator, not from a camera. "Fuji" is the original firmware, "ours" the changes in this repository.

**Cause, very likely:** the green square came to rest about a quarter in from the left edge. The camera has phase detection only in the 7 middle ones of 13 columns. With the square outside of them Fuji's own rule goes over to contrast AF: the lens runs to the far end and slowly back. No reading of a wrong distance is involved, and our choice of the points is not asked.

## What was seen on a camera [F]
The square came to rest on the border of the points of columns 2 and 3 (columns 0 to 12 from the left). About 0.15 s after it had passed that border the lens left the subject, went on past everything in view for about 0.4 s, and came back at an even speed over some 2 s.

| candidate | leaves 0.2 s after the rest | past everything | even, slow return | square right |
|---|---|---|---|---|
| **contrast scan because of the column** | yes, 0.15 s after the column's border | yes | yes | yes |
| a wrong reading believed (after 160 ms) | yes | **no**: nothing is there to be measured | **no**: it would jump back in one step | yes |
| the end of the hold (1 s) | only by chance | yes | yes | yes |
| too dark for phase detection | only by chance | yes | yes | yes |

## Why [R, U]
- `0x17703a4`, at the start of each request at half press, asks `0x176874c`. That one refuses (reason 1) unless the centre of the 5x5 window is in columns 3 to 9 (`0x18ada84`). The centre follows our square, kept 2 points from the edge (`0x17be840`): columns 2 and 10 are possible. Run in Unicorn: columns 0 to 2 and 10 to 12 refused, 3 to 9 not.
- Refused, the request is made by contrast. No record comes, so neither `on_choose()` nor the hold in `on_track()` is reached.
- Second way to the same scan: at the side no point can be measured; after 60 records without a reading Fuji's code gives up by itself.

**What speaks against it:** in two other tries the square was in columns 1.8 to 2.9 for more than a second and the focus stayed. The contrast module has a state in which it only watches (after "in focus"); what makes it scan was not traced. Being on the border, back and forth between the two ways, is what this try had and the others did not. Too dark (reason 4) can't be ruled out: its limits are in adjustments that are not in the update.

## What was changed
For both trackings: they share `wait.c`, and Fuji's rule is the same for both. Reference: class `Wait` (`window()`, `holds()`).
1. **The subject's own distance** (`w.goal`) is kept: the last reading of the follower's own point that our rule used, with the follower sure. Fuji's result (+0x1572) is not taken: it is filtered and predicted, and for up to 5 records after a leap it was 4 to 20 depths of field off [U].
   - The last reading, no median, so that a subject moving in depth is not lagged behind. Error at the side against that reading, at 20 and 40 depths of field a second, half press and burst: 0; what remains is the noise of one reading (0.2 to 0.6 in the runs) [U].
   - Points beside it never move it. At the side they may lead the focus at most 3 depths of field away from it, then it is held. In the middle, if they lead it farther, the distance counts as unknown.
   - It is forgotten at a new press, when an unsure follower's point reads something more than 3 depths of field away, after a scan with the subject in the middle, and when the follower stops.
2. `on_window()` at `0x17aee20`: while it is known the window's centre stays in columns 3 to 9. Phase detection goes on, and the window still covers columns 1 to 11. For every kind of request, but not when the follower has gone on for 3 s without a record.
3. `on_track()`: seen by the follower but outside of those columns, the focus is held there, also if nothing at all can be measured. **If the lens is elsewhere it is sent back**: +0x1572 of the record gets the distance. Fuji's code reads the lens's target from there (`0x18afdd8`, end of `0x177081c`, `0x17727ac`) [R].
4. Both of them also in a burst, there with +0x158b = 1 as well: Fuji's code then doesn't measure a second time before the picture.
5. `on_result()` at `0x17728a4`: "in focus" or not goes by where the lens is, see "Taking the picture".

Because the lens's place is looked at (+0x3c of the record), nothing has to be remembered about what Fuji's code did in between: background taken in a burst while the subject was lost, a request of another way to focus, a scan. All end the same way, one record later [U].

**Ways out**, so that nothing stays blocked: the hold ends when the follower was not sure for 2 s (then 1 s later Fuji's scan may come), or when the lens was not at the distance for 1 s. That time runs on while the subject goes back and forth over the border, until the lens was there or the subject was read.

**"There"** is within 3 depths of field. Or: the lens stands still (within 1) for 0.5 s with our distance as its target, not farther than 10 away. That is for lenses whose place in the record has an offset: Fuji adds `0x17b74e8` to +0x3c only when the sensor stage has a pick, if the lens's data say so (ids from `0x1a270d`) [R]; how large it is is not known. With such a lens the result is "not in focus" for the first 0.5 s at the side. A request of another kind starts the 0.5 s again. A lens that is stuck within 10 is taken for one with an offset.

Random courses of lost, unsure, found, burst, kind 0, side and middle: a subject seen surely at the side for 1.5 s was always in focus at its own distance or in a scan, never blocked, never "in focus" on the background (`test_there_is_always_a_way_out`) [U].

Not changed: the first focus of a press, a subject that is lost, movies, anything while ours does not follow. The rule for believing another distance was not the cause and stays.

**The price:** a subject that comes nearer or goes away while it is at the side is not refocused until it is back in columns 3 to 9, or until AF-ON is pressed again. Fuji's scan would find it, in 2 to 3 s. The camera counts it as in focus all that time, so such a picture is taken out of focus.
- If the follower's own point read the background long enough to be believed (160 ms or more) just before the side, that is what is held. The other way round, a new distance read for a shorter time (100 ms if nearer, 160 ms if farther) is not believed yet, and the old one is held.
- A subject whose own point was never read (only points beside it) is not held at the side: there it goes as with Fuji's firmware.

## Taking the picture, with AF-ON held
**Without point 4 the hold blocks the release** when AF-C PRIORITY is FOCUS:
- A record without a point gives the result 2, "not in focus" (`0x176fa24`, stored by `0x1769a44`). No earlier good result is kept for the release [R, U]. The result goes on to the shutter, which refuses if the priority is FOCUS (`0x10c8900` = 1) and the result is not good (`0x14ef7b4`) [R].
- Fuji's firmware with the result forced: RELEASE takes the picture. FOCUS and "in focus" takes it. FOCUS and "not in focus" takes none for as long as it was watched (1.2 s), and takes it within 0.3 s when the result turns good [E, `emulator/focus_priority.py`].

**Now**, with the subject at the side, its distance known and no reading of it in the record, the result is "in focus" if the lens is within 3 depths of field of that distance and the follower was sure within the last second; else "not in focus", also where Fuji's code would say otherwise. When the follower is sure again it is "in focus" again at once. With a reading of the subject, and everywhere else, the result is Fuji's [U, Fuji's own code makes the result from our record].

**The dot on the screen:** byte +2 of the result is what the release goes by. Byte +3 is for the display [R: its readers `0x17714e8`, `0x17718a0`, `0x1773ac0` have to do with the frames]: Fuji's code sets it from +0x1590, which stays good for some records after the last good one; for records of kind 0 it sets both alike. `on_result()` sets both alike as well. **Open:** which of the two the green dot itself is drawn from was not traced.

| | what a full press asks for | scan possible at the side |
|---|---|---|
| single (dial position 0) | nothing: the last result from AF-ON is used [E] | no |
| slow burst (position 4) | one request before each picture, about every 0.24 s, record kind 2 [E] | before the fix yes: each one asks `0x176874c` about the column [R, U]; **now no** [U] |
| quick burst (position 6), and position 3 | at 6 three pictures without a request, then one of kind 9 (0.6 s after the press); at 3 one of kind 9 after 0.3 s [E]. Whether it comes before a further picture is not known | before yes [E]; **now no** [E] |

**The request of kind 9, at the side: the focus stays.** Its record has kind 0, and there the lens doesn't go to +0x1572 but where the sensor stage's own pick says.

| step | where |
|---|---|
| asked for by the task that takes the picture, between the pictures | `0x163ff80`, message `0x1490` [E, R] |
| the sensor stage's task (queue `0x52`) writes quality `0x1d150c0` (0, 1; 2 none) and place `0x1d150c4`, then sends message `0x1559` to the AF task | `0x1770040` [R] |
| the AF task gets it (`0x1751d2c`) and in one function calls the tracker, where `on_track()` is, reads both words, and decides: 1 in focus, 0 lens there and measure again, 3 not in focus, 4 contrast over the whole range | `0x177081c` [R, E] |
| the result with the place goes to the camera, which sends the lens | `0x17727ac`, +4 of the result [R]; the lens starts at once [E] |

- **The change:** in `on_track()`, so between the writer's message and the reader, in the reader's own task, our distance takes the place of the pick, quality 0. No new hook. The next measurement is asked for only after the decision, so the writer is not running then: the original reads the words at five places in that function and relies on the same order [R].
- The units are made as `0x1770dc8` does for the records of half press (`0xd1f0b0`, best focus by aperture). For some lenses the camera adds an offset to a pick (+0x1ac of the result, from `0x18aef5c`); our distance has it already, so `on_result()` clears that byte [R; emulator and tests have no such lens].
- **Only when** the hold's own conditions are met (`at_side()`: subject outside the columns 3 to 9, distance known, follower sure within 2 s), the request is of kind 9, and the record before it was ours. The last rule keeps out single AF, which asks for kind 9 in a quick burst as well [E] without a new press for the follower, and a burst in which the original has focused in the middle meanwhile: what it found there may be the subject, so our distance is old. Else nothing in the record or the two words is changed (compared byte for byte) [U].
- If the lens is not at the distance it is sent there and the result is "not in focus"; after 1 s of that the pick is the original's again. "In focus" or not goes by the same rules as at half press, so FOCUS priority is not blocked more than there.

Run with the whole firmware (`ultratrack/emulator/ours_short_search.py burst`, `burst_3`, `burst_nothing`; subject at 3000; the pick is made up, all that is decided from it is Fuji's) [E]:

| | before | now |
|---|---|---|
| position 6, pick on the background at 2000 | decided 0, lens to 2000 | decided 1, in focus, lens at 3000 all the time |
| position 3, the same | the same | the same |
| position 6, no pick | decided 4, **scan of the whole range** | in focus, lens at 3000 |
| in the middle (`burst_middle`, `burst_near`) | lens to the pick | the same |
| slow burst (`burst_slow`) | lens at 3000 | line for line the same |

After decision 0 the emulator stops at the second measurement. Whether the picture itself is taken before or after the lens has moved was not seen; now it doesn't move. A long burst with the subject going from the middle to the side is the original's from its first request in the middle on.

**The slow burst's "not in focus" takes no picture away** (so nothing was changed for it). With the subject at the side each request of a slow burst (position 4) is answered without a measurement, and the result comes from a third place (`0x1771c00`) that `on_result()` is not at: "not in focus" (+2), though the focus is held and the lens is there.
- Why: `0x17686c8` wants 80 % of the 5x5 window on the area with phase detection. Around column 3, where `on_window()` puts it, 62 % is, in the middle all of it. So `0x17731e8` chooses way 8, and `0x1771884` makes the result "not in focus" by itself [R, E].
- Priority FOCUS, 1 s of full press: 6 pictures at the side, 5 of them with the status "not in focus", 0.18 to 0.21 s apart. In the middle, in focus, by the original's own way: 6 as well, 0.18 to 0.22 s apart. In the middle with every result in the burst forced to "not in focus": the same 6 at the same times to 2 ms [E, `ours_short_search.py burst_slow`, `burst_slow_middle`, `burst_slow_bad`].
- The status is asked for only at the press: the shutter's check `0x14ef7b4` runs there, waits for one new result (through `on_result()`, "in focus"), and does not run again in the burst [E]. "A picture" here is the capture's own report (`0xd33264`); the emulator has no exposed picture to look at.
- Position 6: results through `0x17728a4`, "in focus", and none from `0x1771c00` but the first after the picture is asked for, which keeps the last one (5), as in the middle at position 4. Position 3: the same results, but the emulator takes no picture there, with RELEASE neither.

Turning the drive dial sets the priority anew from the camera's setting. The script now chooses FOCUS in the menu and checks it. With FOCUS too the lens stays at 3000 through the burst at positions 6 and 3.

That position 4 is CL and 6 is CH follows from the pace of the pictures only.

In the middle, a burst goes by the rule it had: never all points refused, no hold. After the way back from the side the hold lasts 1 s more, as at half press.

## A burst or a long exposure: the follower gets no pictures
**Before:** 1 s after the follower's last result (`GONE`) our code took it for stopped. With the full press let go and AF-ON still held, the next request was Fuji's own: after position 4 the lens went to the background (2000 for 3000), after position 6 a contrast scan began [E].

**Now, with the subject held at the side:**
- **How long the follower has been unsure is counted in its own time** (`shared.clock`, written with each result): a time without results counts `GAP` = 250 ms at most. After a silence it has the rest of its 2 s, at least 1.75 s if it was sure before, to see the subject again; then today's limits hold. "In focus" goes on in the silence only if it was sure less than 1 s before by that clock, and only with the lens at the distance.
- **The upper bound for a silence is 2 s of requests at half press** (`QUIET`; before: 1 s). Requests in a burst (kinds 2 and 0) set it back to nothing, and one record after a gap counts 200 ms at most. So a burst or an exposure may be as long as it likes, but a follower that stays silent though the camera only focuses is given up. 2 s, because a follower that sees and is not sure gets the same.
- The follower stopped, AF-ON let go, a new press, another area: over at once, as before.
- 3 s without a record of ours (`STALE`) are counted by the same clock.
- In the middle and without a hold nothing changes: 8 made-up courses of 1,500 records with silences and bursts gave the same as the code before, record for record (compared once, not in the tests). Neither does it at the side as long as the follower tells its results: 8 more [U].

**What the follower gets on the camera:** between the pictures of a slow burst the capture starts live view (`0x1774304`) and its images go to the follower the same way, but none during the exposure [R, [frame-rate.md](frame-rate.md), 3]. In a quick burst, whether there is any live view between the pictures is not known. In the emulator that start never came, at 4 or 6. So the camera likely has shorter silences than the emulator; both cases are tested. With the subject at the side the records of a slow burst keep the time of the last one before it [E], so also with a follower that goes on they looked older than 1 s; that no longer ends the hold.

**In the emulator the follower doesn't come back by itself:** after the measurement of a request of kind 9 live view is marked as stopping (`0x1cfb1b8`, by `0x1876f74`) and no start (`0x187f410`) clears it. The images come, 60 per s, and none is passed on, in the middle neither (4 s watched). A contrast scan starts it anew. That is taken for a fault of the emulator [A]; if the camera did it too, UltraTrack would stand still after every such burst, held or not.

Whole firmware, subject at 3000, background at 2000, priority FOCUS, 3 s of full press, half press held on for 4 s (`ours_short_search.py long_4`, `long_6`, `..._unsure`, `..._never`) [E]. For the first two the debugger clears that mark 0.8 s after the measurement, as a start would:

| the follower | position 4 | position 6 |
|---|---|---|
| comes back and is sure | silent for 4.1 s, lens at 3000 all the time, "in focus" | 1.5 s, the same |
| comes back, never sure | hold ends 1.8 s later, scan 1 s after that | the same |
| never comes back | hold ends 2.1 s after the request of kind 9, then the scan | the same |

At position 6 the emulator ends the burst after four pictures by itself, so a long quick burst was not run whole; requests of kind 9 one after the other for 13 s are tested in Unicorn. A single picture stops the emulator at the exposure; exposures of 1.5, 5 and 30 s are tested in Unicorn only. AF-ON itself was not run, only half press, which makes the same requests.

## Can the contrast AF search only a short way? [R]
**Built since, another way: [short-search.md](short-search.md).** With the subject at the side, one search of 10 depths at most when UltraTrack says that the size has changed. What follows was read before that.

**There is no ready-made mode for it, but there is one place where the range can be cut.** `0x1808f58` makes the plan of a scan (`0x1b31870`) and `0x1806708` fills it: +1 kind, +2 direction, +8 start, +0xa end, +0xe step.

| kind | range | |
|---|---|---|
| 1, 6 | the lens's whole range | the usual scan |
| 9 | from the present distance one way, to the end of the range | in AF-C; the direction is a guess without phase detection |
| 2 | around the position at `0x118ad74` (+0 valid, +2 position), 2 to 30 steps to each side, about 10 % of the whole range | "LASTPOS", left by the AF before the press (PRE-AF). If it finds nothing clear, kind 1 may follow |
| 7 | around the distance guessed from a face's size | switched off (`0x8908` = 0) |

- **The place:** every kind is cut to `0x1b47bf0` (near or far end) and `0x1b47bf2` (the other). `0x17fe7a0` sets both, called at two places (in `0x180d768` and `0x1810440`). A change of what it returns limits all kinds, also a scan that follows. Sure as far as reading goes.
- **How short:** the range is never less than 3 steps (`0x5807`), and a step is 5 to 7 depths of field (`0x17fcb9c`): about +-10 depths. For "a few" the step has to be made smaller there too. The relation of step and range is likely, not run.
- **How to start it:** let one record go through with +0x158c = 0, for example when the follower says the size has changed. That one start is enough; the watching state afterwards (state 9 of `0x175239c`) reads the contrast without starting the motor.
- **The window** follows the square to columns 2 and 10 (`0x1805784`, `0x17662ec`, both by `0x17be840`), so it covers columns 0 to 4 at the edge.
- **Risk:** contrast has no sign. The lens must go out of focus and back every time to find the peak, and half of the time it starts the wrong way: at f/2 10 depths are plainly visible. While it runs the result is not "in focus", so FOCUS priority waits. The background in the window can win, as in any contrast AF. And the state is Fuji's own memory, changed in the middle of a task: needs its own review.
- Movies and PRE-AF have a search of their own (`0x17aa96c`, request kinds 4 and 5), likely in small steps; how it moves was not read. It is another module with its own state, not a mode of this one.

## Before and after [U, readings made up, 20 runs each]
A scan is counted where Fuji's code asks for one: window outside of the columns, or +0x158c = 0.

| | before | after |
|---|---|---|
| rests in column 3 | 0 of 20 runs with a scan | 0 |
| rests in column 2, 0, 11 | 20, 20, 20 | **0, 0, 0** |
| back and forth between columns 2 and 3 | 20 | **0** |
| in the middle, 12 depths of field nearer: ms until right, median / worst | 133 / 300 | 133 / 300 |
| in the middle, 8 farther | 700 / 700 | 700 / 700 |
| 12 nearer while at the side, from its return on | scan | 33 / 133 |

In columns 3 to 9 everything is as before: 10,960 random records, no difference in any result.

## Not proven
- That the scan seen was asked for by the column and not by the light.
- What the contrast module's window does with a centre moved by one column, if it scans for another reason (too dark).
- The quick burst on a camera, and with a lens that has an offset.
- That the lens really arrives where +0x1572 sends it when the record has no reading: read, not run. If it doesn't, the hold ends after 1 s and it is as before.
- The release and the slow burst with ours on a camera: Fuji's part ran in the emulator, ours in Unicorn, never both together.
