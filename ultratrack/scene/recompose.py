"""A virtual camera in a 3D scene, turned fast to recompose: renders what the follower would see, with truth.

Runs inside Blender (bpy is only imported there); the maths below is also used by ultratrack/sim/scene3d.py and the tests.

  flatpak run org.blender.Blender --background --factory-startup --disable-autoexec --python ultratrack/scene/recompose.py -- JOBS.json

JOBS.json: [{"out": directory, "params": {Params fields}}]. Each job writes frame_NNNN.png, frames.npz
(N x 480 x 640 x 3, sRGB) and truth.json (written last). With "still": true it writes one wide still instead
(still.npz: linear light and depth), from which ultratrack/sim/turn.py makes the frames of any turn that only rotates the camera.

Scenes: a head (Suzanne) before a plain wall or in Blender's Classroom demo scene, or a plant outdoors
(ultratrack/scene/outdoor.py). The demo scene and the outdoor models are not committed: ultratrack/scene/fetch_scene.py and
ultratrack/scene/fetch_outdoor.py download them. Start Blender with --disable-autoexec.

Outdoor frames have the camera's real picture area, 640x426 with black rows above and below,
and also get depth.npz: distance along the optical axis in metres of the 426 picture rows (float16,
inf = sky), sharp (pinhole, no motion blur) at the frame's mid-exposure time.

World: the subject's centre is the origin, the camera starts at (0, -distance, 0) looking along +Y, Z is up.
The sensor's full width (23.6 mm) maps to 640 px with square pixels. Image x goes right, y goes DOWN.
"""
import dataclasses, functools, hashlib, json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hand as handheld

W, H = 640, 480
PICTURE = 426               # rows of 3:2 content in outdoor frames
SENSOR = 23.6               # mm, APS-C width
SUBJECT_WIDTH = 0.2         # m
OFFSET = (-220, 0)          # where the move leaves the subject, pixels from the centre
OFFSET_DIAGONAL = (-200, -130)
HAND_DIR = (1.0, 0.0, 0.3)
CLASSROOM = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                         'work', 'scenes', 'classroom', 'classroom', 'classroom.blend')
OUTDOOR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(CLASSROOM))), 'outdoor')
OUTDOOR_WIDTHS = {'flowers': 0.25, 'fern': 0.3}     # m: stands out | looks like the plants around it
MARGIN = 4.0                # degrees that the wide still for shaky turns reaches farther, each way
OVERSAMPLE = 2              # pixels of the wide still per frame pixel, each way
ROOM = 4.0                  # m: farthest subject that is still inside the classroom
VERSION = 2                 # part of the cache name: bump when the scenes or the rendering change
OUTDOOR_VERSION = 1         # the same for the outdoor scene alone

@dataclasses.dataclass(unsafe_hash=True)
class Params:
    scene: str = 'plain'            # plain | classroom | outdoor
    focal: float = 35.0             # mm
    distance: float = None          # m; None: 2 m at 35 mm, in proportion to focal (same subject size)
    speed: float = 100.0            # peak angular speed of the camera, degrees per second
    fps: float = 30.0
    exposure: float = 1 / 150       # s
    fnumber: float = 2.8
    hand: float = 0.02              # m the camera translates during the move (rotation: shake)
    diagonal: bool = False          # yaw and pitch instead of yaw only
    rolling: float = 0.0            # sensor read-out time in s, 0 = global shutter
    samples: int = 32
    warm: int = 3                   # still frames before the move
    tail: int = 8                   # still frames after it
    mask: str = ''                  # '' | marker | silhouette: white on black, no blur, to check the truth
                                    # visible: as silhouette, minus what the outdoor scene hides
    subject: str = ''               # outdoor: flowers | fern
    phase: float = 0.0              # 0..1: how much of a frame later the frames are, relative to the move
    shake: float = 0.0              # hand-held movement (ultratrack/scene/hand.py): 1 = as measured, 0 = as on a perfect gimbal
    seed: int = 0                   # which hand movement
    reach: float = 0.0              # m from the axis the body turns about to the camera; also adds the hand's sway. 0: no translation

    def __post_init__(s):
        if s.distance is None:
            s.distance = 2.0 * s.focal / 35
        if s.scene == 'outdoor':
            s.subject = s.subject or 'flowers'
            if s.subject not in OUTDOOR_WIDTHS:
                raise ValueError(f'no outdoor subject {s.subject!r}')
        if s.reach and (not s.shake or s.hand):
            raise ValueError('reach is part of the hand-held movement: it needs shake, and hand = 0')
        if not 0 <= s.phase < 1:
            raise ValueError('phase must be in [0, 1)')

