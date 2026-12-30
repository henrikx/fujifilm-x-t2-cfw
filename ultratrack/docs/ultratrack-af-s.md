# UltraTrack in AF-S: the focus point follows while the focus is locked (X-T2 4.41, 2026-12-27)

**[R]** read, **[E]** run in the full emulator, **[I]** concluded, **[A]** assumed. The study came first (sections 1 to 6), then the code (this section and the next).

**It runs on the camera tried since 27 December 2026**, one X-T2 with 4.41: a short try of UltraTrack in AF-S works there, since 28 December also a half press while AF-ON holds (section 5), and since 29 December a press again right after recomposing, in a build that also has other changes. All else on this page comes from the emulator. Not shown on a camera yet: holding it upright with STORE AF MODE BY ORIENTATION, the different displays, and the rest of "Only the camera can show" below.

## In short

**AF-S ON RELEASE** says what happens when you let go after following a subject. It is in the menu under AF/MF SETTING, on the last page, **ULTRATRACK** (long file only).

| choice | when you let go |
|---|---|
| **MOVE POINT** (default) | the focus point moves to where the subject is; nothing is focused |
| **MOVE + FOCUS** | the point moves, and the camera focuses there (after AF-ON, and after a half press alone; not after a half press with a picture) |
| **FOCUS + RETURN** | AF-ON focuses; when you let go, the camera focuses once at the subject and the point is back at once. The shutter only takes the picture. Found: the frame at your own point is green for half a second. Not found: our square is red for a second where it searched |

**The colours of the square:** green, followed and in focus; orange, waiting or searching for focus; red, AF-S gave up; white, the subject is not seen.

Focusing on letting go works with SHUTTER AF on or off, and also when the square is white: then where it last stood, which can be the background.

These fixes (the result of FOCUS + RETURN, the white square and AE-L below) work on one X-T2 (30 December 2026).

**Good to know**
- With FOCUS + RETURN the shutter never focuses in AF-S, though the menu may say SHUTTER AF ON. Focus with AF-ON (assign it to a button).
- With face detection on and a face found, UltraTrack doesn't follow in AF-S; with SHUTTER AF ON the shutter still focuses on the face.
- With AE-L on, the point moves when you let go as without it, and the locked exposure stays.

**AF-L:** letting go of AF-ON or the half press ends the tracking also while AF-L is on. The focus stays locked, and the point moves to the subject.

**Known limits**
- A full press within about 0.2 s of letting AF-ON go can give no picture, with this function off too.
- Three very fast full presses in a row with MOVE + FOCUS can give one picture fewer.
- Bracketing and sleep have not been tried with FOCUS + RETURN.
- Tried on one camera only.

## Answer
- **It works in the emulator** [E]: focus with half press or AF-ON in AF-S single point, recompose, our square stays on the subject, the lens gets no order; on letting go the focus point is moved to the subject and the next focus is made there.
- **Only in builds with the long file** (`LONG_FILE=1`), and off until **ULTRATRACK (AF-S)** is chosen in the AF MODE list. Without the long file `ffboot.bin` is byte for byte what it was before.
- The lock is not one word but three holders: half press, AF-ON, AF-L. AF-L may take a lock over; AF-L pressed alone, without focusing, starts nothing.
- The point is moved once, on letting go, by the focus lever's own event. Subject lost: to where the square last stood.

## What was built
`ultratrack/follow/single.c`, all of it behind `#if SINGLE`. Which task calls what:

| task | hook | what |
|---|---|---|
| AF | `on_result()`, and two more callers of the result, `0x176e144` and `0x1771c00` (`on_single_result()`) | "in focus", request of kind 0 or 10, AF-S single point (`0x119f2bc` = 2), chosen, no movie, no face the focus was given (`0x1daea7c`), not magnified (`0x119f785` = 0), something held: `0x18879d0` starts the follower at the point. In the emulator the results of AF-S come through `0x176e144` |
| AF | `0x178dfb0`, `0x1754364`: `bl 0x17b059c`, the end of the lock (`on_end()`) | as ever, also while AF-L is on (since 2026-12-29); notes when |
| recording side | `0x163fe00` (`on_ask()`), `0x1640004` (`on_no_focus()`), `0x1730030` (`on_send()`) | a half press while AF-ON holds the focus only meters, its pictures too (section 5) |
| follower | `begin()`, after a frame | the kind of message is set to 2; first and last place of the square are kept |
| ui | `0x24f8f90`, the frame of the focus point (`hook_frame` in `ultratrack/square/`) | our square instead of it, kinds 2 and 3; and `single_tick()` |
| ui | `0x24c0378`, before any screen is drawn (`hook_screen`) | `single_tick()` too: with INFO OFF and the information display no frame is drawn at rest. Only for the numbers of the shooting views |
| menus | `0x144de5c`, is the lever on? (`on_lever()`) | yes for our event, which carries the mark 0x5afe (read at `0x120d8a4`); for the real lever as set |
| menus | `0x14e2d24`, `0x14fca00`, the press is sent on (`on_half()`, `on_button()`) | a press before the point has moved, below |
| menus | `0x154f9d8`, where does the point go? (`on_place()`) | for our event: the nearest point to the subject, of 325 or 91 as set, then the firmware's own limits for the frame's size |

