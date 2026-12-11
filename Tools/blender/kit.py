# -*- coding: utf-8 -*-
"""LE KIT DU CHATEAU (FIEF, la nuit) -- fabrique dans Blender, PAR LE CODE.

Claude ne peut pas cliquer dans Blender : il le fait tourner sans fenetre, sur son serveur,
et ce script construit chaque piece, l'exporte en FBX pour Unity, puis fait deux images
(la ligne des pieces, et le couloir dans le noir) pour qu'on voie le resultat.

    blender -b --factory-startup -P Tools/blender/kit.py -- <dossier FBX> <dossier images>

Regles du kit : 1 unite = 1 metre ; pivot au sol ; les murs font 2 m de large (ils se
posent bout a bout) ; tout est en blocs biseautes, ombres plates (low-poly, mais taille
dans la pierre). Les matieres portent des NOMS (Pierre, Joint, Fer...) : Unity les remplace
par ses propres matieres (voir Scripts/Night/Kit.cs).
"""
import bpy, bmesh, math, random, sys, os
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "kit"
SHOTS = argv[1] if len(argv) > 1 else None

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------------------------------------------------------------- matieres
MATS = {}
def mat(name, color, rough=0.85, metal=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (emit[0], emit[1], emit[2], 1)
        b.inputs["Emission Strength"].default_value = strength
    MATS[name] = m
    return m

STONES = [mat("Pierre", (0.30, 0.28, 0.25)), mat("Pierre2", (0.25, 0.24, 0.22)), mat("Pierre3", (0.34, 0.31, 0.27))]
JOINT = mat("Joint", (0.05, 0.05, 0.05), 0.95)
IRON = mat("Fer", (0.03, 0.03, 0.035), 0.45, 0.9)
WAX = mat("Cire", (0.75, 0.68, 0.52), 0.6)
ROBE = mat("Robe", (0.035, 0.033, 0.04), 0.9)
BONE = mat("Os", (0.42, 0.40, 0.34), 0.7)
VOID = mat("Ombre", (0.0, 0.0, 0.0), 1.0)
EYES = mat("Yeux", (0.5, 0.02, 0.0), 0.5, 0.0, (1.0, 0.08, 0.02), 25.0)
ROPE = mat("Corde", (0.16, 0.11, 0.07), 0.95)

# ---------------------------------------------------------------- une piece
class Piece:
    def __init__(self, name):
        self.name = name
        self.bm = bmesh.new()
        self.mats = []

    def mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def _paint(self, verts, m):
        idx = self.mi(m)
        for f in {f for v in verts for f in v.link_faces}:
            f.material_index = idx

    def box(self, centre, size, m, bevel=0.0, rot=None):
        verts = bmesh.ops.create_cube(self.bm, size=1.0)["verts"]
        R = rot.to_4x4() if rot is not None else Matrix.Identity(4)
        bmesh.ops.transform(self.bm, matrix=Matrix.Translation(Vector(centre)) @ R @ Matrix.Diagonal((size[0], size[1], size[2], 1.0)), verts=verts)
        self._paint(verts, m)
        if bevel > 0:
            edges = list({e for v in verts for e in v.link_edges})
            bmesh.ops.bevel(self.bm, geom=edges + list(verts), offset=bevel, segments=1, affect='EDGES', profile=0.5, material=-1)

    def cone(self, z0, z1, r0, r1, m, segs=10, at=(0, 0), rot=None):
        verts = bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=z1 - z0)["verts"]
        R = rot.to_4x4() if rot is not None else Matrix.Identity(4)
        bmesh.ops.transform(self.bm, matrix=Matrix.Translation((at[0], at[1], (z0 + z1) / 2)) @ R, verts=verts)
        self._paint(verts, m)

    def tube(self, a, b, r0, r1, m, segs=8):
        a, b = Vector(a), Vector(b)
        d = b - a
        verts = bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=d.length)["verts"]
        q = d.normalized().to_track_quat('Z', 'Y')
        bmesh.ops.transform(self.bm, matrix=Matrix.Translation((a + b) / 2) @ q.to_matrix().to_4x4(), verts=verts)
        self._paint(verts, m)

    def ball(self, centre, size, m, u=12, v=8):
        verts = bmesh.ops.create_uvsphere(self.bm, u_segments=u, v_segments=v, radius=0.5)["verts"]
        bmesh.ops.transform(self.bm, matrix=Matrix.Translation(Vector(centre)) @ Matrix.Diagonal((size[0], size[1], size[2], 1.0)), verts=verts)
        self._paint(verts, m)

    def lathe(self, profile, m, segs=14, wobble=None):
        """Une silhouette (rayon, hauteur) du bas vers le haut, qu'on fait tourner autour de Z."""
        rings = []
        for i, (r, z) in enumerate(profile):
            ring = []
            for k in range(segs):
                a = k / segs * math.tau
                rr = r * (wobble(i, a, z) if wobble else 1.0)
                ring.append(self.bm.verts.new((math.cos(a) * rr, math.sin(a) * rr, z)))
            rings.append(ring)
        faces = []
        for i in range(len(rings) - 1):
            for k in range(segs):
                q = (rings[i][k], rings[i][(k + 1) % segs], rings[i + 1][(k + 1) % segs], rings[i + 1][k])
                faces.append(self.bm.faces.new(q))
        faces.append(self.bm.faces.new(list(reversed(rings[0]))))
        faces.append(self.bm.faces.new(rings[-1]))
        idx = self.mi(m)
        for f in faces:
            f.material_index = idx

    def build(self):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.normal_update()
        uv = self.bm.loops.layers.uv.verify()
        # Projection en boite : chaque face prend la texture de l'axe qu'elle regarde, 2 m par repetition.
        for f in self.bm.faces:
            n = f.normal
            ax = max(range(3), key=lambda i: abs(n[i]))
            for l in f.loops:
                c = l.vert.co
                u, v = (c.y, c.z) if ax == 0 else (c.x, c.z) if ax == 1 else (c.x, c.y)
                l[uv].uv = (u * 0.5, v * 0.5)
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(self.name, me)
        scene.collection.objects.link(ob)
        return ob

