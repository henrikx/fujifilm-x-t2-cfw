"""Which camera took a picture, and with which firmware: from its EXIF. Reads only."""
import hashlib, re, struct
from .recipe import Bad

def photo(data):
    """{make, model, firmware, camera} of a JPEG straight from the camera. `camera` is a sum of the serial number, or '' if the picture has none: the number itself is not kept."""
    if data[:2] != b'\xff\xd8': raise Bad('not a JPEG')
    at, exif, picture = 2, None, False
    while at + 4 <= len(data) and data[at] == 0xff:
        kind, size = data[at + 1], struct.unpack_from('>H', data, at + 2)[0]
        if kind == 0xda: picture = data.find(b'\xff\xd9', at) > 0; break
        if kind == 0xe1 and data[at + 4:at + 10] == b'Exif\0\0' and exif is None: exif = data[at + 10:at + 2 + size]
        at += 2 + size
    if exif is None: raise Bad('no EXIF')
    if not picture: raise Bad('not a whole JPEG')
    try:
        order = {b'II*\0': '<', b'MM\0*': '>'}[exif[:4]]
        def table(at):
            out = {}
            for k in range(struct.unpack_from(order + 'H', exif, at)[0]):
                tag, kind, n = struct.unpack_from(order + 'HHI', exif, at + 2 + 12 * k)
                if kind == 2:
                    where = at + 10 + 12 * k if n <= 4 else struct.unpack_from(order + 'I', exif, at + 10 + 12 * k)[0]
                    out[tag] = exif[where:where + n].split(b'\0')[0].decode('ascii', 'replace').strip()
                elif kind == 4: out[tag] = struct.unpack_from(order + 'I', exif, at + 10 + 12 * k)[0]
            return out
        first = table(struct.unpack_from(order + 'I', exif, 4)[0])
        more = table(first[0x8769]) if isinstance(first.get(0x8769), int) else {}
    except (KeyError, struct.error): raise Bad('EXIF that can\'t be read')
    text = lambda t, tag: t[tag] if isinstance(t.get(tag), str) else ''
    model, serial = text(first, 0x110), text(more, 0xa431)
    version = re.fullmatch(r'Digital Camera\s+(\S+)\s+Ver\.?\s*(\d+\.\d+)', text(first, 0x131))
    return {'make': text(first, 0x10f), 'model': model, 'firmware': version.group(2) if version and version.group(1) == model else '',
            'camera': hashlib.sha256(b'xt2-helper ' + serial.encode()).hexdigest()[:16] if serial else ''}