- **`single_tick()` does the end:** when the follower has stopped and the square was more than 11 pixels (half a step) from where it started, send the event; again every 100 ms, 10 times at most, nothing later than 5 s after letting go (playback, menu), nothing if you moved the point yourself, turned the switch or changed the mode. **One move per release**: the first answer ends it.
- **What the firmware doesn't end, `end_ours()` does**, whatever is drawn, playback and menus too: a lock that AF-L had taken over; a follower whose start came to the frame task after the button was let go (the firmware's end finds nothing running then), stopped 200 ms after the end, and again every 200 ms if it still runs. If nothing was drawn while AF-L was let go, the 5 s count from when it was last seen to hold: rather no move than a late one.
- **A half press while AF-ON holds the focus, with SHUTTER AF on, does not focus** (2026-12-28, after a try on the camera: the square jumped back to the focus point). Metering, exposure lock and pictures as ever. The rule for letting go: **the lock ends with the last button.** Shutter first: AF-ON holds on, and he can press again as often as he likes. AF-ON first: the half press holds the focus and the square until it is let go, and can still take pictures. Then one move of the point, as after any lock. Details: section 5.
- **The magnified view** (`0x119f785`, 0 at rest, 3 magnified): nothing starts in it, a move that waits is dropped, and magnified during a lock the follower stops and the point stays.
- **A burst ends the follower:** it is started again at the last place, at most every 300 ms, while something is held.
- **The choice** is a byte of the stored settings, +0xd02: 1 = ours in AF-S, anything else plain single point. The rest of the firmware sees single point. Copies: `0x119357e` in use, `0x1194ca2` confirmed, `0x122134e` for flash; whoever writes it by hand writes all three. AF-C has its own byte, +0xd00.
- **The name fits everywhere** it is shown (MENU list, function button's list, title in the Q menu; looked at in screenshots). In AF-C it stays ULTRATRACK.
- **Room, long build:** follower 54,060 of 114,168 bytes (992 of them for the quick press), `menu/` 744 of 864, `ultratrack/square/` 616 of 640, table of changes 1,392 of 1,792.

### Stored
`ALL_BUILT=work/all-long emulator/python.sh store/try_store.py single`, on the build without the write lock [E]: chosen, switched off and on twice; Fujifilm's firmware with the byte stored, its settings changed and stored, and ours again; single point chosen again; C1 saved by the menu and C2 and C1 called, switched off and on; 2, 0x80 and 0xff in the byte. No reset, no failed check, the choice kept, C1 to C7 don't hold it, any other value is plain single point until it is chosen anew. In each a half press shows whether ours starts.

### Shown in the emulator, build locked-long
`JOBS=1 ultratrack/emulator/guide.sh locked-long` runs these with all others; `ultratrack/emulator/single.py` has them. That a measurement succeeds is made up, the pictures too. In each: no request and no order to the lens during the lock, the square within 16 pixels of the subject, the point on the nearest focus point, one move, no flash command.

| scene | what |
|---|---|
| `af_s_turns` | five presses, each from the point the last one left |
| `af_s_af_on` | AF-ON; half presses while it holds, short and long, letting go in both orders and at once: no focusing, the square stays and stays green |
| `af_s_af_on_photo` | the same with pictures: full press straight through, from the half press, after AF-ON was let go, bursts; priority on FOCUS and RELEASE |
| `af_s_af_on_fails` | AF-ON finds no focus: a half press focuses as ever, also when the AF-ON before had found it |
| `af_s_af_l` | the button let go with AF-L on: ours ends, the point moves at once, the focus stays locked, nothing to the lens then or when AF-L is let go; with MOVE + FOCUS too |
| `af_s_ae_l` | AE-L on, SPOT and INTERLOCK SPOT AE: the point moves, ours focuses, also with AF-L too (only the move) and with FOCUS + RETURN; the exposure of live view and picture stays the locked one, and goes with the point without AE-L |
| `af_s_short`, `af_s_full` | let go while it searches, very short presses; full press at once, picture in the lock, burst |
| `af_s_menus`, `af_s_displays` | playback and menu in the lock and right after it; all four displays |
| `af_s_lever`, `af_s_switch` | the lever in the lock (Fujifilm does nothing either); the focus switch turned in the lock; S, C, S |
| `af_s_again` | pressed again 0 to 60 ms after the point has moved ([point-press.md](study/point-press.md)) |
| `af_s_quick`, `af_s_quick_on` | pressed again 20 to 300 ms after letting go, half press and AF-ON, and the one after the other |
| `af_s_quick_more` | three presses in a row, the second very short; not recomposed; full press; no focus found; the lever between |
| `af_s_grid`, `af_s_large` | 325 and 91 points, beyond the outermost ones; the largest frame |
| `af_s_and_c` | AF-C starts at the moved point, and never moves it |
| `af_s_menu`, `af_s_names` | off until chosen, off again with SINGLE POINT; the names |
| `af_s_kept` | the button let go with AF-L on, then playback or the menu at once, AF-L let go there: nothing runs there, no move long after |
| `af_s_page` | the page ULTRATRACK: each value, BACK, and out of it from the page and the list with half press, PLAY, MENU, AF-L, the focus switch, Q and BACK; the camera takes a press after each |
| `af_s_focus_off` | SHUTTER AF OFF by the camera's menu: ours focuses with MOVE + FOCUS and FOCUS + RETURN, his half press doesn't; a picture |
| `af_s_focus_return` | FOCUS + RETURN: ours focuses at the subject and the point is back; the shutter never focuses and always takes its picture: before AF-ON, after ours, while ours searches, no focus found, priority on FOCUS and RELEASE, under AF-ON, a burst; the menus' point is never moved; with MOVE + FOCUS it focuses again |
| `af_s_focus_lost` | MOVE + FOCUS and FOCUS + RETURN with a white square: the camera focuses once where the square last stood, found or not |
| `af_s_focus_shown` | FOCUS + RETURN, what each drawing shows after ours: green for half a second at his own point, red for a second where it searched; a half press, a full press and AF-ON 0.25 s after ours end it at the next drawing and are as quick as 2.5 s after ours |
| `af_s_focus`, `_half`, `_on`, `_full` | MOVE + FOCUS, after AF-ON and after a half press alone, not after a full press; then a half press, AF-ON or a full press 40 to 600 ms after letting go: his counts, a picture each time. These and the next do nothing in a build without it |
| `af_s_focus_play`, `_switch`, `_keys` | playback, menu, focus switch, dials and keys 5 to 160 ms after our press |
| `af_s_magnified` | magnified during the lock with half press and with AF-L; a press in the magnified view |
| `af_s_lost`, `af_s_movie`, `af_s_faces` | subject gone; nothing of ours in a movie; face detection |

Unit tests: `ultratrack/tests/test_single.py`, `tests/test_menu_single.py`; `SQUARE_BIN=work/all-locked-long/square.bin pytest ultratrack/tests/test_square.py` for the frame.

### AF-S ON RELEASE (2026-12-29)
The page ULTRATRACK (`menu.md`), settings +0xd03, `ON_RELEASE` in `ultratrack/follow/single.c`. 0 and anything unknown is MOVE POINT, as before; in it the only change is AF-L, below.
- **MOVE + FOCUS (2)** (0 in `FOCUS_AT_RELEASE` in `ultratrack/follow/single.c` and in `HIGHEST` in `menu/page.S` leave it and FOCUS + RETURN out; `HIGHEST` 2 only the latter): when a lock that AF-ON or a half press began has ended, the point has moved and nothing is held, we press the half button ourselves (`press_ours()`), and let go 100 ms after the result, 4 s at the latest. The menus know nothing of it. The point not moved, as the subject is already there: it focuses too. **Also with a white square** (2026-12-30; until then the subject had to be seen in the last 500 ms): where the square last stood, which can be the background; red if nothing is found there.
  - **With SHUTTER AF OFF** (2026-12-30) the parts of the request are not enough. In AF-S the menus and the recording side ask for the same with OFF as with ON (15), and **the AF task leaves the focusing out itself** [R]:
    the menu's choice (setting 0xbd, stored +0x697; in use at `0x119f7cb`) comes as +0xe0 of the recording side's settings, 0 with OFF [E], and `0xd32280` gives it to the AF task, which asks at some 30 places. For kind 0 (a half press) and 9 (between pictures) OFF means no focusing and no order to the lens (`0x17675b0`, `0x175bf44`); **kind 10, AF-ON, is excepted**.
    So `on_shutter_af()` in place of the reading at `0xd322c0` answers 1 while ours is at it (`s.ours`). Nothing is written, and his own presses get his setting. The emulated camera didn't show it, as our scenes made up each result: `af_s_focus_off` goes by the AF task's own answer, and was red without this [E].
  - **After a half press alone** (2026-12-30; before, only after AF-ON): the same rules, but not when a picture was taken in it, single or burst. The word of the picture (0x8042, 0x8046) may come after he let go: until ours is pressed it still takes the wish away, and while the camera is at the picture ours isn't pressed (`RECORDER`). After AF-ON a picture is no hindrance.
    Tried beside MOVE POINT [E]: a half press let go and a full press 40, 120, 200, 280, 360, 450 and 600 ms later, from two moments of letting go: 14 rows, the same 3 lost with both (at 40 and 120 ms, by the firmware itself), up to 0.2 s later when ours was just pressed. A full press straight through: ours doesn't start. Not tried: bursts, other keys, two presses in a row after a half press. The self-timer of 2 s after a half press: ours doesn't go out while it counts, 4 of 4 [E].
  - **Not an AF-ON of our own:** the recording side can't let one go while it searches, and what he presses then is lost. A half press can be let go at any time [E].
  - **His event ends ours first.** The recording side takes some 0.1 s to let go and loses what it is asked for until then: a press without a picture, and PLAY hung the emulated camera for good. `on_event()` at `0x1410008`, where the menus take the next event, therefore lets ours go and keeps what he does until the recording side is through (`0x1cf9b48` = 0) and the menus have had its word that the letting go was taken (0x803e with 0x20b0000), 2 s at most.
  - **From then on all he does reaches the menus as many ms late as ours kept the first of it** (0.11 to 0.14 s), with his own spacing, until he has done nothing for 0.5 s. For the menus and the camera it is as if he had begun later and ours had never been. Nothing has to be known of what the firmware does with each press. Once ours is through by itself nothing is late.
  - **Why the spacing** (2026-12-29, third round of lost pictures) [R, E]: the menus have two lists of their own. From asking for something until 0x803e comes, *whosever word it is*, all else goes into `0x120d8f0` (`0x140fd9c`, waiting while `0x1212af4` is 1). A press while AF-ON searches, a dial's setting is on its way or a picture is taken goes into `0x1212af8` and is begun with again afterwards (0x7 and 0x8 with 0x110), **but is forgotten when the button is let go before that is over**. So a full press held back alone was lost (AF-ON and a full press 14 of 21, a dial and a full press 2 of 11), a second press that wasn't as late as the first one too, and also one whose letting go wasn't.
  - **Tried and thrown away:** a queue that waits for each answer (the faults above); his event into the menus' own list until our word comes, and then all at once (nothing lost after AF-ON and dials, but the second of two presses 200 ms apart); the second press alone later, by sleeping (what the camera says waits behind it) or without its letting go.
  - **The queue is our own** (`later[]`, 40 events), not one of the menus' lists. It keeps the menus' whole event, 0x50 bytes: how far a ring was turned lies behind value and how, and with only those three an aperture ring turned right after letting go did nothing (0x4023, 0x4024, 0x200b came with 0) [E].
  - **It can't get stuck:** what waits comes out at a tick (0x8033), and the firmware sends none while another one waits (`0xcf8a18`): any tick will do, every event of any kind asks for one more, and so does the ui. Room for 40; full: the oldest goes on, so nothing overtakes. The power switch comes in its order, some 0.1 s late: before, it overtook the full press and its picture was lost.
  - **Keys that the menus make themselves** (0x2012 for the button that has AF-ON) don't wait again. They are told apart by the last message from the mailbox, which still lies where it was received (`0x1d18fb4`, only `0x15c8428` writes there, only for the menus' task) [R]: `made()`.
  - **Tried in the emulator** (`single_order.py`, 2026-12-29), full presses to the ms, MOVE POINT at the same moments beside it. AF-ON again and a full press with it, a dial's click and a full press, half and full, two presses in a row, AF-ON on Fn2, a burst, playback right after, the self-timer: **0 pictures lost that MOVE POINT takes**, 46 rows; before, the two rows that were tried again lost theirs. What MOVE POINT loses too: the second of two presses 90 ms apart, and a full press 60 to 120 ms after a short half press. Random keys (two seeds, 20 rounds): nothing out of order, doubled or held.
  - **Known: three full presses of 90 ms, 110 ms apart**, that begin 20 to 120 ms after our press. MOVE POINT takes 2 of 3 pictures; with ours it was sometimes 1 (4 of 13 runs). Our shortest sleep in the menus' task takes up to 20 ms, so an event comes out that much later than meant and a press can get as much shorter: just enough for the menus to forget one that they kept while the picture before was taken [I]. Letting events out at the nearest moment instead changed nothing for certain, and was left out.
  - `let_go_ours()` can run in the ui and the menus' task at once, a few instructions apart: letting go twice, which the recording side takes without harm [R]. Not guarded.
  - **What it costs him:** what he does within some 0.2 s of our press comes 0.11 to 0.18 s late (0.23 s once; with FOCUS + RETURN up to 0.28 s, as ours is pressed 0.15 s after letting go there and can be only just on its way), only then.
