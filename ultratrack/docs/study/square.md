# One square on the subject: why it trailed, and how it follows now (X-T2 4.41)
**[F]** here: measured on a recording of a test camera's screen. Other marks: [README.md](README.md). Continues part B of [stay-on-subject.md](stay-on-subject.md).

In AF-S (long file only) the same code draws our square in place of the focus point's frame: `hook_frame` at `0x24f8f90`, where the rows are half as far apart, see [ultratrack-af-s.md](../ultratrack-af-s.md).

## Answer
1. **The 330 ms were the emulator's, not the camera's.** [E, sure] Its 2D graphics chip took 144 ms for each of the two passes over the screen, a made-up speed. Meanwhile the ui waits.
   A second made-up time gave the follower only one picture in five. Both are corrected; the ui now draws again within 1-31 ms of a follower result.
2. **No change to the firmware is needed for the redraw.** Byte and hook send no more messages than the original. [E]
3. **In a swing the square is 0.11-0.14 s behind** (mean per run; longest 0.24 s), the original's boxes 0.21-0.26 s (longest 0.47 s). [E] These times depend on three speeds of the real camera that are not known.
4. **It is not yet "super smooth":** a new place appears about every 67 ms, and in the turn it jumps by up to 157 pixels. What would help is under "Next".
5. **On a camera the original boxes trail by 0.4-0.5 s in a swing [F] ([half-press.md](half-press.md)). This step does not explain that.** The group filter probably makes 0.15-0.25 s of it, and one square avoids that filter. [R, I]

## The way of one change [E, fern 120 deg/s, after the correction]
| step | takes | waits on |
|---|---|---|
| picture -> follower starts | 13-20 ms | four jobs for the small pictures (3 ms each, assumed) |
| search | 11-21 ms, the first of a turn 71 ms | processor (an assumed speed) |
| result -> `0x17af6f8` -> message -> `0x1650d80` -> event `0x8033` | 1-2 ms | nothing |
| -> drawer `0x24f88b4` | 1-31 ms | the ui, if it still waits for the last screen picture |
| -> handed over (`0x2753190`) | 5 ms, up to 63 | the same wait |
| -> on the screen (`0x2751af0`) | 43-57 ms | graphics chip 2 x 7 ms (assumed), then the frame sync |

- **The wait:** `0x2753190` sets flag `0x119e448` and hands the picture to `0xcd3948`; task 88 has it drawn by the graphics chip and calls `0x2751af0` after the frame sync, which clears the flag.
  Before the next picture the ui loops on that flag, sleeping in between (`0x275889c`, `0x2753190`). [R, E] Events in that time are not lost, the ui draws the newest state afterwards.
- **Only when something moved:** an unchanged screen is not handed over. That is why the delay came "once boxes have moved".
- **Before the correction:** handed over at 931.6 ms, graphics 939-1089 and 1089-1233, shown at 1250. 144 ms = 720 x 480 x 4 bytes x 5 ticks of 48 MHz, exactly the model's formula.
- The sleep of 3 in the loops can't be shortened: with 1 the runs are the same to the millisecond (probably rounded up to the kernel's tick [I]).

## The correction (`emulator/patches/speeds.patch`)
| | was | is | why |
|---|---|---|---|
| graphics chip, per pixel | 20 ticks | 1 tick (7 ms a screen) | the recording shows new boxes on successive frames of 33 ms, so two passes fit in that: 2 ticks at most [F, I] |
| engine `0xfff7f000`, per job | 18.33 ms | 3 ms | "a model choice" in the emulator; 3 ms is its own value for the engines beside it. The follower needs four in a row [E]; the firmware starts a set at every sensor frame [R] |

- `FUJI_RENDERER_TICKS_PER_PIXEL` and `FUJI_INSTRUCTIONS_PER_TICK` (4) try other speeds without a new build.
- **The recording's fast changes:** 59 sets of boxes between two others lasted one frame (33 ms), 37 two frames. Some are missed boxes, not all.
- **Older emulator runs** had the follower at about 11 pictures a second; now 20-28. Where that matters they should be run again. The comparison with Unicorn still agrees: 33 of 33 and 35 of 35 searches.

