# How the autofocus of the Fujifilm X-T2 works: study notes

Notes on how AF-C and Wide/Tracking work in firmware 4.41, and on what was tried to make them better, written in December 2026 while UltraTrack was built.

**Unofficial.** Not from Fujifilm and not approved by them. Everything comes from static reading of the firmware, an emulator, simulations and a few observations on one test camera. **It may be wrong.** Names of functions, fields and modes are ours unless a string in the firmware says so. Addresses are for 4.41 only. There is no firmware code here beyond the few single instructions that are replaced.

## Reading order
Start with these four:
1. [findings.md](findings.md): the path of the settings, the tracker, the follower, and what the original follower can and can't follow.
2. [frame-rate.md](frame-rate.md): how often the follower gets a picture, and what a burst does to it.
3. [focus-readings.md](focus-readings.md): how twelve part readings become one distance, and the model of it.
4. [half-press.md](half-press.md): what happens from the press to the boxes on the screen.

**The original, in detail**
- [point-choice.md](point-choice.md): how one of 25 focus points is chosen, and when the choice falls on the background.
- [follower-slip.md](follower-slip.md): when the follower slips off a plain subject.
- [brightness.md](brightness.md): what a change of exposure does to the follower.
- [small-subjects.md](small-subjects.md): why small subjects are hard, how the AF areas are laid out.
- [stay-on-subject.md](stay-on-subject.md): a rule for the choice that gained little; how the boxes get to the screen.
- [square.md](square.md): one square instead of the boxes, its delay, viewfinder and back button.
- [point-press.md](point-press.md): a half press just after the focus point has moved.

**The side of the picture, where there is no phase detection**
- [focus-jump.md](focus-jump.md): why the focus runs away there, and how it is held.
- [short-search.md](short-search.md): how a contrast scan is planned, and a short one of our own.
- [size-signal.md](size-signal.md): telling from the subject's size that its distance has changed.
- [subject-sharpness.md](subject-sharpness.md): sharpness as a judge, which failed; better rules for asking.
- [ideas-away.md](ideas-away.md): ten ideas for subjects that go away.
- [own-point.md](own-point.md): the follower's own point in a contrast scan.
- [going-nearer.md](going-nearer.md): subjects that come nearer fast.

**The way to a tracker of our own**
- [ideas.md](ideas.md): the first list of ideas, with sources.
- [ideas-evaluation.md](ideas-evaluation.md): the ideas tested; several did not hold.
- [arm-movement.md](arm-movement.md): the first piece of camera code, a prediction from the movement of the whole picture.
- [guard.md](guard.md): checks around the original follower.
- [from-scratch.md](from-scratch.md): the design that became UltraTrack.
- [comparison.md](comparison.md): the two prototypes against each other.

What UltraTrack is now: [ultratrack.md](../ultratrack.md). The later document is right where two disagree; known corrections stand at the place.

## Marks
| | |
|---|---|
| [R] | read in the firmware's code or data |
| [E] | run in the emulator of the whole camera, with the firmware's own tasks |
| [U] | a part of the firmware, or our code, run alone in Unicorn (a processor emulator) |
| [M] | the result of a model or simulation, often around original code |
| [F] | measured on recordings of a test camera's screen |
| [C] | calculated |
| [S] | from a public source, linked there |
| [I] | inferred, not seen |
| [A] | assumed |

A document says so where it uses a mark differently. No mark is a proof for a real camera. "Kept 5/6" are runs of a simulation; many runs of one scene are not many scenes.

## Words
- **Follower:** the part of the firmware that finds the subject again in each live-view picture (left/right, up/down). It knows nothing of distance.
- **Tracker:** in [findings.md](findings.md) and [point-choice.md](point-choice.md) the part that predicts the subject's *distance* and chooses the focus point. In later documents also our own follower.
- **Reading:** one measured distance at one focus point. **Record:** all readings of one measurement and what was decided from them.
- **Focus points, grid:** 13 columns and 7 rows in Wide/Tracking, numbered from 0. Phase detection only in the middle ones, columns 3 to 9.
- **Window:** the 5 x 5 points that are measured, around the follower's place.
- **Boxes, group:** the green squares the camera draws on up to 5 points. **Square:** our single one.
- **Look, template:** the small picture of the subject that the next pictures are compared with. **First look:** the one from the press.
- **Stock, original, Fuji's:** the firmware as it is.
- **Guard, combined fix:** our checks around the original follower ([guard.md](guard.md)). **Rebuild:** the early version of UltraTrack.
- **Depth (of field), depth of field unit:** the camera's own unit for distance errors, 17.3 um of defocus at f/2. One depth is hardly visible, 3 are about one depth of field at f/2.8 in the usual sense, 10 are plainly soft.
- **Pixels** are those of a 640 pixel wide picture unless something else is said. 35 mm: about 17 pixels per degree.
- **At the side:** outside of columns 3 to 9.
- **Seed:** the number that decides the random parts of a simulated scene. Fresh seeds were not used for choosing a rule.

## What to keep in mind
- **Colours:** the scripts for the scenes with drawn persons and photographs behind [size-signal.md](size-signal.md), [subject-sharpness.md](subject-sharpness.md) and [own-point.md](own-point.md), and the row "photographs, 60 deg/s" in [square.md](square.md), handed the tracker red, green and blue where it expects brightness, Cb and Cr. The scripts (`photos.py`, `nearer.py`, `size_scenes.py` in `ultratrack/sim/rebuild/`) are corrected since, and `ultratrack/tests/test_scene_colours.py` checks it, but the studies were not repeated. In [going-nearer.md](going-nearer.md), where that was done, the gain became smaller but stayed.
- Scenes, saved runs, recordings and firmware are not in this repository. Some older scripts are missing too; the documents name only those that are here, or say so.

- [focus-pulse.md](focus-pulse.md): why the focus moved back and forth on a subject at rest at the side, and the search that goes straight.
