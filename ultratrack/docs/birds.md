# Birds that turn, and birds in flocks

On the camera, with a 55-200 mm lens, UltraTrack kept a bird that flew one way, but lost those that turned, and was confused by many birds at once. That was made again in the simulator, the causes were measured, and it was cured in the simulator and in the C. **All numbers here are from the simulator, with drawn birds. What the change does for real birds has not been reported from a camera yet.**

**In short** (seeds never looked at before the end; share of the frames on the right bird, the wings included):

| | Fujifilm's | UltraTrack before | now |
|---|---|---|---|
| one gull that turns | 24 % | 69 % | **93 %** |
| in a flock of 5 to 20 | 17 % | 50 % | **73 %** |
| in a swarm of small ones | 6 % | 57 % | **90 %** |

## The scenes
`ultratrack/sim/rebuild/flock.py`; its head says what is known, from memory, or assumed. In short: gulls and small dark birds that fly in space (turn rate from bank and speed), at 156 to 200 mm, followed by hand with a delay, before soft clouds, 5 s at 60 a second.
- `bird:turns:SPAN:SHAKE` spans 13, 25, 45, 105 pixels of 640; `bird:flock:...` 25 and 45, one gull passes about twice as near; `bird:swarm:11:...` 45 to 70 birds. SHAKE .2 and .5: the part of the hand's tremor that the lens's stabiliser and the second hand leave. **Which is right is not known**, nor are the speeds looked up.
- Not in it: leaves, the picture's rotation, gaps while photos are taken, changes of exposure, the autofocus itself. All pictures are sharp to the same degree.
- A bird is not pressed on while it can't be seen (from the edge, thinner than a sample).

