# The camera freezes when pictures are fetched over Wi-Fi (2026-12-29)

Fujifilm's own fault, in 4.41. `mods/wifi/` removes it; it runs from the memory card and writes nothing in flash.

**No freeze seen on one X-T2 since the fix (30 December 2026), after a short time of use.**

**[C]** seen on one X-T2, **[T]** the firmware's own code run in the tests, **[E]** the emulated camera, **[R]** read in the code, **[?]** not known.

## The fault
- A phone reads the start of a picture, not all of it, and asks for another one (its information, its thumbnail or the picture). No answer comes, ever, and the buttons are dead; OFF works. **[C]**
- Why: the camera holds an opened picture until its last byte was sent. Meanwhile three state machines are busy: 0 (state 4), `0x59` (7) and `0x5b` (10). The message "a new picture is wanted" (`0x97e5`) is not allowed in that state. The outermost machine, 0, reports a state that can't be (`0x901b`, `PLAY:PLAYCONT`, from `0x2a2f2b0`) and drops it. Nobody asks again, and nothing lets go of the held picture, so it stays busy. **[T]**
- So the empty cell of `0x5b` (`0x2c120fc`) isn't the place: the message never gets that far. Machine `0x59` has an empty cell for it too.
- Information is kept for one picture only, so looking at any other one needs a load. **[R]**
- Fujifilm has a way to give up a picture: the next time the phone reads a property (`GetDevicePropValue`), the held one is let go (`0x2b71e8c`). A phone that does this first is fine **[T]**.
- The same is possible after a picture that *was* read to its end, if the next request is worked on before the message that says so. **[T]** Whether a phone can be that fast: **[?]**
- Two requests at once (PTP doesn't allow it), or one while the camera is still opening the viewer, give the same fault. **[T]**

## What the mod does
- **In front of the work on each message of the screens' task** (`0x2a52a18`). If a picture is wanted while another one is held, the message is kept, and the held picture is let go with the call and the value that PTP uses itself (`0x2b64984(-11)`). When the firmware has worked on that and is ready, the same message is sent once more, and the load goes its usual way. Nothing waits in a loop: each step is done when a message comes.
- While the viewer is still opening: kept, and sent again when it is open. While another picture is being loaded (two at once): that load is cancelled in Fujifilm's own way (`0x247f27e` = 2, `0x247f282` = 1), and the request gets an error. While the camera shuts the connection down: taken away.
- **In front of the function that gives a piece** (table entry `0x2c2ea34`). The firmware doesn't look which picture lies in memory. A later piece of a picture that isn't there any more now gets the error `0x200f`; without that it would get bytes of the other picture. The phone has to start that picture again from its beginning.
- **Files above 16 MB, and all of type 8** (films, probably **[?]**), are read in windows of 12 MB by machine `0x5d`, the next one while the last is being sent; `0x5b` is in state 11 then. A picture asked for meanwhile is answered too: the file is given up the same way, and when the card still works on the next window, the change waits until it is done. **[T]**
- **In front of what PTP does with a loaded window** (table entry `0x2c2ea00`). The firmware hands each window to the last request, whatever that was: a request that comes just before the second window of a file is ready would get an address 12 MB in front of the memory, and PTP would write 12 bytes there. Such a window is no answer to anything now: the file is given up if another picture was asked for since, or if only its information was wanted; else the window is kept for the next piece. The file is also given up at a refused piece, where the firmware's own word after the error would have fetched the next window. **[T]**
- **More than 12 MB in one piece:** the phone gets the 12 MB that lie there. If it asked for all up to the end of the file, PTP says at once that it is done with the window, and the next one is on its way when the phone goes on at 12 MB. That piece waits for it and is answered, as without the mod. To know this from a file that was given up by reading a property (the firmware is silent for good then, the mod refuses), the mod notes in PTP's own two words where the last piece began and how much was wanted (`0x242e1fc`, `0x242e204`; PTP does it itself for all but kind 2). **[T]**
- One thing differs from Fujifilm's there: after the ObjectInfo of a file above 16 MB with everything loaded, the firmware reads all the other windows too, and looks for the information again in the wrong place each time. Now it stops at the second. The answer is the same. By then the card is already reading the third window over the first, so nothing of that file counts as loaded any more: a later piece of it, after its information or thumbnail, gets `0x200f` (only the one behind the first window is answered if it comes before the second one is there), and the file has to be started again. **[T]**
- **A thumbnail PTP thinks it has.** PTP remembers the information of one picture, also when another one was loaded since, and then takes the small picture that lies in memory, whosever it is: information of 5, a piece of 6, thumbnail of 5 gave the thumbnail of 6, and with a file in windows as 6, which has none, PTP wrote 12 bytes to an address that is none. That is Fujifilm's own fault. Now the picture is loaded again (`0x2b79748`, what PTP does when it remembers nothing), and the right thumbnail is the answer; an error if it can't be loaded. In a normal gallery nothing is loaded more often than before. **[T]**
- From the moment a picture is asked for, nothing counts as loaded any more. Without that, a load that fails or is cancelled would leave the new picture's number with the old one's bytes. **[T]**
- All else goes on in the firmware as before: for whole pictures, 100 informations and thumbnails, and pictures given up in Fujifilm's way the answers, messages and their order are the same with and without it **[T]**. A message costs less than 50 instructions more, a piece a few comparisons, whatever its size.
- Without Wi-Fi the message never comes, and nothing is done.

### Every kind of piece
What the function gets (`0x2b7f868`), from reading all its callers **[R]**, each answer from running it **[T]**:

| kind | when | without the mod | with it |
|---|---|---|---|
| 0 | information, thumbnail | loads the picture | the same (those of information don't even pass by the mod) |
| 0, from -1 | thumbnail of the picture whose information is remembered | the small picture in memory, also of another one | the same if it is this picture's, else it is loaded again |
| 1 | the first piece, from 0 | loads the picture | the same |
| 2 or 3, file in windows | after its information or thumbnail, while the windows go by | right, wrong or a write outside, depending on the moment | `0x200f`; right for the piece behind the first window, until the second is there |
| 2 | a later piece, before the end of what is loaded | whatever lies in memory, also of another picture, or from in front of the window | the same if it is this picture and in the loaded part, else `0x200f` |
| 3, small file | behind all that is loaded (only the start was) | silence | `0x200f` |
| 3, file in windows | behind the loaded window | the next window is loaded and answers; right if the piece begins in it, else wrong bytes | the same if it begins in the next window, else `0x200f` |
| 3, file in windows that was given up by reading a property | the same | silence for good | `0x200f` |

After `0x200f` the picture can be started again from its beginning.

## Its place
Code `0x33b00`-`0x33ef0` (1,008 bytes, 996 used; the build makes the logic and the layer into one with `-flto`), memory `0x33ef0`-`0x33f00` (3 bytes used), four rows in the table of changes: `0x2a52a18`, `0x2a52a1c`, `0x2c2ea00`, `0x2c2ea34`. Build: ` wifi` last in `MODS`. Left out, the file is the same as before, byte for byte.

## Tried
- `tests/test_wifi.py`, with the firmware's code from the packet to the answer (`tests/wifi_camera.py` says what is real there): going on to the next picture, a property read, an abort and an unfinished thumbnail, each with either task first; the fault itself without the mod; the end, an abort or a disconnect after each step of a change; a second request after each step of a load.
- An 18 MB and a 31 MB file and a 14 MB one of type 8, read whole in pieces of 1, 4, 5 and 32 MB: every byte right, and the messages, loads and answers the same with and without the mod. The next picture after 1 to 4 pieces of 4 MB, at each step while the card reads a window, and at each step behind an ObjectInfo of such a file, behind a refused piece and behind a property, with a quick card and a slow one: information (and what it was made from), thumbnail and first piece. Any write next to the picture memory stops a test.
- The same big file looked at between two of its pieces; a later piece (in the first window, just at its end, behind it, one on) at each step behind its information; the thumbnail of a picture that is gone, at each step behind a piece of another one, small and in windows.
- Files of 17, 25, 30 and 50 MB in pieces of 12 MB + 1, 13, 16 and 24 MB, all at once, and 1 MB and then the rest; the next piece where the last answer ended, 0 to 40 steps later, also with a property, the information or the thumbnail between: the same answers as without the mod wherever those are right (after information or thumbnail: right or `0x200f`). `WIFI_ALL=1` for all four files.
- Requests at random, one at a time, with random pauses, a card and a socket that are quick or slow: 1,000 rows of 3 to 14, with pieces of up to the whole file. Two failed, both in the one way that stands under "Not known" (D227 = 0). In 7 answers up to 12 bytes were the header of an earlier piece: PTP writes it in front of the piece, into the picture, so a piece read again over that place has it; Fujifilm's own.
- `emulator/wifi.py`: the whole camera starts and works with it, and the message is reported without the mod and taken away with it. There is no Wi-Fi in the emulator.

## Not known
- On a camera only a short time of use: no freeze seen on one X-T2 since the fix (30 December 2026).
- That Camera Remote does this. Its requests have not been seen; the fault fits what was seen.
- What the app makes of `0x200f` when it goes on with the old picture. If it does that often, loading the old picture again would be kinder.
- In the tests the card, the decoding, the sockets and the system's messages are ours. Times and the order in which the real tasks run are not those of the camera; both orders were tried.
- **A big file after its information, ours:** the piece exactly behind the first window is answered as long as the card still reads the second one, and refused later; the firmware alone goes on through the windows and answers it at more steps, but gives wrong bytes or writes outside at others. The file can be started again from its beginning.
- **Not mended, Fujifilm's:** with D227 = 0 a big file is told to be 16 KB long. If the phone reads it and then goes on behind that end within a few messages, it gets wrong bytes or no answer at some of the steps, and without the mod PTP writes outside at more of them. **[T]**
- **Not mended, Fujifilm's:** if the camera itself ends the viewer (`0x807` with 0) while a file above 16 MB is being read, the firmware calls that a state that can't be (`0x2a507b8`), with and without the mod **[T]**. Whether the camera ever sends that then: **[?]**
- Where the reading of a window is stopped by a request, the card's part (machine 6) is ours in the tests: it finishes its window first, as the firmware does when it waits for the card **[R]**.
- Two at once: if the second request comes when the first picture has just been loaded, it is answered with the first one's data, as the firmware does with overlapping requests anyway.
- Not mended: the camera ends the viewer (`0x807`) while a picture is held. It stays busy until the phone reads a property or disconnects, with and without the mod **[T]**. So does the count of property reads for old apps (B on the card).

## Known and left as it is (2026-12-29)
About 1,360 random rows of requests with and without the mod, on files of 17 to 50 MB. Photos in JPEG are below the size where any of this can happen.
- **Files over 24 MB, sent slower than the card reads:** the camera reads a new window over bytes that are still being sent. Forward (all of the file, then on from 12 MB) Fujifilm's code fails in the same rows. Backward (all of a 31 MB file, then 7 MB) the header is overwritten and the phone gets no answer it can use. Cause: PTP no longer holds the window (GIVEN = 5), and LOAD still posts FINISHED for kind 3. Idea, not tried: answer kind 3 then without FINISHED, refuse kind 2; 12 bytes are free here.
- **31 MB, two short pieces after all of it, with a card slower than the sending:** 0x200f where stock is right. The phone can begin the file again.
- `0x242e1fc` has a third reader, `0x2b7fb88`, which compares it with 0 while information is read: harmless, LOAD has just written 0.
- **No test sees the first one:** the tests' socket takes the bytes at once.
- Not looked at: the real order of the tasks, what Camera Remote really asks for, films over 50 MB, the connection lost in the middle of a window.
