# This file is part of OpenTTD. Licensed under the GNU General Public License version 2.
"""
Blender scene and modelling helpers: builds small 3D models from simple parts and renders
them from the game's fixed viewpoint, with soft light and shadows, as sprites.

One Blender unit is one tile. X and Y match the game's tile axes. The camera and the scale
match ground.py, so that rendered models sit exactly on the painted ground.
"""
import math
import os
import random
import tempfile

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image

PX = 128 * math.sqrt(2)  # Pixels per tile edge, at four times normal size.
PZ = PX * math.cos(math.radians(30))  # Pixels per unit of height.
LEVEL = 32 / PZ  # Height of one terrain level.
XC = 4
SAMPLES = 40

_mats = {}


def srgb(c):
    c = [x / 255 for x in c[:3]]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1]


def reset():
    """Start an empty scene."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _mats.clear()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 2
    sc.cycles.seed = 1
    sc.render.film_transparent = True
    sc.render.threads_mode = "FIXED"
    sc.render.threads = int(os.environ.get("REBORN_THREADS", "1"))
    sc.render.use_persistent_data = False
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background") or w.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs[0].default_value = srgb((196, 214, 240))
    bg.inputs[1].default_value = 0.88
    out = w.node_tree.nodes.get("World Output") or w.node_tree.nodes.new("ShaderNodeOutputWorld")
    w.node_tree.links.new(bg.outputs[0], out.inputs[0])
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 2.9
    sun.angle = math.radians(5)
    sun.color = (1, 0.94, 0.84)
    so = bpy.data.objects.new("sun", sun)
    so.rotation_euler = Vector((0.62, -0.28, 0.73)).to_track_quat("Z", "Y").to_euler()
    sc.collection.objects.link(so)
    cam = bpy.data.cameras.new("cam")
    cam.type = "ORTHO"
    co = bpy.data.objects.new("cam", cam)
    co.rotation_euler = (math.radians(60), 0, math.radians(135))
    sc.collection.objects.link(co)
    sc.camera = co


def mat(col, rough=0.8, metal=0.0, vary=0.06, scale=60.0, emit=0.0, two=None):
    """A plain material with slight colour variation. two: second colour for coarse mottling."""
    key = (tuple(col), rough, metal, vary, scale, emit, two)
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new("m%d" % len(_mats))
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    base = srgb(col)
    if vary > 0:
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        n = nt.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = 3
        r = nt.nodes.new("ShaderNodeValToRGB")
        lo = srgb(two) if two else [x * (1 - vary * 3) for x in base[:3]] + [1]
        hi = [min(1, x * (1 + vary * 3)) for x in base[:3]] + [1]
        r.color_ramp.elements[0].position = 0.3
        r.color_ramp.elements[1].position = 0.7
        r.color_ramp.elements[0].color = lo
        r.color_ramp.elements[1].color = hi
        nt.links.new(geo.outputs["Position"], n.inputs["Vector"])
        nt.links.new(n.outputs[0], r.inputs[0])
        nt.links.new(r.outputs[0], b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = base
    if emit:
        b.inputs["Emission Color"].default_value = base
        b.inputs["Emission Strength"].default_value = emit
    _mats[key] = m
    return m


class Mesh:
    """Collects simple shapes that share materials into one object."""

    def __init__(self, company=False):
        self.v, self.f, self.m, self.mats = [], [], [], []
        self.company = company

    def _mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def poly(self, pts, m):
        i = len(self.v)
        self.v += [tuple(p) for p in pts]
        self.f.append(tuple(range(i, i + len(pts))))
        self.m.append(self._mi(m))

    def box(self, x0, y0, z0, x1, y1, z1, m, top=None):
        a = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        self.prism(a, z0, z1, m, top)

    def prism(self, pts, z0, z1, m, top=None):
        """Extrude a counterclockwise outline."""
        n = len(pts)
        for i in range(n):
            (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
            self.poly([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)], m)
        self.poly([(x, y, z1) for x, y in pts], top or m)

    def cyl(self, x, y, z0, r0, z1, r1, m, n=20, top=None):
        a = [2 * math.pi * i / n for i in range(n)]
        for i in range(n):
            p, q = a[i], a[(i + 1) % n]
            self.poly([(x + r0 * math.cos(p), y + r0 * math.sin(p), z0), (x + r0 * math.cos(q), y + r0 * math.sin(q), z0),
                       (x + r1 * math.cos(q), y + r1 * math.sin(q), z1), (x + r1 * math.cos(p), y + r1 * math.sin(p), z1)], m)
        if r1 > 0:
            self.poly([(x + r1 * math.cos(p), y + r1 * math.sin(p), z1) for p in a], top or m)

    def tube(self, p0, p1, r, m, n=8):
        """A round bar between two points."""
        p0, p1 = Vector(p0), Vector(p1)
        d = (p1 - p0).normalized()
        u = d.orthogonal().normalized()
        w = d.cross(u)
        ring = [(u * math.cos(2 * math.pi * i / n) + w * math.sin(2 * math.pi * i / n)) * r for i in range(n)]
        for i in range(n):
            a, b = ring[i], ring[(i + 1) % n]
            self.poly([p0 + a, p0 + b, p1 + b, p1 + a], m)
        self.poly([p1 + a for a in ring], m)
        self.poly([p0 + a for a in reversed(ring)], m)

    def gable(self, x0, y0, x1, y1, z, h, m, wall, along="x", over=0.015):
        """A gabled roof, with the ridge along the given axis."""
        o = over
        d = h * o / ((y1 - y0) / 2 if along == "x" else (x1 - x0) / 2)
        t = 0.012
        if along == "x":
            ym = (y0 + y1) / 2
            for s, ya in ((1, y1 + o), (-1, y0 - o)):
                p = [(x0 - o, ya, z - d), (x1 + o, ya, z - d), (x1 + o, ym, z + h), (x0 - o, ym, z + h)]
                p = p if s > 0 else p[::-1]
                self.slab(p, t, m)
            self.poly([(x1, y0, z), (x1, y1, z), (x1, ym, z + h)], wall)
            self.poly([(x0, y1, z), (x0, y0, z), (x0, ym, z + h)], wall)
        else:
            xm = (x0 + x1) / 2
            for s, xa in ((1, x1 + o), (-1, x0 - o)):
                p = [(xa, y1 + o, z - d), (xa, y0 - o, z - d), (xm, y0 - o, z + h), (xm, y1 + o, z + h)]
                p = p if s > 0 else p[::-1]
                self.slab(p, t, m)
            self.poly([(x1, y1, z), (x0, y1, z), (xm, y1, z + h)], wall)
            self.poly([(x0, y0, z), (x1, y0, z), (xm, y0, z + h)], wall)

    def slab(self, p, t, m):
        up = [(x, y, z + t) for x, y, z in p]
        self.poly(up, m)
        n = len(p)
        for i in range(n):
            self.poly([p[i], p[(i + 1) % n], up[(i + 1) % n], up[i]], m)

    def hip(self, x0, y0, x1, y1, z, h, m, over=0.015):
        o = over
        x0, y0, x1, y1 = x0 - o, y0 - o, x1 + o, y1 + o
        w, d = x1 - x0, y1 - y0
        if w >= d:
            a, b = (x0 + d / 2, (y0 + y1) / 2, z + h), (x1 - d / 2, (y0 + y1) / 2, z + h)
            self.poly([(x0, y1, z), (x1, y1, z), b, a][::1], m)
            self.poly([(x1, y0, z), (x0, y0, z), a, b], m)
            self.poly([(x1, y1, z), (x1, y0, z), b], m)
            self.poly([(x0, y0, z), (x0, y1, z), a], m)
        else:
            a, b = ((x0 + x1) / 2, y0 + w / 2, z + h), ((x0 + x1) / 2, y1 - w / 2, z + h)
            self.poly([(x1, y1, z), (x1, y0, z), a, b], m)
            self.poly([(x0, y0, z), (x0, y1, z), b, a], m)
            self.poly([(x0, y1, z), (x1, y1, z), b], m)
            self.poly([(x1, y0, z), (x0, y0, z), a], m)

    def windows(self, face, a0, a1, z0, z1, pos, nx, nz, m, fill=(0.6, 0.6), frame=None, out=0.004, ledge=None):
        """A grid of windows on a wall. face: 'x' for a wall facing +X at x = pos, 'y' for one facing +Y."""
        cw, ch = (a1 - a0) / nx, (z1 - z0) / nz
        ww, wh = cw * fill[0], ch * fill[1]

        def rect(lo, hi, zl, zh, o, mm):
            p = pos + o
            if face == "x":
                self.poly([(p, lo, zl), (p, hi, zl), (p, hi, zh), (p, lo, zh)], mm)
            else:
                self.poly([(hi, p, zl), (lo, p, zl), (lo, p, zh), (hi, p, zh)], mm)

        for i in range(nx):
            for k in range(nz):
                c = a0 + (i + 0.5) * cw
                zc = z0 + (k + 0.5) * ch
                if frame is not None:
                    e = min(0.008, ww * 0.18)
                    rect(c - ww / 2 - e, c + ww / 2 + e, zc - wh / 2 - e, zc + wh / 2 + e, out * 0.5, frame)
                mm = m[(i * 7 + k * 13 + i * k) % len(m)] if isinstance(m, (list, tuple)) else m
                rect(c - ww / 2, c + ww / 2, zc - wh / 2, zc + wh / 2, out, mm)

    def done(self, smooth=False):
        if not self.f:
            return None
        me = bpy.data.meshes.new("mesh")
        me.from_pydata(self.v, [], self.f)
        for m in self.mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", self.m)
        if smooth:
            me.polygons.foreach_set("use_smooth", [True] * len(self.f))
        me.update()
        ob = bpy.data.objects.new("ob", me)
        ob.color = (1, 1, 1, 1) if self.company else (0, 0, 0, 1)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def foliage(blobs, col, seed=0, leaf=0.02, density=1.0):
    """
    Leafy crowns: each blob (x, y, z, rx, rz) becomes a dark core covered in many small leaves.
    """
    rng = random.Random(seed)
    tones = [mat(tuple(min(255, max(0, c * k + d)) for c, d in zip(col, (dy, 0, -dy))), rough=0.7, vary=0)
             for k, dy in ((0.72, -2), (0.88, 2), (1.0, 5), (1.12, 10), (1.24, 14))]
    core = mat(tuple(c * 0.55 for c in col), vary=0)
    me = Mesh()
    for x, y, z, rx, rz in blobs:
        for i in range(5):
            t0, t1 = math.pi * i / 5 - math.pi / 2, math.pi * (i + 1) / 5 - math.pi / 2
            for j in range(8):
                p0, p1 = 2 * math.pi * j / 8, 2 * math.pi * (j + 1) / 8
                me.poly([(x + rx * .8 * math.cos(t) * math.cos(p), y + rx * .8 * math.cos(t) * math.sin(p), z + rz * .8 * math.sin(t))
                         for t, p in ((t0, p0), (t0, p1), (t1, p1), (t1, p0))], core)
        n = int(density * 13 * (rx * rx + 2 * rx * rz) / 3 / (leaf * leaf))
        for _ in range(n):
            u, a = rng.uniform(-0.75, 1), rng.uniform(0, 2 * math.pi)
            c = math.sqrt(1 - u * u)
            k = rng.uniform(0.78, 1.08)
            nrm = Vector((c * math.cos(a), c * math.sin(a), u))
            p = Vector((x + rx * k * nrm.x, y + rx * k * nrm.y, z + rz * k * nrm.z))
            nrm = (nrm + Vector((rng.gauss(0, .45), rng.gauss(0, .45), rng.gauss(0.25, .4)))).normalized()
            t = nrm.orthogonal().normalized()
            t.rotate(__import__("mathutils").Quaternion(nrm, rng.uniform(0, 6.3)))
            w = nrm.cross(t)
            s = leaf * rng.uniform(0.6, 1.2)
            tone = tones[min(4, max(0, int(2 + rng.gauss(0, 0.9) + u * 0.8)))]
            me.poly([p + t * s, p + w * s * .7, p - t * s, p - w * s * .7], tone)
    return me.done()


def ground_plane():
    """An invisible plane that only shows the shadows cast on it."""
    me = bpy.data.meshes.new("p")
    me.from_pydata([(-6, -6, 0), (6, -6, 0), (6, 6, 0), (-6, 6, 0)], [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new("shadow", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.is_shadow_catcher = True
    return ob


def _render(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return np.asarray(Image.open(path).convert("RGBA"))


def _override(kind):
    m = bpy.data.materials.new(kind)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    if kind == "company":
        src = nt.nodes.new("ShaderNodeObjectInfo").outputs["Color"]
    else:
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        mul = nt.nodes.new("ShaderNodeVectorMath")
        mul.operation = "SCALE"
        mul.inputs[3].default_value = 0.25
        nt.links.new(geo.outputs["Position"], mul.inputs[0])
        src = mul.outputs[0]
    nt.links.new(src, em.inputs[0])
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


def _pass(kind, path):
    sc = bpy.context.scene
    hidden = [o for o in sc.objects if o.name.startswith("shadow")]
    for o in hidden:
        o.hide_render = kind == "company"
        o.is_shadow_catcher = False
    vl = sc.view_layers[0]
    vl.material_override = _override(kind)
    old = sc.cycles.samples, sc.cycles.use_denoising, sc.view_settings.view_transform
    sc.cycles.samples, sc.cycles.use_denoising = 4 if kind == "company" else 1, False
    sc.view_settings.view_transform = "Raw"
    img = _render(path)
    vl.material_override = None
    sc.cycles.samples, sc.cycles.use_denoising, sc.view_settings.view_transform = old
    for o in hidden:
        o.hide_render = False
        o.is_shadow_catcher = True
    return img


def shoot(bounds=None, origin=(0, 0, 0), company=False, split=None, shadow=0.62):
    """
    Render the scene. Returns (image, xofs, yofs), with the offsets relative to the origin's
    position on screen. With company, the image gets a fifth channel marking company colours.
    With split = (nx, ny), returns a dictionary with one such result for each tile.
    """
    sc = bpy.context.scene
    ground_plane()
    pts = []
    for o in sc.objects:
        if o.type == "MESH" and not o.name.startswith("shadow"):
            pts += [o.matrix_world @ v.co for v in o.data.vertices]
    a = np.array(pts)
    if bounds:
        a = np.concatenate([a, np.array(bounds)])
    # Leave room for the shadows, which fall towards -X +Y.
    z = np.maximum(a[:, 2], 0)
    sh = np.stack([a[:, 0] - z * 0.62 / 0.73, a[:, 1] + z * 0.28 / 0.73, a[:, 2] * 0], axis=1)
    b = np.concatenate([a, sh])
    sx, sy = (b[:, 1] - b[:, 0]) * 128, (b[:, 0] + b[:, 1]) * 64 - b[:, 2] * PZ
    ox, oy = (origin[1] - origin[0]) * 128, (origin[0] + origin[1]) * 64 - origin[2] * PZ
    x0, x1 = math.floor((sx.min() - 6) / 4) * 4, math.ceil((sx.max() + 6) / 4) * 4
    y0, y1 = math.floor((sy.min() - 6) / 4) * 4, math.ceil((sy.max() + 8) / 4) * 4
    w, h = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    cam = sc.camera
    q = cam.rotation_euler.to_quaternion()
    right, up, back = q @ Vector((1, 0, 0)), q @ Vector((0, 1, 0)), q @ Vector((0, 0, 1))
    cam.location = right * (cx / PX) + up * (-cy / PX) + back * 20
    cam.data.ortho_scale = max(w, h) / PX
    cam.data.clip_end = 60
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = 100
    tmp = os.path.join(tempfile.gettempdir(), f"reborn_{os.getpid()}.png")
    img = _render(tmp).copy()
    # Soften pure shadow pixels, which have (nearly) black colour.
    dark = img[..., :3].max(axis=2) < 6
    img[..., 3] = np.where(dark, img[..., 3] * shadow, img[..., 3]).astype(np.uint8)
    img[dark, :3] = (18, 26, 34)
    # Denoising leaves a faint haze where there is no shadow at all.
    haze = dark & (img[..., 3] < 14)
    img[haze] = 0
    if company:
        m = _pass("company", tmp)
        on = (m[..., 0] > 127) & (img[..., 3] > 127)
        lum = img[..., :3].max(axis=2).astype(int)
        # The mask selects a company colour shade; the picture's brightness still drives the result.
        mask = np.where(on, np.clip(0xC6 + lum // 32, 0xC6, 0xCD), 0).astype(np.uint8)
        img = np.concatenate([img, mask[..., None]], axis=2)
    xo, yo = int(x0 - ox) + XC, int(y0 - oy)
    if split is None:
        return img, xo, yo
    p = _pass("position", tmp)[..., :3] / 255 * 4
    # Position is clamped at zero, which suits the tile index just as well.
    tx = np.clip(np.floor(p[..., 0] + 0.002), 0, split[0] - 1)
    ty = np.clip(np.floor(p[..., 1] + 0.002), 0, split[1] - 1)
    res = {}
    for i in range(split[0]):
        for j in range(split[1]):
            part = img.copy()
            part[(tx != i) | (ty != j)] = 0
            res[(i, j)] = part, xo - (j - i) * 128, yo - (i + j) * 64
    return res
