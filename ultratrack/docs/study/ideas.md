# Ideas for better autofocus on the X-T2 (4.41)

Written early, before most of the other studies. [ideas-evaluation.md](ideas-evaluation.md) tested the main ideas and **overturned parts of the ranking**; notes marked **Later:** say where. UltraTrack ([ultratrack.md](../ultratrack.md)) is what came of it in the end.

Problems: **A** = green box but unsharp photo (also AF-S), **B** = AF speed, **C** = Wide/Tracking in AF-C loses the subject on a fast recompose, and the box jumps.
Labels: *sim* = seen in the local simulator with synthetic scenes, *inferred* = read from code, *source* = from a page opened for this document, *estimate* = arithmetic.
Nothing here was tried on a camera. "Expected gain" is a judgement, not a measurement. Firmware facts come from [findings.md](findings.md).

## Ranking (gain against effort)

| # | Idea | For | Expected gain | Effort | Confidence | Verdict |
|---|---|---|---|---|---|---|
| 1 | Stronger motion prediction in the follower (one byte, 40 -> about 90 %) | C | clear in sim | very low | medium-high in sim, medium for the camera | **Later: 90 is the wrong value**, it loses sudden reversals |
| 2 | Keep the first template as a check against drift | C | clear on busy backgrounds | medium | medium | **Later: good as a check;** the search has a first look already |
| 3 | After a miss: keep moving for a few frames, then search wider | C | moderate | medium | medium | **Later: keeping on moving gained nothing** |
| 4 | Hold focus while the subject is lost or the camera swings | C | moderate; protects the photo even if the box fails | medium | medium | try now (decision logic) |
| 5 | Check focus again after the lens stops, before showing green | A | possibly large, cause not known yet | high: AF-S path not found | medium-low | find the path now, build later |
| 6 | Estimate the camera's own movement from the whole image | C | large only if frames are far apart | medium-high | medium | **Later: the best of all,** also with frames close together |
| 7 | Blur-aware matching limit | C | small if live view uses the short shutter time | low-medium | low-medium | later |
| 8 | Smooth the drawn box, not the measurement | C (look) | visible, does not improve focus | medium: drawing code not found | high on the method | later |
| 9 | Smaller AF window around the follower (5x5 -> 3x3) | A, C | unknown | low, but read in 10 functions | low | later, test in sim |
| 10 | Better trust rules for phase detection; careful steps when unsure | A, B | unknown | high | low-medium | later |
| 11 | Skip or shorten the contrast scan when phase detection is trustworthy | B | unknown, risks making A worse | high | low | later |

The order that held after testing: 6, then 2 with 4 ([ideas-evaluation.md](ideas-evaluation.md)).

## First: which limit is hit?
An *estimate* that decides how much each C idea is worth. A recompose that shifts the image by a third of its width (213 of 640 px), starting and ending smoothly, peaks at:

| duration | peak speed | per frame at 60 / 30 / 15 / 10 frames/s | smear at 1/150 s | at 1/500 s |
|---|---|---|---|---|
| 0.5 s | 669 px/s | 11 / 22 / 45 / 67 px | 4.5 px | 1.3 px |
| 0.3 s | 1115 px/s | 19 / 37 / 74 / 112 px | 7.4 px | 2.2 px |
| 0.2 s | 1673 px/s | 28 / 56 / 112 / 167 px | 11 px | 3.3 px |

(movement/time x pi/2.) The follower takes 120 px in one jump and, in [findings.md](findings.md), rejects frames at about 16 px smear. So:
- **At 30 frames/s or more, stock should not run out of range in this case.** At about 10-15 it can, mainly with a fast swing. The follower's real frame rate is the most important unknown.
  Gaps between burst shots may matter too: at 8 shots/s, 125 ms x 1115 px/s = 139 px, just over the radius (whether live-view frames stop that long is unknown).
- **Blur is probably not the main cause if live view is exposed as short as the photo** (faster than 1/150 s). It is if live view uses a longer exposure: 1115 px/s at 1/60 s is 19 px. Not known.
- **Drift onto the background needs neither**, and it happens silently. A 32x32 px template can also include background from the first frame.
- Per degree of rotation the image moves about 17 px with 35 mm, 8.5 with 18 mm and 95 with 200 mm. The table is in frame widths, so it holds for every lens, but at 200 mm a small twitch is a big jump.

