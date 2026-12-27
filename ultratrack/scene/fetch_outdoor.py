#!/usr/bin/env python3
"""Download the outdoor scene's models, ground texture and sky (all CC0, polyhaven.com) into work/scenes/outdoor/,
one new directory per asset. The list with URLs and sha256 sums is outdoor_files.json. The files are untrusted
data: nothing in there is executed, and Blender only links meshes out of them with script execution off."""
import hashlib, json, os, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'work', 'scenes', 'outdoor')

def main():
    with open(os.path.join(HERE, 'outdoor_files.json')) as f:
        files = json.load(f)
    for name, (url, want) in files.items():
        path = os.path.normpath(os.path.join(DEST, name))
        if not path.startswith(DEST + os.sep) or not url.startswith('https://dl.polyhaven.org/'):
            raise SystemExit(f'{name}: unexpected path or URL')
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            req = urllib.request.Request(url, headers={'User-Agent': 'fetch-script'})
            with urllib.request.urlopen(req) as r, open(path + '.part', 'wb') as f:
                while block := r.read(1 << 20):
                    f.write(block)
            os.replace(path + '.part', path)
        with open(path, 'rb') as f:
            got = hashlib.file_digest(f, 'sha256').hexdigest()
        if got != want:
            raise SystemExit(f'{path}: sha256 {got}, expected {want}')
    print(f'{len(files)} files in {DEST}')

if __name__ == '__main__':
    main()
