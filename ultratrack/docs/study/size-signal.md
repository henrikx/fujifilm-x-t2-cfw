# Can UltraTrack tell from the subject's size that its distance has changed?

For the short contrast search at the side of the picture ([short-search.md](short-search.md)), where the camera has no phase detection and the focus is held.
**How to read this:** sections 1 to 4 are the first study, with a signal both ways. The camera code (section 5) first asked only for nearer; since the look to both sides is built it asks for smaller too. Section 6 has the limits in use now.
**[M]** here: on drawn scenes and photographs. Nothing was measured on pictures of the camera's own sensor. The scene scripts' colours: see the note in [README.md](README.md).
Code: `ultratrack/sim/rebuild/size_signal.py` (the measure and the rule), `ultratrack/follow/ultra_size.c` (the same in the camera, section 5), `ultratrack/sim/rebuild/size_scenes.py` (the scenes), `ultratrack/tests/test_size_signal.py`. The tracker is not changed.

## Answer
**Usable, as a careful trigger that misses a lot.** With seeds not used for choosing the rule:
- **False tries: 6 in 50 minutes at the side, 0.12 a minute** (95 %: 0.04 to 0.26), in scenes where something else happens nearly all the time. 4 of the 6: a person who turns round. None in 8 minutes of still, light, shadow and photo scenes.
- **A change of size by 10 % or more is noticed in 82 of 144 cases (57 %)**, a median of 1.5 s after it began, 90 % within 3.1 s. The rest stays as today: the focus is held.
- **The direction was right in all 83 first tries**, and in 304 of 305 tries with the rule before the last correction (on the seeds it was chosen with).
- Cost: 10,000 instructions a frame on average (0.02 ms at an assumed 600 MHz), at most 69,000 in one (0.12 ms), about 450 bytes of memory, 700 to 900 bytes of code (estimates).

It can't see small changes near the camera: at 1 m the subject is out of the depth of field after 3 cm, and the signal starts at 9 cm.

## 1. What the tracker has already
| signal | does it follow the size? |
|---|---|
| difference from the first and the recent look | It grows, but as much when the subject turns. At rest the first look's median is 30 (three quarters below 117), after a change of size 68 to 82 (below 115 to 129). No use. [M] |
| the three scales of a look (320, 160, 80 wide) | No. They are all taken at the size of the press, and are compared at that size only. |
| the spot (`blob.r`) and the tones' (`tones.r`) | Set at the press, not updated. The spot exists for 26 % of these subjects only, the tones for 34 %. Its weight could tell the size of a bird in the sky; not tried. |
| `mate` | Another spot like the subject; nothing to do with size. |
| sharpness: fine against coarse detail | Not usable alone. At rest it varies by +-10 %; a blur of 0.8 to 1.6 pixels of 640 gives -16 to +20 %, one of 1.6 to 3 pixels -31 to +18 %. [M] And it would not tell the direction. |
| earlier tries at scale | None in the documents, apart from the check in `distance.py` that the tracker keeps the subject when it grows. |

So one is added: in the first calm moment at the side a look of 20 x 20 samples of the brightness is taken from the 160 wide picture (80 x 80 pixels of 640).
Five times a second the picture is read there as if it had become 2^(k/8) times as large (9 % a step, from half to double), from the last size downhill, each at 49 shifts, and compared in patches of 4 x 4.
On a subject with detail this gives the size to about 3 %. [M]

## 2. How large a change matters
35 mm, f/2, circle 0.02 mm: hyperfocal distance H = 30.6 m. The size that takes the subject to the edge of the depth of field is 1 +- d / H, whatever the subject is. [C]

| distance | sharp from - to | size out of it | what 10 % of size is | the blur then, on the sensor | a head (15 cm) in the 640 picture |
|---|---|---|---|---|---|
| 1 m | -3 / +3 cm | 3 % | 9 cm | 0.061 mm, 3 circles | 150 px |
| 2 m | -12 / +14 cm | 7 % | 18 cm | 0.031 mm, 1.5 | 76 px |
| 4 m | -46 / +60 cm | 13 % | 36 cm | 0.015 mm, sharp | 38 px |
| 8 m | -1.7 / +2.8 m | 26 % | 73 cm | 0.008 mm, sharp | 19 px |

