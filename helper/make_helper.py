#!/usr/bin/env python3
"""Makes the zip for a release: work/helper/xt2-helper.zip. For the maker only; it is not in the zip, and the zip is never committed.
  export MODS="iso highlight zebra log startwarn formatguard wifi"
  LONG_FILE=1 card/build.sh; LONG_FILE=1 all/build.sh locked; LONG_FILE=1 all/build.sh        the two builds, see the README at the top
  LONG_FILE=0 card/build.sh; BUILD=all-highlight-zebra-log-warn-format-wifi-long sdstart/build.sh         the cards of the automatic start (docs/sd-start.md)
  python3 helper/make_helper.py [--update firmware/4.41/FWUP0010.DAT]
Beside it, in xt2-helper.zip.sha256, its sum. The builds go in as recipes: our own bytes, and where the rest stands in Fujifilm's file. No 8 bytes in a row of Fujifilm's are in them; it stops if there are."""
import argparse, json, os, struct, subprocess, sys, zipfile, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import pack
from xt2helper import recipe
FOLDERS = {'trial': 'work/all-locked-highlight-zebra-log-warn-format-wifi-long', 'everyday': 'work/all-highlight-zebra-log-warn-format-wifi-long'}       # all mods (docs/mods.md)
AUTO = {'backup': '1-backup', 'rescue': '2-rescue', 'check': '3-check', 'install': '4-install', 'daily': '6-daily', 'remove': '7-remove'}        # work/sdstart/<folder>
SOURCE = 'https://github.com/henrikx/fujifilm-x-t2-cfw'
NOT_CODE = (':!helper', ':!docs', ':!README.md')                         # of the repository: nothing of it is in the card files
FILES = ['README.md', 'helper.py', 'start-linux.sh', 'start-mac.command', 'start-windows.bat']
RUN = ('.sh', '.command', 'helper.py')

def names():
    """The files that go in as they are."""
    return FILES + sorted(os.path.relpath(os.path.join(d, f), HERE).replace(os.sep, '/') for d, _, files in os.walk(os.path.join(HERE, 'xt2helper')) for f in files if f.endswith(('.py', '.html', '.css', '.js')))

def content(name):
    with open(os.path.join(HERE, name), 'rb') as f: data = f.read()
    return data.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n') if name.endswith('.bat') else data           # Windows looks for a label in the wrong place without

def locked(data): return 'ULTRATRACK TEST'.encode('utf-16-le') in data          # the name in the menu, as the camera has it

def git(*args): return subprocess.run(['git', '-C', ROOT, *args], stdout=subprocess.PIPE, check=True).stdout.decode().strip()

def commit():
    """The newest commit that changed anything that the card files are made of. It is what the licence of sdstart/ asks for, so the files must not come from something else."""
    if git('status', '--porcelain', '--', '.', *NOT_CODE): raise recipe.Bad('there are changes that are not committed: the source of the cards could not be named')
    return git('log', '-1', '--format=%H', '--', '.', *NOT_CODE)

def auto_files(name): return sorted(recipe.NAMES + ((recipe.AUTO[name],) if recipe.AUTO[name] else ()) + (('FFAUTO.BIN',) if name in recipe.LEAVE else ()))

def rescue_parts():
    """What the rescue card's file is made of, from sdstart/rescue.py, as pack.pieces takes it."""
    sys.path.insert(0, os.path.join(ROOT, 'sdstart'))
    try: import rescue
    finally: del sys.path[0]
    return sorted((at, {'seg_230000.bin': 'main', 'seg_440000.bin': 'second'}.get(unpacked, 'flash'), 0 if unpacked else where, length) for at, where, length, unpacked, _ in rescue.PARTS)

def leave(files): return struct.pack('<4s3I', b'FMAS', 1, len(files['ffboot.bin']), zlib.crc32(files['ffboot.bin']))        # as `yes` in sdstart/cards.py