## In a swing [E]
Every frame of the screen, 60 per second, 0.75 s from the start of the turn. The subject's place is that of the picture the screen shows, so the delay of live view itself is not counted.
"Behind": how long ago the subject was where the box is now. For the original the middle of the group counts.

| fern, 120 deg/s, 3 start moments | distance mean / 95 % / most | behind: mean, longest | places shown | largest step |
|---|---|---|---|---|
| original boxes | 48 / 173 / 230 px | 241, 469 ms | 5-7 | 152 px |
| byte only | 49 / 173 / 230 px | 219, 419 ms | 5-6 | 151 px |
| **byte and hook** | **43 / 178 / 230 px** | **120, 243 ms** | 8-11 | 157 px |

| flowers, 240 deg/s, 2 start moments, **follower put on the subject by us** | distance mean / 95 % / most | behind: mean, longest | places shown | largest step |
|---|---|---|---|---|
| original boxes | 48 / 254 / 256 px | 221, 302 ms | 2 | 252 px |
| byte only | 54 / 254 / 256 px | 226, 302 ms | 2 | 252 px |
| **byte and hook** | **48 / 237 / 256 px** | **106, 167 ms** | 8 | 240 px |

- **The distance hardly falls** because both turns are over in 0.1-0.25 s, before any box has moved. The gain is after that: finer steps, and no rest of up to half a point.
- **Fern was run with the movement prediction of `arm/`.** The original follower lost it at most start moments; with `arm/` it held at 3 of 4, and only those are in the table.
- **Flowers can't be measured fairly:** the follower loses them at every start moment with the corrected speeds, also with `arm/`. So its place was filled in, and each search took 65 ms, the long one. Only the delay means something there.
- **Other speeds** (fern, one start moment, 110 ms as assumed): graphics chip at 2 ticks 165 ms, at 0 ticks 81 ms, processor three times faster 93 ms.
- **Cost** in 0.75 s of the turn: 18 follower results; messages 28 (original 28); redraws 19 (21); screen pictures 8 (6). A redraw takes the ui about 5 ms either way.

## The lag on a camera
The drawing takes 0.05-0.1 s, not 0.33 s. What else is in the original's way [I, not measured together]:
- **Group filter `0x1766f50`:** a point is shown once it was in the group in half of the last 300 or 500 ms, counted at fixed places on the grid. In a swing that delays by about half the window, 0.15-0.25 s. [R; size I]
- Follower, whole-point steps and drawing: 0.2 s in the emulator, where the filter is not in play (the group is made up).
- Together about 0.35-0.45 s, near the measured value. A sum of estimates, not a proof.
- With the byte set, `0x17af570` takes the follower's point and does not read the group, so the filter no longer matters for the square. [R]

## Other modes [E]
Same steps with and without byte and hook, screens compared pixel by pixel:

| | |
|---|---|
| single point, zone, menu, playback ("no image"), AF-S with Wide/Tracking | the same |
| Wide/Tracking AF-C | differs only where the boxes are |
| camera turned 90 degrees | the ui turns, picture and box places don't: the square is right |
| 16:9, 1:1 | right, see "Size, and 16:9" |
| viewfinder | **open.** An eye at the sensor changed no box, but the emulator has only the rear screen |

- **Playback** was only seen without pictures on the card. Movie, mirrored screen and 1:1 were not tried.
- **A fault found and fixed:** before the first area of a press the memory once held something else, and the square was drawn at x 1242, y 892. The hook now leaves the box alone if the area is not inside 640x480.

## Size, and 16:9 [E]
- **The word at `0x23d80`** is UltraTrack's: bits 0-7 the side, bit 8 "not sure", bits 10-20 and 21-31 twice the x and y of the square's middle, all in the 640 wide working picture. Middle 0: the follower's area, as before. **Not sure: the square is white instead of green.**
- **Size:** the side is in pixels of the working picture (640 wide) like `side` in `ultratrack/sim/rebuild/shown.py`. The screen shows 9/8 of it: 24, 33, 60, 120 become 27, 37, 67, 135. 0, which is what our file has there: 33 as before.
- The side follows the size of the subject now ([going-nearer.md](going-nearer.md)), up to 360 pixels; the word has half of it.
- The middle stays, the line is 2 pixels at every size, and a smaller square after a larger one leaves nothing behind. Kind 20 draws nothing but this rectangle.
- **At the edge** what lies outside the picture is cut off, so the square closes along the edge. The limits go by the follower's own picture shape `0x1c75c0c`.
- **16:9 was never wrong.** The menu steps did choose it. The only place tried was the middle: there the follower starts at exactly 320, 240 in 16:9 (318, 238 in 3:2), and that puts the box where the focus point's own box is.
  The picture is as large in the working picture as in 3:2, only with fewer rows (60 to 420), so 9/8 around the middle holds. Four focus points in 3:2, 16:9 and 1:1: the hook's box around the follower's first area is at most 3 pixels from the firmware's own box on that point.