It is the other way round than one would think: **the size is too coarse near the camera, not far away.** A signal of 10 % is finer than the depth of field from 3 m on, but not nearer. At 1 m a subject can be three times out of it without a try.
Far away the limit is another one: at 8 m a head is 19 pixels, and the look of 80 pixels shows mostly what is behind it.
At f/4 the depth of field is twice as large and all of this fits from 1.5 m on.

## 3. Measured
**Scenes.** Hand-held swings (`ultratrack/scene/hand.py`, twice as rough as a calm hand) with peaks of 60 to 250 degrees a second, from the middle to columns 0-2 or 10-12, then 8 s there. 1, 2, 4 and 8 m, +-15 %.
Three quarters before photographed panoramas, a quarter before drawn textures; blur of subject and background as the thin lens gives it. The subject: a drawn person in three dimensions (surface turns with it, 70 %) or a thing with a photographed surface;
or, "photo", a detail of the photograph itself, with the whole picture getting larger or smaller. The real tracker follows; the measure sees its square, with its errors.

**Seeds.** 0-11 and 1000-1031 and 2000-2039 were used to choose the rule, 3000-3039 only for the results below. The first rule gave 0.11 false tries a minute on its own seeds and 0.16 on the next ones,
but 0.43 on the third (21 in 49 minutes; a walker who shook four times a second had been too hard for the tracker before, so it was silent there). What was added then is in section 4. The rule was fixed and committed before the last seeds were drawn.

**(a) No change of distance**, last seeds, 5 minutes each (2 for the last four):

| scene | false tries | time in which there is an answer |
|---|---|---|
| turns by 50 to 180 degrees, three times | **4** | 52 % |
| turns, walks, moves the arms, light changes, all at once | 1 | 18 % |
| something covers 25 to 80 % of it for 1.5 s | 1 | 58 % |
| arms swing before the body | 0 | 77 % |
| walks to and fro sideways | 0 | 32 % |
| moves the head | 0 | 77 % |
| camera is aimed again (40 pixels) | 0 | 72 % |
| partly outside the picture | 0 | 71 % |
| light in steps of 0.6 to 1.6 | 0 | 88 % |
| edge of a shadow goes over it | 0 | 62 % |
| stands still | 0 | 75 % |
| photo, stands still | 0 | 78 % |

"No answer" means: the hand moves too much, nothing fits, or the look has too little contrast. In "all at once" and "sideways" the low number of false tries is mostly silence. For each minute with an answer the rate is about 0.2.
By distance: 3 in 12 minutes at 1 m, 2 at 2 m, 1 at 4 m, 0 at 8 m.

**(b) Changes** within 0.5 to 3 s, last seeds:

| change of size | noticed | median time from its start | drawn | photo |
|---|---|---|---|---|
| under 10 % | 1 of 48 | - | 1 of 24 | 0 of 24 |
| 10 to 20 % | 26 of 48 | 1.7 s | 12 of 24 | 14 of 24 |
| 20 to 40 % | 30 of 45 | 1.6 s | 14 of 22 | 16 of 23 |
| over 40 % | 26 of 51 | 1.3 s | 8 of 26 | 18 of 25 |

| distance | half the depth of field | twice that | four times | false tries a minute |
|---|---|---|---|---|
| 1 m | 0 of 16 (3 %) | 1 of 16 (7 %) | 10 of 16 (13 %) | 0.24 |
| 2 m | 0 of 16 (7 %) | 8 of 16 (13 %) | **14 of 16** (26 %) | 0.16 |
| 4 m | 8 of 16 (13 %) | 11 of 16 (26 %) | 9 of 16 (52 %) | 0.08 |
| 8 m | 8 of 16 (26 %) | 7 of 16 (52 %) | 7 of 16 (over 100 %) | 0 |

Missed are mostly: changes just above the limit; subjects under 20 pixels; and large, fast changes (over 40 %), where the tracker itself loses the subject or nothing fits any more (no answer in 37 % of these).

**The trade**, last seeds (chosen: bold). "2" and "4": noticed of 64 each at two and four times half the depth of field.

