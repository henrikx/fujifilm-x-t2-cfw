# Bad pixels in video

**The bad pixels that the camera's own PIXEL MAPPING has found are repaired in videos too. Works on the camera** (one X-T2, 28 December 2026). In the ordinary build, the long file; `PIXELS=0 LONG_FILE=1 all/build.sh` leaves it out.

Fujifilm's firmware uses the list of PIXEL MAPPING for photos only. Videos get other lists, made in the factory, and a pixel that went bad later stays in them as a dot that never moves. Our code puts the two lists together in memory and hands them to the same repair unit. Nothing is written to the adjustments or to flash.

## Use
- **Nothing to switch on.** It takes the list that is in the camera, from the last PIXEL MAPPING.
- **PIXEL MAPPING itself must be run without our card in the camera**, started as usual with Fujifilm's firmware. It writes into the factory adjustments, which exist once. The next start with our card uses the new list.
- Dots that stay after that are most likely pixels that went bad since, or noise.

## What was seen on a camera, and what was not
Lens cap on, ISO 640, 1/60 s, the same camera before and after:

| | before | after |
|---|---|---|
| Full HD 59.94P, spots that stay in one place | 19 | 2 |
| 4K, spots that are in the list of PIXEL MAPPING | some | none |

- A 4K recording started and stopped as usual.
- **In 4K there were some weak spots that were not there before.** The cause was not shown.
- **Not tried:** Full HD at 120 and 100 frames (high speed), other ISO settings, HDMI, and what it does in ordinary pictures instead of a dark one.

## Limits
- In Full HD the camera reads every second row, and in some rows it shows one green pixel in two places [I]. A bad pixel it does not read is not in the video, and gets no entry.
- Photos, the live view between photos and the autofocus get what they always got.
- In doubt Fujifilm's own list is used, e.g. if the two counts of PIXEL MAPPING's list differ, or a list of the factory is not as expected. The whole list of cases is in the study.

## Files
- [bad-pixels-in-video.md](bad-pixels-in-video.md): the study: the lists, how the repair works, and another way that was not taken.
- `pixels.c`, `pixels.ld`: the code, 2.6 KB. The two hooks are in `all/files.py` (`PIXELS`).
- `lists.py` asks the firmware's own code, in Unicorn, which list it takes in each mode; `callers.py` which tasks use the lists; `check.py` tests the other way; `watch.py` looks at the registers in the emulated camera.
- `try_film.py`: the whole emulated camera through the film modes; what the unit gets is compared with `made_up.py`.

```sh
LONG_FILE=1 all/build.sh locked
work/venv/bin/python -m pytest -q tests/test_pixels.py          # this and lists.py, check.py need work/emu-out/square/memory.bin, see lists.py
ALL_BUILT=work/all-locked-long emulator/python.sh pixels/try_film.py ours
```

All of them use made-up lists.
