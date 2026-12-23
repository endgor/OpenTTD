# This file is part of OpenTTD. Licensed under the GNU General Public License version 2.
"""Vehicles, stations, depots and industries."""
import math
import random

import bpy
from mathutils import Matrix

from buildings import GLASS, awnings, block, car, glass, lot, roof_stuff, tree, white
from scene import Mesh, foliage, mat

# --- vehicles -----------------------------------------------------------------------------
# Vehicles are modelled driving towards +X, centred on the origin.

ANGLES = [225, 180, 135, 90, 45, 0, 315, 270]  # Heading for each of the game's directions, from north clockwise.
LIVERY = (150, 150, 150)  # Recoloured by the game to the company's colour.


def place(direction):
    """Turn the finished model to one of the eight directions. Returns the sprite origin."""
    a = math.radians(ANGLES[direction])
    straight = direction % 2 == 1
    k = 1 if straight else 0.76  # Vehicles are shorter along the screen axes in the game's geometry.
    m = Matrix.Rotation(a, 4, "Z") @ Matrix.Scale(k, 4, (1, 0, 0))
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and not o.name.startswith("shadow"):
            o.matrix_world = m
    for o in [o for o in bpy.context.scene.objects if o.name.startswith("shadow")]:
        bpy.data.objects.remove(o)
    bpy.context.view_layer.update()
    if not straight:
        return (-.09, -.09, 0)
    return (-.125, 0, 0) if direction in (1, 5) else (0, -.125, 0)


def dark():
    return mat((38, 38, 42), vary=0)


