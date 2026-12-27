# What one focus reading of an AF point is, and the model of it (`ultratrack/sim/readings.py`)

**[G]** here: geometry. Other marks: [README.md](README.md).
The old model (`DepthReadings`, "dots") took one random pixel within 20 px of the point, a new one for every record. In leaves that jumps between leaf and background
at random. Phase detection does not: it compares two lines made of the whole area.

## What the firmware shows [R]
- **Area:** a square of 7 % of the picture width per point (`0xd54198`, id 0x5d41 = 7), a full step from point to point: 45 px of our 640. The areas touch.
- **Parts:** 4 sub-areas (`0x18a4bec`), each with one pair of lines of up to 275 samples (`0x18a4adc`), 2 pixel sets and a third result: **12 part readings** per point.
  For each, a correlation curve over up to 50 shifts and its lowest place.
- **Contrast test**, only within 6 depths of the present focus (id 0x1132f): the steps over 15 counts along the line, per sample, against the *square root* of darkest + brightest, must reach 0.15 (0x1132e, 0x1132a).
  So it is a test against photon noise, not a fixed contrast.
- **From 12 parts to one reading** (`0x18a5b54`, mode 8), with factory limits, in depths of field at f/2:
  1. Fewer than 2 usable parts: invalid.
  2. Sorted by distance and split where neighbours are 0.37 depths apart. **The nearest group with 5 parts wins**; a farther one only if it has more than 4 parts more. The reading is its mean.
  3. No such group: the mean without the two extremes, if 4 parts are within 0.23 of the present focus, or the parts rise or fall evenly from sub-area to sub-area (a slanted surface).
  4. Else invalid if that mean is within 2.3 depths of the present focus; valid if (nearly) all parts lie on the same side of it.
  5. Else the whole area is measured as one; invalid if its sub-areas point in different directions.
- So a mixed area can give the nearer thing, the farther one, **something in between** (3 and 4), or nothing. Outcomes 5 and 8 of [point-choice.md](point-choice.md) ("exact meaning not traced") are 4 and 5 here.
- `readings.combine` gives the same value and the same validity as the original code in 3000 random cases (`ultratrack/tests/test_readings.py`, whole-area step excepted: read only).

## The model
- Each pixel is moved by its own defocus, half to each side; the rows of a sub-area are added up; the shift with the best agreement is the part reading. Then the contrast test and the rule above.
- **Shift = 0.424 x defocus / f-number** [G: centroids of two half discs]. At f/2.8 one f/2 depth of field is **0.07 px** of our picture (0.7 sensor pixels).
  Things a few depths apart are therefore not two peaks: the lines agree best at a mean weighted by contrast. Two peaks only show from about 15 depths apart. [G, M]
- Shift in proportion to defocus, the lowest place of the correlation and false ones in repeating scenes: [S] [Śliwiński and Wachel 2013](https://file.scirp.org/Html/39976.html). That low contrast makes the
  reading unreliable: [S] [US 11,653,091](https://patents.google.com/patent/US11653091B2/en). No source was found that measures how often real points fail, or an X-T2.
- [A]: sub-areas are strips on top of each other; the two pixel sets are alternate rows, the third result both together; at most half of the contrast may remain unexplained; the lens stands at the subject's distance
  while measuring (the renders are sharp there), so what a badly focused lens does to the next reading is **not** in the model; hidden edges beside a near object are ignored.

| all [A] | easy | likely | hard |
|---|---|---|---|
| sensor counts for full white (sets what "15 counts" means) | 16384 | 4096 | 1024 |
| electrons per sample at full white (noise) | 50 000 | 10 000 | 2 000 |
| delay from exposure to use | 0 | 33 ms | 67 ms |
| extra blur by movement | 0 | 4 ms | 12 ms |
| points failing without a visible reason, 5 records at a time | 0 | 5 % | 20 % |

What comes out for the points on the subject, hand-held turn at 60 deg/s [M, seed 0]; distances in f/2 depths, error against the surface at the point's centre:

| | valid % easy / likely / hard | error, median | error, 90 % | record to record, median |
|---|---|---|---|---|
| flowers | 95 / 86 / 68 | 0.6 / 0.6 / 0.8 | 1.5 / 1.8 / 2.0 | 0.6 / 0.7 / 0.9 |
| fern | 99 / 87 / 74 | 0.7 / 0.7 / 0.9 | 2.3 / 2.2 / 2.5 | 0.7 / 0.8 / 1.0 |
| classroom | 95 / 82 / 66 | 2.2 / 4.8 / 5.4 | 17 / 16 / 14 | 1.9 / 2.2 / 1.9 |

## The target
- The surface the user put the point on: the middle distance of the 17x17 px under the point (at least 60 % of them within 5 %), followed exactly through the scene.
- **Right = within one depth of field at f/2.8**, 3 of the camera's f/2 depths each way: +-52 um at the sensor, a blur circle of 0.018 mm (picture diagonal / 1500). The camera's own depth uses 0.0043 mm, one pixel:
  a picture looked at pixel by pixel wants a third of this, which is about the noise of one reading. The size of the error is reported too, in the same f/2.8 depths.

Interface for other designs: docstring of `ultratrack/sim/readings.py`. Bench: `ultratrack/sim/guard_bench.py turns|scenes --readings easy|likely|hard|dots`. Results: [guard.md](guard.md).
