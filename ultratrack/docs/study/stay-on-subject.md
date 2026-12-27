# Keeping the focus point on the subject, and how the boxes are drawn (X-T2 4.41)
Marks: [README.md](README.md). Part A is a trial in the simulator that was not built. Part B is about the drawing; what became of the square is in [square.md](square.md).

## Answer
1. **One square is possible, and the firmware has most of it.** Tuning byte `0x1650d`, factory 0, set to 1 gives one green box on the follower's focus point instead of the group. [R, E]
   A hook of 136 bytes puts it at the follower's place to the pixel. [E] Tried in the emulator, with made-up focus results.
2. **Keeping the choice on the subject ("stay") is no clear gain for a narrow subject on the ground.** The case is a simulated narrow subject, with a recorded camera path ("replay") and with made-up swings. Boxes beside the subject hardly get fewer and focus is not better, because the ground there is as far away as the subject. The choice jumps less, but boxes are missing much more often. [M]
3. **Where the background is far behind, focus is right more often:** 77 instead of 66 % with the original follower, 87 instead of 80 % with the combined fix (13 stored scenes, 21 runs). [M]
4. **It gets worse** when the subject moves fast in depth and often gives no reading, and with subjects of about one point.
5. So the square is the bigger step. The rule is worth a second look only together with it: the square stays when the rule leaves no point.

## A. The rule (its script is not in this repository)
Asked just before the original chooses (`0x18b14d4`). It only takes the "valid" mark (`0x18b5118`) from points; everything after that is the original.

| step | what | why |
|---|---|---|
| own | only the point nearest to the follower's place, within 22 pixels | the next one is the ground beside a narrow subject; the subject's size is not known |
| doubt | a distance over 2 depths off is not used until that has lasted 150 ms. What fits lies between the last distance and where its trend leads, wider with time | one look at the far background was otherwise kept as the subject's distance while the subject gave none |
| hold | no reading: no point | **the original then keeps its distance and moves it on by its trend, within limits, by itself** [U]. So this costs nothing |
| near | after 250 ms also points one farther away whose distance fits | without it focus is lost when the subject moves in depth |
| free | after 1.5 s without either, the original's rules | the original gives up phase detection after 58 records or 3 s without a point; the rule must end before |

- **"Sure" for the original follower = it found the subject in this picture.** The score was not used: on recorded pictures it is near its limit also when the follower is right. A follower that slid onto the background takes the rule along, as it takes the original's choice.
- **Lost:** the original's rules, because nobody knows where the subject is. Holding for 500 ms instead changed nothing in 19 runs (an earlier form of the rule).
- **A real step is followed** [U, test]: 12 depths on the subject are accepted within a second.
- **Bytes alone** (0x506d = 255, 0x506c = 0) gave the same as stock in 12 swings.
- **As camera code** [compiled, not run]: a first C version is 632 bytes, 552 without `near`, and needs about 16 bytes of state (more for the trend, which it lacks). In the page `arm/` uses, 268 and 120 bytes are free. **It does not fit there.** The hold itself is free; the time limits and `doubt` are a few compares.

### Results [M]
Original follower and choice. "Off" = none of the boxes on the subject, of the frames with boxes. "Focus" = the last distance used is within 3 depths (the trend is left out). Longest = worst single run, seconds.
Replay: 6 pieces of 20 s. Swings: 12 (hands 1100-1105, not used before). 30 pictures/s. **How often real points are unreadable is not known. The unreadable rows are not what to expect on the camera.**

