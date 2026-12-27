"""Small things in photographed panoramas (ultratrack/scene/fetch_photos.py), seen by a turning hand-held camera: is what works on the drawn subjects
true of real pictures? The camera stands still, as the picture was taken from one place: the hand's rotation is there, its translation is not.
Noise, exposure and rows without a picture are those of worlds.py.

SUBJECTS were chosen by eye and written down before the first run; what they are is in the comments. (column, row, size) in the panorama,
size in pixels of the camera's 640 wide picture. FIRST were used while working on the tracker, SECOND and
THIRD only to judge it.
Case: photo:<panorama>.<number>:<turn, pixels per frame; 0: held still>."""
import functools, os
import numpy as np
import chase, scene3d
from chase import Frame, H, W

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'work', 'scenes', 'photos')
WIDTH, HEIGHT = 8192, 4096
PER_DEGREE = 17
FOCAL = PER_DEGREE * 180 / np.pi            # pixels; 35 mm
LEAST = 16                                  # smaller things are marked as if they had this size: 8 pixels beside is still on the spot
FIRST = {
    # white flower, another, burnt patch, flower head, gap in the leaves, leafy shoot, flower
    'meadow_2': [(1805, 2018, 13), (1880, 2018, 9), (407, 2195, 39), (3256, 2048, 11), (7622, 1918, 31), (4926, 2202, 55), (5071, 2195, 11)],
    # give way sign, crossing sign, woman, no entry sign, blue sign far off, lorry, stones
    'wide_street_01': [(1026, 1989, 17), (1260, 2003, 16), (2167, 2083, 20), (6775, 1994, 11), (2914, 2051, 9), (7192, 2026, 22), (2421, 2133, 24)],
    # shed, stone bench, litter bin, lamp, tag on the fence, board, white box far off, stone
    'delta_2': [(1342, 2041, 43), (4387, 2120, 39), (4225, 2208, 35), (3528, 2046, 20), (3487, 2106, 11), (3112, 2077, 27), (7605, 2094, 9), (4243, 2257, 24)],
    # insulators on posts (3), post, spruce far off, white stones, dead wood
    'immenstadter_horn': [(1316, 2147, 10), (2266, 2180, 12), (3280, 2130, 13), (499, 2155, 11), (7956, 2004, 14), (16, 2143, 24), (7919, 2101, 39)]}
SECOND = {
    # orange sign, row of posts, white fence, small sign, bush, young tree, bare earth
    'pretoria_gardens': [(2514, 2072, 20), (2765, 2096, 39), (67, 2071, 16), (7586, 2057, 9), (7651, 2052, 30), (7725, 2052, 16), (3009, 2131, 35)],
    # people (2), white board, birds on the grass (4), man, white board, bins, lighthouse, small sign
    'green_point_park': [(291, 2059, 13), (714, 2059, 14), (1148, 2059, 13), (3446, 2111, 13), (3522, 2113, 9), (3830, 2130, 11), (3962, 2125, 14),
                         (7736, 2054, 14), (8034, 2068, 17), (5074, 2077, 47), (4491, 2003, 27), (5484, 2067, 9)],
    # fire exit sign, notices (2), lights in the wall (2), lamp, lamp, clock, man in a bright jacket, traffic light
    'canary_wharf': [(3137, 1982, 33), (3137, 2027, 22), (5069, 2031, 22), (2891, 2127, 14), (2632, 2038, 11), (2983, 1898, 27), (3251, 1867, 30),
                     (2564, 1983, 11), (1241, 2018, 17), (5706, 1958, 11)],
    # post, box, bush far off, dark spot in the grass, bush, post, dark spot, bird on a trunk, trees on the ridge
    'belfast_farmhouse': [(495, 2124, 13), (4821, 2126, 61), (5461, 2022, 47), (5824, 2262, 11), (7971, 2098, 59), (7380, 2228, 13), (2930, 2104, 17),
                          (1400, 1981, 11), (5044, 1939, 9)]}
THIRD = {
    # roses (3), lamp on a wall, plant in a pot, lamp on a wall, board on the ground, wheelbarrow, traffic cone, notice
    'cambridge': [(876, 2018, 35), (624, 2061, 14), (900, 2092, 9), (5079, 1968, 26), (4376, 2109, 50), (5944, 1995, 22), (5533, 2084, 22), (5775, 2087, 25),
                  (6390, 2137, 40), (6816, 2185, 40)],
    # shop sign, small sign, striped stand, bush in a pot, map, shop sign, logo on glass, plate, notice, small sign
    'schadowplatz': [(628, 1970, 20), (938, 1957, 16), (727, 2064, 35), (4760, 2125, 40), (5530, 2045, 40), (5458, 1947, 35), (7125, 1955, 35), (6669, 1926, 14),
                     (7286, 2040, 28), (8064, 2037, 16)],
    # yellow bush, red container, yellow digger, yellow box, litter bin, snow, blue box, white car, two firs
    'stuttgart_hillside': [(3832, 1981, 20), (6591, 2241, 35), (6765, 2242, 30), (7514, 2164, 18), (8184, 2132, 20), (358, 2111, 30), (6851, 2226, 14),
                           (6339, 2260, 18), (7398, 2067, 25)],
    # something white in the grass, dish aerials (2), door, stones at a wall, round sign, houses far off, car, rollers
    'suburban_football_field': [(217, 2120, 8), (1712, 1957, 16), (2775, 1953, 16), (336, 2064, 22), (1072, 2070, 20), (8127, 2011, 25), (5299, 2056, 30),
                                (3262, 2036, 25), (7263, 2086, 30)]}

