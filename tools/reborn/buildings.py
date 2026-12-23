# This file is part of OpenTTD. Licensed under the GNU General Public License version 2.
"""Town buildings and trees."""
import math
import random

from scene import Mesh, foliage, mat

GLASS = [mat_args for mat_args in ((44, 60, 78), (54, 74, 94), (36, 48, 64), (70, 92, 112))]
FLOOR = 0.078


def glass(tint=None):
    cols = GLASS if tint is None else [tuple(min(255, int(c * k)) for c in tint) for k in (0.8, 0.95, 1.1, 1.25)]
    return [mat(c, rough=0.12, vary=0) for c in cols]


def white():
    return mat((236, 236, 230), vary=0)


def roof_stuff(m, x0, y0, x1, y1, z, rng, n=3, wall=None):
    """Parapet and technical equipment for a flat roof."""
    p = wall or mat((190, 186, 178))
    t, h = 0.016, 0.022
    top = mat((150, 150, 148), scale=30)
    m.box(x0, y0, z, x1, y1, z + 0.002, top)
    m.box(x0, y0, z, x1, y0 + t, z + h, p)
    m.box(x0, y1 - t, z, x1, y1, z + h, p)
    m.box(x0, y0 + t, z, x0 + t, y1 - t, z + h, p)
    m.box(x1 - t, y0 + t, z, x1, y1 - t, z + h, p)
    unit = mat((206, 208, 208), vary=0.03)
    dark = mat((92, 96, 100), vary=0)
    for _ in range(n):
        w, d, e = rng.uniform(.05, .11), rng.uniform(.05, .11), rng.uniform(.025, .06)
        if x1 - x0 < w + 0.07 or y1 - y0 < d + 0.07:
            continue
        x, y = rng.uniform(x0 + .03, x1 - w - .03), rng.uniform(y0 + .03, y1 - d - .03)
        m.box(x, y, z, x + w, y + d, z + e, unit)
        m.box(x + w * .2, y + d * .2, z + e, x + w * .8, y + d * .8, z + e + .004, dark)


def awnings(m, x1, y1, x0, y0, rng, z=0.055):
    """Shop fronts with coloured awnings along both visible walls."""
    g = mat((60, 78, 92), rough=0.1, vary=0)
    cols = [(196, 60, 52), (40, 110, 150), (230, 180, 60), (60, 130, 84), (236, 236, 230), (214, 112, 60)]
    for face, lo, hi, pos in (("x", y0, y1, x1), ("y", x0, x1, y1)):
        n = max(1, round((hi - lo) / 0.18))
        s = (hi - lo) / n
        for i in range(n):
            a, b = lo + i * s + .015, lo + (i + 1) * s - .015
            c = mat(rng.choice(cols), vary=0.02)
            d, z1, z0 = 0.045, z + .022, z + 0.002
            if face == "x":
                m.poly([(pos + .003, a, .008), (pos + .003, b, .008), (pos + .003, b, z), (pos + .003, a, z)], g)
                m.poly([(pos, a, z1), (pos + d, a, z0), (pos + d, b, z0), (pos, b, z1)], c)
            else:
                m.poly([(b, pos + .003, .008), (a, pos + .003, .008), (a, pos + .003, z), (b, pos + .003, z)], g)
                m.poly([(a, pos, z1), (b, pos, z1), (b, pos + d, z0), (a, pos + d, z0)], c)


def tree(x, y, size, col=(92, 134, 50), seed=0, kind="round"):
    m = Mesh()
    bark = mat((104, 80, 58))
    m.cyl(x, y, 0, size * .07, size * .5, size * .05, bark, 7)
    m.done()
    rng = random.Random(seed)
    blobs = [(x, y, size * .68, size * .3, size * .3)]
    for i in range(4):
        a = i * math.pi / 2 + rng.uniform(-.5, .5)
        r = size * rng.uniform(.13, .22)
        blobs.append((x + r * math.cos(a), y + r * math.sin(a), size * rng.uniform(.46, .72), size * .2, size * .19))
    foliage(blobs, col, seed, leaf=max(0.011, size * .06), density=.8)


def car(m, x, y, along, col):
    b, g, t = mat(col, rough=0.25, vary=0), mat((40, 48, 58), rough=.1, vary=0), mat((30, 30, 32), vary=0)
    l, w = .085, .038

    def box(a0, b0, z0, a1, b1, z1, mm, top=None):
        if along == "x":
            m.box(x + a0, y + b0, z0, x + a1, y + b1, z1, mm, top)
        else:
            m.box(x + b0, y + a0, z0, x + b1, y + a1, z1, mm, top)

    box(.004, .002, 0, l - .004, w - .002, .01, t)
    box(0, 0, .008, l, w, .024, b)
    box(l * .22, .003, .024, l * .8, w - .003, .038, g, b)


CAR_COLS = [(190, 48, 44), (238, 238, 238), (48, 84, 140), (60, 62, 68), (212, 170, 60), (120, 150, 160)]


def lot(m, green=True):
    """A low kerbed plot."""
    m.box(.02, .02, 0, .98, .98, .008, mat((186, 182, 174)), mat((112, 146, 62), scale=25, two=(92, 128, 50)) if green else mat((176, 172, 164), scale=40))


# --- houses -------------------------------------------------------------------------------