## Ideas

### 1. Stronger motion prediction
- **What:** the next search starts at the last position plus 40 % of the last movement (id 0x5310). Raise that to about 90 %. During a smooth swing the next movement is close to the last one.
- **Evidence, sim** (kind 2, step 3, 5 seeds, "ease" pan over 12 or fewer frames; sequences still on the subject at the end; run for this document with `ultratrack/sim/pan.py --set 0x5310=N`):

| scene, blur (share of movement) | peak px/frame | 40 % (stock) | 90 % |
|---|---|---|---|
| plain, 0.07 | 144 / 176 / 208 | 5/5, 0/5, 0/5 | 5/5, 5/5, 5/5 |
| hard, 0.07 | 144 / 176 / 208 | 5/5, 0/5, 0/5 | 5/5, 5/5, 3/5 |
| plain, 0.2 | 112 / 144 / 176 | 5/5, 5/5, 4/5 | 5/5, 5/5, 5/5 |
| hard, 0.2 | 112 / 144 / 176 | 1/5, 0/5, 0/5 | 5/5, 3/5, 2/5 |
| hard, out and back, 0.2 | 112 / 144 / 176 | 1/5, 0/5, 0/5 | 5/5, 1/5, 0/5 |

  Start kind 3 (smaller radius), blur 0.07, both scenes, 4 seeds: peak 144 goes from 0/4 to 4/4, 176 stays 0/4. 100 % was no better than 90 % (hard, 208: 2/5).
  Not helped: a first jump beyond the radius. The "constant" profile starts at full speed, so it hardly changes (hard, 112, blur 0.2: 1/5 -> 3/5).
