"""The outdoor scene for ultratrack/scene/recompose.py: a sunny meadow edge with trees, shrubs, ferns and grass, built by this
script from Poly Haven models (CC0, ultratrack/scene/fetch_outdoor.py). Only meshes are taken out of the downloaded files.

Everything is placed relative to an empty at the subject's centre (`anchor`) that is tilted so that the camera,
p.distance behind it, looks slightly down from eye height of someone crouching. World: ground near z = 0, metres.
Nothing stands between the camera's path and the subject. Runs inside Blender only.
"""
import math, os, random

HEIGHT = 0.26           # m the camera is above the subject at 2 m; up to HEIGHT_MAX farther away
HEIGHT_MAX = 0.8
SUN_TURN = 100          # degrees the sky is turned about the vertical
SKY = 1.6               # strength of the sky image, sets the exposure

TREES = [  # model, x, y (m, subject at 0, 0), scale, turn (degrees)
    ('jacaranda_tree_LOD1', -9, 30, 0.6, 0), ('jacaranda_tree_LOD1', 17, 42, 0.7, 100), ('jacaranda_tree_LOD1', 32, 28, 0.5, 220),
    ('jacaranda_tree_LOD1', 2, 62, 0.8, 300), ('jacaranda_tree_LOD1', 45, 48, 0.8, 30), ('jacaranda_tree_LOD1', -30, 48, 0.8, 160),
    ('tree_small_02_LOD1', 2.6, 11, 1.0, 0), ('tree_small_02_LOD1', -3.2, 9, 0.9, 120), ('tree_small_02_LOD1', 8, 8.5, 0.9, 200),
    ('tree_small_02_LOD1', 12, 16, 1.2, 70), ('island_tree_02_LOD1', 5.4, 13, 1.0, 40), ('island_tree_02_LOD1', -7, 17, 1.2, 250),
    ('searsia_lucida_a_LOD1', 1.0, 6.2, 0.8, 0), ('searsia_lucida_b_LOD1', 4.3, 5.2, 0.8, 80), ('searsia_lucida_c_LOD1', -1.7, 5.0, 0.7, 40),
    ('searsia_lucida_d_LOD1', 2.6, 3.6, 0.6, 200), ('searsia_lucida_e_LOD1', 6.0, 3.0, 0.9, 10), ('searsia_lucida_f_LOD1', -0.9, 2.6, 0.6, 0),
    ('searsia_lucida_a_LOD1', 9, 6.5, 0.9, 150), ('dead_tree_trunk_02_LOD1', 2.9, 2.2, 0.55, 25), ('tree_stump_01', -0.75, 1.3, 0.5, 0),
    ('rock_moss_set_01_rock02', 1.35, 1.0, 0.16, 30), ('rock_moss_set_01_rock04', -1.3, 0.3, 0.14, 0), ('rock_moss_set_01_rock05', 0.55, 2.4, 0.2, 110),
    ('fern_02_a', 0.40, 0.30, 0.6, 50), ('fern_02_a', -0.42, 0.25, 0.55, 200), ('fern_02_d', 0.47, -0.12, 0.6, 80), ('fern_02_a', 0.02, 0.62, 0.65, 160), ('fern_02_d', 0.75, 0.0, 0.6, 0), ('fern_02_b', 0.1, 1.2, 0.5, 90),
    ('fern_02_c', 1.1, 0.5, 0.5, 10), ('fern_02_b', -0.75, 0.6, 0.45, 300), ('fern_02_c', 1.7, 0.1, 0.6, 130), ('fern_02_a', -0.35, 0.95, 0.7, 20),
]
NEAR = [  # as TREES, but x, y are relative to the point under the camera (for a 35 mm lens; angles from the first view)
    ('nettle_plant_tall_a_LOD0', 0.34, 1.05, 1.0, 0), ('nettle_plant_tall_b_LOD0', 0.41, 1.1, 1.0, 90), ('shrub_04_c_LOD0', 0.55, 1.05, 0.9, 0),
    ('shrub_01_a_LOD0', 0.52, 1.35, 0.8, 45), ('fern_02_d', 0.8, 1.2, 0.5, 0), ('shrub_04_d_LOD0', -0.38, 1.15, 0.8, 0),
    ('nettle_plant_medium_a_LOD0', -0.33, 1.3, 1.2, 0), ('shrub_01_b_LOD0', 0.75, 0.95, 0.8, 120),
]
# (models, clumps per m2 near, scale)
TURF = [
    (['grass_medium_01_geonodes_large_a_LOD1', 'grass_medium_01_geonodes_large_b_LOD1', 'grass_medium_01_geonodes_large_c_LOD1',
      'grass_medium_01_geonodes_mid_a_LOD1', 'grass_medium_01_geonodes_mid_b_LOD1'], 60, 0.7),
    (['fern_02_a', 'fern_02_d', 'shrub_01_b_LOD0', 'shrub_04_b_LOD0', 'nettle_plant_tall_a_LOD0', 'dandelion_01_a_LOD0', 'dandelion_01_b_LOD0'], 4, 0.6),
]
SHORT = ['grass_medium_01_geonodes_small_a_LOD1', 'grass_medium_01_geonodes_small_b_LOD0']      # beside the line of sight
SUBJECTS = {  # models with x, y, scale, turn; together scaled to the width in recompose.OUTDOOR_WIDTHS
    'flowers': [('flower_gazania_h_LOD0', 0, 0, 1, 0), ('flower_gazania_g_LOD0', 0.07, -0.05, 1, 80), ('flower_gazania_f_LOD0', -0.08, -0.03, 1, 200)],
    'fern': [('fern_02_a', 0, 0, 1, 110), ('fern_02_d', 0.03, 0.05, 1, 30)],
}
FILES = ('jacaranda_tree', 'tree_small_02', 'island_tree_02', 'searsia_lucida', 'dead_tree_trunk_02', 'tree_stump_01', 'rock_moss_set_01',
         'fern_02', 'nettle_plant', 'shrub_01', 'shrub_04', 'grass_medium_01', 'dandelion_01', 'flower_gazania')