ROOFS = [(176, 82, 58), (150, 66, 50), (108, 106, 112), (128, 92, 70), (190, 104, 66), (84, 92, 106)]
WALLS = [(236, 226, 206), (222, 206, 176), (240, 238, 232), (200, 128, 96), (214, 196, 160), (232, 214, 190), (196, 208, 212)]


def one_house(m, x0, y0, w, d, rng, floors=2, style=None):
    wall = mat(rng.choice(WALLS), vary=.03)
    roof = mat(rng.choice(ROOFS), vary=.09, scale=120)
    fr, g = white(), glass()
    h = FLOOR * floors + .015
    x1, y1 = x0 + w, y0 + d
    m.box(x0, y0, 0, x1, y1, h, wall)
    m.box(x0 - .004, y0 - .004, 0, x1 + .004, y1 + .004, .014, mat((150, 144, 134)))
    style = style or rng.choice(["x", "y", "hip"])
    rh = min(w, d) * rng.uniform(.42, .55)
    if style == "hip":
        m.hip(x0, y0, x1, y1, h, rh, roof, .022)
    else:
        m.gable(x0, y0, x1, y1, h, rh, roof, wall, style, .022)
        if style == "x":
            m.windows("x", (y0 + y1) / 2 - .04, (y0 + y1) / 2 + .04, h + .01, h + rh * .55, x1, 1, 1, g, (.6, .8), fr)
        else:
            m.windows("y", (x0 + x1) / 2 - .04, (x0 + x1) / 2 + .04, h + .01, h + rh * .55, y1, 1, 1, g, (.6, .8), fr)
    nx, ny = max(2, round(d / .11)), max(2, round(w / .11))
    m.windows("x", y0 + .01, y1 - .01, .012, h - .005, x1, nx, floors, g, (.5, .56), fr)
    m.windows("y", x0 + .01, x1 - .01, .012, h - .005, y1, ny, floors, g, (.5, .56), fr)
    door = mat(rng.choice([(120, 60, 44), (52, 84, 96), (70, 92, 60)]), vary=0)
    dy = y0 + d / nx * .5
    m.box(x1, dy - .022, 0, x1 + .006, dy + .022, .062, door)
    m.box(x1, dy - .034, .066, x1 + .03, dy + .034, .072, roof)
    ch = mat((150, 90, 72))
    cx, cy = x0 + w * .3, y0 + d * .3
    m.box(cx, cy, h, cx + .034, cy + .034, h + rh + .035, ch, mat((60, 54, 50), vary=0))
    return x1, y1, dy


def suburb(seed):
    rng = random.Random(seed)
    m = Mesh()
    lot(m)
    path = mat((196, 186, 164))
    w, d = rng.uniform(.36, .44), rng.uniform(.34, .42)
    x0, y0 = rng.uniform(.14, .22), rng.uniform(.16, .24)
    x1, y1, dy = one_house(m, x0, y0, w, d, rng, rng.choice([1, 2, 2]))
    m.box(x1, dy - .02, .008, .98, dy + .02, .011, path)
    if seed % 3 != 1:
        # Garage and drive.
        gx, gy = x0 + .06, y1 + .03
        wall = mat((226, 218, 200), vary=.03)
        m.box(gx, gy, 0, gx + .2, gy + .15, .078, wall)
        m.gable(gx, gy, gx + .2, gy + .15, .078, .045, mat(rng.choice(ROOFS), scale=120), wall, "x")
        m.box(gx + .2, gy + .02, .008, gx + .204, gy + .13, .062, white())
        m.box(gx + .2, gy + .015, .008, .98, gy + .135, .011, mat((160, 156, 148)))
        if rng.random() < .7:
            car(m, .7, gy + .055, "x", rng.choice(CAR_COLS))
    else:
        pool = mat((70, 180, 204), rough=.1, vary=0)
        m.box(.62, .7, .008, .84, .84, .012, mat((222, 214, 198)))
        m.box(.64, .72, .012, .82, .82, .013, pool)
    m.done()
    hedge = [(.05 + i * .06, .055, .03, .036, .036) for i in range(16)] + [(.055, .1 + i * .06, .03, .036, .036) for i in range(14)]
    foliage(hedge, (72, 108, 44), seed, .012, .7)
    spots = [(.86, .2), (.14, .84), (.88, .9), (.12, .12), (.5, .9)]
    rng.shuffle(spots)
    for i in range(rng.choice([2, 3])):
        x, y = spots[i]
        tree(x, y, rng.uniform(.2, .32), rng.choice([(82, 122, 46), (98, 134, 52), (64, 104, 44), (150, 132, 52)]), seed * 10 + i)
    foliage([(x1 + .03, y1 - .05 - i * .05, .022, .024, .024) for i in range(3)], rng.choice([(180, 90, 110), (210, 170, 70), (96, 140, 60)]), seed, .01, .8)