# ---------------------------------------------------------------- les pieces
def wall(seed):
    """Un pan de mur de 2 x 4 m, 60 cm d'epaisseur, en pierres de taille."""
    rng = random.Random(seed)
    p = Piece("mur")
    W, T, H = 2.0, 0.6, 4.0
    p.box((0, 0, H / 2), (W - 0.02, T - 0.1, H - 0.02), JOINT)
    y, row = 0.0, 0
    while y < H - 1e-3:
        h = rng.choice((0.42, 0.5, 0.5, 0.58)) if y + 0.6 < H else H - y
        x = -W / 2 - (0 if row % 2 == 0 else rng.uniform(0.25, 0.5))
        while x < W / 2 - 1e-3:
            L = rng.uniform(0.5, 1.05)
            x0, x1 = max(x, -W / 2), min(x + L, W / 2)
            if x1 - x0 > 0.12:
                p.box(((x0 + x1) / 2, rng.uniform(-0.012, 0.012), y + h / 2), (x1 - x0 - 0.035, T + rng.uniform(-0.04, 0.02), h - 0.035),
                      rng.choice(STONES), bevel=0.04)
            x += L
        y += h
        row += 1
    return p.build()

def floor(seed):
    """Une dalle de sol de 2 x 2 m : quatre pierres plates usees, le dessus a 0."""
    rng = random.Random(seed)
    p = Piece("sol")
    p.box((0, 0, -0.1), (2.0, 2.0, 0.16), JOINT)
    for i in range(2):
        for j in range(2):
            top = rng.uniform(-0.025, 0.0)
            p.box((-0.5 + i, -0.5 + j, top - 0.06), (0.96, 0.96, 0.12), rng.choice(STONES), bevel=0.035)
    return p.build()

