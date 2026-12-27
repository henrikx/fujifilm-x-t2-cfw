# The sharpness of the subject itself, and better questions at the side

About the weaknesses of [short-search.md](short-search.md) and [size-signal.md](size-signal.md): subjects that go away, changes nearer than 1.5 m, needless searches. "Today" is the state before this study.
**What came of it:** the two new rules for asking are built ([size-signal.md](size-signal.md), section 6). The judge by sharpness was dropped. The look to both sides was built later after all, with **another judge**, the follower's own point ([own-point.md](own-point.md)).
**[M]** here: on photographs or drawn scenes. Nothing is from the camera's own pictures. The scene scripts' colours: see the note in [README.md](README.md).
Code: `ultratrack/sim/rebuild/sharpness.py` (measure, judge), `both_sides.py`, `sharp_rules.py` (when to ask), `sharp_scenes.py`; tests in `tests/`.

## Answer
1. **Visible?** From about 5 depths of field on at 1/125 s (81 %), often from 3 at 1/500 s (62 %); 1 or 2 hardly ever. Not at 1/30 s.
2. **As a judge after a search it fails** in fresh scenes where people walk, stop, turn and move their arms (section 2b): it kept the background in 127 of 240 answers and the right place in 51 of 101, no better than a coin.
   It works only while the subject keeps still. **So "farther" is not to be built on it.** As the reason to start a search it doesn't work either.
3. **Needless searches and near changes are solved better by the size:** ask only if the subject has become taller too, not only wider, and let the limit follow the distance. The fresh scenes neither confirm nor refute it: too little was asked there.
4. **Both sides first** tells the direction and finds moves both ways, but the background still wins in a third of the cases with the window alone, and the judge that would stop it holds only for a still subject. Not to be built farther with this judge either.

## 1. What a depth of field is in the picture [C]
Two units are in use here. [size-signal.md](size-signal.md) counts half depths with a circle of 0.02 mm. The camera's own depth, in which the search goes "10 depths", is 17.3 um of defocus at f/2 and in
proportion at others: a disc of 8.6 um at every aperture ([focus-readings.md](focus-readings.md)). One half depth of [size-signal.md](size-signal.md) is 2.3 of the camera's. From here on: the camera's.

| depths | 1 | 3 | 5 | 7 | 10 |
|---|---|---|---|---|---|
| disc, pixels of 640 | 0.23 | 0.70 | 1.2 | 1.6 | 2.3 |
| disc, pixels of 320 | 0.12 | 0.35 | 0.6 | 0.8 | 1.2 |

| 35 mm | 1 m | 2 m | 4 m | 8 m |
|---|---|---|---|---|
| size changed by 10 %, f/2 | 7.1 depths | 3.5 | 1.8 | 0.9 |
| the same, f/4 | 3.5 | 1.8 | 0.9 | 0.4 |
| size when 5 depths off, f/2 (visible) | 7 % | 14 % | 28 % | 56 % |
| the same, f/4 | 14 % | 28 % | 56 % | over 100 % |

So a blur is seen before a change of 10 % in size only nearer than about 1.4 m at f/2 and 0.7 m at f/4. Farther away 10 % of size is still sharp, and a search for it is needless.

**Seen** [M]: 200 details of the panoramas, patch 32 x 32 samples at 320, six frames before and six after; how many changed more than 95 % of those with no change:

| exposure, noise at 640 | 1 | 2 | 3 | 5 | 7 | 10 depths |
|---|---|---|---|---|---|---|
| no movement, 2 levels | 10 % | 36 % | 86 % | 99 % | 100 % | 100 % |
| 1/500 s, 2 levels | 6 % | 14 % | 62 % | 99 % | 100 % | 100 % |
| 1/125 s, 1 level | 6 % | 9 % | 20 % | 81 % | 97 % | 98 % |
| 1/125 s, 4 levels | 6 % | 8 % | 20 % | 74 % | 97 % | 98 % |
| 1/30 s, 2 levels | 6 % | 6 % | 8 % | 14 % | 24 % | 56 % |

