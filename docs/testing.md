# Testing

Everything runs from the project's folder. Python needs numpy, unicorn, pytest (and capstone, pillow, scipy for some tools) in `work/venv`; the README has the steps. Set `OPENBLAS_NUM_THREADS=1` when several processes run at once.

**`tools/check` builds what is needed, runs the tests that a change can have touched, several at once, and says what failed: [checking.md](checking.md).** The table is for running a part by hand, and for what it does not do. Two more tools help while working on a change: `tools/map` says what is known here about an address or a word of the firmware, and `tools/find-setting` finds in the emulator where a setting is kept and which code reads it ([tool-map.md](tool-map.md)).

| when | command | time |
|---|---|---|
| after a change in `card/`, `menu/`, `afmode/`, `all/` | `LONG_FILE=1 ALL_BUILT=$PWD/work/all-locked-long pytest tests/test_card.py tests/test_all.py tests/test_movie_limit.py tests/test_menu.py afmode`; for UltraTrack in AF-S, after `SINGLE=1 menu/build.sh`, `pytest tests/test_menu_single.py ultratrack/tests/test_single.py` | a minute |
| after a change in `ultratrack/follow/` or `ultratrack/sim/rebuild/` | `ultratrack/follow/build.sh`, `ultratrack/sim/rebuild/ultra_arm.py --equal --first 3329 --jobs 4` (another seed: `--first 3330`); or `tools/check "ultra scenes"` | a minute |
| after a change in `pixels/` or beside it | `LONG_FILE=1 all/build.sh locked`, `pytest tests/test_pixels.py`, `ALL_BUILT=work/all-locked-long emulator/python.sh pixels/try_film.py ours`, and the same with `original` | 2 minutes |
| after a change in `mods/` | `LONG_FILE=1 all/build.sh`, `pytest tests/test_iso.py`, `emulator/python.sh emulator/iso.py ours C`, the same with `S`, `CON` and `MOVIE` | a minute, and the emulator |
| after a change in `mods/highlight/`, `mods/zebra/` or `mods/log/` | `MODS="iso highlight zebra" LONG_FILE=1 all/build.sh` for the first two tests, `MODS="iso highlight zebra log" LONG_FILE=1 all/build.sh` and the same with `locked` for the rest; `pytest tests/test_highlight.py tests/test_zebra.py tests/test_log.py tests/test_read_state.py`; in the emulator, with `ALL_BUILT=work/all-highlight-zebra-log-long`: `emulator/zebra.py RAW`, `RAWLENS`, `HELD`, `HELDFLASH` and the other cases, `emulator/highlight.py S`, `all/try_log_raw.py`, `all/try_log.py new` and the other cases (cards: `measure/card_images.sh`) | `test_zebra.py` half an hour, `test_highlight.py` 5 minutes, the others one; and the emulator: a few minutes for each case |
| after a change in `mods/startwarn/` | `MODS="iso highlight zebra log startwarn" LONG_FILE=1 all/build.sh`, `pytest tests/test_startwarn.py`; in the emulator, with `ALL_BUILT=work/all-highlight-zebra-log-warn-long`, `emulator/python.sh emulator/startwarn.py START EACH LIMITS APERTURE PRESS FINDER TURNED FILM PLAYBACK MENU WHITE` (`AUTO` compares with the build without it) | 30 seconds for the test, some minutes for the emulator |
| once, at the end | `tools/check --fresh --all`; if a file of the improved Wide/Tracking changed also `ultratrack/sim/follow_cost.py --jobs 4 --dearest` | 33 minutes with `--jobs 4` on a computer with 16 threads that had other work, ten of them the camera scenes |
| the other folders, after `ultratrack/follow/build.sh` and `all/build.sh measure` | `pytest measure boot-rom`; `ALL_BUILT=$PWD/work/all-measure pytest tests/test_all.py` | a minute |
| after a change in `sdstart/` | `sdstart/build.sh`, `pytest sdstart`, `sdstart/start.py`, `emulator/python.sh sdstart/try_sdstart.py` ([sd-start.md](sd-start.md), "Tests") | half an hour |
| in the emulator of the whole camera | `emulator/python.sh all/try_all.py together`, `damaged`; `ultratrack/emulator/guide.sh` (`locked-long` for the scenes in AF-S too); `emulator/python.sh measure/try_measure.py` | 3 to 25 minutes |