def focal_px(focal):
    return focal / SENSOR * W

def shutter_fraction(exposure, fps, rolling=0.0):
    """Blender's shutter, in frames: the time from the first row opening to the last one closing."""
    f = (exposure + rolling) * fps
    if f > 1 + 1e-9:
        raise ValueError(f'exposure {exposure:g} s + read-out {rolling:g} s is longer than a frame at {fps:g} fps')
    return f

def subject_width(p):
    return OUTDOOR_WIDTHS[p.subject] if p.scene == 'outdoor' else SUBJECT_WIDTH

def letterbox(picture, fill=0):
    """The 640x426 picture area in the middle of a 640x480 frame."""
    import numpy as np
    out = np.full((H, *picture.shape[1:]), fill, picture.dtype)
    top = (H - PICTURE) // 2
    out[top:top + PICTURE] = picture
    return out

def offset(p):
    return OFFSET_DIAGONAL if p.diagonal else OFFSET

def amplitude(p):
    """(yaw, pitch) in radians that put a subject from the centre to offset(p)."""
    du, dv = offset(p)
    pitch = math.atan(dv / focal_px(p.focal))
    return math.atan(du * math.cos(pitch) / focal_px(p.focal)), pitch

@functools.lru_cache(maxsize=64)
def movement(p):
    """(ultratrack/scene/hand.py's Hand, its tremor in the first frame), or None without shake. The first frame is the half press:
    the subject is on the focus point there, so the tremor counts from it."""
    if not p.shake:
        return None
    h = handheld.Hand(p.seed, math.degrees(math.hypot(*amplitude(p))), p.speed, p.shake)
    return h, h.tremor(frame_time(p, 0))

def duration(p):
    """Seconds of the move: angle = A (1 - cos(pi t / T)) / 2, whose peak speed is A pi / (2 T). A hand's differs a little."""
    if p.shake:
        return movement(p)[0].duration
    return math.pi * math.hypot(*amplitude(p)) / (2 * math.radians(p.speed))

def n_frames(p):
    return p.warm + math.ceil((duration(p) + (handheld.SETTLE if p.shake else 0)) * p.fps - 1e-9) + p.tail

def frame_time(p, i):
    """Mid-exposure time of frame i; the move starts at 0."""
    return (i - p.warm + 0.5 + p.phase) / p.fps

def pose(p, t):
    """(camera position, yaw, pitch) at time t."""
    yaw, pitch = amplitude(p)
    if p.shake:
        h, start = movement(p)
        s = h.progress(t)
        dy, dp, _ = (math.radians(a - b) for a, b in zip(h.tremor(t), start))
    else:
        x = min(max(t / duration(p), 0.0), 1.0)
        s, dy, dp = (1 - math.cos(math.pi * x)) / 2, 0.0, 0.0
    pos = tuple(b + p.hand * s * d for b, d in zip((0.0, -p.distance, 0.0), HAND_DIR))
    if p.reach:
        ahead = axes(yaw * s, pitch * s)[2]
        sway = zip(h.sway(t), h.sway(frame_time(p, 0)))
        pos = tuple(a + p.reach * (b - c) + d - e for a, b, c, (d, e) in zip(pos, ahead, (0, 1, 0), sway))
    return pos, yaw * s + dy, pitch * s + dp

def roll(p, t):
    """Radians that the camera is turned about its optical axis at time t; positive: its right side goes up."""
    return math.radians(movement(p)[0].tremor(t)[2] - movement(p)[1][2]) if p.shake else 0.0

def axes(yaw, pitch, roll=0.0):
    """The camera's (right, up, forward) in the world; without roll that is Blender's camera rotation XYZ = (90 deg + pitch, 0, yaw)."""
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    right, up, forward = (cy, sy, 0), (sy * sp, -cy * sp, cp), (-sy * cp, cy * cp, sp)
    if roll:
        c, s = math.cos(roll), math.sin(roll)
        right, up = tuple(c * a + s * b for a, b in zip(right, up)), tuple(c * b - s * a for a, b in zip(right, up))
    return right, up, forward