def terrace(seed):
    """A row of narrow town houses."""
    rng = random.Random(100 + seed)
    m = Mesh()
    lot(m)
    n = 3
    fr, g = white(), glass()
    for i in range(n):
        y0 = .08 + i * .28
        wall = mat(rng.choice([(190, 112, 84), (216, 188, 146), (226, 214, 192), (170, 96, 78), (204, 150, 112)]), vary=.05, scale=90)
        h = FLOOR * 2 + .03 + rng.choice([0, .03])
        m.box(.2, y0, 0, .62, y0 + .28, h, wall)
        m.gable(.2, y0, .62, y0 + .28, h, .12, mat(rng.choice(ROOFS), scale=120), wall, "y" if seed % 2 else "x", .008)
        m.windows("x", y0 + .1, y0 + .27, .02, h - .01, .62, 2, 2, g, (.5, .56), fr)
        m.windows("x", y0 + .01, y0 + .1, h * .52, h - .01, .62, 1, 1, g, (.5, .62), fr)
        m.box(.62, y0 + .03, 0, .628, y0 + .08, .066, mat(rng.choice([(40, 74, 110), (130, 44, 40), (44, 92, 66)]), vary=0))
        m.box(.62, y0 + .03, .008, .96, y0 + .08, .011, mat((190, 184, 170)))
        m.box(.3, y0 + .01, h, .35, y0 + .06, h + .17, mat((140, 86, 70)), mat((60, 54, 50), vary=0))
    m.windows("y", .24, .6, .02, FLOOR * 2 + .02, .92, 3, 2, g, (.5, .56), fr)
    m.done()
    foliage([(.93, .15 + i * .055, .028, .032, .03) for i in range(14) if i % 5], (76, 112, 46), seed, .012, .8)
    tree(.8, .24 + .28 * (seed % 3), .2, seed=seed)
    tree(.1, .12, .26, (96, 132, 52), seed + 5)


# --- larger blocks ------------------------------------------------------------------------


def block(m, x0, y0, x1, y1, z0, floors, rng, style, wall, tint=None, fh=FLOOR):
    """One rectangular volume of a building. Returns the height of its top."""
    z1 = z0 + floors * fh
    w = mat(wall, vary=.035)
    g = glass(tint)
    nx, ny = max(2, round((y1 - y0) / .075)), max(2, round((x1 - x0) / .075))
    if style == "glass":
        frame = mat(wall, vary=0, rough=.4)
        m.box(x0, y0, z0, x1, y1, z1, frame)
        m.windows("x", y0, y1, z0, z1, x1, nx, floors, g, (.88, .8))
        m.windows("y", x0, x1, z0, z1, y1, ny, floors, g, (.88, .8))
    elif style == "ribbon":
        m.box(x0, y0, z0, x1, y1, z1, w)
        m.windows("x", y0 + .012, y1 - .012, z0, z1, x1, nx, floors, g, (.94, .5))
        m.windows("y", x0 + .012, x1 - .012, z0, z1, y1, ny, floors, g, (.94, .5))
    elif style == "fins":
        m.box(x0, y0, z0, x1, y1, z1, w)
        m.windows("x", y0 + .01, y1 - .01, z0, z1, x1, nx, floors, g, (.6, .74))
        m.windows("y", x0 + .01, x1 - .01, z0, z1, y1, ny, floors, g, (.6, .74))
        for i in range(nx + 1):
            y = y0 + .01 + i * (y1 - y0 - .02) / nx
            m.box(x1, y - .006, z0, x1 + .013, y + .006, z1, w)
        for i in range(ny + 1):
            x = x0 + .01 + i * (x1 - x0 - .02) / ny
            m.box(x - .006, y1, z0, x + .006, y1 + .013, z1, w)
    elif style == "balcony":
        m.box(x0, y0, z0, x1, y1, z1, w)
        m.windows("x", y0 + .01, y1 - .01, z0, z1, x1, nx, floors, g, (.55, .6), white())
        m.windows("y", x0 + .01, x1 - .01, z0, z1, y1, ny, floors, g, (.55, .6), white())
        rail = mat((228, 226, 218), vary=.02)
        for k in range(floors):
            z = z0 + k * fh + .006
            for i in range(0, nx - 1, 3):
                y = y0 + .01 + i * (y1 - y0 - .02) / nx
                m.box(x1, y + .008, z, x1 + .032, y + 2 * (y1 - y0 - .02) / nx - .008, z + .024, rail)
            for i in range(0, ny - 1, 3):
                x = x0 + .01 + i * (x1 - x0 - .02) / ny
                m.box(x + .008, y1, z, x + 2 * (x1 - x0 - .02) / ny - .008, y1 + .032, z + .024, rail)
    else:  # Punched windows in brick or stone.
        m.box(x0, y0, z0, x1, y1, z1, w)
        fr = mat((232, 226, 210), vary=0)
        m.windows("x", y0 + .01, y1 - .01, z0, z1, x1, nx, floors, g, (.46, .6), fr)
        m.windows("y", x0 + .01, x1 - .01, z0, z1, y1, ny, floors, g, (.46, .6), fr)
        m.box(x0 - .01, y0 - .01, z1 - .012, x1 + .01, y1 + .01, z1 + .006, fr)
        return z1 + .006
    return z1


STONE = [(206, 196, 176), (190, 178, 158), (178, 112, 88), (196, 146, 112), (214, 206, 190), (160, 98, 80)]
MODERN = [(214, 214, 208), (190, 194, 196), (226, 220, 206), (170, 176, 182)]


