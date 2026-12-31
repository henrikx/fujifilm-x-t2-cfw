# X-T2 helper

Makes the memory card that starts UltraTrack, the zebra stripes, the log on the card, the warning at start, the stop at FORMAT and the Wi-Fi fix on a Fujifilm X-T2 with firmware **4.41**. You open one file, and a page in your browser shows one thing to do at a time, in English or Norwegian. *Norsk: se nederst.*

**The ordinary way installs nothing in the camera**: the helper writes only to the memory card that you point out. One [optional part](#autostart-optional) is different, and does write to the camera; it is a choice of its own, and says so before it begins. Read the warning at the top of [the project's README](https://github.com/henrikx/fujifilm-x-t2-cfw) first. The builds work on **one** X-T2. Your own risk.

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

## Autostart (optional)

> **This writes to the camera's flash, and it stays there.** The helper makes a backup and a rescue card first, and checks the camera. If something goes wrong, the camera may not start without the rescue card. An earlier version is in use on one X-T2, but **this version has never run on a real camera**, so a repair is not proven either. The buttons do the same and write nothing.

With Autostart the camera starts our card by itself when the card is in, and Fujifilm's firmware when it is out. The choice *Autostart* (*Start without buttons* in the helper of Xt2+ 0.6 and before) comes in the menu when you have said that the everyday card works with the buttons. Read [docs/sd-start.md](https://github.com/henrikx/fujifilm-x-t2-cfw/blob/main/docs/sd-start.md) first.

**What can't be undone:** what is written stays. Switching it off again writes one more bit, has never been tried on a real camera, and after it the start can never be installed again. Only Fujifilm's update takes it away, and that rewrites the camera's only copy of its factory adjustments: if the power goes then, they may be lost. Nobody has shown how to write your copy back. Nobody has installed the start with this helper yet.

**What it writes:** a small program to 3.5 KB of flash that are empty, and one single bit of the camera's start code. Nothing is erased.

You need a card of 4 to 32 GB and a full battery. **Two** cards are recommended, so that the rescue card can be kept; one is enough. Each step opens only by the proof of the one before:

1. **A copy of the camera's memory**, read twice and compared. If parts of the adjustments are empty, a second copy after the battery was out has to agree; that it was out, the helper has to take your word for. With this card and the next ones you take a picture, which shows that it is the same camera. It is kept in `mine/`, and you copy it to one more place. **It is private:** the serial number and the adjustments of your camera. Nobody has shown how to write it back.
2. **The rescue card** starts on your camera, shown by RESCUE in the menu and a picture. Keep it. With one card, the next cards are written over it once it has started; if the camera goes dark, the helper makes it again on the same card. So keep the computer, the card reader and the helper's folder at hand until the camera has started as usual.
3. **The check card** asks the camera: is it as from Fujifilm, is its boot ROM the known one, does it accept the card? Anything else stops here.
4. **The install card**, after you have typed a word. From orange light until the helper says so: hands off. It says so only when you have read `I:GOOD` (or an error) in the camera's menu, not by the colour of the light.
5. **The check card once more**, then five starts without a card and one with an empty one.
6. **The everyday card** that starts by itself.

What is in the camera is always read from the camera with the check card, never assumed. If the page is closed on the way, the helper goes on where it was; if the camera may be writing just then, the first thing that it asks about is the light. *The camera is dark* is a button on every page of this part. It never leads to Fujifilm's update. An empty battery is ruled out first. If the camera starts only with the rescue card, or only with Fn1 held, the helper says so, asks you to report it, and goes no further until you say that it starts as usual again.

When you unpack a newer version, move the folder `mine` into it: it holds the copy, and what the helper knows about your camera.

**Licence:** the programs on these cards are under the GPL-2.0, unlike the rest, which is under the MIT licence. `autostart/` in the zip has the text of the licence and says which commit of this project holds their complete source.

## What it touches

- **The card**: only a removable drive of at most 32 GB that you have confirmed; larger ones it does not show. It never formats, and deletes only its own three files. If anything else is in the way, it asks you to format the card in the camera.
- **The net**: only `dl.fujifilm-x.com`, and on Windows without Python `www.python.org`, both when you say so. Nothing about you or your camera is sent.
- **Your computer**: only its own folder. `mine/` holds how far you have come. Delete the folder, and all is gone, also the copy of the camera's memory if you have made one: keep that. To know that it is the same camera all the way, the optional part keeps a sum of the serial number there.
- The page is served by your own computer to itself only. `helper.py --terminal` shows the same as text.

## På norsk

Hjelperen lager minnekortet som starter UltraTrack på en Fujifilm X-T2 med fastvare **4.41**, med sebrastripene, loggen på kortet og advarselen ved start. Ingenting installeres i kameraet. Egen risiko: det er prøvd på ett kamera, og hjelperen er ikke prøvd på Windows, macOS eller med et ekte kort ennå.

1. Hent `xt2-helper.zip` fra [Releases](https://github.com/henrikx/fujifilm-x-t2-cfw/releases), og **pakk ut hele zip-filen**. Ikke *Source code (zip)*: den mangler noe. Legg mappen et sted du kan lagre, for eksempel i Dokumenter.
2. Windows: dobbeltklikk `start-windows.bat`. macOS: dobbeltklikk `start-mac.command`, og trykk *OK* hvis den spør om Terminal får bruke Nedlastinger, Dokumenter eller et flyttbart volum (det er kortet). Linux: høyreklikk `start-linux.sh`, *Kjør som program*.
3. Følg siden som åpnes i nettleseren. Knappen *Norsk* står øverst til høyre.

Med kortet i kameraet: aldri PIXEL MAPPING, fastvareoppdatering eller USB-kabel. Mørkt eller fryst: batteriet ut, kortet ut.

**Autostart** (*Start uten knapper* i hjelperen til Xt2+ 0.6 og før) er et eget valg i menyen, når hverdagskortet virker. **Det skriver til kameraet, og det blir der.** En feil kan gi et kamera som ikke starter, og som kanskje ingen kan reparere, og denne versjonen er aldri kjørt på et ekte kamera. Ingen har installert med denne hjelperen ennå. Det kan slås av igjen, men det er aldri prøvd på et ekte kamera, noe blir liggende, og det kan aldri installeres igjen. Bare Fujifilms oppdatering fjerner det, og den skriver kameraets eneste justeringer på nytt: går strømmen da, kan de være tapt. Knappene gjør det samme uten å skrive noe. Hjelperen lager først en kopi av kameraets minne (den er privat) og et redningskort, og spør kameraet før og etter. To minnekort på 4 til 32 GB anbefales, så du kan beholde redningskortet. Ett er nok: da skrives redningskortet over når det har startet, og hjelperen lager det på nytt hvis kameraet blir mørkt. Ha da datamaskinen, kortleseren og hjelperens mappe for hånden til kameraet har startet som vanlig.

## For the maker

`make_helper.py` makes the zip out of the project's two long builds with all mods (`MODS="iso highlight zebra log startwarn formatguard wifi" LONG_FILE=1 all/build.sh`, and `locked`) and the cards of `BUILD=all-highlight-zebra-log-warn-format-wifi-long sdstart/build.sh`, as recipes without Fujifilm's bytes, and its sum in `xt2-helper.zip.sha256` beside it; neither is committed. Tests: `python3 helper/test_helper.py`, `test_web.py`, `test_zip.py`, and `test_paths.py`, which walks every way through Autostart against a model of the camera and of a user who may be wrong once. `python3 helper/try/try.py --update firmware/4.41/FWUP0010.DAT` shows the finished helper beside a pretend camera; `--state SD-ON` or `--other-rom` gives it another one, and `--one-card` takes the second card away. The commit that `autostart/LICENSE.txt` names has to be a published one, so make the zip for a release from the published branch.
