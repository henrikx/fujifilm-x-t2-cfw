<p align="center"><img src="docs/logo.svg" alt="UltraTrack" width="830"></p>

# Xt2+

**Ready to install:** download `xt2-helper.zip` from [Releases](https://github.com/henrikx/fujifilm-x-t2-cfw/releases/latest), and it makes the memory card for you.

Extra features for the Fujifilm X-T2: our own additions to its firmware 4.41, and everything needed to build them into one file that starts from a memory card. The biggest of them is **UltraTrack**, a subject tracking written from scratch.

<p align="center"><img src="docs/ultratrack.gif" alt="The back of an X-T2 by the sea. The camera is turned, and the green square stays on the same stone in the picture" width="480"><br><em>UltraTrack on the camera, in AF-S: focus on a stone, turn the camera, and the square stays on it.</em></p>

Started with the buttons, **no firmware is written to the camera**. One addition is different: [Autostart](docs/sd-start.md) writes to the camera's flash, once, and stays there. It is not needed for anything else here, and **the version in this repository has never run on a camera**, only in a model and an emulator.

> **Good to know before you start.**
> **Started with the buttons, everything here runs from the memory card and in memory.** Battery and card out, and the camera starts Fujifilm's firmware again. We have found no way in which that could damage the camera for good, and there is a write-locked build to begin with. What can happen: a freeze, settings that are reset, a picture that is lost, or a hot camera in long 4K recordings, so stop at the temperature warning.
>
> **The optional [Autostart](docs/sd-start.md) is different:** it writes a little to the camera's flash. A backup, a rescue card and a check come first, and an earlier version is in use on one X-T2. If it goes wrong, the camera may not start without the rescue card, and this version has not been proven on a camera. Read its page first.
>
> This is unofficial. It is thoroughly tested, but on one camera ([State](#state)). It comes with **no warranty**, so you use it at your own risk, and Fujifilm may refuse to service a camera that has run changed firmware. The project is **not affiliated with, or approved by, Fujifilm**; the names are trademarks of their owners.
>
> **With this card in the camera: no PIXEL MAPPING and no firmware update.** Neither has been tried, and both may write to the factory adjustments of your camera (flash `0x3840000`-`0x3a3ffff`), which exist only there. Nothing here writes to them on purpose. Run PIXEL MAPPING without our card; what it finds is then used with ours, too. The write-locked build blocks the four functions of the firmware that erase and write its flash (not an absolute lock, see "Which build").

## Install with the helper

**[helper/](helper/README.md)** makes the memory card for you: unpack [`xt2-helper.zip`](https://github.com/henrikx/fujifilm-x-t2-cfw/releases), open one file, and follow the pictures. It fetches Fujifilm's firmware from Fujifilm, makes first the write-locked card and then the ordinary one, and shows how to start: the card in slot 1, the **rear dial pressed in and Fn1 held** while you switch on, every time. It writes nothing to the camera.

The helper also has a separate, optional part that leads through setting up [Autostart](docs/sd-start.md): a copy of the camera's memory, a rescue card, a check, and only then the card that writes. **That part writes to the camera's flash**; it opens only when the ordinary card works, and says all this before it begins.

The helper itself has been tried with a pretend camera on Linux only. Autostart has been installed on one other X-T2, from macOS, by a user who had Codex run the steps, and it worked. **Nobody has tried it on Windows.** By hand: "Build" and "Start it on the camera" below.

## The additions

![The additions: UltraTrack, Improved Wide/Tracking, AF mode for S and C, the write lock, the measuring build, the repair of bad pixels in video, the ISO in use, the zebra stripes, the log on the card, the warning at start and the fix of the freeze over Wi-Fi run on the camera; Autostart and longer recording run in the emulator; face detection and the boot ROM are studies](docs/features.svg)

| | what | state |
|---|---|---|
| 🎯 **[UltraTrack](ultratrack/docs/ultratrack.md)** | ULTRATRACK, a new entry in the AF MODE list in AF-C: our own subject tracking, with one square on the screen and short focus searches at the sides | 🟢 works on the camera. New, and shown in the simulator only: it keeps [birds that turn, and birds in flocks](ultratrack/docs/birds.md), much better. Only in the long file, the ordinary build |
| 📌 **[UltraTrack in AF-S](ultratrack/docs/ultratrack-af-s.md)** | focus with a half press or AF-ON, recompose, and the square stays on the subject while the focus stays locked. A half press while AF-ON is held leaves it there too. When you let go, [what you chose happens](ultratrack/docs/ultratrack-af-s.md#in-short): MOVE POINT, MOVE + FOCUS or FOCUS + RETURN. The square is green in focus, orange while waiting or searching, red when AF-S gave up, white when the subject is not seen. It works with AE-L on too, and FOCUS + RETURN shows whether it found focus, and where. Only in the long file, the ordinary build; off until chosen | 🟢 on the camera, on one camera; the newest fixes too (30 December 2026) |
| ↔️ **[Improved Wide/Tracking](ultratrack/follow/)** | a layer around Fujifilm's own tracking, so that fast turns lose the subject less often | 🟢 in the build that works on the camera |
| 🔁 **[AF mode for S and C](docs/af-mode-memory.md)** | AF-S and AF-C each remember their own AF mode | 🟢 in the build that works on the camera |
| 🔒 **[Write lock](docs/port.md)** | the locked build: the firmware's functions that erase and write flash do nothing | 🟢 the locked build works on the camera; what the lock blocks was checked in the emulator only |
| ⚡ **[Autostart](docs/sd-start.md)** | switch the camera on with our card in, and it starts, with no buttons to hold. Without the card, Fujifilm's firmware starts. **The only part that writes to the camera's flash: read its page first** | 🔵 **in the emulator only.** An earlier version is installed on the camera; this one was written anew, and nobody has tried it on a camera |
| 🎬 **[Longer recording](docs/recording-limit.md)** | 4K up to 15 minutes without the battery grip, in place of 10. It was 29:59 until a user's camera overheated after about 20 minutes. **Stop at the temperature warning** | 🔵 the new limit was run in Unicorn only |
| ✨ **[Bad pixels in video](pixels/README.md)** | the pixels that the camera's own PIXEL MAPPING has found are repaired in videos too, not only in photos. Run PIXEL MAPPING without our card. Only in the long file, the ordinary build | 🟢 on the camera, in 4K and Full HD with the lens cap on. In 4K a few weak spots were new, cause not known; high speed not tried |
| 🔢 **[ISO in use](docs/iso-in-use.md)** | with AUTO ISO the number on the screen is the sensitivity the camera would use now, not the upper limit. Only in the long file, the ordinary build | 🟢 works on the camera. Not tried: bursts, flash, HDMI |
| 🦓 **[Zebra stripes](docs/zebra.md)** | dark, see-through stripes on what will be blown, in place of the blinking of LIVE VIEW HIGHLIGHT ALERT. With RAW they go by [the sensor's own counts](docs/highlight-warning.md): strong where the raw file will be full, faint where only the JPEG's white is known. **In the helper's cards; by hand only when named in the build** | 🟢 on the camera since 28 December 2026, and works there. Fujifilm's blinking, which came in place of the stripes in bright light, at a press of AF-ON and after a while at f/8, is gone (29 December 2026). Bursts and film were only tried in the emulator |
| 📝 **[SAVE LOG TO CARD](docs/card-log.md)** | made for testing: a box in the menu, off until you tick it. Then a text file on your card gets settings, exposures and photo numbers (no serial number) for each photo, for finding faults. **Look at the file before you share it.** In the helper's cards; by hand only when named in the build | 🟢 on the camera, after a short try |
| 🔔 **[Warning at start](docs/start-warning.md)** | when you switch on, what is not on auto stands over the picture for ten seconds, each near its dial, in yellow or red. It blocks nothing, goes at a press, and can be switched off in the menu. **In the helper's cards; by hand only when named in the build** | 🟢 on the camera, with two seconds. Ten seconds, and red from f/9, ran in the emulator only |
| 🛑 **[Stop at FORMAT](docs/format-guard.md)** | FORMAT of the card the camera was started from stops once and says that the card starts our program; a second press goes on to the camera's own question. Other cards and slot 2 as ever. **In the helper's cards; by hand only when named in the build** | 🟢 on the camera, on one camera (30 December 2026) |
| 📶 **[Freeze over Wi-Fi](docs/wifi-freeze.md)** | Fujifilm's own fault: when a phone asks for another picture before it has read one to its end, the camera stops answering and the buttons are dead. This answers it. **In the helper's cards; by hand only when named in the build** | 🟢 no freeze seen on one X-T2 since the fix (30 December 2026), after a short time of use |
| 🐢 **[Sending again sooner](docs/wifi-speed.md)** | comes with the above: a lost packet of a picture is sent again after about 0.2 s in place of 0.6 s. **It did not by itself solve the slow transfer to a phone. Tip: switch Bluetooth off on the phone while transferring**, it is much faster then | 🟠 on one X-T2: with the phone's Bluetooth off much faster, slow spells rarer and shorter; with it on still about 3, at times 16 Mbit/s. What the wait does by itself is not known |
| ⏱️ **[Measuring build](measure/README.md)** | times and checks of our code, shown in the AF MODE list and written to a text file on the card | 🟢 a build of its own, used on the camera |
| 🙂 **[Face detection](face-detection/README.md)** | where false faces come from | 🟠 study |
| 🧠 **[Boot ROM](boot-rom/README.md)** | what the camera does before our file runs | 🟠 study |

"The camera" is **one** X-T2.

![A square stays on a notice at a wall while the camera turns quickly, comes nearer and goes back](ultratrack/docs/ultratrack.gif)

*Put the focus point on something, start the focus, and recompose: the square stays on the subject and follows its size. This is the simulator, not a film of a camera: the tracker's real output on a photograph seen by a simulated hand-held camera, with one of the clearer subjects (`ultratrack/sim/rebuild/demo.py`).*

![The AF MODE list on the screen of an X-T2, with ULTRATRACK chosen](ultratrack/docs/ultratrack-menu.jpg)

*ULTRATRACK in the AF MODE list, photographed on the screen of a real X-T2.*

## UltraTrack

It follows by the look of the subject, the movement of the whole picture and the subject as a spot, and draws one square on it. The square's size goes with the subject's, and the focus uses that when the subject comes nearer or goes away. At the sides, where the camera has no phase detection, it uses short contrast searches.

**In AF-S:** set the focus switch to S and choose MENU, AF MODE, ULTRATRACK (AF-S). Until then single point is as it always was. Focus, recompose, take the picture, let go: with MOVE POINT, the default, the focus point jumps to the subject. MENU, AF/MF SETTING, ULTRATRACK has two other choices, MOVE + FOCUS and FOCUS + RETURN. These two focus also when the square is white, where it last stood. You can press again at once: that press focuses at the subject too (a press within some 0.15 s goes unnoticed by the firmware itself; then press once more). What was tried and what wasn't: [ultratrack/docs/ultratrack-af-s.md](ultratrack/docs/ultratrack-af-s.md).

How the camera's own autofocus works, as far as we found out: the study notes in [ultratrack/docs/study/](ultratrack/docs/study/README.md).

The tracking as an algorithm, in pseudocode for any camera: [ultratrack/docs/algorithm.md](ultratrack/docs/algorithm.md).

Porting to another camera or firmware version, what is specific to the X-T2 and how to find it again: [docs/porting.md](docs/porting.md).

## How it starts

From a memory card, by holding buttons at power-on. The camera's own firmware is loaded from its flash as always, and some words of it are changed in memory. This start writes no firmware to the camera. Battery out, card out, and the camera is as before, but for what the camera itself stored meanwhile (its settings as always; next to nothing with the write lock).

There is also [Autostart](docs/sd-start.md): with the card in, no buttons to hold. For that a small starter has to be written to the camera's flash once. The one in this repository was written anew and has never run on a camera. The [helper](helper/README.md) can lead you through it, step by step.

## State

**Well tested for what it is: a project for one camera model, tried on one camera.** Before a version goes into that camera it has been through

- **thousands of automatic tests**, many of them with the firmware's own code and the camera's own memory rights;
- **scenes in a whole emulated camera**: presses, bursts, playback, menus, focus switch, settings that are stored, damaged files on the card;
- **an independent review** of the larger changes, and a round on the camera with a list of things to look for. What was wrong there became a test.

**On the camera**, an X-T2 with firmware 4.41 that is used for ordinary photography:

- UltraTrack: the user says that it focuses much better and faster. In AF-S the square stays on the subject while the camera is turned.
- The choices are remembered after switching off, and Fujifilm's own firmware starts with the settings as before.
- Bad pixels in video, filmed with the lens cap on: Full HD had 19 fixed spots before and 2 after, and in 4K none of those that PIXEL MAPPING knew is left ([what was tried and what wasn't](pixels/README.md)).
- The ISO in use, the zebra stripes, the log, the warning at start and the stop at FORMAT work; all but the first are in the installation helper's cards, and in a build by hand only when named.

**What is still an experiment:** another X-T2 than that one, as it has been tried on no other so far; [Autostart](docs/sd-start.md) in the form it has here, which no camera has run; and what the table above marks as emulator only. The build and the start both check for exactly firmware 4.41. The documents say for each result whether it was seen on the camera, in the emulator or in a simulator.

## What you need

- An X-T2 with firmware 4.41, and a card of 32 GB or less for the start.
- **Your own copy of Fujifilm's update file for 4.41**, `FWUP0010.DAT`, from Fujifilm's web site. It is not here, and neither is any other firmware code. Its sha256 has to be
  `dd02ec5a862cf0e6f03a519a600ed99435efa442848249945b13ca6d78fabb25`
- Linux with `podman` (the compiler runs in a container) and Python 3 with `numpy`, `unicorn`, `capstone` and `pytest`.

**Don't pass on the files you build:** `ffboot.bin` and `ffsys.bin` hold parts of Fujifilm's code.

## Build

```sh
mkdir -p firmware/4.41 && cp /where/it/is/FWUP0010.DAT firmware/4.41/
python3 -m venv work/venv && work/venv/bin/pip install numpy unicorn capstone pytest
work/venv/bin/python tools/unpack.py    # the parts of the update that build and tests read, into work/
export LONG_FILE=1                      # the ordinary build: a file of 256 KB, with room for more code
card/build.sh                           # the start from the card
all/build.sh locked                     # with the write lock, for the first tries: work/all-locked-long/
all/build.sh                            # without it, for normal use: work/all-long/
```

Without `LONG_FILE=1` the file is 196 KB, as it was before 27 December 2026, in `work/all-locked/` and `work/all/`. It has no UltraTrack in AF-S, no repair of bad pixels in videos, no ISO in use, and not the newest changes to the tracking ([docs/room.md](docs/room.md)). In the long file `PIXELS=0` before `all/build.sh` leaves that repair out, and `MODS=` the ISO in use (then into `work/all-plain-long/`).

**With zebra stripes, the log and the warning at start**, none of them in the ordinary build (what they do: [docs/zebra.md](docs/zebra.md), [docs/card-log.md](docs/card-log.md), [docs/start-warning.md](docs/start-warning.md)):

```sh
MODS="iso highlight zebra log startwarn formatguard wifi" LONG_FILE=1 all/build.sh locked      # work/all-locked-highlight-zebra-log-warn-format-wifi-long/
MODS="iso highlight zebra log startwarn formatguard wifi" LONG_FILE=1 all/build.sh             # work/all-highlight-zebra-log-warn-format-wifi-long/
```

The card gets the files of that folder then. Leave words out from the end for less: without `wifi` there is no [answer to the freeze over Wi-Fi](docs/wifi-freeze.md) and no [shorter wait](docs/wifi-speed.md) (`WIFI_SPEED=0` leaves out the wait alone), without `formatguard` no [stop at FORMAT](docs/format-guard.md), then the warning at start, the log and the stripes. The installation helper makes its cards from this build, with all of them.

### Which build

| | `work/all-locked-long/` | `work/all-long/` |
|---|---|---|
| for | the first tries on your camera | normal use, when the locked one has behaved well for you |
| what you set (tracking, AF mode, everything else) | gone after switching off | remembered, as always |
| name in the AF MODE list | ULTRATRACK TEST | ULTRATRACK |
| if something of ours goes wrong | most of it is gone with the battery out | wrong settings can be stored; the camera's own menu resets usually help |

The tracking is the same in both: only the lock differs. Without the lock, if the camera freezes, take the battery out instead of switching off, so that nothing is stored.

### The write lock

In the locked build the firmware's four functions that erase and write flash (settings, counters, error log, firmware blocks) do nothing and report success. The change is made before the firmware starts. So what you set is gone after a restart. The limits of it:

- **It can be taken back.** If a part of the firmware that is loaded later is not as expected, or its loading fails, all our changes are undone, the lock too, and the camera runs on as the ordinary firmware that writes as always. The AF MODE list tells: ULTRATRACK TEST means locked. Without the word TEST nothing is locked.
- It is not there in a normal start either, which is what you get with the wrong keys.
- It covers these four functions, not every way to change something: the date and a few bytes of the settings are in the power chip and are still written.
- It has been checked in the emulator, not by reading the flash of a real camera.

More in [docs/port.md](docs/port.md).

## Tests

```sh
export OPENBLAS_NUM_THREADS=1
afmode/build.sh; menu/build.sh; arm/build.sh; ultratrack/follow/build.sh; ultratrack/square/build.sh
export ALL_BUILT=$PWD/work/all-locked-long   # with LONG_FILE=1 from above; the tests of the whole file run on the locked build
work/venv/bin/python -m pytest -q tests/test_card.py tests/test_all.py tests/test_movie_limit.py tests/test_menu.py tests/test_folder.py tests/test_iso.py afmode
```

For work on a change `tools/check` does the builds and the tests that the change needs, several at once ([docs/checking.md](docs/checking.md)). `tools/map ADDRESS` says what is known here about a place in the firmware, and `tools/find-setting` finds in the emulator where a setting is kept ([docs/tool-map.md](docs/tool-map.md)).

More in [docs/testing.md](docs/testing.md). What was known about the ways to run changed code before the first start: [docs/loading.md](docs/loading.md). The emulator of the whole camera is a project of others: clone [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools) at commit `4295e16b003abc900b50e328d5daedc26a1e93be` into `ref/openfugaku_openfugaku-tools`, then `emulator/build.sh` and `emulator/build-python.sh`.

## Start it on the camera

Read [docs/card-test.md](docs/card-test.md) first, above all "What can go wrong".

Before the first start, optional but wise: write down your settings, C1 to C7 too, and set the language to English, auto power-off to OFF. Hold DISP/BACK while switching on to see the version: only 4.41 starts. A full battery, and no USB cable.

1. Format a spare card in the camera, in slot 1. Copy `ffboot.bin`, `ffsys.bin` and `SHA256SUMS` from `work/all-locked-long/` (later `work/all-long/`) to its top folder, and check them there with `sha256sum -c SHA256SUMS`.
   **Only if [Autostart](docs/sd-start.md) is installed:** the card needs a third file, `FFAUTO.BIN`, and it has to belong to this very `ffboot.bin`. `python3 card/folder.py make work/all-long FOLDER` makes the three as one set, for a new folder; `python3 card/folder.py check` with the card's folder says afterwards whether they belong together. With the start file of another version Fujifilm's own firmware starts.
2. Camera off, card in slot 1. (If it then starts normally in spite of the keys: battery out and in again, and once more.)
3. Press in and hold the **rear** dial, hold **Fn1**, and switch on. Hold for about 2 seconds. (With the front dial the camera tried started normally.)
4. Focus switch to C, MENU, AF MODE: the list has ULTRATRACK TEST (ULTRATRACK without the lock). If neither is there, the camera runs its ordinary firmware: a normal start, or our changes were taken back.
5. This start has to be made with the keys each time. Switched on without them, the camera runs Fujifilm's firmware, also with the card in.

Dark or frozen: battery out, card out. Never leave a frozen camera alone or towards the sun, and never use PIXEL MAPPING or start a firmware update with this card in it. To end: off, battery out, card out.

## Folders

| | |
|---|---|
| `ultratrack/` | the tracking: `follow/` (both trackings and the focus at the side, in C), `square/` (the square on the screen), `sim/` (the simulator: Fujifilm's tracking code run in Unicorn, drawn scenes, and in `sim/rebuild/` UltraTrack in Python, which the C code has to equal), `scene/` (rendered scenes and photographs, fetched, not included), `emulator/`, `tests/`, `docs/` |
| `card/`, `all/` | the start from the card; everything joined into one file, the table of changed words, the write lock; `card/folder.py`: the files for a card as one set |
| `sdstart/` | Autostart: the starter in flash, the cards that back up, rescue, check, install and remove. Under GPL-2.0 |
| `helper/` | the installation helper: makes the card for the start with the buttons, in the browser; and, as a part of its own, leads through the start without them |
| `menu/`, `afmode/` | the entry in the camera's menu; the AF mode for S and C |
| `store/`, `room/` | what the camera stores, and which memory is free |
| `arm/` | an early version of the movement prediction, still used by tests |
| `emulator/` | scripts for the emulator of the whole camera, and our patches to it |
| `mods/` | small changes in a form that can be taken elsewhere, one folder each ([docs/mods.md](docs/mods.md)): `iso/`, the ISO in use; `highlight/`, what will be full in the raw file; `zebra/`, the stripes; `log/`, the log on the card; `startwarn/`, the warning at start; `formatguard/`, the stop at FORMAT; `wifi/` and `wifispeed/`, the pictures over Wi-Fi |
| `log/` | `read_state.py`: what the log on the card says, in plain words |
| `pixels/` | the bad pixels in videos: the code, its tests and the study |
| `measure/`, `face-detection/`, `boot-rom/` | the measuring build and the other studies, see the top |
| `tests/`, `tools/`, `docs/` | of everything that is not only the tracking's. For developers: `tools/check`, the tests that a change needs; `tools/map`, the map of the firmware; `tools/find-setting` |

## Thanks to

- **[FujiMod](https://fujimod.com), for the work they have put into SD boot.** Our Autostart builds on it: the idea, the way through block 0, the reading of the card and the form of `FFAUTO.BIN`. What is different in ours is in [docs/sd-start.md](docs/sd-start.md). The idea for the longer recording came from a note of theirs, too, and their work first pointed us to the place where [the zebra stripes](docs/zebra.md) are drawn; the code of the stripes is our own. Their public tools are [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools).
- [xt2-fx-secondary-menu](https://github.com/wyjyyayy/xt2-fx-secondary-menu): the way we start, that is the camera's own firmware from its own flash with a small change in memory; the place in memory for our code, and the sum of `ffsys.bin`.
- [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools): the emulator of the whole camera, which the results marked [E] in `docs/` rest on, and facts about the start from a card, the flash and the service mode.
- [fuji-xe3-custom](https://github.com/nstarinsky/fuji-xe3-custom): the start with the rear dial and Fn1, found on the X-E3.

Facts were taken from them, and the patches in `emulator/patches/` change the emulator.

## Licence

Everything we wrote is under the MIT licence, see `LICENSE`. **Two folders and one file are not:** `sdstart/`, Autostart, takes its idea and the order of its steps from FujiMod's SD boot, and is under the GNU GPL version 2 like their public tools (`sdstart/LICENSE.md`, full text in `sdstart/GPL-2.txt`). `card/folder.py` writes the same start file and is under that licence too. The patches in `emulator/patches/` quote lines of [openfugaku-tools](https://github.com/openfugaku/openfugaku-tools), which is under the GNU GPL version 2, so they are under that licence too (`emulator/patches/LICENSE.md`, full text in `emulator/patches/GPL-2.txt`). And nothing here gives you any right to Fujifilm's firmware. Pictures and models that `ultratrack/scene/fetch_*.py` download are CC0, from Poly Haven and Blender; the photograph in the animation is Poly Haven's "Cambridge".
