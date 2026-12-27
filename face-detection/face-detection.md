# Face detection: where false faces come from, and what could be done (X-T2 4.41)

First evaluation, nothing changed. Marks: **[R]** read in the code, **[E]** seen in the emulator (whole firmware, faces put in by hand), **[A]** assumed, **[S]** suspected. Nothing was run in Unicorn.
**No score of a real picture was measured**, neither of a right nor of a false face: the emulator has no detector.

## Answer
- A circuit in the image processor finds the faces. It gives place, size, angle, direction and a **score** for each, at most 10 per picture. Software only sets its limit and sorts the results. [R]
- Fuji lets faces through easily: the limit is 9 on a scale that allows 0-31, **8 and 7 in dimmer light**, and **4 pictures** are enough. A false face then takes the focus in every AF mode, wherever the focus point is. [R, E]
- The limit and the number of pictures are plain bytes, and a filter of our own fits at one place. **What is missing is the scores of false and real faces on the camera.** Fuji itself doesn't trust all it lets through: its follower demands more (below).

## 1. Where it runs
| part | where | |
|---|---|---|
| detector | registers `0xfff71000`, interrupt 124. Picture 640x480 from the live view (`0x187ce90` -> `0x1721af8` -> `0x18da348` -> `0x18d9c74`) | R, E |
| results: number `0xfff71600`, then three words each | read by `0x18d2ca0`, called at `0x18db384` | R |
| linking from picture to picture, 10 pictures back | task `face` (0x46, core 0, priority 7), `0x18db36c`; ring at `0x22e809c`, 0x42c bytes each | R |
| which faces count, holding | `0x18da600`; smoothing of place and size `0x18dbfe4`; order `0x18d65e8` | R |
| what to look for next: angles, sizes, part of the picture | `0x18d8810` | R |
| eyes | software, task `eye` (0x7d, core 1, priority 9, behind our follower), `0x18d1ac0`; not looked into | R |

- How often: every live-view picture, one per 18 ms in the emulator [E]. The rate on the camera is not known [A: the same].
- The detector is the same block in the X-T20, from the notes of [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools). How it works inside is not known; it learnt its faces at Fuji [S].

## 2. What comes out per face
Result words [R]: 1 = size step (bits 0-3), angle in 30 degrees (8-11), direction front/right/left (12-13), **score (16-31)**; 2 and 3 = x and y of the corner, in 1/128 of a 408 x 306 grid.
Size steps 0-9: 32, 42, 52, 65, 83, 104, 131, 166, 208, 263 of the 408 (`0x1a0c928`), so the smallest is 8 % of the picture's width.
List for everybody else: `0x1c28410`, number first, then 0x58 bytes each; **score at +0x1e**, angle +0x1d, size step +0x23 (counted from the start of the list for the first face) [R, E].

| rule | value | byte | marks |
|---|---|---|---|
| lowest score, to registers `0xfff71570` (every picture) and `0xfff71578` (at a start) | 9 | 0x84d0 | R; the byte reaches the variable `0x1aa90bc` at the next picture [E]. That the circuit drops everything below it is [S] |
| the same, contrasty light [S] | 8 | 0x84d1 | R |
| the same, brightness below 3.0 / 1.5 [unit A: EV] | 8 / 7 (contrasty 7 / 6) | 0x8586, 0x858a (0x8587, 0x858b); steps 0x8580, 0x8581 | R |
| the same for two special modes (0x33, 0x34) | 10, 9 | 0x8894.., 0x88a5.. | R |
| a face counts when seen in this share of the last 10 pictures or fewer | 50 % or 40 % | 0x53e5, 0x53e6, copied to `0x22ec9de`, `0x22ec9df` when the task starts | R, E |
| time looked back | 0.32 / 0.48 s, at half press 0.2 / 0.32 s | 0x53e1-0x53e4, x 10 ms | R; which pair is half press [A] |
| after it is gone it is held | 3 pictures; at once at the edge (10 %) | same share; 0x84e0-0x84e2 | R, E |
| linking: largest difference of direction, angle and size step, else it is a new face | 1, 3, 3 | 0x84d8-0x84da | R |
| Fuji's follower starts on a face only if **6 x score + 15 x size step >= 90** | | 0x51e6-0x51ee (`0x1884354`) | R, E |

- Measured with faces put in at `0x18db388`, into the copy of the result words at `0x22ec260` [E]: always there -> counts at the 4th picture (55 ms after the first); 1 picture in 2 -> counts and stays; 1 in 4 -> never. Share 60, 70, 80, 100 % -> 6th, 7th, 8th, 10th picture.
- After the circuit **nothing in the AF path looks at the score**: a face with score 1 counted and was handed to the AF [E]. Only the follower's rule did: smallest size, score 14 no start, 15 start [E].
- So for a small face Fuji's follower wants 15, for size step 2 10. That is Fuji's own hint that small faces with low scores are doubtful.
- **A held false face can't be told by time.** Persistence helps against flicker; a pattern that looks like a face stays one.

