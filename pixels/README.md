# Bad pixels in video

**A study with a small change to try; the change is in no build, and nothing of it ran on a camera.** Why pixels that PIXEL MAPPING has found are repaired in photos and stay in videos, and eight words that would switch the camera's own filter on from ISO 200.

- [bad-pixels-in-video.md](bad-pixels-in-video.md): the lists, the filter, the change, and what to record to find out.
- `lists.py` asks the firmware's own code, in Unicorn, which list it takes in each mode; `check.py` tests the change; `watch.py` looks at the registers in the emulated camera.

```sh
work/venv/bin/python -I pixels/lists.py         # both need work/emu-out/square/memory.bin, see lists.py
work/venv/bin/python -I pixels/check.py
emulator/python.sh pixels/watch.py movie-filter
```

**Don't run PIXEL MAPPING on a camera to try this:** it writes into the factory adjustments, which exist once.