| rule | false tries a minute | 2 | 4 | median |
|---|---|---|---|---|
| seen once | 0.75 | 33 | 47 | 1.1 s |
| **three times in a row (0.4 s)** | **0.12** | **27** | **40** | **1.5 s** |
| four times | 0.08 | 21 | 34 | 1.9 s |
| least gain 10 of 256 | 0.20 | 31 | 44 | 1.4 s |
| least gain 20 | 0.16 | 31 | 42 | 1.5 s |
| least gain 40 | 0.04 | 23 | 36 | 1.7 s |
| size by 6 % | 0.12 | 30 | 43 | 1.3 s |
| size by 14 % | 0.12 | 24 | 39 | 1.5 s |
| size by 20 % | 0.12 | 20 | 31 | 1.7 s |
| camera calmer (1.5 pixels a frame instead of 4) | 0.06 | 20 | 32 | 2.4 s |
| none of the checks added last, seen once | 1.27 | 41 | 52 | 1.0 s |

**A higher threshold for the size hardly helps**: what is false is far off, not a little. What helps is how clearly the new size fits better, and that it stays.
More picture noise (4 levels at 160 wide) changes nothing. Looks of 12 or 16 samples are worse (0.20 a minute, one the wrong way). 28 samples may be a little better (0.06 a minute, 31 and 42), for twice the time; that is within chance. The 320 wide picture is no better.

## 4. The rule
At the side, all of:
1. **Look:** taken when the subject is seen (locked) and the picture has moved by no more than 4 pixels a frame for three frames; at least 8 levels of contrast. Usually within 0.1 s after the swing has ended.
2. **Every 200 ms**, while it is as calm as that, also if the tracker only holds the place: the best size, at most two steps from the last one.
3. **Counts** if the difference is at most 128 of 256, and that of "no change" is worse by 30 of 256 and by three eighths; not at the ends of the range (half, double).
4. **Changed** if larger or smaller by 10 % and by the half depth of field at the lens' distance (d / 30.6 m at f/2; without the distance: 10 % alone, as good but with tries that are not needed far away).
5. **Three times in a row** the same way, sizes within 15 % of each other: start the search. Larger: nearer. Smaller: farther (no longer: section 5).
6. **Then 3 s without a try**, and a new look, taken after the search has ended: while the lens moves the picture is unsharp, and its size changes with the focus by itself.
7. Five times in a row nothing fits: a new look. A change before it is lost.

One size a frame is enough (3 to 8 sizes per measurement), so no frame gets more than 0.12 ms.

**It is an addition to the held focus:** when it is silent, nothing is lost. AF-ON pressed again stays the way for the rest, and for everything nearer than about 1.5 m, where it matters most and is seen worst.
A search because of time or loss of sharpness alone is not recommended: the first is pumping, the second varies as much at rest.

## 5. As camera code (`ultratrack/follow/ultra_size.c`)
Called after each step of UltraTrack, while `shared.held` is `shared.pressed`. It asks by `shared.asked` and `shared.asked_count` and is silent for 1.5 s.
**When this was measured only nearer was asked** ([short-search.md](short-search.md), "Why only nearer"); smaller was as no change. With the look to both sides smaller is asked by the same limits. **The new look** is taken when `shared.searched` has changed: the search is over and the lens is back. Was the ask dropped or the search broken off, the look stays and it is asked again after 3 s. With this: 4 false tries in 50 minutes on the seeds 3000-3039 and none in 15 on 4000-4019, together 4 instead of 11; of the changes nearer by 10 % or more 41 of 72 and 30 of 42 are noticed. The tables below are from before, with both ways.
**848 bytes of code, 588 of memory, 168 of stack. 34,000 instructions a frame on average, 67,000 at the most, 73,000 if the place is far beside the picture; 60 at the most when nothing is held.** [M, emulator]

The reference (`size_signal.py`) is integers now, and the same to the last bit after every frame: 916 runs of `size_scenes.py`, 250,000 frames, 30 and 60 pictures a second; black, white and flat pictures, the edges in 3:2, 16:9 and 1:1, presses, gaps (`ultratrack/tests/test_size_arm.py`).
The tracking stays the same to the last bit with and without it, also if the working memory is full of rubbish after each frame (17 cases, `size_arm.py tracking`).