- `tools/check quick` and `full` of earlier versions are gone: `tools/check "ultra scenes"` and `tools/check --all`.
- `ultra scenes` needs photographs, about which two of the scenes are: `ultratrack/scene/fetch_photos.py` once.
- It compares every block of the C code with the Python and fails at another result, a crash, an endless loop, or a byte written outside of UltraTrack's memory.
- **Eight tests of `ultratrack/tests/test_rebuild_swing.py` fail at present.** Since the photographs have their right colours, three presses beside something no longer take it, and four tests marked as expected failures pass; and one press costs 15.54 million instructions in the Python version, over its limit of 15.5. In `test_rebuild_repairs.py` one of the drift tests misses its limit by a hair (0.0605 for 0.06). `tools/check` names these nine as known, and counts another error in them as a failure.
- `tests/test_all.py` tests the build in `ALL_BUILT`, without it the unlocked short file in `work/all/`. With `LONG_FILE=1` `tests/test_card.py` takes the long file of `work/card-long/`.
- `tests/test_pixels.py` needs `work/emu-out/square/memory.bin`, the memory of the emulated camera (`ultratrack/emulator/square.py`). The emulator can't record a film, so the frames of a 4K film are only in this test. `PIXELS=0 LONG_FILE=1 all/build.sh` has to give the file without `pixels/` byte for byte, and `MODS=` the one without the mods.
- Tests that need pictures, emulator results or a build that is not there are skipped or say what is missing. The photographs and scenes are fetched by `ultratrack/scene/fetch_*.py`.
- `ultratrack/sim/versus.py` compares versions of the older, improved Wide/Tracking on the same scenes; a version can be a git commit of yours (`NAME@COMMIT`).

## The emulator of the whole camera

The camera in the emulator of [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools), with our patches, runs Fujifilm's firmware or a file of ours from power-on. The README says which version to clone into `ref/`. Then `emulator/build-python.sh` once, and again after each change in `emulator/patches/`; about 6 GB in `work/`. A script is run with `emulator/python.sh SCRIPT`.

| patch | what for |
|---|---|
| `sensor-lines`, `live-view-levels`, `lens-focus` | a second press focuses again; the follower gets live view's pictures in its three sizes; the lens can be told where it stands |
| `lens-iris` | the lens has an iris that answers. Without it a half press just after the focus point has moved stopped the emulated camera for good ([point-press.md](../ultratrack/docs/study/point-press.md); `ultratrack/emulator/point_press.py` shows it) |
| `speeds` | how fast the processor and the graphics part are can be set (`FUJI_INSTRUCTIONS_PER_TICK`, `FUJI_RENDERER_TICKS_PER_PIXEL`); the second is 1 unless given, where the emulator has 20 |
| `thumb-native` | our Thumb code, and the vector unit, run as machine code of the PC instead of one instruction at a time |
| `view-picture-once` | a live view picture is developed once for the same light, not each time |

The last two change no result, only the time: a scene of `ultratrack/emulator/guide.sh` takes about a quarter of what it took.

- `EMULATOR=FOLDER` before `emulator/build-python.sh`, `emulator/python.sh`, `ultratrack/emulator/guide.sh` or `tools/check`: an emulator built in that folder instead of `work/`, to try other patches beside it. `EMULATOR_IMAGE=NAME`: another name for the container image than `localhost/fuji-emulator`.
- `EMU_OUT=FOLDER` before `emulator/python.sh`: where the script writes, instead of `work/emu-out/`.
- One emulator takes about 0.7 GB of memory and up to two threads. The picture before the lens: `emulator/chart.py`.

## Before a build goes to a camera

A build once froze the camera, because a pointer of the firmware was 0 in a case nobody had thought of. So:

1. **Pointers.** Every address our code takes from the firmware is read once, compared with 0 and only then used, also where "it is always set".
2. **Tests stop where the camera stops.** Unit tests of code that runs in the camera use `tests/rights.py` (the camera's own page table). A test that fills in a value of the firmware has a second case with 0 or stale.
3. `tools/check --fresh --all`, then `tools/check --camera FOLDER` on the very file (all scenes of `ultratrack/emulator/guide.sh`): several presses in a row, at the side and in the middle, back button focus, bursts, menus. A new way of using the camera gets a scene in `ultratrack/emulator/guide.py` first.
4. Someone else reads the change.
5. First the locked build (`port.md`), whose lock keeps the firmware's own functions from writing to flash (what it does not cover: `port.md`). The unlocked one only when the locked one has behaved well, and after `store/try_store.py` on that very build (`single` for the choice in AF-S).

Every fault found on a camera becomes a test that fails with the build that had it, before the fix.
