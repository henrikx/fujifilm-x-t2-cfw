# Focus pulsing on a subject at rest at the side

In the lock at the side of the picture the camera has no phase detection for many places. Up to version 36 of this work, a changed size of the subject was answered with a look to both sides first and then a search, so the focus visibly moved back and forth although only one direction was right.

## The search that goes straight (`STRAIGHT`)

In the long file only (`LONG_FILE=1`); the usual file has no room and is the same to the byte. `ultratrack/follow/wait.c` and `ultratrack/follow/ultra_size.c`; the Python reference is class `Straight` of `ultratrack/sim/short_search.py`, tested by `ultratrack/tests/test_straight.py`.

- The search goes at once to the side that the subject's size says.
- A look to both sides comes only if the search finds nothing.
- If the subject is so near that the first scan began beyond it, a search that way follows after all.
- A search that found nothing is asked for again, and noise alone does not end the tries.
- When the zoom is turned, the size is taken anew and nothing is asked for.

All of this ran in the emulator with a made-up lens. The real lens's speed and a real point's noise are not known.