What is different from sections 3 and 4 (whose tables were made before), for room and so that a frame reads one size only:
- a measurement takes six frames: no change, and five sizes around the last one, 24 / 256 apart;
- the look is 24 x 20 samples in 15 patches of 8 x 4, shifted by up to 2 samples; the limit is 10 % of size alone;
- "clearly better" is one condition (22 of 220; before, 30 of 256 and three eighths);
- calm is a speed, 4 pixels in 33 ms, whatever the picture rate, and asked of each frame alone, not of three in a row;
- three in a row the same way *and* 0.5 s, so that 60 or 97 pictures a second don't make it hasty. The 15 % between the sizes in a row and the check of the way are gone: only a size at most one step from the last one counts, so neither can change much, nor the way turn round;
- after a try the new look comes with the end of the search, but the next try 3 s after the last.

| scenes | rule | false tries | noticed, 2 and 4 times half the depth of field | median |
|---|---|---|---|---|
| seeds 3000-3039, 30 a second | before | 6 in 50 min | 67 of 128 | 1.5 s |
| | as camera code | 10 in 50 min | 62 of 128 | 1.7 s |
| new seeds 4000-4019, 30 a second | before | 2 in 15 min | 56 of 96 | 1.6 s |
| | as camera code | 1 in 15 min | 53 of 96 | 1.7 s |
| new seeds 4000-4009, 60 a second | before, calm as a speed | 0 in 8 min | 37 of 64 | 1.6 s |
| | as camera code | 0 in 8 min | 38 of 64 | 1.9 s |

Together 11 false tries in 73 minutes against 8, 153 changes noticed of 288 against 160: the same within chance, perhaps a little worse. No first try had the wrong direction. The seeds from 3000 are no longer untouched: the form was chosen with them, and between two forms with all three sets.
If it speaks too often: `LEAST_GAIN` 30 instead of 22 gave 8 in 65 minutes instead of 11 (30 a second), and 102 noticed of 224 instead of 115.

A bird in the sky has too little contrast for a look: nothing is ever said about it.

## 6. Taller too, and the limit in depths of field
From [subject-sharpness.md](subject-sharpness.md), section 4; measured for nearer only. Both are in `ultratrack/follow/ultra_size.c`, the same to the last bit as `size_signal.py`.
- **Taller too.** When the six frames of a measurement say "nearer", a seventh reads the picture as high as the measurement *before* found it, but only as wide as at first. That has to fit better than no change by 8 of 220, else it counts as nothing. Who turns round gets wider, not taller.
- **Limit** = 4 depths of field / the lens's way from infinity. Farther than 1.5 m never less than 10 %, and "clearly better" stays 22. Nearer: never less than 5 %, and 12. Not known: 10 % and 22.

**The numbers for the limit.** No new word between the cores:
- The lens's place is Fuji's own, `0x11830a6`. While the focus is held that is the subject's distance, also after a search; the last phase reading would be the old one or the background.
- Its place for infinity: `0xd1ce48(zoom step, 0)`, from the lens's own data (`0x1a0317`, with the temperature). It is not 0. Fuji takes the same difference at `0x1730f64`. [R]
- Depth of field: the last reading in `shared.read`, in the same units. It depends on the aperture, not on the subject.
- Focal length: lens data `0x1a2134`, 1/10 mm, for the 1.5 m. [R: `0xd1d7c4` gives ten times it, which the camera divides by 100, rounded]
- The lens's unit, for the 1.5 m as well: below. If it or the focal length is not known: never nearer than 1.5 m.

