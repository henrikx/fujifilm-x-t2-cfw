#!/usr/bin/env python3
"""Download Blender's Classroom demo scene (by Christophe Seux, CC0, blender.org/download/demo-files) into
work/scenes/classroom/. The files are untrusted data: nothing in there is executed, and Blender opens the .blend
with script execution off."""
import hashlib, os, urllib.request, zipfile

URL = 'https://download.blender.org/demo/test/classroom.zip'
SHA256 = '0f0ecc58d45f12b2f4272a53e2d8e69135518e16e956b118f10c20d8dcfdf5e6'
DEST = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'work', 'scenes', 'classroom')

def main():
    os.makedirs(DEST, exist_ok=True)
    path = os.path.join(DEST, 'classroom.zip')
    if not os.path.exists(path):
        urllib.request.urlretrieve(URL, path)
    with open(path, 'rb') as f:
        got = hashlib.file_digest(f, 'sha256').hexdigest()
    if got != SHA256:
        raise SystemExit(f'{path}: sha256 {got}, expected {SHA256}')
    with zipfile.ZipFile(path) as z:
        z.extractall(DEST)          # zipfile drops absolute paths and ".."
    print(os.path.join(DEST, 'classroom', 'classroom.blend'))

if __name__ == '__main__':
    main()