- The emulator paints the live view over the whole screen in every shape. The camera shows black bands above and below in 16:9 [F]; the rows 38 to 442 follow from the working picture. [I]
- **Checked before drawing:** our word `one_box` is 1, Wide/Tracking, kind 20, exactly one box, the middle of the area inside 640x480. Otherwise nothing is changed.
- Same steps on the original and with the hook: only the boxes differ, except in the viewfinder run, where the exposure of the whole picture differs a little as well.

## Viewfinder
- **On a test camera an earlier build had the square up and left of its place in the viewfinder**, in FULL and NORMAL. The hook had the rear screen's 720x480 fixed in it; the viewfinder's picture is 1024x768 with the live view in another place and size per view.
- **Now the firmware is asked:** its own function for the box of a focus point (`0x24f6770`) is called for the middle column at three rows, in the view that is on. That gives the middle and the size of the picture; no table of ours.
- Against that function for all 91 points in 3:2, 16:9 and 1:1, on the screen and in the viewfinder's FULL, NORMAL, DUAL and information display: the middle is 2-3 pixels off at most [U]. The emulator has no viewfinder and turning the camera upright was only read: it comes after the hook, as for Fuji's boxes [R].

## With a button set to AF-ON
- **On a test camera, with an earlier build** (AF by the button alone): the square stands still, unless the half press comes first. WIDE/TRACKING's boxes move.
- **What can hold it still in the ui [R, E]:** `0x24f76e4` decides whether boxes move. At half press they do whatever the focus does; with the button alone only while the ui's focus status (`+0xc935`) is "in focus". Else a still box stands at the start.
  With that status held at "searching" in the emulator our follower goes on, and the square does not move (no box drawn by the moving way).
- **Not proven:** that this is what happened on the camera. In the emulator the focus always gets there, so the fault did not come by itself, and the real cause was another one (last point here). WIDE/TRACKING has the same condition; that its points are refused less often while the focus searches is a guess. A half press added later also ends the still box in the emulator, not on the camera.
  Ruled out in the emulator: another start of the follower, a dark, bright or blurred picture at the start, results without a reading, both settings of SHUTTER AF.
- **Now** (`hook_moving` in `ultratrack/follow/hooks.S`, one changed call at `0x24f772c`): while UltraTrack follows, the ui always takes the moving way. Everything else asks the original (`tests/test_button.py`). `all/af_on.py`: button alone, button then half press, half press then button, SHUTTER AF on and off, also with the status held at "searching": the square follows in all [E].
- Half press and button held, half press let go first: the tracking goes on, also with SHUTTER AF on [E].
- **If it still stands still:** white means the follower has lost the subject or gets no pictures of it, green that it is started anew or not told; the size of the box tells ours from the firmware's.

- **The real cause on the camera was another one:** the follower started again on a smaller picture after a focus scan, and UltraTrack left the frames to the original. Fixed; the next build followed with the button alone on the camera.

## When the square goes: AF-ON let go, a new press
- **AF-ON let go with the half press still held** (SHUTTER AF off): the square stayed and stood still on the camera (an earlier build). Fuji's boxes in WIDE/TRACKING do the same [E], and still do.
  The AF task ends the tracking all the same: `0x17b059c` sends 0x1656 some 50 ms later, the frame task (`0x18852b4`) waits for the frame in work and clears `0x1cfb398`. But at half press (bit 0 of `0x22e7b78`) `0x24f76e4` lets the boxes move while the last ones, `+0x325`, are there [R, E].