def pillar():
    """Un pilier de 4 m : socle, fut a huit pans, chapiteau."""
    p = Piece("pilier")
    p.box((0, 0, 0.14), (0.78, 0.78, 0.28), STONES[1], bevel=0.04)
    p.cone(0.28, 0.42, 0.34, 0.28, STONES[0], segs=8)
    p.cone(0.42, 3.42, 0.25, 0.22, STONES[0], segs=8)
    p.cone(3.42, 3.62, 0.24, 0.34, STONES[2], segs=8)
    p.box((0, 0, 3.81), (0.74, 0.74, 0.38), STONES[1], bevel=0.04)
    return p.build()

def candle():
    """Un grand chandelier de fer, son cierge (la flamme est ajoutee par Unity, a 1,84 m)."""
    p = Piece("cierge")
    for k in range(3):
        a = k / 3 * math.tau
        p.tube((math.cos(a) * 0.24, math.sin(a) * 0.24, 0.0), (0, 0, 0.2), 0.025, 0.03, IRON, 6)
    p.cone(0.16, 1.22, 0.035, 0.028, IRON, segs=8)
    p.ball((0, 0, 0.62), (0.1, 0.1, 0.12), IRON, 8, 6)
    p.cone(1.2, 1.29, 0.04, 0.17, IRON, segs=10)
    p.cone(1.29, 1.72, 0.065, 0.06, WAX, segs=10)
    for k in range(4):
        a = k * 1.7
        p.ball((math.cos(a) * 0.06, math.sin(a) * 0.06, 1.6 - k * 0.08), (0.03, 0.03, 0.09), WAX, 6, 4)
    return p.build()

def arch():
    """Le portail de la chapelle : jambages et arc brise en claveaux, pour une baie de 4 m."""
    p = Piece("arche")
    w, spring, rise, ring, D = 2.0, 2.4, 2.4, 0.6, 0.5
    for s in (-1, 1):
        z = 0.0
        for k, h in enumerate((0.3, 0.55, 0.5, 0.55, 0.5)):
            p.box((s * (w + ring / 2), 0, z + h / 2), (ring + (0.08 if k == 0 else 0.0), D + (0.08 if k == 0 else 0.0), h - 0.03), STONES[k % 3], bevel=0.035)
            z += h
        p.box((s * (w + ring / 2), 0, spring - 0.05), (ring + 0.12, D + 0.1, 0.14), STONES[1], bevel=0.02)
    c = (rise * rise - w * w) / (2 * w)
    R = w + c
    tmax = math.atan2(rise, c)
    n = 7
    for s in (1, -1):
        for k in range(n):
            t = tmax * (k + 0.5) / n
            x = s * (-c + (R + ring / 2) * math.cos(t))
            z = spring + (R + ring / 2) * math.sin(t)
            ang = -t if s > 0 else t - math.pi
            p.box((x, 0, z), (ring, D, (R + ring / 2) * tmax / n - 0.035), STONES[k % 3], bevel=0.03, rot=Matrix.Rotation(ang, 3, 'Y'))
    p.box((0, 0, spring + rise + 0.25), (0.42, D + 0.08, 0.7), STONES[2], bevel=0.04)
    # Le tympan : la pierre entre l'arc et le haut de la baie du mur (4 m).
    x = -w + 0.125
    while x < w:
        y = spring + math.sqrt(max(0.0, R * R - (abs(x) + c) ** 2))
        if y < 4.0:
            p.box((x, 0.12, (y + 4.05) / 2), (0.25, 0.25, 4.05 - y), JOINT)
        x += 0.25
    return p.build()