def flats(seed):
    rng = random.Random(200 + seed)
    m = Mesh()
    lot(m)
    wall = [(232, 222, 200), (206, 140, 104), (218, 206, 186), (190, 200, 206)][seed % 4]
    f = [4, 5, 4, 6][seed % 4]
    x0, y0, x1, y1 = (.16, .1, .6, .9) if seed % 2 else (.14, .14, .84, .64)
    z = block(m, x0, y0, x1, y1, 0, f, rng, "balcony", wall)
    if seed % 4 == 1:
        m.hip(x0, y0, x1, y1, z, .14, mat(ROOFS[0], scale=120))
    else:
        roof_stuff(m, x0, y0, x1, y1, z, rng, 3)
    m.box(.02, .94 if seed % 2 == 0 else .02, .008, .98, .98 if seed % 2 == 0 else .06, .01, mat((170, 166, 158)))
    for i in range(2):
        car(m, .1 + i * .4 if seed % 2 == 0 else .82, .8 if seed % 2 == 0 else .2 + i * .3, "x" if seed % 2 == 0 else "y", rng.choice(CAR_COLS))
    m.done()
    for i, (x, y) in enumerate([(.9, .1), (.5, .9) if seed % 2 == 0 else (.78, .86), (.9, .88)]):
        tree(x, y, rng.uniform(.2, .28), seed=seed * 7 + i)


def shops(seed, floors=3, style="punch"):
    rng = random.Random(300 + seed)
    m = Mesh()
    lot(m, False)
    x0, y0, x1, y1 = .07, .07, .88, .88
    wall = STONE[seed % len(STONE)]
    if seed % 3 == 2:
        # Two different neighbours sharing the plot.
        ym = .46
        z = block(m, x0, y0, x1, ym, 0, floors, rng, style, wall)
        roof_stuff(m, x0, y0, x1, ym, z, rng, 2)
        z = block(m, x0, ym, x1 - .06, y1, 0, max(2, floors - 1), rng, style, STONE[(seed + 3) % len(STONE)])
        roof_stuff(m, x0, ym, x1 - .06, y1, z, rng, 2)
        m.box(x1 - .058, ym, 0, x1 - .052, y1, .07, mat((70, 60, 54), vary=0))
        awnings(m, x1, ym, x0, y0, rng)
    else:
        z = block(m, x0, y0, x1, y1, 0, floors, rng, style, wall)
        if seed % 3 == 1 and floors < 6:
            m.hip(x0, y0, x1, y1, z, .13, mat((92, 100, 106), scale=120), .01)
            m.box(x0 + .25, y0 + .3, z + .1, x1 - .25, y1 - .3, z + .134, mat((120, 126, 130)))
        else:
            roof_stuff(m, x0, y0, x1, y1, z, rng, 4)
        awnings(m, x1, y1, x0, y0, rng)
    m.done()
    tree(.95, .93, .15, seed=seed)


def office(seed, floors, style):
    rng = random.Random(400 + seed)
    m = Mesh()
    lot(m, False)
    wall = MODERN[seed % 4] if style != "punch" else STONE[seed % 6]
    tint = [None, (70, 112, 130), (92, 118, 120), (74, 90, 124)][seed % 4]
    x0, y0, x1, y1 = .08, .08, .9, .88
    p = min(2, floors - 1)
    z = block(m, x0, y0, x1, y1, 0, p, rng, style, wall, tint)
    roof_stuff(m, x0, y0, x1, y1, z, rng, 0)
    e = [.0, .08, .05, .12][seed % 4]
    z2 = block(m, x0, y0, x1 - e, y1 - e * 1.4, z, floors - p, rng, style, wall, tint)
    roof_stuff(m, x0, y0, x1 - e, y1 - e * 1.4, z2, rng, 4)
    m.box(x1, .4, 0, x1 + .04, .56, .06, mat((60, 70, 80), rough=.2, vary=0), mat((220, 220, 216), vary=0))
    m.done()
    tree(.95, .2, .15, seed=seed)
    tree(.95, .8, .15, seed=seed + 1)


