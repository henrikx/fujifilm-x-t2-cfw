# The processor's boot ROM

**A study.** What the X-T2 does before it runs a single word of our file: which keys it reads, what it takes from the card, what it checks (nothing), and in what state it jumps. The start in [`card/`](../card/) rests on it.

- [boot-rom.md](boot-rom.md): what was found, address by address.
- `bootrom.py` runs the ROM's own code in Unicorn with a model of the card and the keys, `test_bootrom.py` checks what the page says.

The ROM is Fujifilm's code and **not here**. With a copy of your own in `firmware/xt2-bootrom/rom-64k.bin` and the files of `card/build.sh`:

```sh
work/venv/bin/python boot-rom/bootrom.py
work/venv/bin/python -m pytest -q boot-rom      # 8 tests, skipped without the ROM
```
