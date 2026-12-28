# One command for the tests

`tools/check` builds what is needed, runs the tests that a change can have touched, several at a time, and says at the end what failed and how to run only that again. It ends with 0 only when all is good. It can be started from a distrobox too.

**What it needs:** Linux with `podman`, `git`, `gcc` and `bwrap` (bubblewrap), Python 3.11 or newer, and what the [README](../README.md) names under "What you need" and does up to `card/build.sh`: Fujifilm's update file, `work/venv`, and the unpacked firmware in `work/`. It makes all other builds itself. For the camera scenes also the emulator (`emulator/build-python.sh`); without it they are said to have failed, and the tests run all the same. Tests that need photographs or memory from the emulator say so and are counted as skipped ([testing.md](testing.md)).

    tools/check                        what is touched by the changes since main, committed or not
    tools/check --list                 only shows what would run, and why
    tools/check test_iso test_menu     these files; a single test: its whole id
    tools/check --fresh --all          everything, trusting no earlier result
    tools/check --root ../other ...      another worktree, with the tool of this one
    tools/check --build 'MODS="iso" LONG_FILE=1 locked'      that build of all/build.sh as well, and the tests of a build on it
    INTO=try-1 LONG_FILE=1 tools/check                       the same, and when all is good the build is copied to work/try-1/
    tools/check --camera work/try-1/all-long                 every camera scene on that file, before it goes to a camera

**Before a merge, and before a build for the camera: `tools/check --fresh --all`.** `--all` runs every camera scene too, on a build of its own. **On the file that goes to the camera: `tools/check --camera FOLDER`** after it. `store/try_store.py` ([testing.md](testing.md)) is not part of either.

- `--jobs N`: how many at once, five eighths of the computer's threads if not given; nothing is started while less than 6 GB of memory are free (`--memory`). All of it runs at the lowest priority.
- **Its own copy.** The files are copied as they are at the start to `work/tool-check/trees/NAME/`, with builds of their own. So you can go on editing and building during a run, and two worktrees can be checked at once. Two checks of one worktree wait for each other. No `work/all*` of yours is read or changed: a test that needs a build which `tools/check.toml` does not make fails as "skipped".
- **Parts.** A slow file runs in several processes, its tests shared out by the time they took before. All ids are compared at the end: a test that fell between the parts is a failure.

## What a change touches

Each run writes down every file it opens or asks for, every folder it lists, every module it loads and every program it starts (`tools/checking/watch.py`). Nothing is guessed from names. Python's own worker processes are started by `fork`, so that theirs are seen as well; one that asks for another way counts as reading every file.

- On main itself, or a branch with nothing committed yet, there is no change to go by: everything runs that has no good result with the files as they are now, builds included.
- A changed file runs all that used it last time. A changed source runs the tests that read a build made of it.
- What a started program reads is not seen. Then a compiler counts as reading the whole folder, and any other program as reading every file of the project; of `work/`, `firmware/` and `ref/` the files that its arguments name.
- A file that nobody has used and that is no document: everything runs. The exception is a Python program whose name stands in no other file of code; it is named under "no check covers", as is a mod that no build takes. Such a file counts on main too: a result is good only with the same contents of it.
- What is left out is counted, `--list` names it with the reason.

## The camera scenes

A scene of `ultratrack/emulator/guide.sh` runs the whole firmware with ours in the emulator, presses the buttons and judges what happens. An ordinary run takes those that a change can touch, on the first build under `[scenes]` in `tools/check.toml`.

- **By what they ran.** `tools/checking/scenes.json`, which `tools/check --record` writes, has, for each scene, the functions of ours that it entered (hooks in the firmware lead to these) and the scripts it opened, and what every file was like then. What counts as changed is what differs from *that*, not from main: a scene that entered nothing of it does what it did.
- A changed `.c` or `.S` runs the scenes that entered one of its functions, a script those that opened it. **Everything else runs all scenes**: headers, linker and build scripts, a file with data that others use, one whose functions are all built into others, a new or removed file, the emulator's patches. What was chosen, by which file, and what was left out is written.
- `tools/check --record` writes the file, with stops at the entries of our functions. Do it after a merge that changed the code: until then what has been merged since counts as changed.
- A scene that was good is not run again for the same bytes of the build, the same scripts and the same emulator.
- **`--camera FOLDER`**: every scene, nothing remembered, on the file in that folder, whose sum is printed before and looked at again after. `ultratrack/emulator/guide.sh` itself judges each scene, with Fujifilm's firmware alone where one is wrong. What each did: `work/tool-check/camera/WORKTREE/`. The scenes are those of the worktree it is started in; `--root WORKTREE` names the one the build is from. Without it nothing is run if another worktree has scenes that this one lacks, and never if the build's mods (`mod-sources.sha256`) are not those of the worktree.
- `EMULATOR=FOLDER` in front: an emulator built there (`emulator/build-python.sh` with the same variable), when this checkout has other patches than the one in `work/`. `EMULATOR_IMAGE=NAME`: another name for the container image than `localhost/fuji-emulator`. `lib_native.so.patches` beside the module says which patches are in it, written when its build has ended; another sum, or none, and nothing is run.

Known: a scene that a change makes *reach* new code is found, as it entered the changed code first. A change of the timing alone, by code that the scene never enters, can't happen; one by the length of the code only moves addresses.

## What is remembered

What passed is not run again while everything it depends on is the same: the files above by their contents, the builds it read, its variables, Python and its packages, the compiler, the emulator's image, and the tool itself. Another worktree with the same files has the same results. Never remembered: a failure, a run that was stopped or died, a run during which one of its files outside of the copy was written. It lies in `work/tool-check/memory/` and can be deleted at any time.

It can't see a file that a C library opens by itself (those of the emulator are named in `tools/check.toml`), a file in `work/`, `firmware/` or `ref/` that a started program opens without its name in the arguments (one in a folder that is named, or after a `cd` in a line for the shell), or a test that depends on the clock or on luck. That is what `--fresh` is for.

## To add something

- A test file is found by its name, `test_*.py`. If it needs a variable or runs on several builds: `[[tests]]` in `tools/check.toml`.
- A new build: `[[build]]`. A program that ends with 0 when all is good, also in the emulator: `[[run]]`.
- A test must not write to a fixed place in `work/`. A test with a fixed name in `/tmp` belongs in `own_tmp` in `tools/check.toml`; podman can't be reached from it.

`tests/test_check.py` tests the tool on a small project of its own.