- **Why it helps on busy backgrounds too:** a well-placed start finds the subject before a lookalike (an explanation, not traced).
- **Literature:** a camera-motion paper gives the same reason for failures, a fixed-size search region that the target leaves (https://www.mdpi.com/1424-8220/20/2/566/html).
- **Cost:** none; a better start usually means fewer search rings.
- **Risks:** overshoot when the swing stops dead or the subject reverses; one wrong match pushes the next search the wrong way. The byte is read once in the parameter load (`0x189b728`); start kind 1 uses another set. A body may use its own stored tuning copy.
- **Test:** the runs above, plus a dead stop, jitter, handheld shake at 200 mm, and Blender frames. Compare 70, 80, 90.
- **Later:** the table has no sudden reversal. In one at 80 px per frame 90 % kept 0 of 12 (stock 12 of 12), and in rendered turns of 240 deg/s and more only 2 of 21 (whole-image movement 21 of 21).

### 2. Keep the first template (drift control)
- **What:** every accepted match becomes the new template. (**Later:** the first look is kept as a second reference in the score, [follower-slip.md](follower-slip.md), but no match is refused for being unlike it alone.) Keep a copy of the first one, compare each match with both, and refuse to update (or call it lost) when the match no longer resembles the first.
- **Evidence, source:** "The Template Update Problem" compares never updating, always updating, and updating with a correction towards the first template. Never updating lost a car after frame 312, always updating had drifted off by about frame 200, the third tracked all 972 frames (https://bmva-archive.org.uk/bmvc/2003/papers/143/paper143.pdf). One example sequence, with a finer alignment method than this follower's.
- **Against it:** a turning face, a new size or changed focus makes the first template wrong. So use it as a loose veto, and refresh it slowly while the match is very good and the camera is still.
- **Where:** after the search `0x189d77c`, before the template rebuild `0x18968b4`; needs a small extra buffer. The "previous template" restore already exists.
- **Cost, estimate:** one more 16x16 comparison = 256 pixels x about 10-20 instructions = under 6 thousand, or 0.2 % of a 3.0 million instruction pan step. Checking a few positions around the match is still small.
- **Risks:** more honest "lost" reports, so it needs idea 3. The veto limit must be set on realistic images.
- **Test:** hard scene, subject turning and changing size, focus blur. Count silent drift separately from reported loss.
- **Later:** the check separated right from wrong matches well ([ideas-evaluation.md](ideas-evaluation.md)).

### 3. After a miss: coast, then widen
- **What:** stock sets the movement to 0 after a miss and repeats the same search at the old place. Instead keep the last speed for 2-4 frames (fading out), then search a larger area on a coarser image, and confirm with the first template (idea 2) before accepting.
- **Evidence:** *sim*: after a loss during a pan the subject was not found again in the "constant" and "ease" runs above. *Source:* MOSSE pauses when its match quality drops (peak-to-sidelobe ratio around 7) and resumes when the object reappears (https://gsy00517.github.io/computer-vision20200120120823/MOSSE.pdf).
- **Where:** miss branch around `0x18945b0`; the 160x120 image is already in the message's pyramid.
- **Cost:** *sim*: radius 120 at step 3 takes 18.8 million instructions against 6.9 for the stock full search. *Estimate* for the whole 160x120 image at step 2: 2.0 million / 61x61 positions = about 540 each, x 19,200 = about 10 million. Only on lost frames, but the time available per frame is not known.
- **Risks:** a wider search finds more lookalikes. Do not ship it without idea 2.
- **Test:** pans past the limit, dropped frames (simulated burst gaps), subject leaving and returning.
- **Later:** coasting gained nothing in turns and hurt with hand shake.

### 4. Hold focus while lost or swinging
- **What:** when the camera only turns, the distance to the subject barely changes. If the follower is lost or the image moves fast, keep the lens where it is instead of focusing on whatever is under the old point.
- **Why:** on a miss the AF point is not updated (`0x17af400` stores it only for status 0), so the window stays at the old place in the frame, which after a swing is background (inferred).
- **Evidence, source:** a Fujifilm patent chooses between focus results depending on whether the detected subject moved much ([US 12,464,236](https://patents.google.com/patent/US12464236B2/en); weak support, it does not describe holding the lens). DPReview saw the X-T2 refocus on the background too readily at the lowest tracking sensitivity (https://www.dpreview.com/reviews/fujifilm-x-t2).
- **Where:** follower status at +0xb0 of the AF record (`0x17b0828`), tracker entry `0x18b8918`. The tracker already has an outlier hold (up to 1.5 s at sensitivity 4), so "follower lost" could trigger it.
- **Cost:** a few comparisons.
- **Risks:** a subject that really moves in depth goes soft during the hold, so limit it (about 0.3-0.5 s, a guess). If the follower drifts without reporting it, this does not trigger: again idea 2.
- **Test:** in `ultratrack/sim/tracker.py`, feed background distances while status is "lost" and check that the output holds. Joining both simulators is new work.
- **Verdict:** try now as logic in the simulator.

### 5. Check focus again before green
- **What:** after the lens stops, take one more phase measurement at the final position. Green only if the remaining error is small *and* the measurement is trustworthy; otherwise correct once more or fall back to contrast AF.
- **Why:** the manual says that green means in focus (https://fujifilm-dsc.com/en/manual/x-t2/taking_photo/autofocus/index.html). Whether 4.41 checks at the end or trusts the planned lens move is **not known**. If it already checks, this idea shrinks to idea 10.
- **Evidence, source:** an Intel patent describes taking a smaller lens step and measuring again when trust is low (https://patents.google.com/patent/US9338345). A Sony patent describes the phase error becoming large and the lens hunting on low-contrast subjects (https://patents.google.com/patent/US10917555B2/en). Patents describe methods; they do not prove hit rates.
- **Cost:** at least one more AF cycle. Fujifilm mentions an AF search every 0.01 s (https://www.fujifilm-x.com/global/stories/x-t2-af-c-custom-setting/); lens settling comes on top. Expect AF-S to get slightly slower.
- **Will not fix:** movement after lock, background inside the AF frame, or focus shift between the AF and the photo aperture.
- **Risks:** more white "failed" boxes and more hunting in poor light.
- **Test:** first trace from the result strings (`MODE_AF_RESULT_OK`, function `0xb608f0`) back to the decision. No local simulation is possible before that.
- **Verdict:** tracing now, building later.

### 6. Whole-image camera movement
- **What:** add up rows and columns of the small image, find the shift against the previous frame, and move the search centre by it. Unlike prediction it also handles the first jump, reversals and dropped frames.
- **Evidence, source:** in a thermal/colour tracking test, four trackers failed about 5-9 % less often with such a step, with no gain in the overall score (https://www.mdpi.com/1424-8220/20/2/566/html; it uses corner points, not sums). In pedestrian tracking, camera compensation raised HOTA from 68.12 to 69.06 and IDF1 from 79.89 to 81.51 (table 1, https://arxiv.org/pdf/2206.14651). Real but modest gains; those scenes are not fast recomposes.
- **Against it, source:** a patent on row/column sums lists trouble with changing light, blur, new content and regular patterns (https://patents.google.com/patent/US9100573B2/en). A subject that fills the frame, or a near subject in front of a far background, also misleads it.
- **Where:** before the search in `0x18945b0`, on the 160x120 image.
- **Cost, estimate:** sums 2 x 19,200 = 38k additions; matching +-60 columns = 121 x about 130 = 16k and +-30 rows = 61 x about 105 = 6k. About 60k steps, at 3-5 instructions each 0.2-0.3 million: roughly 10 % of a pan step.
- **Test:** existing pans with frames removed; parallax only shows in Blender scenes.
- **Later:** built and best in every fast turn; see [ideas-evaluation.md](ideas-evaluation.md), [arm-movement.md](arm-movement.md).

### 7. Blur-aware matching limit
- **What:** raise the limit that rejects smeared frames (0x53b9/0x53ba, 900) only when the predicted movement is large, or smear the template the same way before comparing.
- **Evidence:** *sim*: removing the limit helps in the plain scene and causes silent drift in the hard one ([findings.md](findings.md)). With prediction at 90 % and blur 0.2, a fixed 1400 instead of 900 gave **no gain** (ease, both scenes). *Source:* light blur does not hurt most trackers, heavy blur hurts almost all, and intensity-based trackers cope better (https://ar5iv.labs.arxiv.org/html/1908.07904).
- **Cost, estimate:** smearing a 16x16 template over 8 px = about 2,000 additions, negligible.
- **Verdict:** later, and only if live-view exposure turns out to be long. Never as a fixed higher limit on its own.

### 8. Smooth box
- **What:** the box jumps because the result is rounded to 13x7 points, about 45 px of 640 apart (70 x 0.64). Draw it at the follower's unrounded position through a speed-dependent filter: strong smoothing when still, little when moving. Keep the raw position for focusing.
- **Evidence, source:** the "1 euro filter" does this, with two settings for jitter and lag (https://gery.casiez.net/1euro).
- **Cost:** about 20 calculations per frame.
- **Risks:** a smooth box can look right while focus is elsewhere. Show loss clearly (hide or change the box). The drawing may only support fixed points; not checked.
- **Test:** the filter on simulator output now; the drawing in the emulator later.
- **Later:** the drawing path was found: [stay-on-subject.md](stay-on-subject.md), [square.md](square.md).

### 9. Smaller window around the follower
- **What:** 0x5b8d from 5 to 3. Now 5 of 13 columns and 5 of 7 rows are measured, so background is often inside.
- **Evidence:** none direct. The follower's point already has the largest weight (85, inferred), which limits the gain.
- **Risks:** a late follower puts the subject outside. The byte is read in 10 functions (`0x17aed68`, `0x17be840`, `0x176cd24` ...), so side effects are likely.
- **Verdict:** later, after ideas 1-3, with the point scoring `0x18b14d4` in the simulator.

### 10. Trust rules for phase detection
- **What:** judge each measurement by how clear its matching curve is (depth, sharpness, symmetry, one minimum), compare parts of the AF frame, and take smaller steps when unsure.
- **Evidence, source:** the Intel patent above lists these measures. Fujifilm patents describe low trust when there is no minimum or several, comparing two pixel-pair curves, and moving to contrast AF only after N low results (https://patents.google.com/patent/US9678303B2/en, https://patents.google.com/patent/US11372196B2/en).
- **Against it:** much of it is probably there already. Fujifilm describes 5 blocks x 4 lines x 3 comparisons for the X-H1 (https://www.fujifilm-x.com/fi-fi/stories/x-h1-development-story-6/), and X-T2 firmware 4.00 got the same -1 EV and F11 limits (https://www.photoreview.com.au/news/firmware-update-for-fujifilm-x-t2/), so perhaps the same algorithm (inferred). Fujifilm also says the algorithm runs on a rewritable "DSP" circuit (https://www.fujifilm-x.com/sv-se/stories/has-the-af-gotten-faster-further-more/), so the matching may not be in the ARM code we can read.
- **Cost:** unknown. **Test:** needs real phase data; none available locally.
- **Verdict:** later. Changing only the acceptance limits is the realistic part, once idea 5's path is known.

### 11. Shorter contrast scan
- **What:** when phase detection is trustworthy, skip the contrast scan or limit it to a short range around the phase result.
- **Evidence, source:** contrast AF is Fujifilm's slower fallback. An algorithm change took phase detection from about 1/3 to over 2/3 of their tests while the fastest AF stayed 0.06 s (the "has the AF gotten faster" page linked in 10). Fujifilm already overlaps exposure, readout and processing, with up to 10 searches between shots (https://www.fujifilm-x.com/sv-se/stories/evolution-of-autofocus-for-x-t2-and-x-pro2-ver200/), so the easy speed gains are likely taken.
- **Risks:** works directly against A. **Cost:** saves time, amount unknown. **Test:** needs the AF-S path.
- **Verdict:** later, only after 5.

## Camera settings to try
None of these fixes the follower. Try one at a time.
- **AF-C custom set 2 (KEEP TRACKING), or custom with tracking sensitivity 3-4:** waits longer before switching to another subject (https://fujifilm-dsc.com/en/manual/x-t2/menu_shooting/af_mf_setting/index.html); DPReview used 4 to reduce refocusing on the background. It affects the distance decision; no link to the follower was found.
- **Swing more slowly at the start and end.** 0.5 s instead of 0.2 s cuts the movement per frame to 40 % (table above).
- **For still subjects: AF-S single point, moving the point with the focus stick** instead of recomposing. It avoids the follower entirely.
- **AF-S and AF-C priority on FOCUS:** with RELEASE pictures are taken also when not in focus (same manual page). It cannot stop false green boxes.
- **Face/eye detection off when not needed:** DPReview reports it only works with contrast AF, slower and prone to hunting.
- **Keep the subject in the central phase-detection area** in AF-C where possible; DPReview saw good following inside it.
- **AF frame size, for the green-but-soft problem:** compare a small and a middle size. One user guide calls single point the most accurate, but says a very small one works worse (https://www.fujirumors.com/fujifilm-autofocus-the-unwritten-guide/). Personal experience, not a test.

Useful check: when a green shot is soft, note lens, aperture, distance, and whether something in front or behind is sharp. "Background sharp" and "nothing sharp" point to different causes.

## Dropped
- **Replacing the follower with MOSSE/KCF:** a 64x64 window on the 320x240 image reaches only 32 working px = 64 image px each way, about half the present radius. 128x128 needs about 1.1 million operations per transform (5 N log2 N, N = 16,384) and about three per frame, similar to the present cost, for a full rewrite. MOSSE's 669 frames/s was on a 2.4 GHz desktop-class processor. Its match-quality measure is worth borrowing.
- **Neural-network detection or tracking:** no suitable accelerator is known here and no speed figure for these cores was found. Not measured.
- **Gyro-assisted prediction:** no gyro signal found in a string search of the firmware. OIS lenses need one, but whether they send it to the body is unknown.
- **Larger search radius alone (0x165a9):** no gain with blur in [findings.md](findings.md); up to 2.7 times the cost on misses.
- **Removing the blur limit (0x53b9 = 0xffff):** silent drift.
- **Step 4 (640x480):** 29-30 million instructions per moving frame, about ten times stock, for a radius of only 80 px.
- **Smoothing the position used for focusing:** adds delay exactly during the swing.
- **Limiting focus direction after tracking starts** (US 12,470,818, https://patents.google.com/patent/US12470818B2/en): meant for video with a focus ring.
- **Switching prediction model by error size** (US 9,854,151, https://patents.google.com/patent/US9854151): about saving calculations for approaching subjects, not this problem.

## Not verified
- Real follower frame rate, live-view exposure during AF-C, gaps in a burst, time available per frame. (Later: [frame-rate.md](frame-rate.md) has the rates from the code, and that Wide/Tracking uses start kind 2.)
- What makes the box green in AF-S; whether AF-S focuses wide open and AF-C at the working aperture (seen only in a search summary of a forum thread that refused automated access).
- User reports of green-but-soft X-T2 photos: the forum pages also refused access, so they are not used as evidence.
- Whether Boost mode gives the follower more frames. Plausible and easy to try, no source opened.
- No independent test of the X-T2 on fast recomposing was found.
- Several patents and web pages were read through a summarising tool, and the longer patents only in part.