def cases(subjects, turns=(0, 60, 120)):
    return [f'photo:{name}.{k}:{v}' for name, s in subjects.items() for k in range(len(s)) for v in turns]

@functools.lru_cache(1)
def panorama(name):
    return np.memmap(os.path.join(FOLDER, name, name + '.rgb'), np.uint8, 'r').reshape(HEIGHT, WIDTH, 3)

def turned(yaw, pitch, roll):
    """Camera to world: x right, y down, z ahead. Radians; yaw to the right, pitch down."""
    (a, b), (c, d), (e, f) = ((np.cos(v), np.sin(v)) for v in (yaw, pitch, roll))
    return np.array([[a, 0, b], [0, 1, 0], [-b, 0, a]]) @ np.array([[1, 0, 0], [0, c, d], [0, -d, c]]) @ np.array([[e, -f, 0], [f, e, 0], [0, 0, 1]])

class Photo:
    """camera(t): offset (x, y) in pixels, as in worlds.World; roll(t): degrees. The subject is at `place` for a camera at (0, 0)."""
    def __init__(s, name, number, seed, camera, place, roll=None, exposure=8.0, noise=2.0):
        s.picture = panorama(name)
        u, v, size = {**FIRST, **SECOND, **THIRD}[name][number]
        s.camera, s.roll, s.exposure, s.noise, s.seed, s.size = camera, roll or (lambda t: 0.), exposure, noise, seed, max(size, LEAST)
        lon, lat = u / WIDTH * 2 * np.pi, (v / HEIGHT - .5) * np.pi
        s.ray = np.array([np.cos(lat) * np.sin(lon), np.sin(lat), np.cos(lat) * np.cos(lon)])
        s.yaw, s.pitch = lon - np.arctan((place[0] - W / 2) / FOCAL), lat - np.arctan((place[1] - H / 2) / FOCAL)

    def matrix(s, t):
        x, y = s.camera(t)
        return turned(s.yaw + np.radians(x / PER_DEGREE), s.pitch + np.radians(y / PER_DEGREE), np.radians(s.roll(t)))

    def where(s, t):
        x, y, z = s.matrix(t).T @ s.ray
        return (x / z * FOCAL + W / 2, y / z * FOCAL + H / 2) if z > 0 else (-1e4, -1e4)

    def _render(s, t):
        x, y = np.meshgrid((np.arange(W) - W / 2) / FOCAL, (np.arange(H) - H / 2) / FOCAL)
        d = np.stack([x, y, np.ones_like(x)], -1) @ s.matrix(t).T
        u = np.arctan2(d[..., 0], d[..., 2]) / (2 * np.pi) * WIDTH
        v = np.clip((np.arctan2(d[..., 1], np.hypot(d[..., 0], d[..., 2])) / np.pi + .5) * HEIGHT, 0, HEIGHT - 1.001)
        i, j = np.floor(u).astype(int), v.astype(int)
        a, b = (u - i)[..., None], (v - j)[..., None]
        top, low = j.min(), j.max() + 2
        rows, j = np.asarray(s.picture[top:low], np.float32), j - top
        at = lambda dy, dx: rows[j + dy, (i + dx) % WIDTH]
        return (at(0, 0) * (1 - a) + at(0, 1) * a) * (1 - b) + (at(1, 0) * (1 - a) + at(1, 1) * a) * b

    def frame(s, t):
        a, b = t - s.exposure / 2, t + s.exposure / 2
        smear = np.hypot(*np.subtract(s.where(a), s.where(b)))
        n = 1 if smear < .5 else min(8, int(smear / 3) + 2)
        img = sum(s._render(u) for u in ([t] if n == 1 else np.linspace(a, b, n))) / n
        img = img + np.random.default_rng((s.seed, int(t * 1000))).normal(0, s.noise, img.shape)
        x, y = s.where(t)
        out = scene3d.ycc(np.clip(img, 0, 255).astype(np.float32))
        out[:chase.BAND] = out[H - chase.BAND:] = 0, 128, 128
        return Frame(out, int(round(t)), x, y, s.size, bool(0 < x < W and chase.BAND < y < H - chase.BAND))