def tower(seed, floors, kind):
    rng = random.Random(500 + seed)
    m = Mesh()
    lot(m, False)
    if kind == "deco":
        wall = [(208, 194, 168), (186, 128, 98), (196, 186, 170), (170, 112, 90)][seed % 4]
        steps = [(.08, 1.0), (.14, .55), (.2, .3), (.27, .14)]
        z, done = 0, 0
        cuts = [int(floors * k) for k in (.38, .3, .2)]
        cuts.append(floors - sum(cuts))
        for (e, _), f in zip(steps, cuts):
            z = block(m, e, e, .98 - e, .98 - e, z, max(1, f), rng, "fins", wall)
            m.box(e - .008, e - .008, z - .01, .98 - e + .008, .98 - e + .008, z + .012, mat((226, 214, 188)))
        cap = mat([(96, 140, 126), (120, 126, 130)][seed % 2], rough=.5)
        m.cyl(.49, .49, z, .17, z + .16, .05, cap, 4)
        m.cyl(.49, .49, z + .16, .014, z + .38, .003, mat((200, 200, 196), vary=0), 8)
    elif kind == "round":
        # A white cylindrical tower with dark window bands.
        g = glass([(60, 90, 112), None][seed % 2])
        w = mat((236, 236, 232), vary=.02)
        z = block(m, .1, .1, .9, .9, 0, 2, rng, "ribbon", (222, 220, 212))
        roof_stuff(m, .1, .1, .9, .9, z, rng, 0)
        for k in range(floors - 2):
            a = z + k * FLOOR
            m.cyl(.48, .48, a, .335, a + .036, .335, w, 32)
            m.cyl(.48, .48, a + .036, .315, a + FLOOR, .315, g[k % 2], 32)
        t = z + (floors - 2) * FLOOR
        m.cyl(.48, .48, t, .335, t + .05, .335, w, 32, mat((150, 150, 148)))
        m.cyl(.48, .48, t + .05, .2, t + .1, .2, mat((190, 192, 192)), 24)
        m.cyl(.48, .48, t + .1, .2, t + .104, .17, mat((66, 120, 160), vary=0), 24)
    elif kind == "slab":
        wall = [(224, 222, 214), (196, 204, 208), (214, 200, 178), (182, 190, 196)][seed % 4]
        z = block(m, .07, .07, .91, .91, 0, 2, rng, "glass", (190, 192, 190))
        roof_stuff(m, .07, .07, .91, .91, z, rng, 2)
        x0, y0, x1, y1 = (.16, .1, .62, .88) if seed % 2 else (.1, .16, .88, .64)
        t = block(m, x0, y0, x1, y1, z, floors - 2, rng, "ribbon", wall)
        m.box(x0 + .1, y0 + .1, t, x1 - .1, y1 - .1, t + .08, mat(wall))
        roof_stuff(m, x0, y0, x1, y1, t, rng, 4)
    else:  # Glass towers, one volume stepping back into the next.
        tint = [(64, 104, 128), (84, 128, 136), (72, 86, 116), (110, 130, 138)][seed % 4]
        fr = [(204, 212, 216), (222, 224, 220), (150, 162, 172), (230, 230, 226)][seed % 4]
        a = int(floors * .7)
        z = block(m, .1, .1, .88, .88, 0, a, rng, "glass", fr, tint)
        roof_stuff(m, .1, .1, .88, .88, z, rng, 2)
        x1, y1 = (.66, .88) if seed % 2 else (.88, .66)
        t = block(m, .1, .1, x1, y1, z, floors - a, rng, "glass", fr, tint)
        roof_stuff(m, .1, .1, x1, y1, t, rng, 4)
        if seed % 4 in (0, 3):
            m.cyl(.3, .3, t, .012, t + .34, .004, mat((214, 214, 214), vary=0), 8)
            m.cyl(.36, .36, t, .008, t + .2, .003, mat((200, 70, 60), vary=0), 8)
    m.done()
    for i, (x, y) in enumerate([(.95, .12), (.95, .9), (.12, .95)]):
        tree(x, y, .15, seed=seed + i)


def warehouse(seed):
    rng = random.Random(600 + seed)
    m = Mesh()
    lot(m, False)
    wall = [(178, 106, 82), (196, 188, 170), (166, 176, 184), (190, 128, 96)][seed % 4]
    z = block(m, .08, .08, .8, .9, 0, 3, rng, "punch", wall, fh=.1)
    for i in range(3):
        y = .08 + i * .82 / 3
        m.gable(.08, y, .8, y + .82 / 3, z, .08, mat((120, 126, 132), scale=20), mat(wall), "x", .006)
    for i in range(3):
        m.box(.8, .14 + i * .27, .01, .806, .28 + i * .27, .085, mat((90, 110, 124), vary=.02))
    car(m, .86, .5, "y", (238, 238, 238))
    m.done()


# --- landmarks ----------------------------------------------------------------------------


def church(seed):
    m = Mesh()
    lot(m)
    wall = mat([(200, 188, 164), (184, 110, 86), (230, 224, 210), (190, 180, 168)][seed % 4], scale=80)
    roof = mat([(98, 104, 116), (150, 74, 56), (92, 98, 104), (120, 80, 60)][seed % 4], scale=120)
    g = glass((90, 110, 170))
    m.box(.16, .3, 0, .66, .66, .2, wall)
    m.gable(.16, .3, .66, .66, .2, .22, roof, wall, "x")
    m.windows("y", .2, .64, .04, .19, .66, 5, 1, g, (.4, .85), white())
    m.box(.64, .38, 0, .84, .58, .46, wall)
    m.windows("x", .4, .56, .3, .44, .84, 2, 1, mat((60, 52, 46), vary=0), (.5, .8), white())
    m.windows("y", .66, .82, .3, .44, .58, 2, 1, mat((60, 52, 46), vary=0), (.5, .8), white())
    m.box(.63, .37, .46, .85, .59, .476, white())
    m.poly([(.85, .37, .476), (.85, .59, .476), (.74, .48, .92)], roof)
    m.poly([(.85, .59, .476), (.63, .59, .476), (.74, .48, .92)], roof)
    m.poly([(.63, .59, .476), (.63, .37, .476), (.74, .48, .92)], roof)
    m.poly([(.63, .37, .476), (.85, .37, .476), (.74, .48, .92)], roof)
    m.tube((.74, .48, .9), (.74, .48, .99), .006, mat((220, 190, 90), vary=0))
    m.tube((.74, .455, .965), (.74, .505, .965), .006, mat((220, 190, 90), vary=0))
    m.box(.84, .44, 0, .848, .52, .1, mat((92, 58, 40), vary=0))
    m.box(.848, .45, .008, .98, .51, .011, mat((200, 192, 172)))
    m.done()
    for i, (x, y) in enumerate([(.16, .14), (.4, .86), (.88, .86), (.84, .16)]):
        tree(x, y, .28 if i < 2 else .2, seed=i)