## 3. What a false face does
Tried in AF-S single point, AF-C single point, AF-C Wide/Tracking, set in the camera's menu: FACE ON/EYE OFF in AF-C, FACE ON/LEFT EYE in AF-S [E]. Wide/Tracking was written into memory (`area_mode`):

| | AF-S | AF-C, single and Wide/Tracking |
|---|---|---|
| AF asks for faces | once, at half press | at **every** measurement (41 in 3 s) |
| face appears during the press | ignored | taken at the next measurement |
| face away from the focus point | taken | taken |
| the point's own square | gone while a face counts | the same |

- The code that decides (`0x1766d88` -> `0x1812f40`) asks: detection on, at least one face, mode. **Not where the focus point is, not the score, not the distance** [R]. The table `0x19bfcb0` gives the same for AF-S and AF-C [R]. Zone was not tried.
- It uses phase detection on the face when the light and the face's size allow (`0x176874c`), else contrast [R].
- Several faces: ordered by size and distance from the centre (`0x18d65e8`) [R]; the manual says nearest to the centre. More than one was not tried.
- **Exposure** follows the face too (Fuji's manual; the AE code reads the list, `0x1843314`, `0x18508ac` [S: that these are the AE]).
- **Trackings:** Fuji's follower is started again on the face at every picture; ours and UltraTrack step aside (`m->face`) [R, E]. A face too weak for the follower's rule still takes the AF [R, E in AF-S].
- Not shown: a lens moving to the face, and the face's box on the screen (the emulator's pictures don't show one).

## 4. Can it be run here?
The rules: yes, whole and with invented faces. The detector: no, so no measurement with pictures was possible and none was downloaded.
Needed: **a measuring build** that notes score, size step, angle, number of pictures and brightness of each face, and shows them as digits next to it. Hook at `0x18db384`, reading only.
The invented faces: `emulator/python.sh face-detection/faces.py S 0 up`.

## 5. What others say
- False faces: no report found for this generation. Found: "very erratic" on the X-T2 ([talkphotography](https://www.talkphotography.co.uk/threads/how-does-face-detection-work.675088/)), mostly faces *missed*. DPReview could not be read. This was a short search.
- The [manual](https://www.manualsdir.com/manuals/849442/fujifilm-x-t2.html?page=165): if it takes the wrong subject, recompose or turn it off.
- [Fuji's X-T2 notes](https://www.fujifilm-x.com/global/support/download/firmware/cameras/x-t2/): 2.00 phase detection for faces, 1.10 overexposure in AF-C with faces fixed. Nothing on false faces in any version. X-T3/X-T30 3.00: "about 30 %" better ([Videomaker](https://www.videomaker.com/news/fujifilm-x-t3-firmware-update-significantly-improves-autofocus-function/)); no word on false ones.

## 6. Options
| | gain | cost in real faces | effort | risk | to know first |
|---|---|---|---|---|---|
| **0. Measuring build** | tells which of the others work | none | small to medium (digits on the screen) | low, reads only | - |
| **1. Limit by size** at `0x18db384`: drop a face before anyone sees it, e.g. Fuji's own rule 6 x score + 15 x size >= 90 | large if scores differ [S] | small, distant, dim or turned faces | small | low; one place for AF, exposure, box and trackings | scores of both kinds |
| 1b. Only the bytes 0x84d0.. (9 -> 11-12), dim ones no lower than 9 | the same, blunter | same, all sizes alike | very small | low; meaning of the register is [S] | same |
| **2. More pictures:** share 40/50 -> 70 % | flicker only | counts 55 ms later; blinking faces drop out | very small (two bytes) | low, tried [E] | how long false faces last |
| 3. Face moves the focus only if the focus point is on or near it | large for the focus, certain; box and exposure stay | none lost, but the point must be put on them; changes what the feature is for | small to medium | medium: several users of the list | whether one wants that |
| 4. Size against distance: real face about 15 cm wide | good for patterns much too large or small [S] | children, zoom lenses with rough distance | medium | medium: a face not yet measured has no distance | focal length and distance per area |
| 5. Our own check of the picture (skin colour, eyes, edges) | unknown | skin tones, black and white, coloured light: unfair and unreliable | large | high, time on the cores | - |

**Recommendation:** 0, then 1 with limits from the measurement, together with 2. Option 3 as a menu choice if scores overlap. Not 5.
If false and real faces have the same scores, 1 can't work and only 2-4 are left.

**The test for 0:** detection on, about 20 things that gave false faces and about 20 real faces (near, far, side, glasses, dim), note or film the digits. Half an hour.

## Unknown
- Scores and their real range, and whether they separate the two kinds. Rate on the camera. Meaning of the "contrasty" case and of the brightness unit.
- Eyes, zone, movie, 1:1 and burst were not looked into.
- The filter itself (option 1) was neither written nor run.