- **A new press showed the square of the last one** for 0.12 s and more: from 0x1655, where the follower counts as on, until its start message, where `begin_tracker` clears the word [E].
- **Now** `hook_moving` answers for ULTRATRACK alone: the boxes move while `0x1cfb398` is 1 and the word has a place; 0x1655 clears it (`on_press`). Else the ui draws the still white frame of the start point, as with nothing pressed. The original's boxes no longer come through for it, also not in a picture after AF-ON was let go.
- **The focus:** AF-ON again in the same half press sends 0x1655, so it is a new press with nothing kept, and the scan at the side starts anew [E]. For requests in between without AF-ON (one after a picture) `follows()` in `wait.c` asks `0x1cfb398` too. In pictures and bursts with AF-ON held it stays 1 (drive dial 2, 3, 4, 6) [E]; the other positions don't run in the emulator.
- With SHUTTER AF on, 0x1656 only comes when both are let go [E]. Exposure lock is not touched.
- Scenes: `next_press`, `on_*`, `half_first*`, `both_*`, `side_again`, `side_picture` in `ultratrack/emulator/guide.py`; `tests/test_button.py`.

## The first press after power-on
- **On a test camera** (an earlier build): Fuji's group for a moment, then one square that hops from focus point to focus point and keeps its size, until the menu is opened or the eye goes to the viewfinder.
- **Hopping:** the recording side keeps two copies of its settings (`0x10cd5e0`, 0x1fa0 apart) and writes them by turns; `0x10c2fe0` says which one counts. The hook asked the first one for the area mode. After power-on that one is empty until a setting changes, so the hook left the firmware's box alone. Now it asks the copy that counts.
- **The group first:** `one_box` was set at the follower's start, after the first boxes. Now at the press already (`on_press`), and the start still has the last word.
- Seen in the emulator in both states, `all/default.py`: before 5 boxes, then 8 places; now one square from the first drawing, 14 places [E]. After WIDE/TRACKING the group of the last press may be drawn once more.

## Code and room
- `ultratrack/square/`: 504 of 640 bytes, from `0x23d80`, in front of the starter in our `ffboot.bin` ([room.md](../../../docs/room.md)), the size in front of the code. It was at `0x13d4f00`, where `all/` now has the bridge for the menus.
- **Two changed instructions** at `0x24f8df0`: `ldr pc, [pc, #-4]` and the address `0x23d84`, because a branch does not reach that far. Nothing jumps to the second one. The hook makes the replaced call itself.
- **It is in the joined build** (`all/build.sh`), changed with the menus at `0xcf75bc`; the follower's code starts behind the starter ([room.md](../../../docs/room.md)). There the byte `0x1650d` is not touched: its five readers ask our own word at `0x17fef8`, as the hook does ([port.md](../../../docs/port.md)).

## Next
1. **Place ahead of time: built** (`ultratrack/follow/ultra_square.c`, reference `ultratrack/sim/rebuild/shown.py`). UltraTrack's square is drawn ahead by the way of 70 ms, at most 40 pixels of 640; nothing below 40 pixels a second, all of it from 80. The focus uses the tracker's place as before. Distance from the subject to the square on the screen 130 ms later, mean, pixels of 640 [the code's own square]:

   | | before | ahead |
   |---|---|---|
   | an ordinary swing, 0.6 widths/s | 51 | 30 |
   | twice as fast | 92 | 72 |
   | photographs, 60 deg/s, three | 69-103 | 58-87 |
   | jerks of 120-200 deg/s in 0.1 s | 67-94 | 62-95, no gain: over before the screen shows them |
   | birds | 35-45 | 30-38 |
   | at rest after a swing, 95 % | 10-23 | 9-34 |

   In the emulated camera, a turn of 120 deg/s: right after it the follower is 41 pixels of the 720 wide screen behind the subject, the square 3 [E, one moment of `all/joined.py`].
   100 ms, or 80 pixels at most, gained little more and shot farther past the stop. Not measured on a camera; the 0.13 s are read from a recording of the screen.
2. **Place taken later:** after the wait in `0x27532d8`, not before it. Saves the wait, up to 60 ms.
3. **The real speeds:** a slow-motion film of the screen (240 frames/s) in a swing gives the redraw time and the follower's rate at once.
Scripts: `ultratrack/square/build.sh`, `ultratrack/emulator/square.py`, `all/default.py`, `all/af_on.py`, `ultratrack/emulator/guide.py`. Tests: `ultratrack/tests/test_square.py`, `tests/test_button.py`.