ABOUT = """The files in this folder are recipes: from them and from Fujifilm's own update file the helper makes the six memory cards of the automatic start.

The programs that they give are free software under the GNU General Public License, version 2 only: the whole text is in GPL-2.txt beside this file. No warranty.
(The rest of the helper is under the MIT licence, see LICENSE one folder up. Fujifilm's firmware is Fujifilm's: none of it is here, and the finished cards, which hold some of it, are not to be passed on.)

Their complete source, with the scripts that build them, is the commit
  {commit}
of {source}:
  {source}/tree/{commit}/sdstart
  {source}/archive/{commit}.zip
How to build them is in docs/sd-start.md there: LONG_FILE=0 card/build.sh; BUILD=all-highlight-zebra-log-warn-format-wifi-long sdstart/build.sh, after the build it names (MODS="iso highlight zebra log startwarn formatguard wifi" LONG_FILE=1 all/build.sh)
"""

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--update', default=os.path.join(ROOT, 'firmware', '4.41', recipe.UPDATE_NAME)); p.add_argument('--out', default=os.path.join(ROOT, 'work', 'helper', 'xt2-helper.zip'))
    args = p.parse_args(argv)
    with open(args.update, 'rb') as f: sources = recipe.Sources(f.read())
    built = {name: pack.read(os.path.join(ROOT, folder)) for name, folder in FOLDERS.items()}
    if not locked(built['trial']['ffboot.bin']) or locked(built['everyday']['ffboot.bin']): raise recipe.Bad('the trial build has to be the locked one, and the other one not')
    auto = {name: pack.read(os.path.join(ROOT, 'work', 'sdstart', folder), auto_files(name)) for name, folder in AUTO.items()}
    if auto['daily']['ffboot.bin'] != built['everyday']['ffboot.bin']: raise recipe.Bad('6-daily has to be the ordinary build')
    if auto['daily']['FFAUTO.BIN'] != leave(auto['daily']) or auto['check']['FFAUTO.BIN'] != leave(auto['check']): raise recipe.Bad('FFAUTO.BIN does not belong to ffboot.bin')
    source = commit(); made = pack.recipes([d for files in list(built.values()) + list(auto.values()) for d in files.values()], sources, parts=rescue_parts())
    date = subprocess.run(['git', '-C', ROOT, 'log', '-1', '--format=%cs'], stdout=subprocess.PIPE, check=True).stdout.decode().strip()
    entries = {n: content(n) for n in names()}
    with open(os.path.join(ROOT, 'LICENSE'), 'rb') as f: entries['LICENSE'] = f.read()
    with open(os.path.join(ROOT, 'sdstart', 'GPL-2.txt'), 'rb') as f: entries['autostart/GPL-2.txt'] = f.read()
    entries['autostart/LICENSE.txt'] = ABOUT.format(source=SOURCE, commit=source).encode()
    for name, files in [(f'builds/{n}', f) for n, f in built.items()] + [(f'autostart/{n}', f) for n, f in auto.items()]: entries[name + '.json'] = json.dumps({n: made[recipe.sha(d)] for n, d in files.items()}, separators=(',', ':')).encode()
    entries['builds/date.txt'] = date.encode()
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with zipfile.ZipFile(args.out, 'w') as z:
        for name in sorted(entries):
            info = zipfile.ZipInfo('xt2-helper/' + name, tuple(int(x) for x in date.split('-')) + (12, 0, 0)); info.create_system = 3; info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100755 if name.endswith(RUN) else 0o100644) << 16; z.writestr(info, entries[name])
    with open(args.out, 'rb') as f: data = f.read()
    with open(args.out + '.sha256', 'w', encoding='ascii', newline='\n') as f: f.write(f'{recipe.sha(data)}  {os.path.basename(args.out)}\n')
    print(args.out, len(data), recipe.sha(data)); print(*sorted(entries), sep='\n')

if __name__ == '__main__':
    try: main()
    except (recipe.Bad, OSError) as e: sys.exit(f'Stopped: {e}')