`nice work/venv/bin/python -I ultratrack/sim/rebuild/flock_bench.py turns flock swarm turnspress flockpress swarmpress [--who stock]` gives, over all frames in which the bird is in the picture: % on it, on its wing (more than half its size from the body), waiting (says that it isn't seen), on another bird, on the sky.

## Why it was lost
- **One size for ever.** The half size of the box round the spot was chosen at the press and kept. A gull that turns shows its wings from the edge, then their whole area, up to ten times as much. The spot was found, exactly on the bird, and refused: too much of it lay around the box, or too little in it. It was *not* the width of the search and not overshoot at the turn: those were looked at first.
- **One tone for ever**: the dark side and the light one. Smaller, but it is there.
- **One other bird was remembered.** In a flock the subject was seen at its place, and the only known other one, or a new one, still made it jump; a jolt of the hand by as much as from one bird to the next took the nearest. That was the confusion.
- When nothing was seen for a moment, the tones and looks took over: the other gulls have the same.

## What was changed
In `Blob` (`ultratrack/sim/rebuild/blob.py`, `ultratrack/follow/ultra_blob.c`) and a few lines of the tracker:
1. `refit`: every frame the neighbouring sizes are tried; the first that holds nearly all of it counts. Never smaller than at the press, at most two sizes up in a frame, not so far that its box meets another bird's, not beside something that is no bird (a branch). Its weight is learned four times as fast.
2. `relearn`: the tone follows by an eighth a frame, or at once if the bird turns over.
3. `among`: up to six others are remembered by where they are, *seen from the subject*, and how they move against it. So the camera's movement doesn't matter. The place from which the others are where they should be is the subject. For that it looks 24 samples beyond the reach. If it and another one are one spot, the path of both says where it is in it, and after that which is which. If only the others are to be seen, it waits.
4. In a flock its tones and looks are not asked for the first 400 ms: they would take another bird.
5. Nothing at the press and next to nothing in the picture: tried again for a second.

With a scene's detail in the picture (`scene.rich`: leaves, people, most photographs) the old rules count, and beside something that is no bird (`odd`) the size stays: the first version lost birds in front of leaves (60 to 30 %), and took a textured subject that grows for one.

**Only in the long file** (`LONG_FILE=1`, the ordinary build): `FLOCK` in `ultratrack/follow/link.sh`, as with `AFTER_BLUR`. The short file has 120 bytes left; there, and in the test builds `plain` and `neon`, everything is as before (`blob.FLOCK = False`). `near` and `near-plain` are the test builds with it.

## Numbers
Seeds 9100 to 9109 (Fujifilm's: 9100 to 9103), used once, after the last change of a rule. The rules were made on seeds 0 to 13; there they do better (flocks 85, swarms 91 %). Seeds 9000 to 9009, used once before the last change, gave 92, 81 and 79 % (before: 65, 53, 69). on + wing / waiting / another bird / sky, %; whole: runs never lost for more than 200 ms.

| scene, span, shake | Fujifilm's | before | now |
|---|---|---|---|
| turns 13 0.2 | 7+0 / 0 / 0 / 93, 0 of 4 | 77+0 / 19 / 0 / 4, 7 of 10 | 97+0 / 3 / 0 / 0, 10 of 10 |
| turns 13 0.5 | 7+0 / 0 / 0 / 93, 0 of 4 | 70+0 / 26 / 0 / 5, 5 of 10 | 92+0 / 7 / 0 / 1, 6 of 10 |
| turns 25 0.2 | 25+1 / 0 / 0 / 74, 0 of 4 | 86+0 / 14 / 0 / 0, 4 of 10 | 98+0 / 2 / 0 / 0, 10 of 10 |
| turns 25 0.5 | 9+0 / 3 / 0 / 88, 0 of 4 | 73+1 / 26 / 0 / 0, 3 of 10 | 89+0 / 10 / 0 / 2, 7 of 10 |
| turns 45 0.2 | 18+10 / 2 / 0 / 71, 0 of 4 | 60+2 / 39 / 0 / 0, 4 of 10 | 91+3 / 5 / 0 / 0, 8 of 10 |
| turns 45 0.5 | 17+10 / 0 / 0 / 73, 0 of 4 | 53+1 / 46 / 0 / 0, 1 of 10 | 92+3 / 5 / 0 / 0, 8 of 10 |
| turns 105 0.2 | 33+25 / 0 / 0 / 42, 1 of 4 | 56+11 / 32 / 0 / 0, 1 of 10 | 74+21 / 5 / 0 / 0, 8 of 10 |
| turns 105 0.5 | 21+13 / 1 / 0 / 65, 0 of 4 | 58+6 / 36 / 0 / 0, 2 of 10 | 66+15 / 10 / 0 / 9, 5 of 10 |
| flock 25 0.2 | 18+1 / 0 / 0 / 80, 0 of 4 | 56+0 / 10 / 33 / 0, 2 of 10 | 90+0 / 4 / 6 / 0, 9 of 10 |
| flock 25 0.5 | 12+4 / 0 / 1 / 83, 0 of 4 | 34+0 / 24 / 42 / 0, 0 of 10 | 50+0 / 11 / 37 / 2, 2 of 10 |
| flock 45 0.2 | 11+4 / 2 / 4 / 79, 0 of 4 | 66+1 / 32 / 2 / 0, 2 of 10 | 85+2 / 8 / 5 / 0, 8 of 10 |
| flock 45 0.5 | 15+2 / 1 / 23 / 59, 0 of 4 | 41+0 / 39 / 20 / 0, 0 of 10 | 65+1 / 16 / 17 / 0, 4 of 10 |
| swarm 11 0.2 | 7+0 / 5 / 0 / 88, 0 of 4 | 63+1 / 3 / 31 / 2, 4 of 10 | 91+4 / 1 / 3 / 0, 7 of 10 |
| swarm 11 0.5 | 5+0 / 0 / 2 / 92, 0 of 4 | 49+0 / 3 / 47 / 0, 2 of 10 | 85+0 / 2 / 12 / 0, 8 of 10 |
| **all turns** | 17+7 / 1 / 0 / 75, 1 of 32 | 67+3 / 30 / 0 / 1, 27 of 80 | 87+5 / 6 / 0 / 2, 62 of 80 |
| **all flock** | 14+3 / 1 / 7 / 75, 0 of 16 | 49+0 / 26 / 24 / 0, 4 of 40 | 72+1 / 10 / 16 / 0, 23 of 40 |
| **all swarm** | 6+0 / 3 / 1 / 90, 0 of 8 | 56+0 / 3 / 39 / 1, 6 of 20 | 88+2 / 2 / 8 / 0, 15 of 20 |
| all turns, pressed beside | - | 64+3 / 32 / 0 / 1, 26 of 80 | 85+6 / 8 / 0 / 2, 58 of 80 |
| all flock, pressed beside | - | 46+0 / 26 / 27 / 0, 4 of 40 | 73+1 / 10 / 16 / 0, 23 of 40 |
| all swarm, pressed beside | - | 52+0 / 4 / 43 / 1, 6 of 20 | 88+2 / 2 / 8 / 0, 15 of 20 |

**What it did before**, seeds 3300 to 3305 (photographs: 3324), kept / on the right thing %. Nothing is worse than its noise; two birds gained most. A branch in the sky seemed to lose (25 pixels, 6 runs: 90 to 83 % on the bird, the rest waiting), but that was chance: on 24 new seeds it waits in 13.4 % of the frames, 20.1 % before.

| | before | now | | before | now |
|---|---|---|---|---|---|
| swings | 88 of 90, 100 | 88, 100 | birds before leaves | 5 of 54, 59 | 5, 58 |
| people, objects | 134 of 138, 99 | 134, 99 | the same, pressed beside | 5 of 54, 54 | 4, 55 |
| small | 106 of 108, 100 | 106, 100 | turning, brighter, crossing | 74 of 84, 99 | 73, 99 |
| small, pressed beside | 45 of 54, 91 | 45, 91 | two birds | 24 of 36, 97 | 33, 100 |
| bird in the sky | 129 of 132, 100 | 131, 100 | photographs | 85 of 114, 87 | 85, 87 |
| the same, pressed beside | 128 of 132, 100 | 130, 100 | the same, pressed beside | 46 of 114, 49 | 46, 49 |

**Cost:** million instructions a frame, counted in the camera code: at most 9.3 in four whole runs (the dearest three gulls and the dearest flock by `cost.py`), 2.6 to 3.9 on average. `cost.py`, which counts too much, says 14.0 at most over the new scenes. Inputs made to be dear reach 13.9, 1.4 more than the same frame before. One made frame costs 16.2, over the 16 that `ultra.c` names, but the same without this change: the search for the spot fails, then tones, looks and `grow()` all run in one frame. A flock is cheaper than before (its looks aren't searched). **Room:** 3,016 bytes of code and 244 of memory in the long file (code up to 0x32484).

**The C gives the same answers:** 50 runs of 5 s and 28 of the old scenes compared block by block (`ultratrack/sim/rebuild/ultra_arm.py --kind near`), no difference; the short build on the old ones too.

## Tried and dropped
- Waiting after a jolt until the others fit, and a tolerance that grows with the time not seen: no gain (flock 76.8 instead of 77.0).
- A sight of the others that doesn't count for their movement while they touch the subject: birds that cross were mixed up.
- Growing by three sizes a frame: no better for gulls, and it grew into branches.
- Tones and looks in a flock as well: they jump to the other birds.
- A subject is searched wider, or its place foreseen better: the bird was found in nearly every frame in which it was lost.

## What is weak
- **A jolt by 60 to 100 pixels a frame in a flock** (SHAKE .5): at 25 pixels it is on another bird in 37 % of the frames of these seeds (12 % of the ones before), and it rarely comes back from one; it has no way to know.
- **A gull that passes in front, for long:** for a time the box is on both, and it may leave with the other one.
- **A swarm** at SHAKE .5: 12 % of the frames on another bird.
- **A bird of 13 pixels** that shows nothing within a second after the press is not found at all.
- A large gull (105 pixels) near: 15 % of the frames on a wing instead of the body.
- A white bird before a grey sky that is as bright as itself while it turns: there is nothing to see; it waits.
- All of it in drawn pictures. What the lens does (out of focus, the autofocus after a wrong bird) is not in it, and the scenes have 60 pictures a second without a gap.
