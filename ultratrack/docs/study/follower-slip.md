# Does the original follower slip off a plain, dim subject? (X-T2 4.41)

Original code run: follower, frame task and restart (`ultratrack/sim/session.py`). Modelled: the pictures. **[F]** here: measured on a recording of a test camera's screen. Marks: [README.md](README.md).

## Answer
1. **It does not leave the subject as long as the background has another colour (mean Cb + Cr more than 12 apart) or visible detail.** 0 of 1060 runs left it, at any contrast, noise, speed up to 200 deg/s or frame rate tried. [M]
2. **On a subject without any detail it wanders inside the outline**, up to 1.5 focus points from the centre, and reports "found" all the time. [M]
   That needs detail well below the noise. A spread of 3 levels with noise 4 is enough to hold it within 0.1 point.
3. **It leaves a plain subject only for a background that is just as plain and nearly the same colour**: 8 to 13 of 20 runs, up to 10 points away, again reporting "found". [M]
4. **The wandering alone can move the drawn boxes 2 points without a gap.** The group is shifted by the follower's change of point since the last measurement (`0x17af570`). [R]
   On a plain subject the group is 2 or 3 points off its place in 11-12 % of the frames with 67 ms between measurements, in 14-16 % with 133 ms; with detail above the noise in 0 %. [M]
5. **Whether that is what the camera shows is open.** Its changes of shape cannot come from the follower (below), its single box that jumps 2 points could.

Confidence: points 1-3 high for these pictures, medium for the camera, because the noise and detail of its reduced live image are unknown. Point 4: rule high, share low.

## Measured on the camera's screen [F]
- The picture on the screen was 16:9, and the boxes lie on the 13 x 7 grid. The follower has its own case for that (`0x1893670`: 60 rows above, 360 of picture) [R]; all runs here use it.
- A plain subject of 3.4 x 2.8 points. All boxes on it in 61 % of the frames, none in 24 % (766 live-view frames).
- A set of boxes lasts 5 live-view frames (median; 10-90 %: 2-10), so something new is drawn about every 80 ms. While a set stays, it stays put on the screen; the subject moves under it by 0.3 points (median).
- One box: 20 changes of shape, 37 moves as it is. With the subject nearly still, 24 moves: 14 by 1 point, 7 by 2, 3 by 3.
- Two boxes and more: 34 changes of shape, 18 moves as a rigid group. With the subject nearly still, 6 moves, **all by 1 point**.
- A change of shape is a new measurement [R], so the choice itself changes often while the subject is still. A single box cannot tell the two causes apart.
  A shift by a wandering follower would move larger groups by 2 points too; none did, but 6 moves are few.
- Some boxes were hidden by blur of the recording or missed on a bright background.

## Controlled test [M]
Subject 160 x 124 px, one colour, 20 seeds a case, soft background of other colours, 60 frames/s, turning to and fro at 40 deg/s, start at the centre.
"Contrast" = spread of the subject's own detail, "noise" = spread per pixel, both in levels of 255. Distances in focus points. No frame was reported lost in any of these.

| contrast | noise | moved on the subject: median / 90 % / most | frames 1 point or more from the centre | left the subject | group shifted 2 points or more (67 ms) |
|---|---|---|---|---|---|
| 0 | 1 / 4 / 10 | 0.7 / 1.1-1.2 / 1.5 | 15-20 % | 0 of 60 | 11-12 % |
| 3 | 1 | 0.03 / 0.05 / 0.1 | 0 | 0 | 0 |
| 3 | 4 | 0.04 / 0.09 / 1.1 | 0 | 0 | 0.1 % |
| **3** | **10** | **0.4 / 1.1 / 1.5** | 12 % | 0 | 5 % |
| 8 | 1 / 4 / 10 | 0.03 / 0.05-0.07 / 0.1-1.1 | 0 | 0 | 0 |
| 25 | 1 / 4 / 10 | 0.02 / 0.05 / 0.1 | 0 | 0 | 0 |