def height(x, y):
    """Ground level: flat around the subject, rolling farther away."""
    r = math.hypot(x, y)
    far = min(max((r - 3) / 30, 0), 1)
    return far * (0.7 * math.sin(x / 11 + 1) + 0.6 * math.cos(y / 14 + x / 23)) \
        + 0.03 * min(r / 3, 1) * (math.sin(2.1 * x) + math.sin(1.7 * y + 1))

def load_models(bpy, folder, names):
    """name -> (mesh, rotation and scale it has in its file)."""
    out = {}
    for f in FILES:
        path = os.path.join(folder, f, f + '.blend')
        want = [n for n in names if n.startswith(f)]
        if not want:
            continue
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            missing = set(want) - set(src.objects)
            if missing:
                raise ValueError(f'{path}: no {missing}')
            dst.objects = list(want)
        for n, o in zip(want, dst.objects):
            out[n] = (o.data, o.matrix_basis.to_3x3().to_4x4())
    return out

def ground(bpy, folder):
    """Rolling ground with a photographed grass-and-leaves texture."""
    import bmesh
    n, half = 160, 90
    grid = [half * math.copysign(abs(t) ** 2, t) for t in (2 * i / n - 1 for i in range(n + 1))]    # finer near the subject
    me = bpy.data.meshes.new('ground')
    me.from_pydata([(x, y, height(x, y)) for y in grid for x in grid], [],
                   [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i) for j in range(n) for i in range(n)])
    me.shade_smooth()
    m = bpy.data.materials.new('ground')
    m.use_nodes = True
    nt = m.node_tree
    sh = nt.nodes['Principled BSDF']
    sh.inputs['Roughness'].default_value = 0.9
    co = nt.nodes.new('ShaderNodeTexCoord')
    scale = nt.nodes.new('ShaderNodeMapping')
    scale.inputs['Scale'].default_value = (0.6, 0.6, 0.6)
    nt.links.new(co.outputs['Object'], scale.inputs['Vector'])
    for name in ('diff', 'nor'):
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = bpy.data.images.load(os.path.join(folder, 'leafy_grass', name + '.jpg'))
        nt.links.new(scale.outputs[0], t.inputs['Vector'])
        if name == 'diff':
            tint = nt.nodes.new('ShaderNodeVectorMath')     # moss and soil under the turf rather than autumn leaves
            tint.operation = 'MULTIPLY'
            tint.inputs[1].default_value = (0.3, 0.42, 0.25)
            nt.links.new(t.outputs['Color'], tint.inputs[0])
            nt.links.new(tint.outputs[0], sh.inputs['Base Color'])
        else:
            t.image.colorspace_settings.name = 'Non-Color'
            nm = nt.nodes.new('ShaderNodeNormalMap')
            nt.links.new(t.outputs['Color'], nm.inputs['Color'])
            nt.links.new(nm.outputs[0], sh.inputs['Normal'])
    me.materials.append(m)
    return bpy.data.objects.new('ground', me)