def wheels(m, xs, w, r=.021, z=None, rail=False):
    t = dark() if not rail else mat((70, 62, 58), vary=0)
    for x in xs:
        for y in (-w / 2, w / 2 - .012):
            n = 10
            pts = [(x + r * math.cos(2 * math.pi * i / n), r + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
            m.poly([(px, y + .012, pz) for px, pz in pts][::-1], t)
            m.poly([(px, y, pz) for px, pz in pts], t)
            for i in range(n):
                (ax, az), (bx, bz) = pts[i], pts[(i + 1) % n]
                m.poly([(ax, y, az), (ax, y + .012, az), (bx, y + .012, bz), (bx, y, bz)], t)


def both(m, lo, hi, z0, z1, w, n, mm, fill=(.8, .8)):
    """Windows on both long sides."""
    s = (hi - lo) / n
    for i in range(n):
        c, h = lo + (i + .5) * s, s * fill[0] / 2
        for y, f in ((w / 2 + .002, 1), (-w / 2 - .002, -1)):
            p = [(c + h, y, z0), (c - h, y, z0), (c - h, y, z1), (c + h, y, z1)]
            m.poly(p if f > 0 else p[::-1], mm)


def ends(m, x, z0, z1, w, mm, sides=(1, -1)):
    for s in sides:
        X = s * x + s * .002
        p = [(X, -w / 2, z0), (X, w / 2, z0), (X, w / 2, z1), (X, -w / 2, z1)]
        m.poly(p if s > 0 else p[::-1], mm)


def body(m, x0, x1, w, z0, z1, mm, top=None, bevel=.012):
    """A box with chamfered upper edges."""
    a, b = w / 2, w / 2 - bevel
    m.box(x0, -a, z0, x1, a, z1 - bevel, mm)
    zb = z1 - bevel
    p = [(x0, -a), (x1, -a), (x1, a), (x0, a)]
    q = [(x0 + bevel, -b), (x1 - bevel, -b), (x1 - bevel, b), (x0 + bevel, b)]
    for i in range(4):
        j = (i + 1) % 4
        m.poly([(*p[i], zb), (*p[j], zb), (*q[j], z1), (*q[i], z1)], top or mm)
    m.poly([(*v, z1) for v in q], top or mm)


def lights(m, x, w, z, tail=True):
    y = mat((255, 244, 200), vary=0, emit=1)
    r = mat((220, 40, 36), vary=0, emit=.6)
    for s in (-1, 1):
        c = s * w * .34
        m.poly([(x + .003, c - .009, z), (x + .003, c + .009, z), (x + .003, c + .009, z + .012), (x + .003, c - .009, z + .012)], y)
        if tail:
            m.poly([(-x - .003, c + .009, z), (-x - .003, c - .009, z), (-x - .003, c - .009, z + .012), (-x - .003, c + .009, z + .012)], r)


def bus(era):
    p, c = Mesh(), Mesh(True)
    liv, g, cream = mat(LIVERY, rough=.35, vary=0), mat(GLASS[0], rough=.1, vary=0), mat((238, 232, 214), rough=.4, vary=0)
    L, w = [.36, .4, .42][era], .145
    h = [.15, .155, .16][era]
    wheels(p, (-L * .3, L * .3), w)
    c.box(-L / 2, -w / 2, .018, L / 2, w / 2, .075, liv)
    if era == 0:
        body(p, -L / 2, L / 2 - .05, w, .075, h, cream)
        p.box(L / 2 - .05, -w / 2 + .012, .075, L / 2 - .004, w / 2 - .012, .084, cream)
        both(p, -L / 2 + .015, L / 2 - .06, .084, .122, w, 6, g)
        ends(p, L / 2 - .05, .084, .125, w * .8, g, (1,))
        p.box(L / 2, -.03, .03, L / 2 + .006, .03, .07, mat((200, 200, 200), rough=.3, vary=0))
    else:
        body(p, -L / 2, L / 2, w, .075, h, cream if era == 1 else mat((236, 238, 240), rough=.3, vary=0))
        both(p, -L / 2 + .015, L / 2 - .015, .078 if era == 2 else .084, .13, w, 7 if era == 1 else 5, g, (.86, 1) if era == 1 else (.95, 1))
        ends(p, L / 2, .075, .135, w * .88, g)
        p.box(-.07, -.04, h, .05, .04, h + .014, mat((206, 208, 208), vary=0))
    lights(p, L / 2, w, .04)
    p.done()
    c.done()


CARGO = {
    "coal": (44, 44, 48), "grain": (222, 188, 84), "iron": (158, 86, 58), "steel": (150, 160, 172), "wood": (156, 110, 66),
}


def load_heap(m, cargo, x0, x1, w, z, full):
    """The visible load of open trucks and wagons."""
    if not full:
        m.box(x0 + .01, -w / 2 + .01, z - .03, x1 - .01, w / 2 - .01, z - .028, mat((92, 86, 80), vary=0))
        return
    if cargo == "wood":
        for j in range(4):
            for i in range(3 - j // 2):
                y = (i - (2 - j // 2) / 2) * w * .32
                m.tube((x0 + .012, y, z - .01 + j * .022), (x1 - .012, y, z - .01 + j * .022), .017, mat(CARGO["wood"], scale=90), 7)
    elif cargo == "steel":
        for i in range(max(2, int((x1 - x0) / .1))):
            x = x0 + .05 + i * .1
            if x < x1 - .03:
                m.tube((x, -w * .3, z + .018), (x, w * .3, z + .018), .038, mat(CARGO["steel"], rough=.25, metal=.7, vary=0), 14)
    else:
        mm = mat(CARGO[cargo], rough=.7, vary=.12, scale=130)
        a, b, h = w / 2 - .006, w / 5, .034
        p = [(x0 + .006, -a), (x1 - .006, -a), (x1 - .006, a), (x0 + .006, a)]
        q = [(x0 + .05, -b), (x1 - .05, -b), (x1 - .05, b), (x0 + .05, b)]
        for i in range(4):
            j = (i + 1) % 4
            m.poly([(*p[i], z - .004), (*p[j], z - .004), (*q[j], z + h), (*q[i], z + h)], mm)
        m.poly([(*v, z + h) for v in q], mm)


def hull(m, c, cargo, x0, x1, w, z0, z1, full, liv):
    """The load-carrying part of a truck or wagon."""
    grey = mat((112, 114, 118), rough=.5, vary=.02)
    if cargo in ("coal", "grain", "iron"):
        c.box(x0, -w / 2, z0, x1, w / 2, z1, liv, mat((70, 70, 72), vary=0))
        for x in range(1, 5):
            X = x0 + (x1 - x0) * x / 5
            for y in (-w / 2 - .004, w / 2):
                c.box(X - .004, y, z0, X + .004, y + .004, z1, liv)
        if full:
            load_heap(m, cargo, x0, x1, w, z1 + .002, True)
        else:
            m.box(x0 + .012, -w / 2 + .012, z1, x1 - .012, w / 2 - .012, z1 + .001, mat((58, 56, 56), vary=0))
    elif cargo in ("wood", "steel"):
        m.box(x0, -w / 2, z0, x1, w / 2, z0 + .012, grey)
        c.box(x0, -w / 2, z0, x0 + .008, w / 2, z1 + .01, liv)
        if full:
            load_heap(m, cargo, x0 + .01, x1, w, z0 + .032 if cargo == "wood" else z0 + .02, True)
        for x in range(4):
            X = x0 + .02 + (x1 - x0 - .04) * x / 3
            for y in (-w / 2, w / 2 - .006):
                m.box(X - .003, y, z0, X + .003, y + .006, z1 + .01, grey)
    elif cargo == "oil":
        r = w * .47
        m.box(x0, -w * .3, z0 - .004, x1, w * .3, z0 + .02, grey)
        n = 16
        for s, X0, X1 in ((c, x0 + .01, x1 - .01),):
            s.tube((X0, 0, z0 + r + .004), (X1, 0, z0 + r + .004), r, mat(LIVERY, rough=.25, vary=0), n)
        m.cyl((x0 + x1) / 2, 0, z0 + 2 * r, .022, z0 + 2 * r + .016, .022, grey, 10)
    elif cargo == "livestock":
        body(c, x0, x1, w, z0, z1 + .05, liv)
        both(m, x0 + .015, x1 - .015, z0 + .035, z0 + .05, w, 5, mat((52, 40, 32), vary=0))
        both(m, x0 + .015, x1 - .015, z0 + .062, z0 + .076, w, 5, mat((52, 40, 32), vary=0))
    elif cargo == "valuables":
        body(c, x0, x1, w, z0, z1 + .045, liv)
        m.box(x0 + .03, -w / 2 - .003, z0 + .03, x1 - .03, w / 2 + .003, z0 + .045, mat((236, 200, 84), vary=0))
    elif cargo == "mail":
        body(c, x0, x1, w, z0, z1 + .06, liv)
        both(m, x0 + .02, x1 - .02, z0 + .04, z0 + .075, w, 1, mat((240, 236, 224), vary=0), (.8, 1))
    else:
        body(m, x0, x1, w, z0, z1 + .065, mat((226, 226, 222), rough=.5, vary=.02))
        both(c, x0 + .02, x1 - .02, z0 + .03, z0 + .07, w, 1, liv, (1, 1))


def truck(cargo, era, full):
    p, c = Mesh(), Mesh(True)
    liv, g = mat(LIVERY, rough=.35, vary=0), mat(GLASS[0], rough=.1, vary=0)
    L, w = [.36, .4, .43][era], .14
    cab = [.1, .1, .11][era]
    wheels(p, (-L * .34, -L * .22, L * .32) if era else (-L * .3, L * .3), w)
    p.box(-L / 2, -w * .36, .026, L / 2 - .02, w * .36, .044, dark())
    x1 = L / 2
    if era == 0:
        c.box(x1 - .055, -w * .36, .03, x1, w * .36, .086, liv)
        c.box(x1 - .055 - cab * .8, -w / 2, .03, x1 - .055, w / 2, .092, liv)
        body(p, x1 - .055 - cab * .8, x1 - .055, w, .092, .142, mat((236, 232, 220), rough=.4, vary=0))
        ends(p, x1 - .055, .096, .13, w * .8, g, (1,))
        both(p, x1 - .05 - cab * .8, x1 - .06, .096, .128, w, 1, g)
        back = x1 - .07 - cab * .8
    else:
        c.box(x1 - cab, -w / 2, .024, x1, w / 2, .09, liv)
        body(c, x1 - cab, x1, w, .09, .158 if era == 1 else .175, liv)
        ends(p, x1, .092, .138 if era == 1 else .15, w * .86, g, (1,))
        both(p, x1 - cab + .02, x1 - .012, .092, .135, w, 1, g, (1, 1))
        back = x1 - cab - .015
    hull(p, c, cargo, -L / 2, back, w, .046, .1, full, liv)
    lights(p, x1, w, .042, False)
    p.done()
    c.done()


def wagon(cargo, full):
    p, c = Mesh(), Mesh(True)
    liv, g = mat(LIVERY, rough=.35, vary=0), mat(GLASS[0], rough=.1, vary=0)
    L, w = .45, .165
    wheels(p, (-L * .38, -L * .24, L * .24, L * .38), .15, .019, rail=True)
    p.box(-L / 2, -w * .42, .03, L / 2, w * .42, .046, dark())
    p.box(-L / 2 - .02, -.012, .032, L / 2 + .02, .012, .042, dark())
    if cargo == "passengers":
        c.box(-L / 2, -w / 2, .042, L / 2, w / 2, .098, liv)
        body(p, -L / 2, L / 2, w, .098, .175, mat((240, 234, 216), rough=.4, vary=0), mat((112, 116, 122), vary=0), .018)
        both(p, -L / 2 + .02, L / 2 - .02, .104, .142, w, 7, g, (.76, 1))
        ends(p, L / 2, .104, .142, w * .4, g)
    else:
        hull(p, c, cargo, -L / 2, L / 2, w, .046, .112, full, liv)
    p.done()
    c.done()


def steam(kind):
    """kind 0: small tank engine; 1: express engine with tender; 2: streamlined express."""
    p, c = Mesh(), Mesh(True)
    liv, blk = mat(LIVERY, rough=.3, vary=0), mat((46, 46, 50), rough=.4, vary=0)
    brass, red = mat((214, 176, 84), rough=.3, metal=.5, vary=0), mat((168, 48, 42), vary=0)
    L, w = .45, .16
    wheels(p, (-.08, .0, .08), .16, .032, rail=True)
    wheels(p, (-.17, .165), .15, .018, rail=True)
    p.box(-L / 2, -w / 2, .034, L / 2, w / 2, .046, blk)
    p.box(L / 2 - .006, -w / 2, .026, L / 2 + .004, w / 2, .056, red)
    if kind == 2:
        for i in range(8):
            a, b = L / 2 - .1 + i * .0125, L / 2 - .1 + (i + 1) * .0125
            h = .165 - .1 * (i / 8) ** 2
            c.box(a, -w / 2 + .01, .046, b, w / 2 - .01, h, liv)
        body(c, -.06, L / 2 - .1, w - .01, .046, .166, liv, None, .03)
        p.box(.1, -.018, .16, .15, .018, .178, blk)
    else:
        r = .052 if kind == 0 else .056
        zc = .046 + r + .012
        front = L / 2 - .015
        c.tube((-.08, 0, zc), (front - .06, 0, zc), r, liv, 18)
        p.tube((front - .06, 0, zc), (front, 0, zc), r + .003, blk, 18)
        p.cyl(front - .03, 0, zc + r - .005, .015, zc + r + .05, .02, blk, 12)
        p.cyl(.05, 0, zc + r - .006, .02, zc + r + .024, .012, brass, 12)
        for x in (-.03, .06):
            p.tube((x - .004, 0, zc), (x + .004, 0, zc), r + .002, brass, 18)
        if kind == 0:
            c.box(-.06, -w / 2 + .005, .046, .1, -w / 2 + .045, .12, liv)
            c.box(-.06, w / 2 - .045, .046, .1, w / 2 - .005, .12, liv)
    c.box(-.15, -w / 2, .046, -.06, w / 2, .12, liv)
    p.box(-.15, -w / 2, .12, -.142, w / 2, .17, blk)
    p.box(-.068, -w / 2, .12, -.06, w / 2, .17, blk)
    p.box(-.165, -w / 2 - .006, .17, -.045, w / 2 + .006, .18, blk)
    both(p, -.14, -.07, .125, .16, w, 1, mat(GLASS[2], vary=0))
    c.box(-L / 2, -w / 2 + .006, .046, -.16, w / 2 - .006, .115, liv, mat((40, 40, 42), vary=.1, scale=150))
    p.done()
    c.done()


def diesel(kind):
    """kind 0: boxy diesel; 1: larger diesel; 2: high-speed power car; 3: electric; 4: railcar."""
    p, c = Mesh(), Mesh(True)
    liv, g = mat(LIVERY, rough=.3, vary=0), mat(GLASS[0], rough=.1, vary=0)
    yel, cream, roof = mat((240, 196, 60), vary=0), mat((238, 234, 222), rough=.4, vary=0), mat((104, 108, 114), vary=0)
    L, w = .46, .165
    wheels(p, (-.17, -.12, .12, .17), .15, .02, rail=True)
    p.box(-L / 2, -w * .4, .024, L / 2, w * .4, .046, dark())
    if kind == 2:
        n = 7
        for i in range(n):
            a, b = L / 2 - .13 + i * .13 / n, L / 2 - .13 + (i + 1) * .13 / n
            h0, h1 = .18 - .11 * (i / n) ** 1.6, .18 - .11 * ((i + 1) / n) ** 1.6
            k = w / 2 - .02 * (i / n) ** 2
            c.box(a, -k, .046, b, k, h1, liv)
            p.poly([(a, -k * .8, h0 + .001), (b, -k * .8, h1 + .001), (b, k * .8, h1 + .001), (a, k * .8, h0 + .001)], g if 1 < i < 5 else yel)
        c.box(-L / 2, -w / 2, .046, L / 2 - .13, w / 2, .115, liv)
        body(p, -L / 2, L / 2 - .13, w, .115, .182, cream, roof, .02)
        both(p, -L / 2 + .03, L / 2 - .14, .122, .15, w, 3, dark(), (.6, 1))
    else:
        c.box(-L / 2, -w / 2, .046, L / 2, w / 2, .115, liv)
        body(p, -L / 2, L / 2, w, .115, .182, cream if kind in (3, 4) else mat((214, 216, 214), rough=.4, vary=0), roof, .02)
        if kind == 4:
            both(p, -L / 2 + .05, L / 2 - .05, .12, .152, w, 7, g, (.76, 1))
        else:
            both(p, -.1, .1, .122, .148, w, 4, dark(), (.7, 1))
            both(p, L / 2 - .065, L / 2 - .02, .12, .155, w, 1, g, (1, 1))
        ends(p, L / 2, .122, .162, w * .84, g)
        ends(p, L / 2, .06, .1, w * .8, yel)
    if kind == 3:
        for x in (-.12, .1):
            p.tube((x, 0, .182), (x + .05, 0, .215), .004, dark())
            p.tube((x + .05, 0, .215), (x, 0, .245), .004, dark())
            p.box(x - .004, -.05, .243, x + .004, .05, .249, dark())
    else:
        for x in (-.1, 0, .1) if kind != 4 else (-.1, .1):
            p.cyl(x, 0, .18, .024, .19, .024, dark(), 12)
    lights(p, L / 2, w, .068)
    p.done()
    c.done()


# --- stations and depots ------------------------------------------------------------------


def turned(axis, fn):
    """Build along X, then mirror to the Y axis if wanted."""
    before = set(bpy.context.scene.objects)
    fn()
    if axis == "y":
        for o in set(bpy.context.scene.objects) - before:
            if o.type == "MESH":
                for v in o.data.vertices:
                    v.co.x, v.co.y = v.co.y, v.co.x
                o.data.flip_normals()


def platform(axis, side, kind):
    """side: 'rear' or 'front'. kind: 'plain', 'building' or 'pillars'."""
    def make():
        m, c = Mesh(), Mesh(True)
        y0, y1 = (0.01, .31) if side == "rear" else (.69, .99)
        pave, edge = mat((196, 192, 184), scale=30), mat((236, 214, 110), vary=0)
        m.box(0, y0, 0, 1, y1, .045, mat((150, 146, 140)), pave)
        e = y1 - .03 if side == "rear" else y0 + .02
        m.box(0, e, .045, 1, e + .012, .0465, edge)
        liv, st, g = mat(LIVERY, rough=.4, vary=0), mat((120, 128, 136), vary=0), glass()
        yc = y0 + .08 if side == "rear" else y1 - .1
        if kind == "building":
            wall = mat((198, 116, 88), scale=100)
            m.box(.12, .04, .045, .88, .22, .22, wall)
            m.windows("y", .15, .85, .07, .2, .22, 6, 1, g, (.5, .7), white())
            m.windows("x", .06, .2, .07, .2, .88, 1, 1, g, (.5, .7), white())
            c.box(.1, .02, .22, .9, .26, .234, liv)
            m.hip(.12, .04, .88, .22, .234, .09, mat((96, 104, 116), scale=120))
            c.box(.1, .22, .2, .9, .3, .208, liv)
        elif kind == "pillars":
            for x in (.12, .5, .88):
                m.box(x - .012, yc - .012, .045, x + .012, yc + .012, .26, st)
            c.box(0, y0 - .005, .26, 1, y1 + .005, .275, liv, mat((206, 212, 216), rough=.4, vary=0))
            m.box(.25, yc - .03, .045, .42, yc, .075, mat((130, 86, 54), vary=0))
        else:
            m.box(.3, yc - .02, .045, .46, yc + .01, .07, mat((130, 86, 54), vary=0))
            for x in (.15, .85):
                m.tube((x, yc, .045), (x, yc, .24), .006, st)
                m.box(x - .03, yc - .012, .235, x + .03, yc + .012, .246, mat((250, 246, 224), vary=0))
            c.box(.56, yc - .006, .12, .74, yc + .006, .165, liv)
            for x in (.58, .72):
                m.tube((x, yc, .045), (x, yc, .13), .005, st)
        m.done()
        c.done()
    turned(axis, make)


def station_roof(axis, half):
    """Glass canopy over the track. half: which side of the track this tile covers."""
    def make():
        m, c = Mesh(), Mesh(True)
        st = mat((206, 212, 218), rough=.4, vary=0)
        g = mat((126, 160, 178), rough=.12, vary=.02)
        liv = mat(LIVERY, rough=.4, vary=0)
        z = .3
        n = 8
        for i in range(n):
            # Tile A rises towards the front and tile B falls again, forming one arch over two platforms.
            t0, t1 = i / n, (i + 1) / n
            f = (lambda t: math.sin((t if half == "A" else 1 - t) * math.pi / 2) * .22)
            m.poly([(0, t0, z + f(t0)), (1, t0, z + f(t0)), (1, t1, z + f(t1)), (0, t1, z + f(t1))], g)
            for x in (0, .325, .65, .975):
                m.poly([(x, t0, z + f(t0) + .004), (x + .025, t0, z + f(t0) + .004), (x + .025, t1, z + f(t1) + .004), (x, t1, z + f(t1) + .004)], st)
        e = 0 if half == "A" else .97
        c.box(0, e, z - .012, 1, e + .03, z + .02, liv)
        for x in (.02, .95):
            m.box(x, e, .04, x + .025, e + .025, z, st)
        m.done()
        c.done()
    turned(axis, make)


def depot(kind, facing, part):
    """
    A depot with its door towards a tile edge. part 'inside' is drawn behind vehicles that
    drive in, and 'outside' in front of them.
    """
    axis = "y" if facing in ("SE", "NW") else "x"

    def make():
        m, c = Mesh(), Mesh(True)
        wall = mat((196, 118, 90) if kind == "rail" else (222, 214, 196), scale=90)
        roof, liv = mat((116, 124, 134), scale=30), mat(LIVERY, rough=.4, vary=0)
        x0, x1, y0, y1, h = .08, .93, .13, .87, .3
        d0, d1, dh = .3, .7, .24
        blk = mat((34, 34, 38), vary=0)
        if part == "inside":
            # Dark interior seen through the door.
            m.poly([(x1 - .05, d0, 0), (x1 - .05, d1, 0), (x1 - .05, d1, dh), (x1 - .05, d0, dh)], blk)
            m.poly([(x1 - .05, d0, .001), (x1, d0, .001), (x1, d1, .001), (x1 - .05, d1, .001)], mat((74, 72, 70), vary=0))
            m.done()
            return
        if facing in ("SW", "SE"):
            m.box(x0, y1 - .03, 0, x1, y1, h, wall)
            m.box(x1 - .03, y0, 0, x1, d0, h, wall)
            m.box(x1 - .03, d1, 0, x1, y1 - .03, h, wall)
            m.box(x1 - .03, d0, dh, x1, d1, h, wall)
            c.box(x1, d0 - .03, dh, x1 + .012, d1 + .03, dh + .035, liv)
        else:
            m.box(x0, y0, 0, x1, y1, h, wall)
            m.windows("x", y0 + .06, y1 - .06, .08, .24, x1, 4, 1, glass(), (.6, .8), white())
        m.windows("y", x0 + .06, x1 - .06, .08, .24, y1, 5, 1, glass(), (.6, .8), white())
        m.gable(x0, y0, x1, y1, h, .15, roof, wall, "x", .02)
        c.box(x0 + .1, .47, h + .13, x1 - .1, .53, h + .19, liv, mat((210, 214, 216), vary=0))
        m.done()
        c.done()
    turned(axis, make)


def stop(kind, axis, side):
    """Road stop furniture. side: 'rear', 'front' strips along the road, or 'end-far', 'end-near' at its closed end."""
    def make():
        m, c = Mesh(), Mesh(True)
        st, liv, g = mat((110, 118, 126), vary=0), mat(LIVERY, rough=.4, vary=0), mat((150, 190, 206), rough=.1, vary=0)
        pave = mat((188, 184, 176), scale=30)
        if side.startswith("end"):
            x0 = .02 if side == "end-far" else .86
            m.box(x0, .02, 0, x0 + .12, .98, .02, pave)
            for i in range(4):
                m.box(x0 + .03, .1 + i * .22, .02, x0 + .09, .24 + i * .22, .05, mat((160, 150, 136)))
            m.done()
            foliage([(x0 + .06, .13 + i * .073, .06, .035, .03) for i in range(11) if i % 3 != 2], (84, 124, 48), 3, .012, .9)
            return
        y0 = .02 if side == "rear" else .84
        m.box(.02, y0, 0, .98, y0 + .14, .02, pave)
        yb = y0 + .02
        if kind == "bus":
            m.box(.2, yb, .02, .8, yb + .006, .15, g)
            for x in (.2, .5, .79):
                m.box(x, yb, .02, x + .01, yb + .012, .16, st)
                m.box(x, yb + .1, .02, x + .01, yb + .11, .16, st)
            c.box(.17, y0, .16, .83, y0 + .14, .176, liv)
            m.box(.28, yb + .02, .035, .7, yb + .05, .05, mat((140, 92, 56), vary=0))
            m.tube((.92, y0 + .07, .02), (.92, y0 + .07, .2), .006, st)
            c.box(.89, y0 + .064, .17, .95, y0 + .076, .23, liv)
        else:
            wall = mat((206, 196, 176))
            m.box(.12, y0, .02, .62, y0 + .13, .17, wall)
            c.box(.1, y0 - .01, .17, .64, y0 + .15, .19, liv)
            for i in range(3):
                m.box(.16 + i * .16, y0 + .13, .03, .27 + i * .16, y0 + .134, .14, mat((96, 112, 124), vary=0))
            r = random.Random(5)
            for i in range(5):
                x = .68 + (i % 3) * .085
                z = .02 + (i // 3) * .05
                m.box(x, y0 + .03, z, x + .075, y0 + .1, z + .048, mat(r.choice([(178, 126, 76), (60, 110, 150), (190, 70, 56), (110, 140, 90)])))
        m.done()
        c.done()
    turned(axis, make)


# --- industries ---------------------------------------------------------------------------


def yard(m, col=(150, 142, 126), n=1, k=1):
    m.box(.01, .01, 0, n - .01, k - .01, .005, mat(col, scale=20, two=tuple(c * .78 for c in col)))


def shed(m, x0, y0, x1, y1, h, rh, wall, roof, along="x", doors=1):
    w = mat(wall, vary=.05, scale=40)
    m.box(x0, y0, 0, x1, y1, h, w)
    m.gable(x0, y0, x1, y1, h, rh, mat(roof, scale=30), w, along)
    m.windows("y", x0 + .04, x1 - .04, h * .35, h * .85, y1, max(2, round((x1 - x0) / .13)), 1, glass(), (.6, .7), white())
    for i in range(doors):
        s = (y1 - y0) / doors
        m.box(x1, y0 + s * (i + .25), 0, x1 + .005, y0 + s * (i + .75), h * .75, mat((84, 100, 114), vary=0))


def chimney(m, x, y, h, r=.05, col=(178, 110, 84), z0=0):
    m.cyl(x, y, z0, r, z0 + h, r * .68, mat(col, scale=60), 16, mat((40, 38, 38), vary=0))
    m.cyl(x, y, z0 + h * .84, r * .77, z0 + h * .9, r * .74, mat((232, 230, 224), vary=0), 16)


def heap(m, x, y, r, h, col, seed=0):
    rng = random.Random(seed)
    mm = mat(col, rough=.85, vary=.16, scale=70)
    n, rings = 18, 5
    prev = None
    for k in range(rings + 1):
        t = k / rings
        cur = [(x + r * (1 - t) * math.cos(2 * math.pi * i / n) * rng.uniform(.88, 1.1), y + r * (1 - t) * math.sin(2 * math.pi * i / n) * rng.uniform(.88, 1.1), h * t ** .85) for i in range(n)]
        if prev:
            for i in range(n):
                j = (i + 1) % n
                m.poly([prev[i], prev[j], cur[j], cur[i]], mm)
        prev = cur


def conveyor(m, p0, p1, w=.03):
    m.tube(p0, p1, w, mat((116, 124, 132), vary=.03), 4)
    for t in (.35, .7):
        x, y, z = (p0[i] + (p1[i] - p0[i]) * t for i in range(3))
        m.tube((x, y, 0), (x, y, z), .008, mat((120, 112, 104), vary=0))


def tank(m, x, y, r, h, col=(226, 228, 226), band=None):
    m.cyl(x, y, 0, r, h, r, mat(col, rough=.35, vary=.02), 28)
    m.cyl(x, y, h, r, h + r * .16, r * .2, mat(tuple(c * .95 for c in col), rough=.4, vary=.02), 28)
    if band:
        m.cyl(x, y, h * .55, r + .003, h * .75, r + .003, mat(band, vary=0), 28)


COAL = (46, 46, 52)


def coal_mine(i):
    m = Mesh()
    yard(m, (112, 102, 92))
    if i in (0, 2):
        # Winding tower, with its engine house.
        st = mat((150, 66, 52) if i == 2 else (92, 104, 118), vary=0)
        for x, y in ((.3, .3), (.3, .58), (.58, .3), (.58, .58)):
            m.tube((x, y, 0), (.44 + (x - .44) * .45, .44 + (y - .44) * .45, .8), .016, st)
        for z in (.25, .5):
            k = 1 - .55 * z / .8
            a, b = .44 - .14 * k, .44 + .14 * k
            for p, q in (((a, a), (b, a)), ((b, a), (b, b)), ((b, b), (a, b)), ((a, b), (a, a))):
                m.tube((*p, z), (*q, z), .01, st)
        m.box(.34, .34, .8, .54, .54, .83, mat((120, 124, 130), vary=0))
        for y in (.4, .48):
            m.tube((.44, y - .006, .92), (.44, y + .006, .92), .1, mat((60, 60, 66), vary=0), 20)
        m.tube((.52, .44, .97), (.86, .44, .2), .004, mat((60, 60, 64), vary=0))
        shed(m, .62, .22, .94, .74, .2, .1, (184, 112, 86), (110, 116, 124), "y")
        heap(m, .2, .82, .14, .1, COAL)
    elif i == 1:
        shed(m, .1, .14, .84, .6, .24, .12, (196, 130, 100), (106, 114, 124), "x", 2)
        conveyor(m, (.3, .86, .04), (.62, .5, .42))
    elif i == 3:
        shed(m, .3, .2, .82, .74, .3, .12, (206, 196, 172), (150, 82, 62), "y")
        chimney(m, .2, .2, .7, .045)
    else:
        for k, (x, y, r, h) in enumerate([[(.4, .4, .34, .26), (.74, .74, .2, .14)], [(.55, .5, .38, .3)], [(.3, .6, .26, .2), (.7, .34, .26, .22)]][i - 4]):
            heap(m, x, y, r, h, COAL, k + i)
        m.box(.8, .1, 0, .92, .2, .06, mat((226, 176, 56), vary=0))
    m.done()


def power(i):
    m = Mesh()
    yard(m, (168, 164, 154))
    if i == 0:
        # Cooling tower.
        mm = mat((214, 210, 200), scale=14, vary=.05)
        prof = [(.4, 0), (.34, .2), (.285, .45), (.262, .65), (.27, .82), (.285, .92)]
        for (r0, z0), (r1, z1) in zip(prof, prof[1:]):
            m.cyl(.48, .48, z0, r0, z1, r1, mm, 36, mat((96, 96, 98), vary=0))
        m.cyl(.48, .48, .9, .29, .935, .29, mat((196, 74, 60), vary=0), 36, mat((214, 220, 224), vary=0))
        m.cyl(.48, .48, .935, .25, .9355, .25, mat((236, 240, 242), vary=0), 36)
    elif i == 1:
        m.box(.06, .16, 0, .74, .86, .46, mat((206, 200, 186), vary=.04, scale=30))
        roof_stuff(m, .06, .16, .74, .86, .46, random.Random(3), 5)
        m.windows("x", .2, .82, .06, .42, .74, 6, 1, glass((90, 120, 140)), (.5, .9))
        m.windows("y", .1, .7, .06, .42, .86, 6, 1, glass((90, 120, 140)), (.5, .9))
        chimney(m, .87, .5, 1.25, .06, (214, 210, 202))
    elif i == 2:
        shed(m, .1, .1, .84, .46, .26, .1, (206, 200, 186), (112, 120, 130))
        heap(m, .5, .74, .2, .12, COAL)
        conveyor(m, (.5, .74, .12), (.5, .36, .34))
    else:
        st, cer = mat((150, 158, 164), vary=0), mat((150, 74, 54), vary=0)
        for x in (.16, .5, .84):
            for y in (.2, .8):
                m.tube((x, y, 0), (x, y, .4), .014, st)
            m.tube((x, .16, .4), (x, .84, .4), .012, st)
            for y in (.32, .5, .68):
                m.tube((x, y, .3), (x, y, .4), .011, cer)
        for y in (.32, .5, .68):
            m.tube((.16, y, .3), (.84, y, .3), .004, dark())
        for x in (.33, .67):
            m.box(x - .08, .36, 0, x + .08, .64, .16, mat((130, 146, 140), vary=.02))
            for y in (.42, .5, .58):
                m.cyl(x, y, .16, .014, .22, .01, cer, 8)
    m.done()


PLANK = (178, 132, 82)


def logs(m, x0, y0, x1, y1, rows, r=.032):
    n = int((y1 - y0) / (2 * r))
    for k in range(rows):
        for i in range(n - k):
            y = y0 + r + (i + k * .5) * 2 * r
            c = [(150, 106, 64), (168, 122, 76), (132, 92, 58)][(i * 3 + k) % 3]
            m.tube((x0, y, r + k * r * 1.75), (x1, y, r + k * r * 1.75), r, mat(c, scale=70), 9)


def sawmill(i):
    m = Mesh()
    yard(m, (176, 156, 116))
    if i == 0:
        shed(m, .1, .1, .82, .88, .24, .16, (150, 98, 62), (108, 116, 124), "x", 2)
    elif i == 1:
        shed(m, .08, .08, .9, .6, .2, .12, (164, 110, 70), (152, 78, 58), "x")
        logs(m, .12, .68, .8, .94, 3)
    elif i == 2:
        shed(m, .12, .12, .84, .84, .28, .16, (156, 102, 66), (124, 130, 138), "y", 2)
    elif i == 3:
        logs(m, .1, .08, .9, .5, 5)
        logs(m, .1, .56, .9, .94, 4)
    else:
        for a, b, h in ((.1, .1, .16), (.1, .54, .11), (.54, .1, .1), (.54, .54, .18)):
            for k in range(int(h / .02)):
                m.box(a, b, k * .022, a + .36, b + .34, k * .022 + .016, mat((214, 172, 112) if k % 2 else (198, 154, 96), scale=60))
    m.done()


def forest(i):
    if i == 1:
        m = Mesh()
        logs(m, .2, .3, .75, .75, 3)
        for x, y in ((.85, .2), (.12, .15), (.88, .86), (.12, .88)):
            m.cyl(x, y, 0, .03, .04, .026, mat((110, 82, 56)), 10, mat((206, 170, 120), vary=0))
        m.done()
        return
    import buildings
    rng = random.Random(4)
    col = (56, 94, 50)
    spots = [((a + .5) / 4 + rng.uniform(-.05, .05), (b + .5) / 4 + rng.uniform(-.05, .05)) for a in range(4) for b in range(4)]
    for n, (x, y) in enumerate(spots):
        conifer(x, y, rng.uniform(.34, .5), tuple(c * rng.uniform(.88, 1.16) for c in col), n)


def conifer(x, y, s, col, seed):
    rng = random.Random(seed)
    m = Mesh()
    m.cyl(x, y, 0, s * .05, s * .3, s * .04, mat((104, 80, 58)), 7)
    tones = [mat(tuple(c * k for c in col), vary=0) for k in (.65, .85, 1.02, 1.2)]
    for i in range(8):
        t = i / 8
        z, r = s * (.14 + .8 * t), s * .28 * (1 - t) ** .85 + s * .02
        for j in range(11):
            a = 2 * math.pi * (j + rng.random()) / 11
            q = r * rng.uniform(.8, 1.12)
            w, c, d = q * .38 + s * .012, math.cos(a), math.sin(a)
            m.poly([(x, y, z + s * .15), (x + q * .6 * c - w * d, y + q * .6 * d + w * c, z), (x + q * c, y + q * d, z - s * .055),
                    (x + q * .6 * c + w * d, y + q * .6 * d - w * c, z)], tones[min(3, int(rng.random() * 3 + (t > .5)))])
    m.done()


def pipes(m, pts, col=(196, 200, 204), r=.014):
    for a, b in zip(pts, pts[1:]):
        m.tube(a, b, r, mat(col, rough=.35, vary=0))


def refinery(i):
    m = Mesh()
    yard(m, (166, 162, 152))
    if i == 0:
        tank(m, .48, .48, .38, .34, band=(64, 120, 170))
        pipes(m, [(.86, .48, .04), (.98, .48, .04)])
    elif i == 1:
        for x, y, h in ((.3, .3, .95), (.66, .34, .7), (.34, .7, .8), (.72, .74, .5)):
            tank(m, x, y, .11, h, (214, 218, 220), (200, 80, 60) if h > .9 else None)
            for z in (.3, .5, .7):
                if z < h:
                    m.cyl(x, y, z, .135, z + .012, .135, mat((220, 180, 70), vary=0), 16)
        pipes(m, [(.3, .3, .5), (.66, .34, .5)])
        pipes(m, [(.34, .7, .4), (.72, .74, .4)])
    elif i == 2:
        chimney(m, .5, .5, 1.2, .045, (206, 208, 210))
        m.cyl(.5, .5, 1.2, .034, 1.32, .004, mat((255, 168, 60), vary=0, emit=2.5), 10)
        m.box(.36, .36, 0, .64, .64, .08, mat((190, 186, 176)))
    elif i == 3:
        st = mat((206, 96, 66), vary=0)
        for x in (.14, .5, .86):
            for y in (.14, .5, .86):
                m.tube((x, y, 0), (x, y, .56), .013, st)
        for z in (.2, .38, .56):
            m.box(.12, .12, z, .88, .88, z + .012, mat((150, 156, 160), vary=0))
        for x, y in ((.32, .32), (.68, .32), (.32, .68), (.68, .68)):
            tank(m, x, y, .12, .5)
    elif i == 4:
        for x, y, r, h in ((.3, .3, .2, .42), (.72, .28, .16, .34), (.32, .74, .16, .3), (.72, .72, .18, .4)):
            tank(m, x, y, r, h, (228, 228, 224), (206, 84, 62) if r > .18 else (64, 120, 170))
        pipes(m, [(.3, .3, .2), (.72, .28, .2), (.72, .72, .2), (.32, .74, .2)], (212, 90, 66))
    else:
        m.box(.18, .1, 0, .8, .86, .2, mat((226, 222, 210)))
        roof_stuff(m, .18, .1, .8, .86, .2, random.Random(1), 3)
        m.windows("x", .12, .84, .03, .18, .8, 6, 2, glass(), (.7, .6), white())
        m.windows("y", .2, .78, .03, .18, .86, 5, 2, glass(), (.7, .6), white())
    m.done()


def oil_well(i):
    m = Mesh()
    yard(m, (150, 134, 104))
    st, r = mat((58, 74, 92), vary=0), mat((206, 70, 54), vary=0)
    m.box(.2, .42, 0, .8, .58, .03, mat((170, 166, 156)))
    for y in (.44, .56):
        m.tube((.42, y, .03), (.5, .5, .36), .014, st)
        m.tube((.58, y, .03), (.5, .5, .36), .014, st)
    t = (-.09, 0, .09, 0)[i % 4]
    m.tube((.24, .5, .36 - t), (.78, .5, .36 + t), .022, r)
    m.box(.76, .47, .25 + t, .84, .53, .42 + t, r)
    m.tube((.8, .5, .02), (.8, .5, .3 + t), .005, dark())
    m.cyl(.3, .5, .03, .06, .14, .06, st, 14)
    m.tube((.28, .5, .12), (.26, .5, .35 - t), .01, st)
    tank(m, .2, .2, .1, .14)
    m.done()


def farm(i):
    m = Mesh()
    m.box(.01, .01, 0, .99, .99, .005, mat((156, 140, 92), scale=18, two=(120, 136, 66)))
    if i == 0:
        import buildings
        buildings.one_house(m, .3, .2, .4, .5, random.Random(2), 2, "y")
    elif i == 1:
        shed(m, .14, .16, .84, .7, .22, .18, (176, 56, 46), (112, 118, 126), "x")
        m.box(.845, .34, 0, .85, .52, .18, mat((240, 238, 230), vary=0))
    elif i == 2:
        shed(m, .12, .12, .6, .86, .2, .15, (188, 66, 52), (226, 226, 222), "y")
        m.box(.72, .3, .03, .86, .42, .09, mat((52, 122, 62), vary=0))
        m.box(.72, .31, .09, .79, .41, .15, mat(GLASS[0], rough=.1, vary=0))
    elif i == 3:
        for k in range(7):
            m.tube((.16 + (k % 4) * .2, .25 + (k // 4) * .3, .06), (.16 + (k % 4) * .2, .39 + (k // 4) * .3, .06), .06, mat((220, 188, 96), scale=100), 14)
    elif i == 4:
        for x, y in ((.32, .34), (.62, .42)):
            m.cyl(x, y, 0, .13, .62, .13, mat((206, 212, 216), rough=.35, vary=.03), 24)
            m.cyl(x, y, .62, .13, .7, .03, mat((186, 192, 198), rough=.35, vary=0), 24)
        shed(m, .2, .64, .8, .92, .14, .08, (188, 66, 52), (112, 118, 126), "x")
    else:
        post = mat((226, 220, 206), vary=0)
        for a in range(6):
            t = .08 + a * .168
            for x, y in ((t, .08), (t, .92), (.08, t), (.92, t)):
                m.box(x - .008, y - .008, 0, x + .008, y + .008, .07, post)
        for z in (.03, .055):
            for p, q in (((.08, .08), (.92, .08)), ((.92, .08), (.92, .92)), ((.92, .92), (.08, .92)), ((.08, .92), (.08, .08))):
                m.tube((*p, z), (*q, z), .005, post)
        for x, y in ((.3, .4), (.55, .62), (.66, .3)):
            m.box(x, y, .03, x + .11, y + .045, .08, mat((240, 238, 232) if x < .6 else (120, 82, 58), vary=.2, scale=40))
            m.box(x + .1, y + .008, .06, x + .14, y + .036, .095, mat((90, 66, 52), vary=0))
    m.done()
    if i in (0, 3, 5):
        tree(.86, .86, .28, seed=i)
        tree(.12, .12, .3, (98, 134, 52), seed=i + 3)


def factory():
    """A works covering two by two tiles."""
    m = Mesh()
    yard(m, (166, 162, 152), 2, 2)
    w, brick = mat((214, 208, 194), vary=.03, scale=30), (190, 116, 88)
    m.box(.12, .12, 0, 1.4, 1.84, .34, mat(brick, scale=70))
    for i in range(6):
        y = .12 + i * 1.72 / 6
        # Saw-tooth roof with glazed faces.
        y1 = y + 1.72 / 6
        m.poly([(.12, y, .34), (.12, y1, .34), (.12, y, .5)][::-1], w)
        m.poly([(1.4, y, .34), (1.4, y1, .34), (1.4, y, .5)], w)
        m.poly([(1.4, y1, .34), (.12, y1, .34), (.12, y, .5), (1.4, y, .5)], mat((116, 124, 134), scale=30))
        for k in range(8):
            a, b = .16 + k * .155, .29 + k * .155
            n = lambda t: (y + (y1 - y) * t, .5 - .16 * t + .003)
            (p, z), (q, zz) = n(.2), n(.75)
            m.poly([(b, q, zz), (a, q, zz), (a, p, z), (b, p, z)], glass((120, 160, 180))[k % 4])
    m.windows("x", .2, 1.76, .05, .3, 1.4, 12, 1, glass(), (.6, .8), white())
    m.windows("y", .2, 1.36, .05, .3, 1.84, 9, 1, glass(), (.6, .8), white())
    m.box(1.4, .75, 0, 1.75, 1.2, .24, w)
    roof_stuff(m, 1.4, .75, 1.75, 1.2, .24, random.Random(2), 2)
    m.windows("x", .78, 1.17, .03, .22, 1.75, 5, 2, glass(), (.7, .6), white())
    chimney(m, .4, 1.0, 1.0, .06, z0=.3)
    chimney(m, .75, 1.0, .85, .05, z0=.3)
    r = random.Random(8)
    for i in range(10):
        x, y, z = 1.52 + (i % 3) * .14, 1.42 + (i // 3 % 3) * .16, 0
        m.box(x, y, z, x + .12, y + .13, z + r.choice([.06, .12]), mat(r.choice([(178, 126, 76), (60, 110, 150), (196, 74, 58), (110, 140, 90)])))
    for i in range(4):
        car(m, 1.6 + (i % 2) * .16, .14 + (i // 2) * .16, "x", r.choice([(190, 48, 44), (238, 238, 238), (48, 84, 140)]))
    m.done()


def steel_mill(i):
    m = Mesh()
    yard(m, (134, 124, 114))
    if i == 0:
        shed(m, .08, .08, .9, .9, .36, .14, (150, 160, 170), (112, 86, 76), "x", 2)
    elif i == 1:
        shed(m, .1, .12, .86, .56, .3, .12, (164, 104, 84), (112, 118, 126), "x")
        heap(m, .45, .78, .16, .1, (158, 86, 58))
    elif i == 2:
        shed(m, .1, .5, .86, .9, .24, .1, (150, 160, 170), (112, 86, 76), "x")
        for x in (.25, .5, .75):
            chimney(m, x, .28, .95, .05)
    elif i == 3:
        for k in range(3):
            for j in range(3):
                m.tube((.18 + k * .28, .14 + j * .27, .07), (.18 + k * .28, .3 + j * .27, .07), .07, mat((158, 168, 178), rough=.25, metal=.7, vary=0), 18)
    elif i == 4:
        # Blast furnace.
        mm = mat((130, 84, 68), vary=.08, scale=40)
        for (r0, z0), (r1, z1) in zip(((.28, 0), (.26, .3), (.2, .6), (.12, .8)), ((.26, .3), (.2, .6), (.12, .8), (.1, 1.0))):
            m.cyl(.45, .45, z0, r0, z1, r1, mm, 24)
        for z in (.3, .6, .8):
            m.cyl(.45, .45, z, .31 - z * .16, z + .015, .31 - z * .16, mat((210, 170, 70), vary=0), 24)
        pipes(m, [(.45, .45, 1.0), (.45, .45, 1.1), (.8, .45, .9), (.8, .45, 0)], (150, 100, 82), .03)
        m.box(.7, .5, 0, .76, .62, .05, mat((255, 150, 50), vary=0, emit=2))
        conveyor(m, (.2, .92, .04), (.42, .5, .98))
    else:
        shed(m, .1, .1, .62, .88, .3, .1, (170, 108, 86), (112, 118, 126), "y")
        chimney(m, .8, .3, 1.05, .055)
        m.cyl(.8, .66, 0, .12, .4, .12, mat((140, 150, 158)), 20)
    m.done()


def bank():
    """Two tiles along X... drawn as one building."""
    m = Mesh()
    m.box(.02, .02, 0, 1.98, .98, .008, mat((190, 186, 176), scale=40))
    st, col = mat((224, 216, 196), vary=.03), mat((238, 232, 216), vary=.02)
    m.box(.12, .12, 0, 1.86, .74, .42, st)
    for i in range(3):
        m.box(.12 - i * 0, .74, 0, 1.86, .94 - i * .03, (i + 1) * .02, col)
    for i in range(9):
        m.cyl(.2 + i * .197, .85, .06, .03, .38, .026, col, 14)
    m.box(.1, .7, .38, 1.88, .93, .43, col)
    m.poly([(1.88, .93, .43), (.1, .93, .43), (.99, .93, .6)], col)
    m.poly([(1.88, .5, .43), (1.88, .93, .43), (.99, .93, .6), (.99, .5, .6)], mat((96, 142, 126), rough=.6))
    m.poly([(.1, .93, .43), (.1, .5, .43), (.99, .5, .6), (.99, .93, .6)], mat((96, 142, 126), rough=.6))
    m.windows("x", .16, .7, .05, .38, 1.86, 4, 2, glass(), (.5, .7), white())
    m.windows("y", .16, 1.82, .06, .36, .745, 8, 1, mat((90, 66, 48), vary=0), (.4, .85), white())
    m.cyl(.99, .4, .42, .2, .56, .2, col, 28)
    for k in range(5):
        a, b = k * math.pi / 10, (k + 1) * math.pi / 10
        m.cyl(.99, .4, .56 + .2 * math.sin(a), .2 * math.cos(a), .56 + .2 * math.sin(b), max(.004, .2 * math.cos(b)), mat((214, 176, 84), rough=.35, vary=0), 28)
    m.done()


def iron_mine():
    """An open pit, four by four tiles."""
    m = Mesh()
    rng = random.Random(12)
    red = [(178, 112, 80), (164, 98, 70), (150, 86, 62), (136, 76, 56), (120, 66, 50)]
    n = 40
    m.box(.02, .02, 0, 3.98, 3.98, .004, mat((170, 122, 88), scale=8, two=(142, 116, 78)))

    def ring(k, r):
        a = 2 * math.pi * k / n
        w = 1 + .07 * math.sin(3 * a + 1) + .05 * math.sin(5 * a)
        return 1.85 + r * w * math.cos(a), 1.85 + r * w * math.sin(a)

    # The game cannot dig below the ground, so the pit is a low rim with terraces stepping down inside.
    tops = [(1.68, 0), (1.5, .16), (1.34, .16), (1.3, .11), (1.02, .11), (.98, .06), (.66, .06), (.62, .012), (0, .012)]
    for j, ((r0, z0), (r1, z1)) in enumerate(zip(tops, tops[1:])):
        mm = mat(red[min(4, j // 2)], vary=.1, scale=26)
        for k in range(n):
            p, q = ring(k, r0), ring(k + 1, r0)
            u, v = ring(k + 1, r1), ring(k, r1)
            m.poly([(*p, z0), (*q, z0), (*u, z1), (*v, z1)], mm)
    for x, y, r, h in ((3.4, .6, .4, .3), (3.5, 3.4, .36, .26), (.5, 3.5, .34, .24)):
        heap(m, x, y, r, h, (158, 86, 58), int(x * 10))
    shed(m, 2.95, 1.4, 3.7, 2.0, .3, .14, (206, 196, 172), (112, 118, 126), "x", 2)
    conveyor(m, (3.4, .7, .28), (3.4, 1.45, .4))
    for x, y, a in ((1.4, 1.5, "x"), (2.2, 2.1, "y"), (1.7, 2.4, "x")):
        yl = mat((236, 180, 44), vary=0)
        m.box(x, y, .03, x + .22, y + .13, .1, yl, mat((110, 62, 46), vary=.1))
        m.box(x + .15, y + .01, .1, x + .22, y + .12, .16, yl)
        m.box(x + .02, y - .01, .012, x + .2, y + .14, .04, dark())
    m.done()