def park(seed, fountain=False):
    rng = random.Random(700 + seed)
    m = Mesh()
    lot(m)
    path = mat((214, 200, 168), scale=40)
    m.box(.44, .02, .008, .56, .98, .011, path)
    m.box(.02, .44, .008, .98, .56, .0112, path)
    m.cyl(.5, .5, .008, .2, .0125, .2, path, 28)
    if fountain:
        st = mat((214, 210, 200))
        wa = mat((90, 180, 206), rough=.08, vary=0)
        m.cyl(.5, .5, 0, .17, .045, .17, st, 28, wa)
        m.cyl(.5, .5, .04, .03, .13, .02, st, 12)
        m.cyl(.5, .5, .12, .04, .14, .08, st, 20, wa)
        m.cyl(.5, .5, .14, .012, .2, .02, mat((220, 240, 246), vary=0), 10)
    else:
        m.cyl(.5, .5, 0, .09, .03, .09, mat((190, 184, 172)), 20)
    bench = mat((130, 86, 54), vary=0)
    for x, y in ((.38, .4), (.6, .4), (.38, .6), (.6, .6)):
        m.box(x, y - .03, .008, x + .02, y + .03, .024, bench)
    m.done()
    if not fountain:
        tree(.5, .5, .4, (92, 128, 50), seed)
    for i, (x, y) in enumerate([(.2, .2), (.2, .8), (.8, .2), (.8, .82), (.3, .3), (.12, .5) if seed % 2 else (.7, .7)]):
        tree(x, y, rng.uniform(.22, .36), rng.choice([(82, 122, 46), (106, 140, 54), (62, 102, 46), (176, 140, 50)]), seed * 9 + i)
    foliage([(.5 + .24 * math.cos(a / 8 * 6.283), .5 + .24 * math.sin(a / 8 * 6.283), .02, .03, .022) for a in range(8)], [(206, 84, 96), (226, 180, 64), (170, 96, 170)][seed % 3], seed, .01, .9)


def statue(seed):
    m = Mesh()
    lot(m, False)
    st, br = mat((206, 200, 188)), mat((92, 132, 116), rough=.5)
    for i in range(3):
        e = .25 + i * .04
        m.box(e, e, i * .018, 1 - e, 1 - e, (i + 1) * .018, st)
    m.box(.4, .4, .05, .6, .6, .22, st)
    m.cyl(.5, .5, .22, .045, .36, .035, br, 12)
    m.cyl(.5, .5, .36, .04, .42, .045, br, 12)
    m.cyl(.5, .5, .42, .022, .47, .02, br, 10)
    m.tube((.5, .5, .4), (.58, .46, .5), .012, br)
    m.done()
    foliage([(x, y, .03, .06, .035) for x in (.14, .86) for y in (.14, .5, .86)], (80, 118, 46), seed, .012, .9)


def theatre(seed, cinema=False):
    rng = random.Random(800 + seed)
    m = Mesh()
    lot(m, False)
    if cinema:
        wall = mat((226, 206, 178), vary=.03)
        m.box(.08, .08, 0, .74, .9, .3, wall)
        roof_stuff(m, .08, .08, .74, .9, .3, rng, 4)
        m.box(.74, .14, 0, .88, .84, .19, mat((70, 90, 104), rough=.1, vary=0), mat((200, 196, 190)))
        m.box(.72, .12, .1, .94, .86, .135, mat((186, 44, 48), vary=0), mat((230, 226, 220), vary=0))
        m.box(.74, .44, .19, .8, .54, .56, mat((40, 70, 130), vary=0))
        for i in range(5):
            m.box(.8, .455, .22 + i * .065, .804, .525, .265 + i * .065, mat((255, 214, 90), vary=0, emit=.7))
        m.windows("y", .12, .7, .06, .26, .9, 4, 1, [mat(c, vary=0) for c in ((200, 70, 60), (60, 120, 160), (230, 180, 70))], (.6, .8), white())
    else:
        wall, col = mat((222, 210, 182), vary=.03), mat((236, 228, 208), vary=.02)
        m.box(.08, .1, 0, .74, .88, .3, wall)
        m.hip(.08, .1, .74, .88, .3, .15, mat((96, 142, 126), rough=.6))
        for i in range(6):
            m.cyl(.86, .17 + i * .128, .03, .02, .27, .017, col, 12)
        m.box(.74, .12, 0, .92, .86, .03, col)
        m.box(.73, .1, .27, .9, .88, .3, col)
        m.poly([(.9, .1, .3), (.9, .88, .3), (.9, .49, .43)], col)
        m.poly([(.74, .1, .3), (.9, .1, .3), (.9, .49, .43), (.74, .49, .43)], mat((96, 142, 126), rough=.6))
        m.poly([(.9, .88, .3), (.74, .88, .3), (.74, .49, .43), (.9, .49, .43)], mat((96, 142, 126), rough=.6))
        m.windows("y", .12, .7, .05, .28, .88, 5, 2, glass(), (.4, .7), white())
        m.windows("x", .16, .84, .04, .2, .741, 5, 1, mat((110, 66, 44), vary=0), (.4, .9), white())
    m.done()