def penitent():
    """LE PENITENT : 2,4 m, une robe en lambeaux, la capuche, un vide noir, deux braises. Il regarde vers -Y."""
    rng = random.Random(7)
    p = Piece("penitent")
    def folds(i, a, z):
        f = 1.0 + 0.07 * math.cos(7 * a + z * 2.0) * max(0.0, 1.0 - z / 1.5)
        if i == 0:
            f *= rng.uniform(0.86, 1.08)          # l'ourlet dechire
        return f
    p.lathe([(0.66, 0.0), (0.64, 0.12), (0.55, 0.5), (0.45, 0.95), (0.38, 1.3), (0.37, 1.5), (0.42, 1.64), (0.33, 1.78), (0.16, 1.86), (0.0, 1.88)], ROBE, segs=16, wobble=folds)
    p.cone(1.04, 1.12, 0.47, 0.45, ROPE, segs=16)
    p.tube((0.12, 0.0, 1.06), (0.2, -0.32, 0.55), 0.025, 0.02, ROPE, 5)
    # La capuche : une coque, une pointe qui retombe dans le dos, et le vide du visage.
    p.ball((0, 0.03, 2.06), (0.56, 0.6, 0.6), ROBE, 14, 10)
    p.tube((0, 0.12, 2.25), (0, 0.42, 2.0), 0.2, 0.02, ROBE, 8)
    p.ball((0, -0.17, 2.02), (0.34, 0.2, 0.4), VOID, 12, 8)
    p.ball((-0.075, -0.255, 2.07), (0.05, 0.03, 0.035), EYES, 6, 4)
    p.ball((0.075, -0.255, 2.07), (0.05, 0.03, 0.035), EYES, 6, 4)
    # Les manches, et les mains jointes, decharnees.
    for s in (-1, 1):
        p.tube((s * 0.34, 0.0, 1.62), (s * 0.1, -0.3, 1.36), 0.14, 0.11, ROBE, 8)
    p.ball((0, -0.36, 1.4), (0.16, 0.13, 0.26), BONE, 8, 6)
    # Une chaine de fer qui pend du cou.
    for k in range(7):
        a = (k - 3) * 0.32
        p.ball((math.sin(a) * 0.3, -0.27 - math.cos(a) * 0.05, 1.72 - math.cos(a) * 0.16 + 0.12), (0.06, 0.06, 0.045), IRON, 6, 4)
    return p.build()

def sconce():
    """Une torche murale : un bras de fer, une coupe, le manche de bois (le feu est ajoute par Unity, a 0,62 m devant le mur)."""
    p = Piece("torche")
    p.box((0, -0.04, 0), (0.18, 0.08, 0.34), IRON, bevel=0.015)
    p.tube((0, -0.06, 0.0), (0, -0.42, 0.1), 0.025, 0.025, IRON, 6)
    p.cone(-0.08, 0.04, 0.04, 0.1, IRON, segs=8, at=(0, -0.45))
    p.tube((0, -0.45, -0.32), (0, -0.48, 0.2), 0.035, 0.045, ROPE, 6)
    return p.build()

def export(ob, path):
    for o in scene.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={'MESH'}, apply_scale_options='FBX_SCALE_ALL',
                             axis_forward='-Z', axis_up='Y', bake_space_transform=True, mesh_smooth_type='FACE',
                             add_leaf_bones=False, bake_anim=False, use_tspace=False)

os.makedirs(OUT, exist_ok=True)
pieces = {"mur": wall(3), "sol": floor(5), "pilier": pillar(), "cierge": candle(), "arche": arch(), "penitent": penitent(), "torche": sconce()}
for name, ob in pieces.items():
    export(ob, os.path.join(OUT, name + ".fbx"))
    print("[kit] %-9s %5d triangles" % (name, sum(len(f.vertices) - 2 for f in ob.data.polygons)))

if not SHOTS:
    sys.exit(0)

# ---------------------------------------------------------------- les images
os.makedirs(SHOTS, exist_ok=True)
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 1280, 720
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Punchy'
world = bpy.data.worlds.new("Nuit")
world.use_nodes = True
scene.world = world
bg = world.node_tree.nodes["Background"]

def inst(src, loc, rz=0.0):
    o = bpy.data.objects.new(src.name + "_", src.data)
    o.location = loc
    o.rotation_euler = (0, 0, rz)
    scene.collection.objects.link(o)
    return o

def light(kind, loc, energy, color, size=0.05, radius=None):
    d = bpy.data.lights.new("l", kind)
    d.energy = energy
    d.color = color
    if kind in ('POINT', 'SPOT'):
        d.shadow_soft_size = size
    o = bpy.data.objects.new("l", d)
    o.location = loc
    scene.collection.objects.link(o)
    return o