| | | boxes off % | no box % | chosen point on subject % | focus right % | longest out s | jumps/s |
|---|---|---|---|---|---|---|---|
| replay | stock | 4 | 5 | 90 | 95 | 0.3 | 0.26 |
| | stock + stay | 3 | 27 | 96 | 94 | 0.7 | 0.11 |
| | combined fix | 10 | 6 | 82 | 86 | 1.0 | 0.57 |
| | fix + stay | 5 | 24 | 90 | 90 | 2.2 | 0.10 |
| swings | stock | 4 | 10 | 92 | 93 | 0.2 | 0.30 |
| | stock + stay | 3 | 23 | 97 | 93 | 0.3 | 0.07 |
| | combined fix | 6 | 11 | 89 | 92 | 0.2 | 0.49 |
| | fix + stay | 2 | 24 | 97 | 94 | 0.2 | 0.03 |
| replay, "hard" readings | stock | 11 | 50 | 73 | 83 | 0.4 | 0.18 |
| | stock + stay | 9 | 77 | 86 | 80 | 1.0 | 0.02 |
| | combined fix | 18 | 47 | 75 | 71 | 1.6 | 0.24 |
| | fix + stay | 9 | 77 | 88 | 78 | 1.2 | 0.03 |
| swings, "hard" | stock | 19 | 63 | 70 | 71 | 0.8 | 0.10 |
| | stock + stay | 6 | 87 | 86 | 72 | 3.2 | 0.02 |
| | combined fix | 23 | 55 | 77 | 68 | 1.0 | 0.33 |
| | fix + stay | 6 | 86 | 85 | 74 | 3.2 | 0.02 |
| replay, subject unreadable 40 %, 2 s | stock | 44 | 13 | 46 | 91 | 0.8 | 0.88 |
| | stock + stay | 45 | 31 | 46 | 85 | 1.2 | 0.43 |
| | combined fix | 46 | 15 | 44 | 74 | 2.3 | 0.73 |
| | fix + stay | 46 | 29 | 44 | 84 | 1.6 | 0.48 |
| swings, the same | stock | 23 | 17 | 72 | 92 | 0.3 | 0.35 |
| | stock + stay | 20 | 32 | 76 | 92 | 0.3 | 0.07 |
| | combined fix | 23 | 16 | 70 | 83 | 0.7 | 0.42 |
| | fix + stay | 20 | 33 | 76 | 93 | 0.4 | 0.05 |
| replay, unreadable 60 %, 0.25 s | stock | 55 | 25 | 36 | 93 | 0.3 | 0.86 |
| | stock + stay | 51 | 54 | 47 | 86 | 1.0 | 0.21 |
| | combined fix | 61 | 20 | 34 | 70 | 1.4 | 0.87 |
| | fix + stay | 51 | 51 | 45 | 81 | 1.1 | 0.25 |
| swings, the same | stock | 39 | 32 | 41 | 90 | 0.3 | 0.37 |
| | stock + stay | 31 | 59 | 59 | 87 | 0.6 | 0.07 |
| | combined fix | 45 | 28 | 43 | 79 | 0.8 | 0.90 |
| | fix + stay | 29 | 58 | 59 | 87 | 0.6 | 0.07 |

The follower was right in 100 % of the frames with stock, 88-100 % with the fix. "Fix + stay" has this rule in place of the fix's own `Wait`.

| subject of [point-choice.md](point-choice.md), stock -> stay, 24 runs each | chosen on the background % | no point % | focus right % | longest out s |
|---|---|---|---|---|
| all readable | 0 -> 0 | 0 -> 0 | 100 -> 100 | 0 -> 0 |
| 70 % unreadable | 1 -> 0 | 0 -> 44 | 96 -> 98 | 0.4 -> 0.3 |
| 90 % unreadable | 10 -> 0 | 0 -> 70 | 81 -> 98 | 1.4 -> 0.5 |
| **follower 2 points off** | 23 -> 16 | 0 -> 55 | **32 -> 17** | 1.4 -> 6.2 |
| **small subject, 1.2 points** | 0 -> 0 | 0 -> 60 | **35 -> 27** | 0.9 -> 4.2 |
| **hidden for 1 s** | 5 -> 5 | 0 -> 12 | **66 -> 63** | 1.8 -> 4.5 |
| starts beside it for 0.5 s | 0 -> 0 | 0 -> 3 | 100 -> 97 | 0 -> 0.2 |
| comes closer, 5 / 15 / 50 depths/s, all readable | 0 -> 0 | 0 -> 0 / 0 / 1 | 100 -> 100 / 100 / 99 | 0 -> 0 / 0 / 0.1 |
| **comes closer, 70 % unreadable, 15 / 50 depths/s** | 3 / 5 -> 0 | 0 -> 50 / 52 | **95 / 92 -> 86 / 80** | 1.8 / 5.2 -> 2.0 / 2.2 |