def hotel(seed):
    """Two tiles, side by side along Y."""
    rng = random.Random(850 + seed)
    m = Mesh()
    base = mat((178, 174, 166), scale=40)
    m.box(.02, .02, 0, .98, 1.98, .008, base)
    wall = [(236, 222, 198), (206, 214, 218), (214, 160, 124), (230, 230, 224)][seed % 4]
    z = block(m, .08, .1, .86, 1.9, 0, 2, rng, "ribbon", (214, 206, 192))
    roof_stuff(m, .08, .1, .86, 1.9, z, rng, 3)
    t = block(m, .14, .2, .58, 1.76, z, 8, rng, "balcony", wall)
    roof_stuff(m, .14, .2, .58, 1.76, t, rng, 7)
    m.box(.56, .84, t, .6, 1.16, t + .1, mat((190, 50, 48), vary=0))
    m.box(.86, .8, .05, .97, 1.2, .062, mat((190, 50, 48), vary=0))
    m.box(.64, .3, z + .002, .8, .7, z + .006, mat((74, 184, 208), rough=.1, vary=0))
    m.done()
    for i in range(5):
        tree(.93, .15 + i * .43, .15, seed=seed + i)


def stadium(seed, modern=False):
    m = Mesh()
    m.box(.02, .02, 0, 1.98, 1.98, .008, mat((172, 168, 160), scale=40))
    a = mat((96, 150, 58), vary=.02)
    b = mat((112, 166, 66), vary=.02)
    for i in range(8):
        m.box(.5 + i * .125, .62, .009, .5 + (i + 1) * .125, 1.38, .0095, a if i % 2 else b)
    wl = white()
    for x0, y0, x1, y1 in ((.5, .62, 1.5, .628), (.5, 1.372, 1.5, 1.38), (.5, .62, .508, 1.38), (1.492, .62, 1.5, 1.38), (.996, .62, 1.004, 1.38)):
        m.box(x0, y0, .01, x1, y1, .0105, wl)
    seats = [mat(c, vary=.05, scale=150) for c in ([(48, 96, 160), (200, 60, 54)] if modern else [(190, 60, 50), (206, 190, 160)])]
    wall = mat((222, 222, 216) if modern else (182, 116, 90))
    n, hi = 44, .42 if modern else .26

    def ring(t, r):
        c, s = math.cos(t), math.sin(t)
        k = (abs(c) ** 4 + abs(s) ** 4) ** -.25
        return 1 + c * k * (.55 + r), 1 + s * k * (.43 + r)

    for i in range(n):
        t0, t1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        rows = 5
        for j in range(rows):
            r0, r1 = .03 + j * .3 / rows, .03 + (j + 1) * .3 / rows
            z = .02 + (j + 1) * (hi - .06) / rows
            zp = .02 + j * (hi - .06) / rows
            p, q, u, v = ring(t0, r0), ring(t1, r0), ring(t1, r1), ring(t0, r1)
            m.poly([(*p, zp), (*q, zp), (*q, z), (*p, z)][::-1], mat((160, 158, 152), vary=0))
            m.poly([(*p, z), (*v, z), (*u, z), (*q, z)][::-1], seats[(i // 4) % 2])
        p, q = ring(t0, .34), ring(t1, .34)
        m.poly([(*p, 0), (*q, 0), (*q, hi), (*p, hi)], wall)
        if i % 2 == 0:
            p, q = ring(t0, .343), ring(t1, .343)
            m.poly([(*p, .06), (*q, .06), (*q, hi * .75), (*p, hi * .75)], glass()[1])
        if modern:
            p, q, u, v = ring(t0, .14), ring(t1, .14), ring(t1, .37), ring(t0, .37)
            m.poly([(*p, hi + .1), (*q, hi + .1), (*u, hi + .03), (*v, hi + .03)][::-1], mat((236, 238, 240), rough=.3, vary=0))
            m.poly([(*p, hi + .1), (*q, hi + .1), (*u, hi + .03), (*v, hi + .03)], mat((150, 160, 170), vary=0))
    if not modern:
        for x, y in ((.12, .12), (1.88, .12), (.12, 1.88), (1.88, 1.88)):
            m.tube((x, y, 0), (x, y, .62), .012, mat((160, 164, 168), vary=0))
            m.box(x - .05, y - .05, .6, x + .05, y + .05, .68, mat((240, 240, 220), vary=0))
    m.done()


def mall(seed):
    rng = random.Random(900 + seed)
    m = Mesh()
    m.box(.02, .02, 0, 1.98, 1.98, .008, mat((172, 168, 160), scale=40))
    m.box(1.45, .06, .008, 1.95, 1.94, .0095, mat((104, 106, 110)))
    for i in range(12):
        m.box(1.62, .1 + i * .15, .0095, 1.9, .106 + i * .15, .0105, white())
        if rng.random() < .75:
            car(m, 1.68 + rng.uniform(0, .1), .125 + i * .15 + .03, "x", rng.choice(CAR_COLS))
    wall = (230, 220, 200)
    z = block(m, .08, .08, 1.38, 1.9, 0, 3, rng, "ribbon", wall, (90, 130, 140), .1)
    roof_stuff(m, .08, .08, 1.38, 1.9, z, rng, 10)
    g = mat((120, 180, 200), rough=.08, vary=0)
    m.box(.5, .2, z, .9, 1.78, z + .05, mat((224, 224, 220)))
    m.gable(.5, .2, .9, 1.78, z + .05, .12, g, g, "y", .004)
    m.box(1.38, .8, 0, 1.46, 1.18, .3, g, mat((220, 220, 216)))
    m.box(1.38, .3, .2, 1.392, .62, .28, mat((206, 60, 60), vary=0))
    m.box(1.38, 1.4, .2, 1.392, 1.72, .28, mat((50, 110, 170), vary=0))
    m.done()
    for i in range(6):
        tree(1.5, .15 + i * .34, .17, seed=i)


# --- building sites -----------------------------------------------------------------------


def site(stage, tall):
    rng = random.Random(stage * 2 + tall)
    m = Mesh()
    m.box(.03, .03, 0, .97, .97, .004, mat((158, 130, 92), scale=22, two=(120, 96, 68)))
    con = mat((186, 182, 174))
    if stage == 0:
        m.box(.15, .15, 0, .8, .8, .02, con)
        for i in range(5):
            for j in range(5):
                m.box(.17 + i * .145, .17 + j * .145, .02, .185 + i * .145, .185 + j * .145, .06, mat((150, 90, 66), vary=0))
    else:
        n = 7 if tall else 2
        for k in range(n):
            z = k * FLOOR * 1.1
            m.box(.13, .13, z, .83, .83, z + .012, con)
            if k == n - 1:
                break
            for i in range(5):
                for j in range(5):
                    if i == 4 or j == 4 or (i + j) % 3 == 0:
                        m.box(.14 + i * .162, .14 + j * .162, z, .158 + i * .162, .158 + j * .162, z + FLOOR * 1.1, con)
        y = mat((232, 180, 48), vary=0)
        h = n * FLOOR * 1.1 + .35
        m.tube((.9, .12, 0), (.9, .12, h), .012, y)
        m.tube((.62, .12, h - .03), (1.0, .12, h - .03), .009, y) if not tall else m.tube((.25, .12, h - .03), (1.05, .12, h - .03), .009, y)
        m.box(.97, .095, h - .07, 1.03, .145, h - .02, con)
    for x, y0, c in ((.88, .5, (176, 120, 70)), (.88, .68, (150, 150, 150))):
        m.box(x, y0, 0, x + .07, y0 + .12, .03, mat(c))
    m.done()


# --- trees --------------------------------------------------------------------------------

TREES = {
    "oak": ((82, 120, 46), "round", 1.0), "beech": ((98, 134, 52), "round", 1.08), "lime": ((112, 148, 56), "round", .92),
    "maple": ((160, 112, 46), "round", .92), "poplar": ((84, 122, 50), "column", 1.2), "birch": ((124, 152, 66), "column", 1.0),
    "spruce": ((52, 90, 52), "cone", 1.15), "fir": ((62, 98, 50), "cone", 1.0), "pine": ((70, 104, 56), "pine", 1.15), "bush": ((90, 124, 50), "bush", .8),
}
STAGE = [.36, .58, .8, 1, 1, .95, .9]


def tree_sprite(kind, stage):
    col, shape, size = TREES[kind]
    col = tuple(c * 1.14 for c in col)
    if stage >= 5:
        k = .4 * (stage - 4)
        col = tuple(c * (1 - k) + d * k for c, d in zip(col, (156, 120, 62)))
    s = .4 * size * STAGE[stage]
    seed = sum(map(ord, kind))
    rng = random.Random(seed)
    m = Mesh()
    bark = mat((196, 192, 182) if kind == "birch" else (104, 80, 58), scale=70)
    m.cyl(0, 0, 0, s * .06, s * .6, s * .035, bark, 8)
    m.done()
    leaf = max(.011, s * .042)
    dens = 1 if stage < 6 else .5
    if shape == "round":
        b = [(0, 0, s * .74, s * .3, s * .3)]
        for i in range(7):
            a = i * 2 * math.pi / 7 + rng.uniform(-.3, .3)
            r = s * rng.uniform(.18, .28)
            b.append((r * math.cos(a), r * math.sin(a), s * rng.uniform(.46, .78), s * rng.uniform(.15, .2), s * rng.uniform(.14, .19)))
    elif shape == "column":
        b = [(rng.uniform(-.03, .03) * s, rng.uniform(-.03, .03) * s, s * (.26 + i * .145), s * r, s * .15) for i, r in enumerate((.14, .19, .2, .17, .13, .07))]
    elif shape == "bush":
        b = [(rng.uniform(-.24, .24) * s, rng.uniform(-.24, .24) * s, s * rng.uniform(.2, .4), s * .2, s * .19) for _ in range(7)]
    elif shape == "pine":
        b = [(rng.uniform(-.16, .16) * s, rng.uniform(-.16, .16) * s, s * z, s * r, s * .09) for z, r in ((.5, .16), (.62, .22), (.72, .24), (.82, .2), (.93, .13))]
    if shape != "cone":
        foliage(b, col, seed, leaf, dens)
        return
    # Conifers: stacked skirts of needles.
    m = Mesh()
    tones = [mat(tuple(c * k for c in col), vary=0) for k in (.62, .8, 1, 1.18)]
    layers = 9
    for i in range(layers):
        t = i / layers
        z, r = s * (.14 + .8 * t), s * .3 * (1 - t) ** .85 + s * .02
        n = 15
        for j in range(n):
            a = 2 * math.pi * (j + rng.random()) / n
            q = r * rng.uniform(.8, 1.12)
            w = q * .3 + s * .012
            c, d = math.cos(a), math.sin(a)
            tip = (q * c, q * d, z - s * .055)
            m.poly([(0, 0, z + s * .14), (q * .6 * c - w * d, q * .6 * d + w * c, z), tip, (q * .6 * c + w * d, q * .6 * d - w * c, z)], tones[min(3, int(rng.random() * 3 + (t > .5)))])
    m.done()
