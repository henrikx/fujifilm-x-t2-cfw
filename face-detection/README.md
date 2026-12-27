# Face detection: false faces

**A study, nothing is built.** Where the camera's false faces come from, what the detector gives for each face, which limits decide, and what could be changed.

- [face-detection.md](face-detection.md): the results and the options.
- `faces.py` puts invented faces into the results of the detector in the emulated camera and prints what the firmware makes of them. The emulator has no detector of its own, so no real picture was measured.

```sh
emulator/python.sh face-detection/faces.py S 0 up       # needs the emulator, see docs/testing.md
```
