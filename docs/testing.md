# Testing

Everything runs from the project's folder. Python needs numpy, unicorn, pytest (and capstone, pillow, scipy for some tools) in `work/venv`; the README has the steps. Set `OPENBLAS_NUM_THREADS=1` when several processes run at once.

| when | command | time |
|---|---|---|
| after a change in `card/`, `menu/`, `afmode/`, `all/` | `LONG_FILE=1 ALL_BUILT=$PWD/work/all-locked-long pytest tests/test_card.py tests/test_all.py tests/test_movie_limit.py tests/test_menu.py afmode`; for UltraTrack in AF-S, after `SINGLE=1 menu/build.sh`, `pytest tests/test_menu_single.py ultratrack/tests/test_single.py` | a minute |
| after a change in `ultratrack/follow/` or `ultratrack/sim/rebuild/` | `tools/check quick` (another seed: `SEED=3330 tools/check quick`) | a minute |
| after a change in `pixels/` or beside it | `LONG_FILE=1 all/build.sh locked`, `pytest tests/test_pixels.py`, `ALL_BUILT=work/all-locked-long emulator/python.sh pixels/try_film.py ours`, and the same with `original` | 2 minutes |
| after a change in `mods/` | `LONG_FILE=1 all/build.sh`, `pytest tests/test_iso.py`, `emulator/python.sh emulator/iso.py ours C`, the same with `S`, `CON` and `MOVIE` | a minute, and the emulator |
| once, at the end, after `all/build.sh` and, for UltraTrack in AF-S, `LONG_FILE=1 card/build.sh; LONG_FILE=1 all/build.sh locked` | `tools/check full` | some 10 minutes |
| the other folders, after `ultratrack/follow/build.sh` and `all/build.sh measure` | `pytest measure boot-rom`; `ALL_BUILT=$PWD/work/all-measure pytest tests/test_all.py` | a minute |
| after a change in `sdstart/` | `sdstart/build.sh`, `pytest sdstart`, `sdstart/start.py`, `emulator/python.sh sdstart/try_sdstart.py` ([sd-start.md](sd-start.md), "Tests") | half an hour |
| in the emulator of the whole camera | `emulator/python.sh all/try_all.py together`, `damaged`; `ultratrack/emulator/guide.sh` (`locked-long` for the scenes in AF-S too); `emulator/python.sh measure/try_measure.py` | 3 to 25 minutes |

- `tools/check full` stops if one of the two builds is missing, and fails if a test of UltraTrack in AF-S would be skipped.
- `tools/check` needs photographs, about which two of the scenes are: `ultratrack/scene/fetch_photos.py` once.
- `tools/check quick` compares every block of the C code with the Python and fails at another result, a crash, an endless loop, or a byte written outside of UltraTrack's memory.
- **Eight tests of `ultratrack/tests/test_rebuild_swing.py` fail at present.** Since the photographs have their right colours, three presses beside something no longer take it, and four tests marked as expected failures pass; and one press costs 15.54 million instructions in the Python version, over its limit of 15.5. In `test_rebuild_repairs.py` one of the drift tests misses its limit by a hair (0.0605 for 0.06).
- `tests/test_all.py` tests the build in `ALL_BUILT`, without it the unlocked short file in `work/all/`. With `LONG_FILE=1` `tests/test_card.py` takes the long file of `work/card-long/`.
- `tests/test_pixels.py` needs `work/emu-out/square/memory.bin`, the memory of the emulated camera (`ultratrack/emulator/square.py`). The emulator can't record a film, so the frames of a 4K film are only in this test. `PIXELS=0 LONG_FILE=1 all/build.sh` has to give the file without `pixels/` byte for byte, and `MODS=` the one without the mods.
- Tests that need pictures, emulator results or a build that is not there are skipped or say what is missing. The photographs and scenes are fetched by `ultratrack/scene/fetch_*.py`.
- `ultratrack/sim/versus.py` compares versions of the older, improved Wide/Tracking on the same scenes; a version can be a git commit of yours (`NAME@COMMIT`).

## Before a build goes to a camera

A build once froze the camera, because a pointer of the firmware was 0 in a case nobody had thought of. So:

1. **Pointers.** Every address our code takes from the firmware is read once, compared with 0 and only then used, also where "it is always set".
2. **Tests stop where the camera stops.** Unit tests of code that runs in the camera use `tests/rights.py` (the camera's own page table). A test that fills in a value of the firmware has a second case with 0 or stale.
3. `tools/check full`, then `ultratrack/emulator/guide.sh`: several presses in a row, at the side and in the middle, back button focus, bursts, menus. A new way of using the camera gets a scene in `ultratrack/emulator/guide.py` first.
4. Someone else reads the change.
5. First the locked build (`port.md`), whose lock keeps the firmware's own functions from writing to flash (what it does not cover: `port.md`). The unlocked one only when the locked one has behaved well, and after `store/try_store.py` on that very build (`single` for the choice in AF-S).

Every fault found on a camera becomes a test that fails with the build that had it, before the fix.