def project(pos, yaw, pitch, point, focal, roll=0.0):
    """Pinhole: (u, v, depth) of a world point."""
    d = [a - b for a, b in zip(point, pos)]
    x, y, z = (sum(a * b for a, b in zip(axis, d)) for axis in axes(yaw, pitch, roll))
    f = focal_px(focal)
    return W / 2 + f * x / z, H / 2 - f * y / z, z

def truth(p, i):
    t = frame_time(p, i)
    v = H / 2
    margin = (H - PICTURE) // 2 if p.scene == 'outdoor' else 0
    for _ in range(3 if p.rolling else 1):      # rolling shutter: the time of the subject's row
        row = t + (v / H - 0.5) * p.rolling
        pos, yaw, pitch = pose(p, row)
        turned = roll(p, row)
        u, v, z = project(pos, yaw, pitch, (0, 0, 0), p.focal, turned)
    return dict(time_ms=round(i * 1000 / p.fps), x=u, y=v, size=focal_px(p.focal) * subject_width(p) / z,
                visible=0 <= u < W and margin <= v < H - margin, distance=math.dist(pos, (0, 0, 0)),
                yaw=math.degrees(yaw), pitch=math.degrees(pitch), roll=math.degrees(turned))

def still_view(p):
    """(yaw, pitch, width, height in pixels) of the still that covers all frames of the horizontal and the diagonal
    turn, taken from the start position with OVERSAMPLE times the frames' pixels per degree in its centre."""
    ends = [(0.0, 0.0)] + [amplitude(dataclasses.replace(p, diagonal=d)) for d in (False, True)]
    if p.shake:
        m = math.radians(MARGIN)
        ends = [(y + a, q + b) for y, q in ends for a in (-m, m) for b in (-m, m)]
    yaw, pitch = ((min(e[k] for e in ends) + max(e[k] for e in ends)) / 2 for k in (0, 1))
    f = focal_px(p.focal)
    rows = PICTURE if p.scene == 'outdoor' else H
    a = b = 0
    for e in ends:
        right, up, forward = axes(*e)
        for x in (-W / 2 / f, W / 2 / f):
            for y in (-rows / 2 / f, rows / 2 / f):
                d = [x * i + y * j + k for i, j, k in zip(right, up, forward)]
                s = [sum(i * j for i, j in zip(axis, d)) for axis in axes(yaw, pitch)]
                a, b = max(a, abs(s[0] / s[2])), max(b, abs(s[1] / s[2]))
    return yaw, pitch, *(2 * math.ceil(OVERSAMPLE * f * t * 1.02 + 4) for t in (a, b))

def still_name(p):
    keep = dict(scene=p.scene, subject=p.subject, focal=p.focal, distance=p.distance, fnumber=p.fnumber, samples=p.samples)
    if p.shake:
        keep['margin'] = MARGIN
    full = json.dumps([VERSION, OUTDOOR_VERSION, OVERSAMPLE, OFFSET, OFFSET_DIAGONAL, keep], sort_keys=True)
    return f"still-{p.scene}{'-' + p.subject if p.subject else ''}-f{p.focal:g}-{hashlib.sha1(full.encode()).hexdigest()[:10]}"

def cache_name(p):
    d = dataclasses.asdict(p)
    if p.shake:
        d['hand version'] = handheld.VERSION
    else:
        d['seed'] = 0
    for name, default in (('subject', ''), ('phase', 0.0), ('shake', 0.0), ('seed', 0), ('reach', 0.0)):     # added later: older names stay valid
        if d[name] == default:
            del d[name]
    full = json.dumps([VERSION, d] + ([OUTDOOR_VERSION] if p.scene == 'outdoor' else []), sort_keys=True)
    return (f"{p.scene}{'-' + p.subject if p.subject else ''}-f{p.focal:g}-v{p.speed:g}-fps{p.fps:g}-sh{1 / p.exposure:.0f}-{'diag' if p.diagonal else 'hor'}"
            f"{'-' + p.mask if p.mask else ''}-{hashlib.sha1(full.encode()).hexdigest()[:10]}")

# --- Blender -------------------------------------------------------------------------------------------------

