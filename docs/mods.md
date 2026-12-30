# How a small change is made here: a mod

For small changes that others may want to take into a build of their own: the same source file in both. The first one is `mods/iso/` ([iso-in-use.md](iso-in-use.md)); `mods/highlight/` ([highlight-warning.md](highlight-warning.md)), `mods/zebra/` ([zebra.md](zebra.md)), `mods/log/` ([card-log.md](card-log.md)) and `mods/startwarn/` ([start-warning.md](start-warning.md)) are only built when they are named. Older parts (`menu/`, `ultratrack/`, `afmode/`) stay as they are.

## What stands in which file
| file | what | may not |
|---|---|---|
| `mods/NAME/NAME.h`, `NAME.c` | the logic: values in, a decision out. Plain C, its state in a struct that the caller owns | know an address, a register, a camera, a firmware name; draw, wait, allocate; call anything but functions it is handed |
| `mods/NAME/test.c` | its tests, on the PC: `cc NAME.c test.c && ./a.out` | need the firmware |
| `mods/NAME/xt2-441.json` | the facts about one camera and firmware: each hook with its stock words, the firmware's functions, numbers and how values are coded, each with a line on what it is | hold code or choices of ours |
| `mods/NAME/ours.c`, `ours.ld` | the layer for our own build: reads the firmware's data, checks it, calls the logic, calls the firmware. And its place in our file | hold logic worth testing by itself |
| `mods/hooks.py` | from the facts: `facts.h`, the hooks' code, the changed words | |

- **Two kinds of hook**, since the first mod needed two: `call` (a call of the firmware goes to `on_NAME`, which calls the original itself) and `entry` (the start of a function; `on_NAME` gives 0 to let the original go on; its first two words are run elsewhere then, so `mods/hooks.py` refuses any that jump, use pc, or are of a kind it does not know). Add another when a mod needs it. A mod that needs a place another one has too can stand in for it: `"instead"` in its facts names the changes of the other that are left out then (`startwarn` for the menu row of `log`). And `words`: words of the firmware's tables, such as a row in a menu's list.
- **Stock words:** `all/files.py` compares each with the official firmware and does not build if one differs. The camera compares them again at the start, and leaves everything as it was if one does.
- **Building:** `LONG_FILE=1 all/build.sh` puts in every mod named there (`MODS`, `iso` if not said); `MODS= LONG_FILE=1 all/build.sh` leaves them out, into `work/all-plain-long/`. `MODS="iso highlight zebra log"` has all four, into `work/all-highlight-zebra-log-long/`; without the last, or the last two, it works too, but `log` needs the other three and `zebra` needs `highlight`; and `startwarn` may stand behind all four (`-warn` in the folder's name); and `formatguard` behind that (`-format`, [format-guard.md](format-guard.md)); and `wifi`, last with any of them (`-wifi`, [wifi-freeze.md](wifi-freeze.md)), with the one changed word of `wifispeed` ([wifi-speed.md](wifi-speed.md)) unless `WIFI_SPEED=0`; `all/build.sh` refuses anything else. The short file never has them.
- **A new mod:** its name in `all/build.sh` (`MODS`) and `all/files.py` (`MODS`), its place in front of the last one (now `mods/wifi/`: code before `0x33b00`; the working memory is full there, see [room.md](room.md)). The follower's region ends where the first mod behind it begins (`mods/formatguard/` lies in front of all else, [room.md](room.md)); an overlap with anything else stops the build.

## In a layer
- Know which task and core runs each hook, and say it in the file. State has one writer.
- Every pointer and value from the firmware is checked first: 0, out of range, old. Then the original's own behaviour is what remains.
- No waiting, nothing stored in flash or settings, no writes outside of the mod's own memory but where the original itself writes at that moment.

## What a layer for another build has to provide
For `iso`, and in the same way for others:
- a call of `iso_read` for each reading of the automatic exposure, with the sensitivity in 1/100 stop, whether it is fixed, and a clock in ms; if it gives 1, the item is drawn again
- a call of `iso_show` where the text of the item is made; 0 means the original goes on
- the function from sensitivity to the number shown (the firmware's own, limited to its table)
- 20 bytes of memory, 0 at the start
- its own hooks and its own check of the stock words. The facts file can be read by it, or serve as the list to copy from.

## The gate: before it goes on a camera, or elsewhere
1. The logic's tests and the hooks' tests pass, and were seen to fail without the mod.
2. The whole emulated camera, next to Fujifilm's own firmware, in all that a user will do with it.
3. Without the mod the built file is the same, byte for byte.
4. Someone else reads the change, and what [testing.md](testing.md) asks for before a build goes to a camera.
5. It works on a camera, on ordinary days of use.
6. A list of what was not tried goes with it.

1 to 4 before the first camera, all six before it goes elsewhere. `iso` has 1 to 4 and 6, and has just begun with 5. `highlight`, `zebra` and `log` have had two days on one camera, `startwarn` one, with 2 seconds in place of 4.