def sky(bpy, folder):
    w = bpy.data.worlds.new('sky')
    w.use_nodes = True
    nt = w.node_tree
    env = nt.nodes.new('ShaderNodeTexEnvironment')
    env.image = bpy.data.images.load(os.path.join(folder, 'meadow_2', 'meadow_2.hdr'))
    co, turn = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeMapping')
    turn.inputs['Rotation'].default_value = (0, 0, math.radians(SUN_TURN))
    nt.links.new(co.outputs['Generated'], turn.inputs['Vector'])
    nt.links.new(turn.outputs[0], env.inputs['Vector'])
    nt.links.new(env.outputs[0], nt.nodes['Background'].inputs['Color'])
    nt.nodes['Background'].inputs['Strength'].default_value = SKY
    return w

def whiten(bpy, mesh):
    """Mask renders: the mesh glows white but keeps the holes its leaf textures cut out."""
    mesh = mesh.copy()
    for i, m in enumerate(mesh.materials):
        m = m.copy()
        nt = m.node_tree
        bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        glow, clear, mix = (nt.nodes.new(t) for t in ('ShaderNodeEmission', 'ShaderNodeBsdfTransparent', 'ShaderNodeMixShader'))
        alpha = bsdf.inputs['Alpha']
        if alpha.is_linked:
            nt.links.new(alpha.links[0].from_socket, mix.inputs[0])
        else:
            mix.inputs[0].default_value = alpha.default_value
        nt.links.new(clear.outputs[0], mix.inputs[1])
        nt.links.new(glow.outputs[0], mix.inputs[2])
        out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output)
        nt.links.new(mix.outputs[0], out.inputs['Surface'])
        for link in list(out.inputs['Displacement'].links):
            nt.links.remove(link)
        mesh.materials[i] = m
    return mesh