def camera(loc, rot, lens=24):
    c = bpy.data.cameras.new("cam")
    c.lens = lens
    o = bpy.data.objects.new("cam", c)
    o.location = loc
    o.rotation_euler = rot
    scene.collection.objects.link(o)
    scene.camera = o
    return o

# 1. La ligne des pieces, en lumiere de studio.
for o in pieces.values():
    o.hide_render = True
lineup = []
x = -6.0
for name in ("mur", "arche", "pilier", "penitent", "cierge", "sol", "torche"):
    o = inst(pieces[name], (x, 0, 0 if name != "torche" else 1.6))
    lineup.append(o)
    x += {"mur": 3.2, "arche": 4.2, "pilier": 1.8, "penitent": 1.6, "cierge": 2.0, "sol": 2.2, "torche": 1}[name]
ground = inst(pieces["sol"], (0, 0, -5))
ground.hide_render = True
bg.inputs[0].default_value = (0.05, 0.055, 0.07, 1)
bg.inputs[1].default_value = 1.0
sun = light('SUN', (0, 0, 10), 3.0, (1.0, 0.9, 0.8))
sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
fill = light('AREA', (2, -9, 4), 400, (0.6, 0.7, 1.0))
fill.data.size = 6
fill.rotation_euler = (math.radians(70), 0, 0)
cam = camera((0.6, -13.5, 3.2), (math.radians(82), 0, 0), 26)
scene.cycles.samples = 48
scene.render.filepath = os.path.join(SHOTS, "kit-pieces.png")
bpy.ops.render.render(write_still=True)
for o in lineup + [sun, fill, cam]:
    o.hide_render = True

# 2. Le couloir, la nuit : la torche, le Penitent au bout, la chapelle qui attend.
bg.inputs[0].default_value = (0.0, 0.0, 0.0, 1)
for y in range(0, 26, 2):
    for xx in (-1, 1):
        inst(pieces["sol"], (xx, y + 1, 0))
        o = inst(pieces["sol"], (xx, y + 1, 4.0))
        o.rotation_euler = (math.pi, 0, 0)
    for s in (-1, 1):
        inst(pieces["mur"], (s * 2.3, y + 1, 0), math.pi / 2)
for y in (5, 11, 17):
    for s in (-1, 1):
        inst(pieces["pilier"], (s * 1.6, y, 0))
inst(pieces["arche"], (0, 26.3, 0))
inst(pieces["penitent"], (0.7, 17.6, 0), math.radians(5))
for xx in (-1.3, 1.3):
    inst(pieces["cierge"], (xx, 29.5, 0))
    light('POINT', (xx, 29.5, 1.86), 25, (1.0, 0.55, 0.22), 0.05)
for s in (-1, 1):
    inst(pieces["torche"], (s * 1.98, 8.0, 1.7), -s * math.pi / 2)
    light('POINT', (s * 1.55, 8.0, 1.95), 18, (1.0, 0.5, 0.18), 0.08)
light('POINT', (0, 33, 3.5), 120, (0.35, 0.5, 1.0), 0.5)
light("POINT", (0.45, 0.2, 1.45), 22, (1.0, 0.6, 0.3), 0.06)
camera((0.05, 0.6, 1.65), (math.radians(90.5), 0, math.radians(-1)), 20)
fog = bpy.data.objects.new("brume", bpy.data.meshes.new("brume"))
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
bmesh.ops.transform(bm, matrix=Matrix.Translation((0, 18, 2)) @ Matrix.Diagonal((5, 40, 4.2, 1)), verts=bm.verts)
bm.to_mesh(fog.data)
vol = bpy.data.materials.new("brume")
vol.use_nodes = True
nt = vol.node_tree
nt.nodes.remove(nt.nodes["Principled BSDF"])
sc = nt.nodes.new("ShaderNodeVolumeScatter")
sc.inputs["Density"].default_value = 0.022
nt.links.new(sc.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
fog.data.materials.append(vol)
scene.collection.objects.link(fog)
scene.cycles.samples = 96
scene.cycles.volume_step_rate = 4.0
scene.render.filepath = os.path.join(SHOTS, "kit-couloir.png")
bpy.ops.render.render(write_still=True)
print("[kit] images :", SHOTS)
