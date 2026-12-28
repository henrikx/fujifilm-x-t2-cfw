# X-T2 helper

Makes the memory card that starts UltraTrack on a Fujifilm X-T2 with firmware **4.41**. You open one file, and a page in your browser shows one thing to do at a time, in English or Norwegian. *Norsk: se nederst.*

**Nothing is installed in the camera**, and the helper writes nothing to it, only to the memory card that you point out. Read the warning at the top of [the project's README](https://github.com/henrikx/fujifilm-x-t2-cfw) first. The builds work on **one** X-T2. Your own risk.

> **Not tried by anybody yet:** Windows, macOS, and the helper with a real card and camera. So far it has been through its tests and a pretend camera, on Linux.

## Open it

Fetch `xt2-helper.zip` from [Releases](https://github.com/henrikx/fujifilm-x-t2-cfw/releases), and **unpack the whole zip**. Not *Source code (zip)*, which GitHub puts beside it: the builds are not in that one. `xt2-helper.zip.sha256` holds the sum of the right one. Put the folder where you may save files, Documents for example.

| | |
|---|---|
| **Windows** | Double click `start-windows.bat`. If Windows warns: *More info*, *Run anyway*. If you have no Python, it asks, and fetches the official one from python.org into its own folder. Nothing is installed. |
| **macOS** | Double click `start-mac.command`. If macOS refuses: *System Settings*, *Privacy & Security*, *Open Anyway*. If it asks whether Terminal may use files in Downloads or Documents, or on a removable volume: *OK*; the last one is the card. If you have said no before: *System Settings*, *Privacy & Security*, *Files and Folders*, *Terminal*. If Python is missing or too old, it says how to get it. |
| **Linux** | Right click `start-linux.sh`, *Run as a program*; or `sh start-linux.sh` in a terminal. Python 3.8 or newer is there on most systems. |

You need the camera with a full battery, a memory card of 4 to 32 GB that may be erased, and a card reader.

## What it does

1. **The camera.** You write down your settings, set the language to English and AUTO POWER OFF to OFF, format the card in the camera and take one picture. The picture tells the helper that it is an X-T2 with 4.41; otherwise it stops.
2. **Fujifilm's file.** It fetches the firmware 4.41 from Fujifilm's server and checks its sum. Without net you can give it the file yourself. The helper holds none of Fujifilm's code; the card is made on your computer. Don't pass the files on the card on to others.
3. **The trial card**, with the write lock: the camera forgets what you set when you switch it off.
4. **The start**: hold the rear dial pressed in and Fn1, and switch on. You do this every time. Without the buttons the camera starts Fujifilm's ordinary program.
5. **The everyday card**, when you say that the trial behaves well: the camera remembers what you set.

Back to Fujifilm: switch off, battery out, card out.

**With the card in the camera: never PIXEL MAPPING, never a firmware update, never a USB cable.** Dark or frozen: battery out, card out.

The start without buttons writes to the camera and is a separate thing, not in the helper: [docs/sd-start.md](https://github.com/henrikx/fujifilm-x-t2-cfw/blob/main/docs/sd-start.md).

## What it touches

- **The card**: only a removable drive of at most 32 GB that you have confirmed; larger ones it does not show. It never formats, and deletes only its own three files. If anything else is in the way, it asks you to format the card in the camera.
- **The net**: only `dl.fujifilm-x.com`, and on Windows without Python `www.python.org`, both when you say so. Nothing about you or your camera is sent.
- **Your computer**: only its own folder. `mine/` holds how far you have come. Delete the folder, and all is gone.
- The page is served by your own computer to itself only. `helper.py --terminal` shows the same as text.

## På norsk

Hjelperen lager minnekortet som starter UltraTrack på en Fujifilm X-T2 med fastvare **4.41**. Ingenting installeres i kameraet. Egen risiko: det er prøvd på ett kamera, og hjelperen er ikke prøvd på Windows, macOS eller med et ekte kort ennå.

1. Hent `xt2-helper.zip` fra [Releases](https://github.com/henrikx/fujifilm-x-t2-cfw/releases), og **pakk ut hele zip-filen**. Ikke *Source code (zip)*: den mangler noe. Legg mappen et sted du kan lagre, for eksempel i Dokumenter.
2. Windows: dobbeltklikk `start-windows.bat`. macOS: dobbeltklikk `start-mac.command`, og trykk *OK* hvis den spør om Terminal får bruke Nedlastinger, Dokumenter eller et flyttbart volum (det er kortet). Linux: høyreklikk `start-linux.sh`, *Kjør som program*.
3. Følg siden som åpnes i nettleseren. Knappen *Norsk* står øverst til høyre.

Med kortet i kameraet: aldri PIXEL MAPPING, fastvareoppdatering eller USB-kabel. Mørkt eller fryst: batteriet ut, kortet ut.

## For the maker

`make_helper.py` makes the zip out of the project's two long builds, as recipes without Fujifilm's bytes, and its sum in `xt2-helper.zip.sha256` beside it; neither is committed. Tests: `python3 helper/test_helper.py`, `test_web.py` and `test_zip.py`. `python3 helper/try/try.py --update firmware/4.41/FWUP0010.DAT` shows the finished helper beside a pretend camera.
