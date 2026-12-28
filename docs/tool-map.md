# The firmware map and the setting finder

## `tools/map`: what do we know about this address or word?
Reads all documents here, `mods/*/*.json`, the linker scripts, our C, assembler and Python each time (under 0.1 s; the index is in `work/tool-map/cache/`), so there is no list to keep up to date. It needs Python only: no container and no firmware. `helper/` is left out, and so is this page, whose addresses are examples.

| | |
|---|---|
| `tools/map 0x10cd5e0` | what it is (function, data, register, hook, our memory), its names, which parts of our code have it, and each place that says something about it, with how sure that place is |
| `tools/map 0x10cd692` | an address nobody wrote down: what it is a part of (`+0xb2` of `SETTINGS`), and the nearest known ones |
| `tools/map write lock` | lines with all these words, the best first |
| `tools/map --near 0x189d91c` | the known addresses around it |
| `tools/map --code 0x189d91c` | also callers, callees and the first lines of the function (`tools/fn.py`). This, and "function" in the other answers, needs Fujifilm's code decompiled into `work/c/` on your own computer (`tools/ghidra/run.sh`); without it the rest works as before |
| `tools/map --room [BUILD]` | code and memory given, used and free for each part, and the changed places in the firmware, from the files of a build. Without BUILD: the newest with the mods of this checkout; it says which. Room that a mod has on another branch stands there as TAKEN; work that is not committed, or in no mod, is not seen |

`--all`: no limit; `-n 20`; `--also BRANCH`: the pages and code of that branch too.
- **How sure** is the mark of the page itself (`[E] seen in the emulator`), in its own words. "not marked how sure" means just that. The nearest mark behind the address in the same sentence counts. Without one, a mark that ends the paragraph is shown as "mark of the paragraph": it may be meant for that sentence only, open the place.
- **Places that disagree** are all shown, the names with "different names".
- Whether something is the start of a function comes from the decompiled code (`tools/cq.py`); "in or behind function" is only its place.
- Instructions as numbers (0x10000000 to 0xefffffff in code) are left out.

## `tools/find-setting`: where is a setting kept, and which code obeys it?
Runs the original firmware in the emulator, chooses each value in mixed order as by hand (some twice in a row), takes a picture of the first 64 MB of memory each time, and keeps the bytes that got the same value again each time. Counters, clocks and what goes to and fro drop out. It needs the emulator of the whole camera (`emulator/build-python.sh`, [testing.md](testing.md)) and Fujifilm's update file. Lowest priority, one emulator at a time; what it writes is in `work/tool-map/find/`.

    tools/find-setting --open "menu left right down right" --names FINE,NORMAL,FINE+RAW,NORMAL+RAW,RAW
    tools/find-setting --last --has 0x10cd692          # the last result again, only the kinds with this byte
    tools/find-setting --value S=switch:S --value C=switch:C --value M=switch:M
    ... --has 0x10cd692 --decides photo                # which of the places with this code does the photo obey?
    ... --at 0x10cd692 --readers photo                 # no search: who reads this byte, where it is copied to, who reads the copy

- `--open`: the keys from the shooting view to the list of values. The second time the menu's cursor stands elsewhere; the tool finds the shorter way itself. Without arguments: all options.
- **Kinds:** bytes with the same code for each value stand together, small numbers first. A setting is usually in several kinds: its number, and answers such as "RAW yes or no" (+0xb2 of `0x10cd5e0`). Many kinds at the end are pictures and texts on the screen.
- **Proof on known answers:** IMAGE QUALITY gives `0x10cd692` and its copy `0x10cf632`, +0x1fa0; AF MODE gives `0x10cd685` (+0xa5), its copy, and `0x119f2bc`. AF MODE was known before, in another way ([menu.md](menu.md)).
- **How long:** a search with 5 values 2 minutes, 3 values with `--decides photo` 5 minutes, `--readers photo` 2 1/2 minutes for each step of copies on a computer with 16 threads, busy with other work (the emulator is about 20 times slower while a byte is watched, more when much used memory lies beside it: one such run was not done after 5 minutes). `WALL_SECONDS` is the limit, 1200 unless given.

**What it does not show**
- Records that are written by turns can be missed when each gets a value too seldom ("late"): `--rounds 6`.
- With two values only, chance finds are more likely: take three or more, or more rounds.
- Copies by DMA or into memory above 64 MB (`--range`) are not seen; copies only made during a photo: `--when half` or `--when photo`. "nobody" under `--readers` means only that no code read it in this action.
- `--decides` looks only at which files are on the card. A byte that decides may need others to fit: a missing file is not a safe way to switch something.
- All of it is the emulator, not a camera.