- **The hand is the limit, not noise and not 320 pixels.** At 1/125 s the 640 wide picture is no better (76 % at 5 depths); it is at 1/500 s for 2 depths (69 % against 14 %).
- Measure: mean of |second difference| over mean of |difference from the mean|, the sharpest of 8 frames. A fit of the blur between two pictures (`fitted()`) is no better and dearer.
- [A]: ISO 200 to 6400 is taken as 1 to 4 levels at 640. Sharpening multiplies fine detail before and after alike and should cancel; noise reduction that smears it is not in it and would hurt. How the camera
  reduces its picture is not known. A sudden change of light alone: 1 to 4 % of the backgrounds slip through instead of 1 %.

## 2. The judge after a search, on photographs [M, with the scan of `wrong_ask.py`]
Sharpest of 8 frames before against 8 after it, 24 x 24 samples at 320 (fewer for a small subject), 3.5 % sharper at the least; else back to the held distance.
Limits chosen on seeds 0-599; here 1000-1599. "Background": the scan ended more than 5 depths from the subject.

| one way farther | background left | 3 to 5 depths off, left | right ones kept |
|---|---|---|---|
| 1/500 s | 2 % | 15 % | 90 % |
| 1/125 s | 2 % | 14 % | 90 % |
| 1/60 s | 4 % | 21 % | 84 % |

While something else happens (seeds 1000-1299, 1/125 s, only calm frames, at most 4 pixels in 33 ms):

| | background left | 3 to 5 off | right ones kept |
|---|---|---|---|
| still | 1 % | 18 % | 81 % |
| light by 0.6 to 1.6 | 1 % | 11 % | 85 % |
| **turns round** | **15 %** | 28 % | 64 % |
| walks sideways | 1 % | 5 % | 33 % |
| all three | 6 % | 15 % | 23 % |

- Turning is the weak point: another surface can be finer than the one before. The question must keep it out (section 4).
- Without the rule of calm frames someone who walks and then stops looks "sharper". In the rendered scenes with everything at once ("busy") 17 of 17 backgrounds were taken that way; in those with
  turns, arms and cover 4 of 53. With the rule: section 2b. Right ones there: 16 of 36 kept, as the drawn clothes have no fine detail near the camera.
- No answer means back, so the price of the judge is a move away that is not followed, as today.

## 2b. The judge frozen, then fresh scenes [M]: it fails
Frozen before anything was drawn: 8 frames before and 8 after, of these the calm ones (the square moved by at most 4 pixels of 640 in 33 ms), noise taken off, patch for a subject 32 cm wide at the lens's
distance, 3.5 % sharper; no calm frame: back. The patch comes from the distance, as the camera doesn't know the subject's size; the photographs above used the true one.

**The old scenes again** (5000-5005): background kept in "busy" 13 of 17 (17 before), turns 2 of 18, arms 4 of 17, cover 3 of 18; together 22 of 70. Right ones kept 20 of 36.

**60 new scenes**, seeds 7000-7059, 1/125 s, UltraTrack following: a person or thing walks to and fro, or walks, stands and walks on; turns, moves the arms, the light changes. 20 of them come nearer or go away as well. Two questions in each at a time
that has nothing to do with the scene, up to three answers of the scan. Background 5.5 to 10 depths behind.

| | new distance kept | scenes with one kept at least (95 %) | no calm frame, so back |
|---|---|---|---|
| **background, off by over 5 depths** | **127 of 240 (53 %)** | **32 of 42 (61 to 88 %)** | 3 of 240 |
| walks to and fro | 73 of 127 | 19 of 23 | 3 of 127 |
| walks and stops | 54 of 113 | 13 of 19 | 0 of 113 |
| first answer to each question only | 41 of 79 | 28 of 40 (53 to 83 %) | 1 of 79 |
| tracker sure, square on the subject | 9 of 36 (25 %) | 3 of 10 (7 to 65 %) | 3 of 36 |
| tracker not sure, or the square beside it | 118 of 204 | | 9 of 315, all answers |
| off by 3 to 5 | 15 of 16 | 8 of 9 | 1 of 16 |
| **found, within 3** | **51 of 101 (50 %)** | 16 of 20 | 8 of 101 |
| without the rule of calm frames: background / found | 130 of 240 / 53 of 101 | | |

