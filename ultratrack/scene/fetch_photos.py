#!/usr/bin/env python3
"""Download photographed panoramas (CC0, polyhaven.com) into work/scenes/photos/, one new directory each, for ultratrack/sim/rebuild/photos.py.
The list with sha256 sums is PHOTOS. The files are untrusted data: only JPEG, only given to ffmpeg's JPEG reader, which writes
the plain samples (8192 x 4096 x 3) beside them; nothing in there is executed."""
import hashlib, os, subprocess, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'work', 'scenes', 'photos')
URL = 'https://dl.polyhaven.org/file/ph-assets/HDRIs/extra/Tonemapped%20JPG/{}.jpg'
SIZE = 8192, 4096
PHOTOS = {
    'belfast_farmhouse': '4a5d52ff45306735ba8a15eab2f6445ec8f1666ce501fe3d7600cadee1311a60',
    'cambridge': '5a483c149196e8cc910ca0b0a4b6877b11fda5974f55cdf13612c7763441cedc',
    'canary_wharf': '62169f131300e52610930edb0d304e3e38a22f3a6b2762c0849ea8824610cf6a',
    'delta_2': '1272ca9970f93822b3d7c2fa6455b54c6f90d187612924df1ddbf4e559a80183',
    'green_point_park': 'e6451627dd3c017ff29408d81060ec379ce737c168cf9e0c3368c84eebcf3c80',
    'immenstadter_horn': '161540f8bb386423296c063c51731106c20a39359b37ed658b0aa404edb65dc0',
    'meadow_2': 'c1ef3ab28fb1f127c54b8fdf2ea99ec43c033837c4517c74637a9897cfdfaa96',
    'pretoria_gardens': '274689dbc5bad4914e8ab2abe2a0c487c96b2a0558fd78d9adb9ba4a86498cd5',
    'schadowplatz': '13247339bc6c51a341ea93a2f3f81fa4943bb0a2e585c89623ef19b0e1096487',
    'stuttgart_hillside': 'a55f1e835ed540c41805a3b757fe074037a983282c928268d8172799397bf4c9',
    'suburban_football_field': '2f6f9ac67d4e80d72fdfbf46b472fbacffba214ea327428bf9054261757e6fad',
    'wide_street_01': '6fc798b65a6ba62d45da328e58dd914adafd160084824a031d3af95785c33e7d',
}

def main():
    for name, want in PHOTOS.items():
        path = os.path.join(DEST, name, name + '.jpg')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            req = urllib.request.Request(URL.format(name), headers={'User-Agent': 'fetch-script'})
            with urllib.request.urlopen(req) as r, open(path + '.part', 'wb') as f:
                while block := r.read(1 << 20):
                    f.write(block)
            os.replace(path + '.part', path)
        with open(path, 'rb') as f:
            got = hashlib.file_digest(f, 'sha256').hexdigest()
        if got != want:
            raise SystemExit(f'{path}: sha256 {got}, expected {want}')
        raw = path[:-3] + 'rgb'
        if not os.path.exists(raw):
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'mjpeg', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'rgb24', raw + '.part'], check=True)
            os.replace(raw + '.part', raw)
        if os.path.getsize(raw) != SIZE[0] * SIZE[1] * 3:
            raise SystemExit(f'{path}: another size than {SIZE}')
    print(f'{len(PHOTOS)} panoramas in {DEST}')

if __name__ == '__main__':
    main()
