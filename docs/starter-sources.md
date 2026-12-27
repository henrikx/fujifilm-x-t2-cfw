# Where the starter's facts come from

For `sdstart/stub.S`, `stub.c`, `stub.ld` and `sd.h` ([sd-start.md](sd-start.md)). ROM: the first 32 KB of `rom-64k.bin`, addresses as from 0 (see `boot-rom/`). Block 0 and loader: flash of the official 4.41 update. Firmware: its main part, unpacked, at its load addresses. All read by us in the disassembly. The file format of `FFAUTO.BIN` is the one in `sdstart/cards.py`.

| fact | read where |
|---|---|
| Keys `0xfff0a000`, bits 3 and 4, 0 while pressed | ROM `0x3ac`-`0x3b8` |
| Cycle counter: started with PMCR = 7 and PMCNTENSET bit 31, read, stopped with PMCNTENCLR and PMCR = 6 | ROM `0x1e3c`, `0x1e6c`, `0x1e50`; ARM DDI 0406C, performance monitors |
| 476,190,476 cycles are 1 s | ROM `0x2fc4`: limit of the loop with ACMD41, for which the SD specification has 1 s |
| Card on: `0xfff0a070` \|= `0xaa8`, `0xfff0a008` \|= `0x80000`, `0xfff0c28c` = `0x1400140` | ROM `0x31e0`-`0x3208` |
| `0xfff0c28c`: two bits a pin, the upper half is the mask, so these are pins 10-3 and 10-4 | firmware `0xc5744c` (sets), `0xc577f4` (reads), `0xc5731c` (addresses of the registers) |
| `0xfff0c294`: levels of pins 10-n | firmware `0xc5726c`, `0xc575cc`: base `0xfff0c000`, 0x40 a group, and the offset 0x14 |
| Pin 10-4 is the switch of slot 1, low with a card | firmware, table of keys and switches at `0xfa4d00`, 28 bytes a row: row 1 has pin 10-4, row 2 pin 10-8 (slot 2), of the same kind as row 28, Fn1 |
| Controller `0xfff92000`: bit 0 of its first word is a reset; from 0x200 on as in the specification | ROM `0x2ab8`-`0x2b74`; SD Host Controller Simplified Specification, chapter 2 |
| "Card inserted" and "card state stable", bits 16 and 17 of 0x224 | the same specification; the ROM only looks at 16 (`0x2ae0`) |
| Clock dividers `0xe1` and `5`, supply `0xe00` then `0xf00`, then 125,000,000 cycles, time limit `0xe` | ROM `0x2b24`-`0x2b64`, `0x30b4` with `0x2b78` |
| Command words, with kind of answer and checks | ROM: CMD0 `0x2ea8`, 2 `0x2da4`, 3 `0x2d4c`, 6 `0x2ba8`, 7 `0x2cb0`, 8 `0x2e60`, 16 `0x2c58`, 17 without DMA `0x32c8`, 41 `0x2dfc`, 55 `0x2c00` |
| Order of the commands, argument `0x100000` of ACMD41, old cards that don't answer CMD8 | ROM `0x2f00`-`0x30c8`; SD Physical Layer Simplified Specification, chapter 4.2 |
| A sector: block register `0x10200`, four lines `0xf02`, wait for bits 0, 5 and 1 of 0x230, 128 words from 0x220 | ROM `0x323c`-`0x3390` |
| Reset of the command line, bit 25 of 0x22c | ROM `0x30dc` |
| Error bits in the answer to CMD17 | SD Physical Layer Simplified Specification, card status |
| Partition table, FAT32 | Microsoft's FAT specification |
| exFAT | Microsoft's exFAT specification. Not checked: sums of boot region, entry sets and names; a volume with two tables is refused |
| CRC-32 | the usual one: `0xedb88320`, lowest bit first, start and end inverted; a byte at a time by two tables of 16 words, made at run time |
| State at the ROM's jump to address 0: supervisor mode, interrupts, MMU and caches off, stack `0xfff0de00`, card and controller on | ROM `0xc4`-`0x218` |
| Way from block 0 to `0x30000`: `r0` behind the copy loop, `lr` | block 0 `0x18`-`0x3c`, `0x1c0`-`0x1dc` |
| Which core: MPIDR, bits 0 and 1 | block 0 `0x40`; ARM DDI 0406C |
| No access over a 4 KB boundary, none unaligned, with the MMU off | ARM DDI 0406C, "Memory access restrictions" |
| Inner memory `0xfff0d000`-`0xfff0d7ff` is free then: it holds the ROM's copy of flash `0x210`-`0xa0f` | ROM `0x4b4`-`0x528` uses it; block 0 `0x168` and `0x188` take the same from flash; the loader has no such address among its constants |

**Reads from flash:** the starter reads its constants, and the loader a second time, by `ldr` only, one aligned word at a time; letters are a word each. The boot ROM and block 0 read it by words too. Whether narrower reads work at that stage is not known, so there are none, also none made by the compiler (`test_flash_is_read_by_whole_words`).

**Assumed:** the processor may fetch Thumb code from flash as it does ARM code (most of the starter is Thumb; with the caches off the width of a fetch is the processor's own choice); a cycle counter that gives the same number 64 times has stopped (then every wait ends at once; behind that a number of looks ends it, at 16 clock cycles a look, less than any takes); code may run from this inner memory (`check` and `install` do it too, before anything is written, as the sum of the ROM is made there); the level of pin 10-4 can be read whatever the pin is used for; bit 17 of 0x224 is there as in the specification.