- The rule of calm frames changes nothing (130 to 127), and too few calm frames are rare. Movement blur was not the main reason.
- The follower was sure at only 51 of the 357 answers. The real search takes a result only when it is sure, which helps, but a quarter of the backgrounds (3 of 10 scenes) still pass.
- Likely reasons, not taken apart: another surface, an arm or an edge comes into the patch, and that changes its fine detail by more than 5 depths of blur do; the square moves on the subject or off it. The photographs in section 2 had none of
  that but the turn, which was already the worst line there.
- **The rule was not adjusted afterwards.** A new one would need new scenes again.

## 3. A look to both sides first [M]
Places -2.5, 0, +2.5 depths in one sweep. If one side is better than the middle and clearly better than the other, on that way in steps of 2.5 until it falls. Subject not moved (background 3 to 10 depths behind, 30 to 90 % of
the window) or moved by 3 to 8. 300 cases each, seeds 1000-1299, limits chosen on 0-299. Still subject, 1/125 s:

| range nearer / farther | who decides | not moved: taken over 3 depths away | nearer found | away found |
|---|---|---|---|---|
| 10 / 10 | (i) window | **100** | 194 | 252 |
| | (ii) own patch, a frame a place | 11 | 134 | 127 |
| | (iii) both agree on the way | 13 | 128 | 143 |
| | **(iv) window, then own patch for 8 frames after it** | **1** | **157** | **197** |
| 10 / 7.5 | (i) | 61 | 194 | 157 |
| | (iv) | 1 | 157 | 105 |
| 10 / 5 | (i) | 17 | 194 | 35 |
| | (iv) | 1 | 157 | 14 |
| 10 / 3, steps of 1 | (i) | 0 | 177 | 4 |
| one way farther, 10 | (i) | 168 | - | 254 |
| | (iv) | 0 | - | 197 |
| one way farther, 5 | (i) | 46 | - | 90 |

The subject turns meanwhile: 10 / 10 with (i) 94, (iii) 8, (iv) 19 taken away; found 219 + 240, 123 + 142, 146 + 154. One way farther with (iv): 35.

- **Looking both ways alone** cuts the wrong ones from 168 to 100 of 300, no more: with much background the window's contrast really rises that way.
- **A shorter range farther is no way out.** 5 depths still give 17 wrong ones and find 35 of 300; 3 give none and find 4. A peak needs a lower place behind it, so 5 depths reach a change of about 3.
- (iii) is the best against turning, and finds fewer. (iv) finds most. Both sides against one way farther, both with (iv): the same moves away found, half of the wrong ones when it turns, and it finds nearer as well.
- **Time** [C, A]: 4 places when nothing has changed, 5 when found: 160 to 200 ms at 40 ms each, and the way back. Today's plan goes one way only and there is a second plan if the sweep must turn round; each new request took about 110 ms of
  preparation in the emulator. So about 0.3 to 0.5 s, and then 8 calm frames for the judge (0.27 s at 30 a second).
- **How visible** [C]: 2.5 depths are a disc of 0.022 mm, 0.6 pixel of 640: at the edge of what the screen shows, less than a tenth of what 10 depths look like in area. A subject that has not moved is left within 3 depths in 200 of 300 cases (window). In the
  rest the lens goes on to the background, up to 10 depths (2.3 pixels, plainly visible), and is back after the judge's 0.3 s. In a photograph taken in that moment 2.5 depths are 5 pixels of the sensor.
- **(iv) rests on the judge of section 2, for a still or slowly turning subject on photographs. After section 2b its numbers are not to be expected of people who move.**
- [A]: that Fuji's samples can be had at the start and on both sides, backlash, 2 % noise, and the shape of the peaks. The search's steps were not run in the emulator.