def open_outdoor(bpy, p, folder, width, project):
    """Build the scene. Returns (scene, anchor); the subject's outline, seen from the start position, is centred on
    the anchor and as wide as `width` metres at the anchor's distance."""
    from mathutils import Matrix, Vector
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    parts = SUBJECTS[p.subject]
    names = {t[0] for t in parts}
    whole = p.mask in ('', 'visible')
    if whole:
        names |= {t[0] for t in TREES + NEAR} | {n for models, _, _ in TURF for n in models} | set(SHORT)
    models = load_models(bpy, folder, sorted(names))

    def place(name, x, y, scale, turn, z=None):
        mesh, basis = models[name]
        o = bpy.data.objects.new(name, mesh)
        z = height(x, y) if z is None else z
        o.matrix_world = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, 'Z') @ Matrix.Scale(scale, 4) @ basis
        sc.collection.objects.link(o)
        return o

    # the subject: a natural group standing on the ground at (0, 0); find the anchor and scale that make it `width` wide
    up = min(HEIGHT * p.distance / 2, HEIGHT_MAX)
    tilt = math.asin(up / p.distance)
    group = [Matrix.Translation((x, y, 0)) @ Matrix.Rotation(math.radians(turn), 4, 'Z') @ Matrix.Scale(s, 4) @ models[n][1] for n, x, y, s, turn in parts]
    points = [g @ v.co for g, (n, *_) in zip(group, parts) for v in models[n][0].vertices]
    turn = Matrix.Rotation(-tilt, 4, 'X')
    local = [turn.inverted() @ v for v in points]
    lo, hi = (Vector([f(v[k] for v in local) for k in range(3)]) for f in (min, max))
    centre, scale = (lo + hi) / 2, width / (hi.x - lo.x)
    for _ in range(8):          # perspective: match the outline, not the box
        uv = [project((0, -p.distance, 0), 0, 0, scale * (v - centre), p.focal) for v in local]
        (u0, u1), (v0, v1) = [[f(q[k] for q in uv) for f in (min, max)] for k in (0, 1)]
        px = project((0, -p.distance, 0), 0, 0, (0.01, 0, 0), p.focal)[0] - 320      # pixels per centimetre at the anchor
        centre += Vector(((u0 + u1) / 2 - 320, 0, 240 - (v0 + v1) / 2)) / px * 0.01 / scale
        scale *= width / ((u1 - u0) / px * 0.01)
    anchor = bpy.data.objects.new('anchor', None)
    sc.collection.objects.link(anchor)
    place_group = Matrix.Scale(scale, 4)
    anchor.matrix_world = Matrix.Translation(scale * (turn @ centre)) @ turn
    for g, (n, *_) in zip(group, parts):
        o = bpy.data.objects.new('subject', whiten(bpy, models[n][0]) if p.mask else models[n][0])
        o.matrix_world = place_group @ g
        sc.collection.objects.link(o)
    if not whole:
        return sc, anchor

    for name, x, y, scale, turn in TREES:
        place(name, x, y, scale, turn)
    wide = p.focal < 100
    if wide:
        for name, x, y, scale, turn in NEAR:
            place(name, x, y - p.distance, scale, turn)
    # turf in the sector the camera sees, thinner and coarser with the distance; seen from the camera's position
    rnd = random.Random(1)
    left, right = (-28, 42) if wide else (-6, 8)
    for models_, density, size in TURF:
        for near, far, thin, grow in ((0.45, 7, 1, 1), (7, 16, 0.3, 1.7), (16, 45, 0.05, 4)):
            count = int(math.radians(right - left) / 2 * (far ** 2 - near ** 2) * density * thin)
            for _ in range(count):
                r, a = math.sqrt(rnd.uniform(near ** 2, far ** 2)), math.radians(rnd.uniform(left, right))
                x, y = r * math.sin(a), r * math.cos(a) - p.distance
                name, turn, s = rnd.choice(models_), rnd.uniform(0, 360), size * grow * rnd.uniform(0.7, 1.2)
                if abs(x) < 0.32 and y < 0.25:      # the line of sight to the subject, and its own place
                    if math.hypot(x, y) < 0.06:
                        continue
                    for _ in range(4):
                        dx, dy = rnd.uniform(-0.06, 0.06), rnd.uniform(-0.06, 0.06)
                        if math.hypot(x + dx, y + dy) > 0.06:
                            place(rnd.choice(SHORT), x + dx, y + dy, 0.4 * rnd.uniform(0.7, 1.2), rnd.uniform(0, 360))
                    continue
                place(name, x, y, s, turn)
    sc.collection.objects.link(ground(bpy, folder))
    sc.world = sky(bpy, folder)
    if p.mask:
        for o in sc.objects:
            o.is_holdout = o.name.split('.')[0] != 'subject'
    return sc, anchor