**The lens's unit**. `0xd1e390(zoom step)`: how far one unit goes in the picture, 1/100 um. From lens data `0x1b1b00`, 11 values of 16 bits for each zoom step, by the place from infinity (`0xd1cf3c`; here a fixed one, infinity + `0x1a0572`), times `0x1a2640` / 1000; 0xffff: not known. The camera makes a record's depth of field with the same function (`0xd1e4a4`, record +0x30): 2 x f-number x 4.3 um (`0x5800`) / unit, rounded down. [R; run on its own and in the emulator] So 40 units at f/2 are 0.43 um each, the emulator's lens. A real lens that was tried has a coarser unit, 5 in a depth.
Until then 0.43 um was taken for every lens, and with 5 units in a depth nothing was ever nearer than 1.5 m. On the scenes of section 6, all four sets (73 minutes; `sharp_rules.py ... rules=lenses`), needless asks / changes nearer by 3 to 12 depths noticed: 40 units 2 / 59 of 120, 5 units 2 / 59, 5.9 units (kept as 5) 1 / 58; before, with 5 or 5.9 units, 1 / 50. **So with such a lens there is one needless ask more, the known one at 1 m (partly outside the picture), and nearer than 1.4 m 17 of 31 are noticed instead of 8;** beyond 1.4 m nothing changes.

**Measured** with this code's Python, scenes as in section 5, nearer only: needless asks / changes nearer by 3 to 12 depths that are noticed.

| | 3000- (chosen on) | 4000- | turns, 6000- | busy, 7000- |
|---|---|---|---|---|
| before | 4 in 50 min / 31 of 64 | 0 in 15 / 30 of 48 | 1 in 3 | 0 in 5 / 0 of 8 |
| taller too | 1 / 26 | 0 / 27 | 0 | 0 / 0 |
| limit in depths alone | 3 / 34 | 2 / 32 | 1 | 0 / 0 |
| **both, as built** | **1 / 30** | **1 / 29** | **0** | **0 / 0** |
| at 1 m: before | 3 in 12 min / 5 of 16 | 0 in 4 / 5 of 12 | 0 in 1 | 0 in 1 / 0 of 3 |
| at 1 m: both | 0 / 10 | 1 / 7 | 0 | 0 / 0 |

- **Near is the gain:** at 1 m, 3 to 6 depths nearer is noticed in 7 of 14 instead of 0 of 14.
- **Needless:** 0.08 to 0.02 a minute on the seeds of the choice; on the others 1 in 23 minutes before and after. So fewer needless asks are not proven on fresh seeds. The new one is at 1 m (partly outside the picture); beyond 1.5 m there is none on the fresh seeds.
- Changes under 3 depths, still sharp, are not asked for any more: 0 of 64 instead of 10.
- **Price:** it takes longer, 2.7 s after the change begins instead of 1.7 (median, 3000-), and at 4 and 8 m fewer changes are noticed (8 of 32 instead of 13), partly because the limit is higher there.
- At f/1.4 the least limit of 5 % is reached at 1 m; with the depth of field set to that: 1 needless in 50 minutes, 0 in 15 (the pictures are those of f/2).

**Cost:** a measurement that says "nearer" takes seven frames instead of six, still one reading a frame: 36,000 instructions on average, 74,000 at the most (before: 73,000). The room came from one compiler flag each for `ultra.c`, `ultra_scene.c`, `ultra_press.c` and `ultra_size.c` (`link.sh`), 264 bytes; the tracking is the same to the last bit and takes 0.3 % more instructions, 0.5 % in the dearest frame. [M, emulator]

## Not proven
- **No real people.** The drawn person is stiff: no faces that move, no folds, no hair in the wind, nobody who bends or sits down. Turning is the worst case here, so real ones can be worse.
- Not the camera's reduced pictures and its noise, 97 pictures a second not at all and 60 with few scenes, no rolling shutter, no change of size by the lens itself.
- A false try is counted, not seen: how visible a short search is, and whether it comes back to the held distance, has to be shown with Fuji's code.
- Someone who walks on gets one try per 3 s at the most. This is no continuous focus. Repeated tries on a long walk were not measured (changes ended within 3 s).
- What changes during the swing, before the look, is not noticed.
- Birds and other spots before plain surroundings are not measured separately.
- 50 minutes give a wide range: up to 0.26 a minute is possible, in scenes as busy as these. In quiet use it should be less.

Scripts: `ultratrack/sim/rebuild/size_scenes.py` (makes the runs), `size_signal.py`, `sharp_rules.py`, `size_arm.py` (the camera code beside the Python). Tests: `ultratrack/tests/test_size_signal.py`, `ultratrack/tests/test_size_arm.py`.
