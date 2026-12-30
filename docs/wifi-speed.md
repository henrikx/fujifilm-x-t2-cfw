# Sending again sooner over Wi-Fi (2026-12-29)

`mods/wifispeed/`: when a packet with a part of a picture is lost, the camera sends it again after about 0.2 s in place of 0.6 s. One changed number, from the memory card, nothing in flash. **Whether this is what makes the phone slow is not proven.**

**Tried on one X-T2 (30 December 2026): the shorter wait alone did not solve the slow transfer to the phone,** which was still about 3, at times 16 Mbit/s, with Bluetooth on.

**Tip: switch Bluetooth off on the phone while transferring.** With it off the transfer became much faster: still not an even 16 Mbit/s, but the slow spells are rarer and shorter. So the phone's Bluetooth, which shares the 2.4 GHz band, is a large part of the slowness. **[?]** Not known: how much the shorter wait does by itself, and what the remaining slow spells come from.

**[T]** the firmware's own code run in the tests, **[E]** the emulated camera, **[R]** read in the code, **[?]** not known.

## Why
The camera sends 14 Mbit/s to a PC, but mostly 3 to 5, sometimes 16, to a user's phone (app Fudge, 1 MB at a time, Bluetooth on). That is 1 to 2 s more for each MB, which would fit two or three waits of 0.6 s in each. **[?]** The gaps themselves have not been seen.

## What the number is
- `0x2b60028` sets option `0x4009` of the firmware's TCP (Treck's) for a socket: the least wait before a packet without an answer goes again, 1000 in stock, now 400. **[T]** It is the right place: nothing else sets it for these sockets.
- **It is not in ms.** The network code's clock goes on 100 for each round of its timer task (`0x2baef34`, `0x2b92fb4`) **[R, T]**, and a round is 60 ms: a pause of 50 that the system makes 60 of **[E]**. So 1000 is 540 to 600 ms, and 400 is 180 to 240 ms. (200 would have been 60 to 120 ms: too close to what a phone's radio sleeps.) The first wait of a new connection, 3000, is 1.8 s, and stays.
- The real wait is the measured time to and fro with some room, but at least this number. The clock is so coarse that every answer within 60 ms counts as 100, so for a phone nearby the least wait is what counts. **[T]**
- **Which sockets:** those that `0x2b5ff88` sets up: PTP with the phone (55740, requests and pictures), and saving to a PC. Live view has its own (40, `0x2b6c050`), and so do the events (1000, `0x2b6df04`): both as before. **[T]**

## Sending again without waiting
- It exists: at the third answer for the same place (or one, if the packet is older than the wait) the packet is sent again at once. **[T]** Selective answers (SACK) are on, slowing down after a loss is off. **[R]**
- It needs packets behind the lost one that do arrive. When the end of a 1 MB piece is lost, or all that is on its way (the phone's radio is with Bluetooth or asleep), no such answers come, and only the wait helps. A wait sends one packet, not all of them again **[R]**, so several lost ones can cost several waits.

## When the phone is gone
12 tries, each wait twice the last up to 64 times, then the connection ends. The first waits are shorter now, but nearly all the time is in the long ones **[T]**:

| answers came within | stock | now |
|---|---|---|
| 60 ms | 35.0 s | 33.9 s |
| 180 ms | 101.3 s | 100.8 s |
| 480 ms | 267.1 s | 267.0 s |

So the number of tries stays at 12.

## Leaving it out
`WIFI_SPEED=0` in front of `all/build.sh`; the rest of the build is the same. It takes one row (12 bytes) in the table of changes, no code or memory.

## Not proven
- How much of the slowness comes from these waits. To see: the same picture with and without it, beside the camera, Bluetooth on and off, with the time of each MB; or a recording of the packets.
- That sending again after 0.2 s is never too soon: if the phone answers later than that now and then, a packet goes twice. That costs one packet, and the wait then adapts to what is measured.
- On an uneven link some packets are sent twice (7 of 8 late answers in a model of the link). If the phone gets slower with this, try 600.
- In the tests the locks and the sending of the packet itself are ours; that it should go, when, and how often is the firmware's. The 60 ms are the emulated camera's: its system clock is the real one's (10 ms), the network task itself has not run there.