- Nearly still or 70 deg/s: the same. 30 and 20 frames/s: the same, except single jumps inside the subject of 1.1-1.4 points at 40-70 deg/s (contrast 3 and 8).
- One turn of 95 or 180 px at 70, 125 or 200 deg/s: 0 of 240 left it, none lost.
- Movements as measured on the camera (11 pieces, up to 110 deg/s, 30 frames/s): contrast 0 / 3 / 8 as above, 0 of 60 left it.
- Lens focused on the background for 0.4 s: 0 of 80 left it; most 1.4 points at contrast 0 and 3.
- Start 1 point beside the centre: stays there. Start just outside the subject (2 points): stays on the background, 60 of 60, as it should.
- **Plain background (contrast 3) of the subject's colour**, 0-25 levels brighter: contrast 0 left it in 9-13 of 20 runs (12-21 % of the frames), contrast 3 in 1 of 20.

## Why [R, confirmed by changing one thing at a time, M]
- **Two templates, not one.** The search adds the difference from the last match and the difference from the *first look* (work buffer +0x17c804 and +0x16c804); the first look is never renewed, because the limit
  for that (params+0x8c, id 0x165b1) is 0. This is why a subject with a little detail is held so well.
  Without the first look: contrast 3, noise 10 moves 0.7 instead of 0.3 (median). Without the update after each match: 0.25, no real change; on the background of its colour 9 of 20 left instead of 8. So **the update is not the cause**.
- **Too small a template.** It covers 32 x 32 px, 0.7 points. On a plain area every place fits equally well, the noise decides, and the whole area within 120 px is searched. No term prefers the nearest place.
- **Stopping the search early** (id 0x165ac 18 -> 2) does not cure the wandering (0.9 instead of 0.3 at contrast 3, noise 10) but makes the steps shorter: on the background of the same colour 1 of 20 instead of 8 left.
- **Colour is a gate, not part of the score.** A place is refused if its mean colour differs by more than 12 (Cb + Cr, id 0x165fb) or its mean brightness by more than 60 (id 0x5322).
  Cr 6 and 11 lower: exactly the same paths as with the same colour (8 of 20 left). Cr 14 lower: 0 of 20. With 14 and the colour test off (0x16604 = 255): 8 of 20 again, the same paths.
  So against a plain background this gate alone holds a plain subject. A background with detail holds it too: with the test off, 0 of 20 left in the usual scene.

## Restart [M]
- A loss needs the subject to be gone from view; no turn, blur or defocus above caused one. The restart comes after 30 frames, at the last found point **on the screen**, whatever is there by then.
- Something covers the picture and the subject moves meanwhile (contrast 8, 20 seeds a case):

| moved by | covered 0.25 s | covered 0.85 s |
|---|---|---|
| 1 point | back on it, 20 of 20 | restarts 1.0 point beside the centre, on the subject, 20 of 20 |
| 2 points | back on it, 20 of 20 | **restarts 2.1 points off, on the background, stays: 20 of 20** |
| 3 points | back on it, 20 of 20 | restarts 3.1 points off, stays: 20 of 20 |

- So a restart alone can put it 2 points off, but only after half a second without the subject. Nothing covered the subject in the recorded jumps.

## What prevents it (30 frames/s, contrast 0, plain background of the same colour; stock 8 of 20 left)
| | left | frames off the subject | moved, median |
|---|---|---|---|
| first-look check (`variants.TemplateCheck`) | 8 of 20, the same paths: it never rejects a plain match | 21 % | 0.9 |
| whole-picture movement (`variants.Movement`) | 3 of 20 | 5 % | 0.7 |
| **template 64 x 64 px** (ids 0x165a5, 0x165a7: 32 -> 64) | 0 of 20 | 0 | 0.5 |
| **template 96 x 96 px** | 0 of 20 | 0 | 0.3 |

Two tuning bytes are enough for the larger template. Not measured: its cost in time, small subjects (it would take in background), and fast turns.

## If not the follower: what else moves boxes 2 points without a gap
- The choice of the point itself: the many changes of shape on a still subject show that it changes ([point-choice.md](point-choice.md)).
- The group shift, if the camera's live image of a plain subject has less detail than noise. `ultratrack/sim/clip.py` runs the follower on a clip.

## Limits
Flat world, no parallax, no change of size or light; white noise; black bands; box-filtered reduced images. The subject's detail is random texture; real things have shading and edges.
Runs last 0.7-2 s. Prototypes were not tuned.

Run: `ultratrack/sim/slip.py main speed rate once edge rack similar tint 'similar causes' 'plain causes' hidden`, `ultratrack/sim/slip.py shifts main`. Tests: `ultratrack/tests/test_slip.py`, `ultratrack/tests/test_clip.py`.