- **Subject never readable from the press on:** the same as stock. The rule only starts with a first reading.
- **Scenes of versus.py:** only 13 of the 41 quick scenes with a running choice were still in the store; 14 of the 21 runs are turns with changing light. Seeds 600-702, seen before. Focus right: stock 66, + stay 77, fix 80, fix + stay 87 %. No box: 27, 37, 37, 39 %.
- The rule was changed three times after looking at the replay and on hands 500-505 and 1000-1005. The replay is therefore not a fresh test.

## B. How the green boxes get to the screen
| step | where | |
|---|---|---|
| a measurement ends; its result holds "a result" (+1), quality (+2), reported point (+0xc), anchor (+0x14), count (+0x1c), points (+0x20) | `0x1769a44` | R |
| stored in the settings block: count +0x28, points +0x2c, as column and row | `0xd28a88`, `0xd28b38` | R |
| after each picture of the follower, at most every 20 ms: the group is moved by whole points | `0x17af6f8`, `0x17af570` | R, E |
| copy to the ui, message `0x11f3` | `0x1642758`, `0x16380b0` | R, E |
| ui keeps **one byte each for column and row**, 49 at most, then event `0x8033` | `0x1650d80`, `0xd083cc`, `0x163432c` | R, E |
| drawing: for each box column and row -> x, y, width, height on the screen (`0x24f6770`), then a rectangle in pixels (`0x24b776c`) | `0x24f88b4`, kind 20 | R, E |

- **So only the grid travels to the ui, but the drawing takes any pixel place and size.** [R; place: E, size: not tried] The hook sits between the two, at `0x24f8df0`.
- **Byte `0x1650d` = 1** makes `0x17af570` hand over one point, the follower's. [R, E] It is asked in four more places, all in this path. Whether Fujifilm used it is not known.
- **Why the emulator showed no boxes:** its sensor and lens give no focus measurement. The AF task ends each request through `0x176dda4` with an empty group; tracker and choice never run. [E]
  `ultratrack/emulator/square.py` fills in the result at `0x1769a44`. With that the firmware draws its boxes and the green focus dot. Choice and group are **not** tested by this.
- **The trial** (`ultratrack/square/`): the follower's area is read, x 9/8 and y 9/8 around the middle, 720x480 only. Only with Wide/Tracking, kind 20 and exactly one box. Box drawn at the follower's place in every drawing once there is an area, within 1 pixel, over a turn from x 358 to 72. [E]
- **Without a measured distance** the square stays (`--none`). [E] Only the group is empty there; "a result" is still set, as the phase path does (`0x17727ac` sets +1 always [R]).
- **The square trailed in the emulator** by about 330 ms. That was a made-up speed of the emulator, not the camera: [square.md](square.md).

## Not checked
- The real AF result: whether +1 is set on the camera in every case, and the colour of the square without a sharp focus.
- Viewfinder, 16:9, 1:1, playback and other AF modes: see [square.md](square.md). Mirrored screen and movie: not tried.
- The rule as ARM code, and the rule together with the square. Other lenses than 35 mm.
- Reading the follower's area while the follower writes it: two tasks, no lock.

Scripts: `ultratrack/square/build.sh`, `ultratrack/emulator/square.py`. Tests: `ultratrack/tests/test_square.py`.