def material(bpy, name, colors, feature, emission=False):
    """Procedural noise between three colours; feature: size of the noise in metres."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    if emission:
        sh = nt.nodes.new('ShaderNodeEmission')
        sh.inputs['Color'].default_value = (1, 1, 1, 1)
    else:
        sh = nt.nodes.new('ShaderNodeBsdfPrincipled')
        sh.inputs['Roughness'].default_value = 0.8
        co, noise, ramp = (nt.nodes.new(t) for t in ('ShaderNodeTexCoord', 'ShaderNodeTexNoise', 'ShaderNodeValToRGB'))
        noise.inputs['Scale'].default_value = 1 / feature
        noise.inputs['Detail'].default_value = 2
        el = ramp.color_ramp.elements
        el.new(0.5)
        for e, pos, c in zip(el, (0.38, 0.5, 0.62), colors):
            e.position, e.color = pos, (*c, 1)
        nt.links.new(co.outputs['Object'], noise.inputs['Vector'])
        nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        nt.links.new(ramp.outputs['Color'], sh.inputs['Base Color'])
    nt.links.new(sh.outputs[0], out.inputs['Surface'])
    return m

SKIN = ((0.12, 0.05, 0.03), (0.55, 0.28, 0.17), (0.85, 0.6, 0.45))

def mesh_object(bpy, kind, width, mat, location, rotation=(0, 0, 0)):
    """A head (Suzanne), cube or ball `width` metres wide, its bounding box centred on its origin."""
    from mathutils import Matrix, Vector
    add = {'head': bpy.ops.mesh.primitive_monkey_add, 'cube': bpy.ops.mesh.primitive_cube_add,
           'ball': bpy.ops.mesh.primitive_ico_sphere_add}[kind]
    add(**({'subdivisions': 4} if kind == 'ball' else {}))
    o = bpy.context.object
    me = o.data
    if kind == 'head':      # smoother head
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=2, use_grid_fill=True, smooth=1.0)
        bm.to_mesh(me)
        bm.free()
    lo, hi = (Vector([f(v.co[k] for v in me.vertices) for k in range(3)]) for f in (min, max))
    me.transform(Matrix.Scale(width / (hi.x - lo.x), 4) @ Matrix.Translation(-(lo + hi) / 2))
    me.materials.append(mat)
    o.location, o.rotation_euler = location, rotation
    return o

def background(bpy, p):
    """The plain case: one soft wall behind the subject, 2.5 subject distances from the start position."""
    unit = p.distance * SENSOR / p.focal       # frame width at the subject's distance
    bpy.ops.mesh.primitive_plane_add(size=20 * unit, location=(0, 1.5 * p.distance, 0), rotation=(math.pi / 2, 0, 0))
    bpy.context.object.data.materials.append(
        material(bpy, 'wall', ((0.16, 0.2, 0.26), (0.24, 0.29, 0.34), (0.34, 0.38, 0.4)), 0.3 * unit * 2.5))

def open_classroom(bpy, p):
    """Blender's Classroom demo scene (ultratrack/scene/fetch_scene.py) with its own lights. Returns the scene and an empty
    at the subject's place, p.distance ahead of the file's camera and level with it; our camera and head are its
    children, so the truth maths is the same as in the plain scene."""
    bpy.ops.wm.open_mainfile(filepath=CLASSROOM, load_ui=False, use_scripts=False)
    sc = bpy.context.scene
    old = sc.camera
    eye, heading = old.matrix_world.translation.copy(), old.matrix_world.to_euler().z
    if p.distance > ROOM:
        raise ValueError(f'the classroom is too small for a subject {p.distance:g} m away; use the plain scene')
    bpy.data.objects.remove(old)
    anchor = bpy.data.objects.new('anchor', None)
    anchor.location = (eye.x - p.distance * math.sin(heading), eye.y + p.distance * math.cos(heading), eye.z)
    anchor.rotation_euler = (0, 0, heading)
    sc.collection.objects.link(anchor)
    sc.render.use_compositing = sc.render.use_sequencer = False
    sc.render.use_border = False
    return sc, anchor

def build(bpy, p):
    classroom, outside = p.scene == 'classroom', p.scene == 'outdoor'
    if classroom:
        sc, anchor = open_classroom(bpy, p)
        if p.mask:          # only our head and camera, on black
            for o in sc.objects:
                o.hide_render = o is not anchor
    elif outside:
        import outdoor
        sc, anchor = outdoor.open_outdoor(bpy, p, OUTDOOR, subject_width(p), project)
        if p.mask == 'marker':
            for o in sc.objects:
                o.hide_render = o is not anchor
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc, anchor = bpy.context.scene, None
    unit = p.distance * SENSOR / p.focal
    if p.mask == 'marker':
        head = mesh_object(bpy, 'ball', 12 / focal_px(p.focal) * p.distance, material(bpy, 'm', None, 1, True), (0, 0, 0))
        head.parent = anchor
    elif not outside:
        mat = material(bpy, 'subject', SKIN, 0.03 * unit / 1.35, emission=bool(p.mask))
        head = mesh_object(bpy, 'head', SUBJECT_WIDTH, mat, (0, 0, 0))
        head.parent = anchor
    if p.mask or p.scene == 'plain':
        world = bpy.data.worlds.new('w')
        sc.world = world
        world.use_nodes = True
        bg = world.node_tree.nodes['Background']
        bg.inputs['Color'].default_value = (0, 0, 0, 1) if p.mask else (0.6, 0.65, 0.7, 1)
        bg.inputs['Strength'].default_value = 0.6
    if not p.mask and p.scene == 'plain':
        background(bpy, p)
        sun = bpy.data.lights.new('sun', 'SUN')
        sun.energy, sun.angle = 3.0, 0.1
        o = bpy.data.objects.new('sun', sun)
        o.rotation_euler = (math.radians(45), math.radians(-30), 0)
        sc.collection.objects.link(o)

    cam = bpy.data.cameras.new('cam')
    cam.sensor_width, cam.sensor_fit, cam.lens = SENSOR, 'HORIZONTAL', p.focal
    cam.clip_end = 1000
    cam.dof.use_dof = not p.mask
    cam.dof.focus_distance = p.distance     # focused on the subject at the start and left there
    cam.dof.aperture_fstop = p.fnumber
    c = bpy.data.objects.new('cam', cam)
    sc.collection.objects.link(c)
    sc.camera = c
    c.parent = anchor

    r = sc.render
    r.engine = 'CYCLES'
    r.resolution_x, r.resolution_y, r.resolution_percentage = W, PICTURE if outside else H, 100
    r.fps, r.fps_base = 1000, 1000 / p.fps
    r.threads_mode, r.threads = 'FIXED', min(8, os.cpu_count())
    r.image_settings.file_format, r.image_settings.color_mode = 'PNG', 'RGB'
    r.use_persistent_data = True
    sc.cycles.samples, sc.cycles.use_denoising, sc.cycles.seed = p.samples, classroom or outside, 1
    sc.cycles.device = 'CPU'
    sc.view_settings.view_transform = 'Standard'       # plain sRGB encoding
    r.use_motion_blur = not p.mask
    r.motion_blur_position = 'CENTER'
    r.motion_blur_shutter = shutter_fraction(p.exposure, p.fps, p.rolling)
    sc.cycles.rolling_shutter_type = 'NONE'
    if p.rolling:
        sc.cycles.rolling_shutter_type = 'TOP'
        sc.cycles.rolling_shutter_duration = p.exposure / (p.exposure + p.rolling)

    # Blender frame i + 1 is our frame i; 16 keys per frame give the motion blur the real path
    bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
    from mathutils import Matrix
    c.rotation_mode = 'QUATERNION'          # XYZ angles cannot hold yaw, pitch and roll in our order
    for k in range(-16, 16 * n_frames(p) + 1):
        pos, yaw, pitch = pose(p, frame_time(p, k / 16))
        right, up, forward = axes(yaw, pitch, roll(p, frame_time(p, k / 16)))
        c.location, c.rotation_quaternion = pos, Matrix((right, up, [-x for x in forward])).transposed().to_quaternion()
        c.keyframe_insert('location', frame=1 + k / 16)
        c.keyframe_insert('rotation_quaternion', frame=1 + k / 16)
    return sc

def exr_output(sc):
    sc.view_layers[0].use_pass_z = True
    sc.render.image_settings.media_type = 'MULTI_LAYER_IMAGE'
    sc.render.image_settings.file_format = 'OPEN_EXR_MULTILAYER'

def read_pass(sc, path, name, channels):
    """One pass of a multi-layer EXR as rows x columns x channels, floats."""
    import OpenImageIO as oiio
    f = oiio.ImageInput.open(path)
    part = 0
    while f.seek_subimage(part, 0):         # one part per pass
        label = f.spec().getattribute('name', oiio.STRING)
        names = [f'{label}.{n}' for n in f.spec().channelnames]
        k = [next((i for i, n in enumerate(names) if name in n and n.split('.')[-1] in c), None) for c in channels]
        if None not in k:
            a = f.read_image(part, 0, 0, len(names), oiio.FLOAT)
            f.close()
            return a.reshape(sc.render.resolution_y, sc.render.resolution_x, -1)[..., k]
        part += 1
    raise RuntimeError(f'no {name} pass in the render')

def pinhole(sc):
    """One ray per pixel, no lens or motion blur: for depth."""
    sc.camera.data.dof.use_dof = sc.render.use_motion_blur = sc.cycles.use_denoising = False
    sc.cycles.samples, sc.cycles.max_bounces, sc.render.filter_size = 1, 0, 0.01

def shoot(bpy, sc, path):
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)

def read_depth(sc, path):
    """Metres along the optical axis, inf = sky."""
    import numpy as np
    z = read_pass(sc, path, 'Depth', ('ZV',))[..., 0]
    return np.where(z > 1e4, np.inf, np.minimum(z, 6e4)).astype(np.float16)

def render_depth(bpy, sc, count, out):
    import numpy as np
    pinhole(sc)
    exr_output(sc)
    path = os.path.join(out, 'depth.exr')
    depth = []
    for i in range(count):
        sc.frame_set(i + 1)
        shoot(bpy, sc, path)
        depth.append(read_depth(sc, path))
    os.remove(path)
    np.savez_compressed(os.path.join(out, 'depth.npz'), depth=depth)

def render_still(bpy, p, out):
    """The wide still of still_view(p): lens, focus and aperture as at the start, on a larger sensor."""
    import numpy as np
    os.makedirs(out, exist_ok=True)
    sc = build(bpy, p)
    yaw, pitch, w, h = still_view(p)
    c, r = sc.camera, sc.render
    c.animation_data_clear()
    c.rotation_mode = 'XYZ'
    c.location, c.rotation_euler = (0, -p.distance, 0), (math.pi / 2 + pitch, 0, yaw)
    c.data.sensor_width = SENSOR * w / (W * OVERSAMPLE)
    c.data.dof.focus_distance = project((0, -p.distance, 0), yaw, pitch, (0, 0, 0), p.focal)[2]
    r.resolution_x, r.resolution_y, r.use_motion_blur = w, h, False
    exr_output(sc)
    path = os.path.join(out, 'still.exr')
    shoot(bpy, sc, path)
    rgb = read_pass(sc, path, 'Combined', ('RX', 'GY', 'BZ')).astype(np.float16)
    pinhole(sc)
    shoot(bpy, sc, path)
    np.savez_compressed(os.path.join(out, 'still.npz.part'), rgb=rgb, depth=read_depth(sc, path))
    os.remove(path)
    os.replace(os.path.join(out, 'still.npz.part.npz'), os.path.join(out, 'still.npz'))

def render(bpy, p, out):
    import numpy as np
    os.makedirs(out, exist_ok=True)
    sc = build(bpy, p)
    rgb = np.empty((n_frames(p), H, W, 3), np.uint8)
    for i in range(len(rgb)):
        path = os.path.join(out, f'frame_{i:04d}.png')
        sc.frame_set(i + 1)
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(path)
        a = np.empty(W * img.size[1] * 4, np.float32)
        img.pixels.foreach_get(a)          # bottom row first
        a = np.rint(a.reshape(-1, W, 4)[::-1, :, :3] * 255)
        rgb[i] = letterbox(a) if len(a) == PICTURE else a
        bpy.data.images.remove(img)
    np.savez_compressed(os.path.join(out, 'frames.npz'), rgb=rgb)
    if p.scene == 'outdoor' and not p.mask:
        render_depth(bpy, sc, len(rgb), out)
    with open(os.path.join(out, 'truth.json'), 'w') as f:
        json.dump(dict(params=dataclasses.asdict(p), frames=[truth(p, i) for i in range(len(rgb))]), f, indent=1)

def main():
    import bpy
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    with open(sys.argv[sys.argv.index('--') + 1]) as f:
        jobs = json.load(f)
    for n, job in enumerate(jobs):
        (render_still if job.get('still') else render)(bpy, Params(**job['params']), job['out'])
        print(f'JOB {n + 1}/{len(jobs)} {os.path.basename(job["out"])}', flush=True)

if __name__ == '__main__':
    main()
