# A subject that goes away at the side: ideas, judged (X-T2 4.41)

At the side of the picture the camera has no phase detection and the focus is held ([focus-jump.md](focus-jump.md)). **What came of it:** ideas 1 and 2 were studied farther in [own-point.md](own-point.md); idea 1 alone failed there, both together are built ([short-search.md](short-search.md), "A look to both sides first").
**[E]** seen in the emulator with our firmware; **[D]** from another document here. Other marks: [README.md](README.md).
Depths = the camera's own depth of field. Pixels are of the 640 wide picture. Scripts: `ultratrack/sim/points/` (`blocks.py`, `calc.py`, `calc2.py`).

## The find: Fuji's contrast scan measures each point by itself
The studies so far took the AF window as one curve, subject and background mixed. That is not what the camera does.
- For every picture of a scan the hardware gives sums for up to 7 x 7 blocks, 4 filters each; `0x183f854` copies them [R].
- `0x17fa384` looks for a peak in each of the 49 blocks separately, then `0x17f1720` / `0x17f0494` pick one of them [R]. In Wide/Tracking 5 x 5 blocks are used, one for each AF point [E].
- `0x176b530` puts the 25 peaks into the AF record: candidate k at +0xdc + 20 k; byte +0 not 0: there is a peak; +2: the place, in the units of `PEAK` (+0x4b2) [R, E].
- Our code then read only `PEAK`, which is Fuji's pick among the 25, not the follower's point [R, `ultratrack/follow/wait.c`].

The emulator's lens (`emulator/lens.py`) writes the same number into all blocks, so no run before could show it.

**Run with our firmware, each block with its own best place [E]** (start 3000, 40 units a depth, "farther" set by the debugger):

| case | the subject's points say | the background's points say | Fuji picks, and so we do |
|---|---|---|---|
| subject still, background 6 depths behind (the case that ended "farther") | 2978, 2969, 2960: not moved | 2759 to 2796 | **2787, the background** |
| the same, points noisy by 3 to 20 %, one column flat, 3 seeds | 2950 to 2985; once 2895, once none | 2749 to 2797 | 2787 to 2797, the background |
| subject 4 depths farther (2840), background at 2760 | 2870, 2861, 2852 | 2759 to 2796 | 2870 |
| subject 4 farther, background 9 behind | 2870, 2861, 2852 | 2669 to 2687 | 2870 |
| nearer, columns at 3120, 3160, 3200, 3240, 3280 | 3105, 3139, 3181, 3222, 3257 | - | 3231 |

A flat point gives a peak by chance now and then (3 of 15 or so), so a peak alone is no proof.

**How often the background is in the subject's own point [C].** Ellipse on the 45 px grid at random, square off by 15 px (one sigma), background 3 to 12 depths behind, 5 % noise. Per cent; "wrong" = more than 3 depths off.

| subject | still: wrong by window / own point / and not where the background's points are | moved 4 to 8: found by window / own point / with that rule |
|---|---|---|
| head 1 m, 142 px | 62 / 0 / 0 | 46 / 100 / 100 |
| trunk 2 m, 213 px | 0 / 0 / 0 | 100 / 100 / 100 |
| head 2 m, 71 px | 76 / 14 / 1 | 2 / 86 / 83 |
| trunk 4 m, 107 px | 61 / 1 / 0 | 45 / 100 / 99 |
| head 4 m, 36 px | 77 / 58 / 4 | 1 / 39 / 33 |

With 15 % noise in each point (hand and subject move during the 0.1 s): wrong 3 to 6, found 72 to 95 (31 for the head at 4 m). With 30 %: wrong 6 to 16, found 48 to 88 (21). Asking also that the peak is within 3 depths of what the size says: 1 to 4 wrong at 15 %, 5 to 11 at 30 %.
The noise of a single point on a real camera is the number that decides, and it is not known.

## The ideas

### 1. The follower's own point in the scan
- **How:** size says smaller -> the scan of today, farther. `w.goal` = the peak of the follower's own candidate, not `PEAK`. Refused, back to the old place, if: no peak; the pure background points (those far from the square) have their peak at the same place; optionally if a neighbour on the subject disagrees or it does not fit the size.
- **Why the background can't win:** it only counts where it is inside the subject's own 45 px. It loses for everything from about 70 px on; the second rule catches most of the rest, as the background's own points say where it is.
- **Needs:** nothing that is not there. Same scan, same time (0.15 to 0.3 s [D]), same visible movement (10 depths out).
- **Code [estimate]:** reading the own point 30 to 60 bytes, comparing with the background 80 to 120, both ways again 40 to 80: 150 to 260 in all.
- **Wrong:** the lens ends on the background, "in focus", as before, but seldom. No peak: back, as today.
- **Also for nearer:** the same fault is there (something in front, the background pulling: "1 depth short" [D]). 30 to 60 bytes, worth having alone.
- **What changed since it failed:** the measured thing itself, not a rule on the mixed curve.
- **Test cheaply:** give `lens.py` a value for each block, from the masks and depths of the busy scenes 7000-7059 and the tracker's real square. **On the camera:** the first AF-ON at the side is already such a scan by Fuji.

### 2. A small look both ways, judged by the own point
- The look to both sides ([subject-sharpness.md](subject-sharpness.md), 3) with the right judge: places -2.5, 0, +2.5, then on in the better direction, never more than needed. The study's 100 of 300 wrong ones came from the mixed window [D]; by idea 1's numbers most of these go.
- Gives the direction without the size, less visible (0.6 px of 640), finds nearer and farther.
- Costs a second plan in a request (never done), 150 to 250 bytes on top. After 1 works, not before.

