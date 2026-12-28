#!/usr/bin/env python3
"""Makes the zip for a release: work/helper/xt2-helper.zip. For the maker only; it is not in the zip, and the zip is never committed.
  LONG_FILE=1 card/build.sh; LONG_FILE=1 all/build.sh locked; LONG_FILE=1 all/build.sh        the two builds, see the README at the top
  python3 helper/make_helper.py [--update firmware/4.41/FWUP0010.DAT]
Beside it, in xt2-helper.zip.sha256, its sum. The builds go in as recipes: our own bytes, and where the rest stands in Fujifilm's file. No 8 bytes in a row of Fujifilm's are in them; it stops if there are."""
import argparse, json, os, subprocess, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import pack
from xt2helper import recipe
FOLDERS = {'trial': 'work/all-locked-long', 'everyday': 'work/all-long'}
FILES = ['README.md', 'helper.py', 'start-linux.sh', 'start-mac.command', 'start-windows.bat']
RUN = ('.sh', '.command', 'helper.py')

def names():
    """The files that go in as they are."""
    return FILES + sorted(os.path.relpath(os.path.join(d, f), HERE).replace(os.sep, '/') for d, _, files in os.walk(os.path.join(HERE, 'xt2helper')) for f in files if f.endswith(('.py', '.html', '.css', '.js')))

def content(name):
    with open(os.path.join(HERE, name), 'rb') as f: data = f.read()
    return data.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n') if name.endswith('.bat') else data           # Windows looks for a label in the wrong place without

def locked(data): return 'ULTRATRACK TEST'.encode('utf-16-le') in data          # the name in the menu, as the camera has it

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--update', default=os.path.join(ROOT, 'firmware', '4.41', recipe.UPDATE_NAME)); p.add_argument('--out', default=os.path.join(ROOT, 'work', 'helper', 'xt2-helper.zip'))
    args = p.parse_args(argv)
    with open(args.update, 'rb') as f: sources = recipe.Sources(f.read())
    built = {name: pack.read(os.path.join(ROOT, folder)) for name, folder in FOLDERS.items()}
    if not locked(built['trial']['ffboot.bin']) or locked(built['everyday']['ffboot.bin']): raise recipe.Bad('the trial build has to be the locked one, and the other one not')
    made = pack.recipes([d for files in built.values() for d in files.values()], sources)
    date = subprocess.run(['git', '-C', ROOT, 'log', '-1', '--format=%cs'], stdout=subprocess.PIPE, check=True).stdout.decode().strip()
    entries = {n: content(n) for n in names()}
    with open(os.path.join(ROOT, 'LICENSE'), 'rb') as f: entries['LICENSE'] = f.read()
    for name, files in built.items(): entries[f'builds/{name}.json'] = json.dumps({n: made[recipe.sha(d)] for n, d in files.items()}, separators=(',', ':')).encode()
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