- **FOCUS + RETURN (4)** (2026-12-29; it has STAY's place): letting go AF-ON focuses once at the subject as MOVE + FOCUS does, and as soon as that is through and let go the point and the square are where he had put them, found or not. **The shutter works as with SHUTTER AF off, whatever that is set to** (2026-12-30): only AF-ON focuses, always at his own point, and ours when it is let go.
  - **How the shutter is kept from focusing:** `on_ask()` makes his half press and his pictures requests of manual focus (`shutter_only()`), the way of section 5, and the setting isn't touched. There is no state: decided anew at each request, and valid only with UltraTrack chosen, AF-S, single point, not film, not magnified, no face. Everywhere else his setting counts.
  - **The pictures are always taken** [E], also with priority on FOCUS: "in focus" stays as long as it is so (frame and dot green while he presses), and anything else is taken away at his press (`on_no_focus()`), as Fuji's own way does in MF. So also after an AF-ON that found nothing, where the status 1 would keep the shutter back (`0x14ef7b4`).
  - **A press of his before ours or while it searches** ends ours first, as in MOVE + FOCUS. The picture is taken with the lens where our search was stopped, which need not be at the subject.
  - **The menus' point never moves.** The place at the subject is only the recording side's, by the means of "Pressed again before the point has moved" below: `from[]` and `was[]` differ from letting go until ours is let go (`s.holds`), only `press_ours()` asks for a focus there, and the square is drawn there (`show_place()`). So there is nothing to put back and nothing that could be stored or lost: power off, battery out or a crash leave his own point. To go back is to forget (`go_home()`).
  - **It goes back** when ours is let go or nothing came of it (`single_tick()`), at any new press, before it asks for its focus (`new_press()`), at playback, a menu, the focus switch, film, the magnified view and the lever, which steps from his own point.
  - **Playback** has no settings of shooting to go by (`0x1cd92c2` is -1 there) [E]: `even()` takes the menus' point itself then, in AF-S.
  - **Ours doesn't focus** when the subject wasn't surely seen at the end, after a half press alone, with a face, with AF-L on, or after a picture under AF-ON; the point is back at once then.
  - **Colours** (2026-12-30): the square at the subject is orange while the camera searches there. **Found:** green there for the 0.1 s until ours is let go, then the firmware's frame at his own point is green for 0.5 s. **Not found:** our square is red where it searched until 1 s after ours was let go, and nothing is red at his own point. Before, that frame was red, as if the middle had failed.
    Only the drawing stays: the point is back when ours is let go, as before, so nothing waits for the showing. It ends at the next drawing after any event of his (`s.got` = 0 in `on_event()` and `make_room()`), also when our answer comes after his press. Green only with the answer "in focus" (its +2 is 0). No answer within 4 s: nothing is shown.
  - **Could a full press wait while ours searches?** (studied 2026-12-30, not built) Only a question here: in MOVE + FOCUS his press focuses itself, by his own priority. It could be done in `on_event()`: his first event is kept as now, but ours is let go only at its answer or after a limit. The full press can't be told from the half press before it, so each press in the search would wait, and all he does until he rests for 0.5 s is as late. How long ours searches on the camera isn't known. So: first measure it there; if it is mostly under 0.3 s, build it with that limit, only with priority on FOCUS.
- **STAY is gone.** Its value 1 is MOVE POINT now, as every unknown one, and gets no new meaning: whoever chose it wanted nothing to focus by itself. 3 was meant for MOVE + FOCUS + SHUTTER. So FOCUS + RETURN is 4, which no build has had. Back in version 36 a 4 is MOVE POINT too.
- **MOVE + FOCUS + SHUTTER (3)** is not in the list since 2026-12-29: **focusing at a picture isn't built** . A stored 3 is an unknown value, MOVE POINT.
- **AF-L (2026-12-29):** tracking ends when the last of AF-ON and half press is let go, also with AF-L on. The point moves then, the focus stays locked by AF-L, and MOVE + FOCUS only moves. The firmware refuses the lever while AF-L holds (`0x14dc4c0`), so `on_lever` asks its other questions itself and goes back to `0x144de78`, behind that one. A half press while AF-L is on focuses, as with Fuji's alone, and is followed.
- **AE-L (2026-12-30):** the firmware refuses the lever then too (`0x121ac57` = 2, the same `0x14dc4c0`), so before this change the point stayed and nothing focused. Now it goes the same way round as with AF-L: the point moves, and MOVE + FOCUS focuses there. Also with AE-L and AF-L on one button, where it only moves. FOCUS + RETURN worked before: the menus' point never moves there.
  - **The locked exposure stays** [E]: the photo's exposure (`0x1c21ac4`) had one value to 1/100 stop from the lock to after a picture, and live view the same, over the move, our half press, his full press and a light ten times weaker. In SPOT, CENTER-WEIGHTED, MULTI and AVERAGE, each with AF-ON and half press in MOVE + FOCUS, AF-ON in FOCUS + RETURN, and both locks together; two places each. INTERLOCK SPOT AE was on, and SPOT's window was made up to go with the point: without AE-L the same move changed the exposure by 4.4 stops.
  - **Why** [R]: with the AE task's own lock on (`0x1b49be9` = 1, set by `0x18142b0`) `0x1817cd0` and `0x1817980` say "keep", before anything else is asked, whatever the way to meter.
  - Only the camera can show: the real meter. The emulator's window for SPOT doesn't move by itself.
- **The table of changes and the follower's place are nearly full:** `room.md`.

## The colours (2026-12-29, long file only)
**White:** the subject is not seen (wins over the rest). **Green:** followed, and in focus. **Orange:** waiting or searching for focus. **Red:** AF-S gave up. No menu choice. Only memory is read, nothing goes to the lens.

| | searching | in focus | gave up |
|---|---|---|---|
| AF-S, before our square is up | the firmware's frame at the point, orange | (the lock: our square, green) | the firmware's frame, red |
| AF-C, our square | orange | green | - |

- **AF-S** (`frame_colour()` in `ultratrack/follow/single.c`): the follower starts only at a found focus, so while the camera searches there is nothing to follow: the firmware's own frame stays where it is and gets our colour, never a second frame. Searching: the ui's word `0x22e7b78` = 0x2000 at a half press, `0x121a1d5` = 1 with AF-ON. Gave up: the word 1, or `0x121a1d5` = 2, with `0x10c7601` = 1. Only while the button is held. With AF-ON the firmware's frame stays white when it gives up: ours is red.
- **In the lock** the square stays green, also if the subject gets unsharp (parked).
- **MOVE + FOCUS:** our square is orange while the move waits; the frame at the new point while our half press searches. A half press of ours that finds nothing: the frame is red until 1 s after it was let go, or until he does something (2026-12-29).
- **FOCUS + RETURN, a half press alone** focuses nothing, so nothing is green: `on_no_focus()` lets the firmware tell so unless AF-ON is held, as in MF. Before this change the frame, the dot and AFL stayed green from the focus before (seen on the camera and in `af_s_focus_return`, 2026-12-30) [E].
- **SHUTTER AF off, a half press after an AF-ON that found nothing:** the status is still that of the AF-ON, and the firmware's own frame goes by it too and would be red. It gets the colour of a frame without an answer. In AF-S the request has the focusing parts with OFF too, so the setting itself is looked at (`on_send()`).
- **A new press while the point has not moved** shows the firmware's frame at the point while it searches or has given up, in place of our square.
- **AF-C, by phase detection** (`colour_measured()`, called at the end of `on_track()`): orange when the record has no focus and the camera gives up phase detection (`uses_phase` 0), and when the place measured is over 2 depths of field from the lens in two records in a row; green again at 1.25 or less. The place is the record's own (+0x1572) when it has a focus (+0x1571), else the subject's distance last read. **A new press is orange until its first result in focus.** The limit was "under 1" in version 36; but the camera moves the lens only for more than 1 depth (`0x17703a4`, adjustment `0x10056` = 8 eighths [R]), so a lens at rest at exactly 1 could have stayed orange.
- **AF-C, the subject at the side with its distance known:** the same word as the shutter gets (`w.says`): in focus, green; not in focus in two records in a row, orange. So orange while the lens is on its way to a new distance.
- **AF-C, by contrast** (at the side without a known distance, or too dark for phase detection, in any column): each scan's result as the shutter gets it (`on_result()`): in focus green, else orange. **The camera's own scans begin again and again, and that is not shown** as long as its word stays "in focus" (`0x10c7600` = 2): the shutter would take the picture (2026-12-29). A new request that finds another word there makes it orange (`on_plan()`; the camera can give a result without a record, `0x176dda4`, past our hooks). **A search of ours**, begun because the size has changed, is orange until the lens is where the shutter is told "in focus" again.
- **The camera's word stays from the press before.** It never makes the square green, only orange. Green needs a result of a request whose plan was made in this press (`w.planned`): one of the press before can still come some 30 ms after letting go [E].
- **Why it stayed orange in version 36** [E]: requests by contrast went past `colour_measured()`, so the colour of the last record by phase detection stood until the press ended. At the side with the distance known the last answer stayed too, by design.
- **Seen with the camera's own scans** [E, made-up lens, a still subject]: press at the side: orange, green at 270 ms, orange 1410 to 1810 and 2730 to 3120. There the camera itself said "not in focus" after a scan (at 1404 and 2725), its dot too, and the shutter would have waited: no delay hides that. Version 36: orange for all 4 s.
- **In the drawn scenes** (made-up measurements; `emulator/guide.py` prints `COLOURS`): `sides`, 6 presses: 5 changes, the longest orange 80 ms (version 36: two presses orange all through). `grows_side`: 3 changes, orange 0.7 s while the lens goes to the new distance. The colour is only seen from the square's first drawing on, so little is left of a press's first orange. `there_and_back`, version 36: 7 changes in 7 s, shortest green 99 ms, orange 358 ms.
- **Pictures:** `emulator/guide.py af_s_colours` (`colour-*.png`; an answer comes after some ms there, so for the search the camera's word is held as it is while searching). AF-C: `colour-afc-*.png` from any drawn scene.
- **Only the camera can show:** how long the search's orange is seen, whether AF-C's measurements swing around the limits, and what `0x22e7b78` is with other settings.

### Only the camera can show
- **AF-S ON RELEASE:** that our half press now focuses with SHUTTER AF off too (`on_shutter_af()`), how long it takes, and where the lens stays when AF-S finds nothing: not known. We send nothing to put it back, and it isn't searched twice; ours is let go 100 ms after the result, whatever that is.
- How many pictures a second come in AF-S, and whether those at the lock's start are sharp enough.
- Which caller gives AF-S's results there, by phase detection and by contrast.
- The viewfinder.
- **Holding the camera upright, with STORE AF MODE BY ORIENTATION, and turning it during the lock: could not be shown.** The emulated camera has no position sensor. With the setting for the position written by hand one way round works, the other gives no half press at all, and which of the stored points is moved was not seen. To try on the camera: focus lying, turn upright, let go; the point belongs in the position you let go in, and the other position's point should be untouched.
- **The half press while AF-ON holds** with a real lens and real measurements: that the lens stands still at the half press and in the picture, and the pictures are sharp where AF-ON focused. In the emulator the firmware's order to the lens is 0 steps from where it is.
- That the lever's event is taken as quickly as here (next section).

### Known limits
- **A press that Fujifilm's firmware takes no notice of** [E]: before it is through with the last one, some 0.15 s after letting go of the shutter button (0.1 s with AF-ON), the same without ours; and within 20 ms after the point has moved (about 0.25 s after letting go), as after a step of the lever. Then press once more, and it is right. Any other press focuses at the subject (next section).
- **Your own step of the lever in the 20 ms after our move is dropped** in the same way [E].
- In the emulator the live view stands still after a half press in the magnified view, with Fujifilm's firmware alone too, so what follows it was not seen.
- **Face detection on:** without a face as ever. With one, Fujifilm focuses on the face wherever it is, so nothing of ours starts and the point stays.
- **AF-ON pressed while a half press holds focuses anew at the old point**, as Fujifilm's firmware does, and ours starts there anew: AF-ON is taken as "focus now". Also when AF-ON was let go during the half press and is pressed again.
- **A half press in the first moment of AF-ON**, before the firmware says that the focus is found (`0x121a1d5` = 2), focuses as ever. Nothing is recomposed by then.
- After playback the emulated camera takes no half press until the third one, with ours chosen or not.
- Good when run by hand, not in a scene: AF-L as a switch, 16:9, and 1:1 (there the firmware's own limits keep the point within 8 columns). Not run: ALL in the list with ours chosen (counts as single point with the last choice).

### Pressed again before the point has moved (2026-12-28)
On the camera tried, SHUTTER AF: half press, recompose, let go quickly and press again at once, and the square and the focus were at the old point. The move takes about 0.2 s from letting go (drawing, event, settings), and the firmware takes a new press after 0.15 s [E]. **Now the recording side has the new place from the moment he lets go, and the request itself gets it once more:**

| task | where | what |
|---|---|---|
| AF | `on_end()` | writes the subject's point to the recording side's own copy that is in use (`0x10cd5e0`, number at `0x10c2fe0`, + 4 and + 8). The live view measures the exposure there from its next picture on. With the firmware's limits: the picture's shape is asked for at the press, `0xc199ac` only calculates. Without this the press finds a measurement for another point (`0x17cf6e4` compares it), and the firmware makes a new one first, 130 ms and two orders to the iris [E] |
| menus | `0x14e2d24` (`on_half()`), `0x14fca00` (`on_button()`), the menus send the half press or AF-ON | if the move is still to come: the exact place, with the firmware's limits for the frame's size. The point itself is never written, not for a moment |
| recording side | `on_ask()` | writes that place, before the request is made from it. If something of ours is there and doesn't count any more, the menus' point, in every focus mode |
| AF | `single_result()` | reads where this request has focused (`0x118bbe8`), and starts the follower there |

- The menus and the stored settings keep the old point until the event, after this lock: `from[]` is where a lock has focused, `was[]` what the menus had then. As long as they differ, one move is still owed, also if he has not turned since. Any number of quick presses in a row end in one move.
- **While something is held our event is not taken** (`on_lever()`), nor in the first 100 ms after a request: the button counts as held only some ms later.
- A press that finds no focus: the square stays where it was, and the move comes after letting go.
- **What must hold: but for the time from letting go to the move, and a lock begun in it, the recording side's copy has the point that the menus sent last, whatever is pressed**, and a press at rest focuses there.
  - **The menus don't see to that** [R, E]. The recording side compares new settings with the last ones (`0xd09450`; the point at `0x1cd92f4`, the same steps as in the copy, right in every focus mode). A record begins as a copy of the one in use (`0xd3b2ec`), and only what differs is written to it (`0xd3444c`, the point with bit 0x4000000). So ours stays there for good when the point is the same: the first version did that when the focus switch was turned before the move, and when the move ended at the old point (a large frame at its limit, 1:1, recomposed back). Then every slow press focused at the wrong place, AF-C's too.
  - `even()` takes the point from `0x1cd92f4`. The ui calls it at every drawing, playback and menus too, and `on_ask()` before a request of any focus mode, if ours is there and `owed()` says no. `changed` is only a mark that it may be there; it goes when both are found equal, 50 ms after the last correction or later: a record may have been begun as a copy just before.
  - Tested by `test_at_rest_both_sides_have_the_same_point_whatever_he_did`: random presses, moves, AF-L, focus switch, mode dial, list, playback, menu, magnified view, face, frame size, 1:1, grid, lever, follower gone (lens), with and without anything drawn. `LIVES=2400` were 19,200 times at rest, all right; the first version fails within the first lives. Not modelled: tasks that interrupt each other in the middle of a function, and power-off (what is stored is the menus' own).
  - Weighed against writing only the request's own place: then nothing could stay, but every quick press measures the exposure anew, 130 ms in which a press may be lost. Not needed as long as the above holds.
- **Corrected on 29 December 2026:** AF-L had taken the lock over and was let go, and nothing was drawn for more than 5 s after it: the next press focused at the subject of before. Now it focuses at the point (`test_a_press_long_after_af_l_with_nothing_drawn_focuses_at_the_point`). Shown in the tests, not seen on a camera.
- Not done, as before: AF-ON during a half press, a half press under AF-L.
- Shown by `af_s_quick`, `af_s_quick_on`, `af_s_quick_more`: the place in the request itself, the follower's start, the square, one move in the end. `af_s_quick_switch`, `af_s_quick_limit`: nothing of ours stays.

| pressed again after [E] | before | now |
|---|---|---|
| 20 ms | for the firmware the button was never let go | same |
| half press 60 to 170 ms, AF-ON 60 and 100 ms | no notice taken, Fujifilm's own | same |
| half press 200 and 230 ms, AF-ON 150 and 200 ms, the one 200 ms after the other | **the old point** | the subject |
| half press 245 ms, just after the move | no notice taken, as after the lever | same |
| 260 and 300 ms, AF-ON 240 ms | the subject, the point had moved | same |

The move waits for the ui to draw something: 0.1 to 0.5 s after letting go, so on another day the third row is longer or shorter. How fast the camera itself is there is not known.

## 1. The lock, and the pictures
The menus' side keeps the state, all bytes [E unless marked]:

| | address | values |
|---|---|---|
| half press held | `0x1193f76` (setting 0x42a) | 1 from the press to letting go [R] |
| AF-ON | `0x121ac55` | 1 off, 2 held |
| AF-L | `0x121ac56` | 1 off, 2 locked |
| focus status, **for AF-ON only** | `0x121a1d5` | 0 none, 1 searching, 2 the focusing is over, **also when it found nothing** [E]. Stays 0 in a half press |
| result of the last measurement | `0x10c7600` | 0 none, 1 failed, 2 in focus. **Stays 2 after letting go**, so it does not say "locked" |

The firmware has no function for all three. `0x25018cc` answers "AF-L or AF-ON" for the screen [R].

| what holds | what happens [E] |
|---|---|
| half press, SHUTTER AF on | request of kind 0, result; on letting go `0x14e84f8`, and the AF task calls its "end the follower" `0x17b059c` |
| half press, SHUTTER AF off (AF-S) | only meters: no request, so nothing starts [R; seen in AF-C, `all/af_on.py`]. Chosen in the menu (stored byte +0x697 = 1, AF-C +0x698) the camera sends the same request in AF-S as with ON [E], and the AF task leaves the focusing out ("AF-S ON RELEASE" above) |
| AF-ON (AF-L button set to it) | request of **kind 10**, result; on letting go `0x14fccec`, then `0x17b059c` too |
| half press, then AF-L, half press let go | the lock stays on, the frame stays green. But `0x17b059c` is called at the half press's end already |
| AF-L alone | locked **without focusing**; the result goes to 0, the frame is white. A half press during it still focuses |
| AF-L as a switch (hold or toggle, setting 0x20) | the same byte `0x121ac56`, set at the first and cleared at the second press [R: `0x14df4ac`, `0x14e72e4`, `0x14e438c`]. Not run: the setting changed for it (0x182) was another one |

- **After the focus is found the AF task rests** in AF-S: no request in 0.8 to 1.5 s of holding [E].
- **Pictures:** 15 and 14 in 0.7 s for half press and AF-ON, 11 for AF-L, all searched, the follower's box moves with the scene [E]. The follower was started by the firmware's own `0x18879d0` (message 0x1655) with no functions to call back, and stopped by `0x1887a4c` (0x1656). Both only send a message, so any task may.
- **Who starts it today:** only the AF task, `0x17b04cc`. It did not in AF-S with single point [E]. If a follower runs, that function leaves it alone, and **`0x17b059c` ends any follower that runs, ours too** [R, E]. So the end of a half press or of AF-ON stops ours without code of ours.
- **Kind of follower:** the message says 0 in AF-S (the area mode is 2, not 5). Set to 2 at the start (`0x1c6dc41`, as `begin()` sets the size) it worked with the image 320 wide [E].

## 2. Where the point is, and how it is moved
- **Settings 0x338 and 0x339**, x and y from the middle, -12..12 and -6..6. In use `0x119f2e8`/`e9`, stored at settings +0x1ee/+0x1ef. With STORE AF MODE BY ORIENTATION others for 90, 180 and 270 degrees (0x33a to 0x33f); `0xc19d38` picks [R].
- **One point for S and C**: after the switch was turned the recording side had the same one [E]. So a point moved in AF-S is also where AF-C starts. The joystick does that too.
- On the recording side it is column 12 + x, row 6 - y (`0x10cd5e0` + 4 and + 8, the newest copy) [E].
- **Joystick with single point in the shooting view** [R]: event 0x33 to 0x3b -> `0x14dfa70` "may it move?" -> `0x14dc5f8` asks for setting 0x389, AFAREA_DIRECT_MOVE. Only with the lever's setting 0x31b at 2 (ON).
- **The way of the event** [E]: `0xbf9df4(0x33, value)` only sends. The menus' task (1): `0x144dd98`, its checks, the lever's setting 0x31b read at `0x144de5c` (must be 2), then setting 0x389, in whose setter `0x154f9d8` asks `0xc1d8b0` for the place (step, limits, frame size); then all settings go to the recording side (`0x14e5510`). The second number of the event is at `0x120d8a4`. `0x14e55a4` and its twin `0x14e5e0c` (cancels AF-L) do the same for others; the lever's event does not come through them.
- The refusals in `0x144dd98` are silent (setting 0x1de, `0x10c827a` = 1, `0x14dc4c0`: AF-L held, and others): hence the repeat.
- `0xc1d8b0` also knows an absolute place (key 0x119, `0x120d8b1`/`b2` doubled, only used for touch by remote control). It gives every second point only, and that command also takes a picture, so it is no way for us.
- **Tried:** those steps with a place of our own, called from the screen's drawing task. The recording side had the new point within 1 ms and the frame was drawn there, stored too [E]. **But the next half press gave no request and no green frame**, until the focus switch was turned [E]. By the lever's event it does (5 of 5 each with half press and AF-ON, `ultratrack/emulator/af_s.py`).
- **How many a second:** not measured. Each sends all 1,412 bytes of settings. For one move at the end it doesn't matter.

## 3. Grid and error
In the 640 wide working picture one step is 22.4 pixels both ways [E: start (6, 3) came out at (185, 172); fits [findings.md](study/findings.md)].

| | step | largest error each way | with a 35 mm lens |
|---|---|---|---|
| 325 points | 22.4 | 11.2 px, 1.75 % of the width | 0.7 degrees |
| 91 points | 44.8 | 22.4 px, 3.5 % | 1.3 degrees |

- The points reach from 51 to 589 of 640 across and from 106 to 374 of the 27 to 453 that show a 3:2 picture. A subject outside of that gets the nearest edge point, up to 79 pixels off at top and bottom. A large frame narrows it further (`0xc199ac`).
- 325 or 91 is the camera's own setting (0x34d); ours should round to the one chosen.
- Left and right of the phase detection columns the camera focuses by contrast there, as with the joystick. Slower next focus, nothing for us to do.

## 4. Flash
- The point is in the ordinary settings: written at power-off or standby, if a byte differs [R, [stored-data.md](../../docs/stored-data.md)]. No write or erase was sent in any of the runs [E]. One move for each lock is less than the joystick makes.
- It stayed through the next half press, a picture, and S -> C -> S [E]. Through power-off without the lock: by the same block as all settings [R], not run. **With the write lock it is gone after power-off**, as everything.

## 5. Does it disturb the lock?
- **Following:** no request, no change of the result [E]. A picture in the middle: taken, the follower went on (2 pictures in the 0.5 s around it, then 41 in 1.5 s) [E].
- **After that picture the camera makes a request of kind 9**, with the half press still held [E]. It must not start the tracking anew.
- **A half press while AF-ON holds, with SHUTTER AF on, focuses again, on the old point** [E: Fujifilm's own; on the camera tried, with ours, the square jumped]. After recomposing that point is beside the subject. **With ours running it is held back:**
  - The menus ask the recording side with message 0x3d, noted at `0x1cf9cd0`: +1 what for (0 half press, 1 picture, 16 AF-ON), +11 the focus mode (0 is MF) [R, E]. `0x163ff80` makes the AF task's request of it (message 0x1490, 0x2c bytes): word +8 has the parts, 4 and 8 for focusing, 1 and 2 without. For focus mode 0 it leaves out 4 and 8: 3 for the half press and 2 for the picture, in place of 15 and 14 [R, E].
  - `on_ask()` writes 0 in +11, for this one request, when AF-ON holds (`0x121ac55` = 2), has found the focus (`0x121a1d5` = 2 and the last measurement `0x10c7600` = 2), ours follows and nothing has ended. So a half press goes **the way of manual focus**, all of it Fujifilm's code: the same requests and orders as with the switch at M [E]. The byte is written anew at each request; no setting is touched. The pictures of such a half press go the same way, also once AF-ON is let go.
  - **After a picture with the shutter button let go, the firmware asks for AF-ON's focus again** (what for 16, and AF-ON is already noted as held; at a new press it isn't yet) [E]. That would jump just the same. The focus mode doesn't count for AF-ON there, so `on_send()` leaves out 4 and 8 itself, as the firmware does with adjustment 0x57e5 at 2 [R].
  - In MF the firmware tells at the start of the request that nothing is in focus (`0x1634290(5, 5)` puts 0 in `0x10c7600`): the square turned white. `on_no_focus()` leaves that out, so it stays 2, the square and the dot green, and the shutter's check `0x14ef7b4` passes with priority on FOCUS (it would with 0, too [R]). It waits for no result of the half press.
  - The picture's notes for the focus (Fujifilm's part of the EXIF data) are the same as after an ordinary half press, but for the picture's number [E].
  - A button event that is lost: everything is decided anew at each half press, and nothing waits.
- **Moving the point during the lock** was not shown to be harmless: in the run for it the half press was not taken (above). Not needed. With INTERLOCK SPOT AE & FOCUS AREA it would change the metering while only AF-ON or AF-L is held [I]; not with AE-L [E].
- Bursts in AF-S were not run. In a burst other code may end the follower (`0x1789c5c`, `0x178db3c`) [R].

## 6. The menu (built this way, [menu.md](../../docs/menu.md))
- **An entry ULTRATRACK in the AF-S list, stored as single point plus one byte of ours** (free: settings +0xd02 [R]). The camera then sees single point everywhere. A new value of the AF mode is the worse way ([menu.md](../../docs/menu.md)).
- In `menu/`: `hook_available` shows it in S too, `hook_choose`/`hook_leave` note it, `hook_current` puts the cursor on it for "S, 2, byte is 1". The byte must be 0 = off: single point stays as it is for whoever chooses nothing. ALL with the dial keeps plain single point.
- `afmode/` already keeps S and C apart, so nothing there changes. Without a menu entry the thing is always on with single point: fine for one test build, not for use.

## 7. Subject lost on letting go
**Put the point where the square stands**, green or white. You see the square and can hold on until it is green again, and no hidden rule moves the point elsewhere. The start is the one place that is surely wrong after recomposing. If the tracking never saw the subject after its start, the point stays.