## 4. When to ask [M]
**Taller too.** Who turns round becomes wider or narrower, not taller. One more reading per measurement, only as high as last measured but as wide as at first, has to fit better than no change by 8 of 240.
Of the 10 needless questions (both ways) on seeds 3000-3039 nine gained 5 or less that way; of the true ones 95 % gained 6 or more.
**The limit in depths:** 4 depths instead of 10 % (6 % at 1 m, 11 % at 2 m, 23 % at 4 m at f/2), and "clearly better" 12 instead of 22.

| | today's rule, both ways | the new one |
|---|---|---|
| needless nearer + away, seeds 3000-3039 (chosen on them) | 4 + 6 in 50 min | 0 + 2 |
| 4000-4019 | 0 + 1 in 15 min | 0 + 0 |
| 24 new scenes of people who turn (6000-6045) | 1 + 0 in 3 min | 0 + 0 |
| **together** | **12 in 68 min, 0.18 a minute** | **2, 0.03 a minute** |
| nearer by 3 to 6 / 6 to 12 depths, 4000-4019 | 15 / 15 of 24 | 16 / 14 of 24 |
| away by the same | 13 of 29 / 10 of 19 | 14 of 29 / **5 of 19** |
| nearer by 3 to 6 at 1 m: 3000- / 4000- | 0 of 8 / 0 of 6 | 4 of 8 / 2 of 6 |
| away by 3 to 6 at 1 m | 0 of 8 / 0 of 6 | 2 of 8 / 3 of 6 |
| asked though under 3 depths, still sharp (3000-) | 21 of 64 | 0 of 64 |

- On the seeds not used for choosing there are only 2 needless questions to lose: that they are gone is likely, not proven. Both halves of the chosen seeds say the same (5 to 1, 5 to 1).
- **Fresh scenes** (7000-7059, 5 minutes without a change of distance, 20 changes): needless 0 + 1 today, 0 + 0 new; noticed 1 of 20 today, 0 of 20 new. In scenes as busy as these the size says almost nothing, so they can't tell the rules apart.
- **Nearer only**, as the camera does it now:

| needless / noticed of the changes nearer | 3000- (chosen on) | 4000- | turns, 6000- | busy, 7000- |
|---|---|---|---|---|
| today | 4 in 50 min / 31 of 64 | 0 in 15 / 30 of 48 | 1 in 3 | 0 in 5 / 0 of 8 |
| taller too, else as today | 1 / 27 | 0 / 28 | 0 | 0 / 0 |
| taller too, and 4 depths with 12 | 0 / 30 | 0 / 30 | 0 | 0 / 0 |

  On seeds that were not used for choosing that is 1 against 0 in 23 minutes: no proof. What speaks for it is the reason behind it and that it costs few of the true ones (27 for 31, 28 for 30).
- Larger moves away are noticed less often on the new seeds (5 instead of 10 of 19). Not solved.
- Under 3 depths nothing is asked: that is in focus by the measure of [focus-jump.md](focus-jump.md).
- **Sharpness as a second witness** of the size: 10 to 5 needless, but 36 instead of 62 true ones left (3000-). Worse than the height.
- **Sharpness alone** as the reason: 27 needless in 50 min, 4 in 15, 3 in 3, for hardly any more changes noticed. No.

## 5. How often the background would be taken, if farther were built on this [C]
Needless questions with the new rule, both ways: 2 in 73 minutes, 0.027 a minute (95 %: 0.003 to 0.10); on seeds not used for choosing 0 in 23 minutes, so up to 0.13. Of these the scan ends on the background in a third (both sides first) to
a half (one way), and the judge lets a quarter (sure and on the subject; 7 to 65 %) to a half (all) of them pass.
- **About once in 2 to 8 busy hours, but anything from half an hour to some days fits the numbers.** 
- It also takes the judge as independent of the question; both go wrong when somebody turns, so it can be worse.
- And without gain: half of the right finds are sent back.

If the judge is taken up again: pictures from the camera first, and the subject's own surface has to be matched before its sharpness is compared.