### 3. To and fro: A-B-A-B by 2.5 depths, the subject's own sharpness in the 320 picture
- The judge that failed compared pictures of before with pictures seconds later, so a turn of the body beat the blur. Here each picture is compared with its neighbours 67 ms away; what changes slowly cancels out. Farther place sharper: the subject is farther.
- **Calculated on 48 photographs, 16 pictures (0.5 s), limit at 5 % false [C]:**

| | 3 | 5 | 7 depths off |
|---|---|---|---|
| 1/125 s, surface stays | 69 % | 90 % | 100 % |
| 1/125 s, surface turns into another one meanwhile | 69 % | 90 % | 98 % |
| 1/500 s, either | 96-98 % | 98-100 % | 100 % |

- The background is not in the patch, unless the square is off the subject (the reason not yet beaten: arms, edges, a slipping square).
- The lens can be moved by changing `w.goal` by +-2.5 every few records, inside the "in focus" limit of 3, so FOCUS priority is not blocked [D for the mechanism, not tried with such small steps].
- About 350 to 450 bytes, and pictures must be matched to lens places across the cores. Gives the direction, not the distance. Best as the check after idea 5. Not at 1/30 s.

### 4. Phase points in the outermost columns that still see the subject
- No phase detection beyond column 3: 62 % of the 5 x 5 window around **column 3** (not 2) is on the phase area, which is columns 3 to 5 of 1 to 5, nothing more [D]. But a wide subject at column 1 still reaches into column 3.
- **How often a 45 px area there is 60 % on the subject, its middle anywhere in columns 0 to 2 [C]:** trunk 1 m 100 %, 2 m 59 %, 4 m 19 %, 8 m 0; head 1 m 33 %, 2 m 6 %. Good where the depth of field is thin.
- Rule: a point counts only if it read the subject's distance when the hold began, the square has not moved outwards since, and its reading goes away in small steps (1 m/s at 2 m is 0.6 depths a record, the jump to a background 5 and more). Today these points may lead by 3 depths at most, then the hold takes over [D]; this would let them go on.
- Wrong: when the edge leaves the area the reading glides to the background, as two things less than 15 depths apart give a mean [D]. So only with the size saying the same.
- No visible movement, continuous, 100 to 200 bytes. Second best; nothing for heads and birds.

### 5. Moved by the size (studied elsewhere), then checked
- It has a sure sign and no background, but 3 % of size is 2 depths at 1 m, and a needless ask moves the lens off a subject that was sharp. Idea 1 gives the exact place and refuses needless asks; the size gives how far to scan and what to believe. **They fit together:** go to the size's place, scan 5 depths around it, take the own point; none: believe the size only if the project's own study says so.

### 6. Areas of 27 px placed on the subject
- For phase detection the areas are free rectangles down to 27 px [D, [small-subjects.md](small-subjects.md)]. For contrast the block size comes from a table that was not traced here. Would help idea 1 below 70 px and idea 4 a little (59 to 67 % at 2 m). Large change, later.

### 7. Tell the photographer
- Size says smaller and the search found nothing or was refused: square in another colour until the subject has been read again. A small swing or AF-ON again helps then. 40 to 80 bytes [estimate]. Works whenever the change is noticed, which is only 14 of 29 and 5 of 19 [D]. A fallback, not a solution.

### 8. One search at the full press
- Idea 1 when the shutter goes down and the last sure distance is old. The lens moves only then, but the picture comes 0.15 to 0.3 s later, and with FOCUS priority the shutter already waits for one new result [D]. Later, as an option.

### 9. The photographer steps back: seen in the middle columns
- Still things at 4 m move by one depth per 23 cm of the camera, at 8 m per 90 cm, at 15 m per 3.2 m; a subject at 2 m tolerates 17 cm [C]. Works only with still things within about twice the subject's distance, which are then 17 depths out of focus, where readings are poor. Nothing when the subject walks. At most a witness.

### 10. Speed at the edge of the phase columns
- Known when the square leaves column 3: go on with it for 0.3 to 0.5 s if the size agrees. Helps one case (already walking away) and is wrong when the subject stops. Small gain.

### Thrown out
- Any rule on the mixed curve; only a shorter range farther: failed before.
- Steady small movement of the lens as information without a pattern: Fuji's moves are too small and not known picture by picture.
- 640 or a cut-out instead of 320 with before / after: the hand limits it at 1/125 s [D], and the time between is the fault, not the pixels.
- Two pictures and depth from their blur (as Panasonic does): idea 3 is the form that survives the hand; the full one needs the lens's blur as a table.
- Motion sensor for stepping back: half a degree of wrong tilt is 17 cm after 2 s [C]; no such reading is known.
- Full contrast scan at the side: 2.4 s, measured on a camera's screen.

## Not known
- The real noise of a single point, and whether the level of a dim or plain one is enough. Fuji uses these points itself, which speaks for it.
- That a contrast block covers just the 45 px of its AF point: assumed from the one-to-one mapping.
- That today's candidates are filled for other lenses and in dim light alike.
- The scans had a farther direction forced by the debugger; the shape and width of the curves are made up, as in all runs before.
- The size notices only about half of the moves away; none of the ideas but 2 and 4 helps there.
