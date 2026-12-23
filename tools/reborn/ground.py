# This file is part of OpenTTD. Licensed under the GNU General Public License version 2.
"""
Paints ground tiles (land, water, beaches, roads, track) as flat top-down textures, and
projects them onto every tile slope the game knows.

Tile space: u runs along the game's X axis (towards the lower left of the screen) and
v along the Y axis (towards the lower right); both run from 0 to 1 over one tile.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

W, S, E, N = 1, 2, 4, 8
STEEP = 16
# Slope for each of the 19 ground sprites, in the order the game uses.
SLOPES = list(range(15)) + [STEEP | (15 - S), STEEP | (15 - E), STEEP | (15 - N), STEEP | (15 - W)]
SLOPES[15] = None  # Filled below; the steep order is N, S, W, E highest.
RES = 192  # Texture pixels per tile edge.
XC = 4  # Screen position of the tile's north corner in sprites, to line up with the original art.


def corner_heights(slope):
    """Heights of the N, W, S and E corners."""
    if slope & STEEP:
        low = {15 - S: "S", 15 - E: "E", 15 - N: "N", 15 - W: "W"}[slope & 15]
        opposite = {"S": "N", "N": "S", "E": "W", "W": "E"}
        return tuple(0 if c == low else 2 if c == opposite[low] else 1 for c in "NWSE")
    return tuple(1 if slope & bit else 0 for bit in (N, W, S, E))


# Offsets 15..18 are drawn for slopes 29 (ISEN with W low), 23, 27 and 30.
SLOPES[15:19] = [STEEP | 13, STEEP | 7, STEEP | 11, STEEP | 14]

_geometry = {}


def geometry(slope, ss=2):
    """Per (sub)pixel texture position, height and light for a slope."""
    key = (slope, ss)
    if key in _geometry:
        return _geometry[key]
    hn, hw, hs, he = corner_heights(slope)
    pts = {"N": (0, 0, hn), "W": (1, 0, hw), "S": (1, 1, hs), "E": (0, 1, he)}
    # The fold runs between the two corners that are alike.
    if hw + he != hn + hs:
        fold = "NS" if hn == hs and hw != he else "WE"
        if slope in (N | S,):
            fold = "NS"
    else:
        fold = "NS"
    tris = [("N", "S", "W"), ("N", "S", "E")] if fold == "NS" else [("W", "E", "N"), ("W", "E", "S")]
    top = -32 * max(corner_heights(slope))
    w, h = 260, 130 - top
    ys, xs = np.mgrid[0:h * ss, 0:w * ss]
    px = (xs + 0.5) / ss - 128 - XC + 2
    py = (ys + 0.5) / ss + top - 1
    U = np.zeros(px.shape, np.float32); V = U.copy(); Z = U.copy(); L = U.copy()
    mask = np.zeros(px.shape, bool)
    best = np.full(px.shape, -1e9)
    sun = np.array([0.62, -0.28, 0.73])
    sun /= np.linalg.norm(sun)
    for t in tris:
        p = [pts[c] for c in t]
        scr = [((v - u) * 128, (u + v) * 64 - z * 32) for u, v, z in p]
        (x0, y0), (x1, y1), (x2, y2) = scr
        det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(det) < 1e-6:
            continue
        a = ((px - x0) * (y2 - y0) - (x2 - x0) * (py - y0)) / det
        b = ((x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)) / det
        c = 1 - a - b
        edge = np.minimum(np.minimum(a, b), c)
        inside = (edge > -0.006) & (edge > best)
        u = c * p[0][0] + a * p[1][0] + b * p[2][0]
        v = c * p[0][1] + a * p[1][1] + b * p[2][1]
        z = c * p[0][2] + a * p[1][2] + b * p[2][2]
        n = np.cross(np.subtract(p[1], p[0]) * (1, 1, 0.204), np.subtract(p[2], p[0]) * (1, 1, 0.204))
        n = n / np.linalg.norm(n) * (1 if n[2] > 0 else -1)
        light = np.clip(0.42 + 0.58 * max(0, n @ sun) / sun[2], 0.6, 1.3)
        for dst, src in ((U, u), (V, v), (Z, z)):
            dst[inside] = src[inside]
        L[inside] = light
        best[inside] = edge[inside]
        mask |= inside
    _geometry[key] = (np.clip(U, 0, 1), np.clip(V, 0, 1), Z, L, mask, top)
    return _geometry[key]


def project(texture, slope, tile=(0, 0), ss=2, quantise=4, water=None, light_scale=.55):
    """
    Project a texture (RGBA, covering one or more whole tiles) onto a slope.
    tile: which tile of the texture to use. Returns (image, xofs, yofs).
    """
    U, V, Z, L, mask, top = geometry(slope, ss)
    n = texture.shape[0]
    tiles = n // RES
    cu = (np.minimum(U, 0.9999) + tile[0]) * RES
    cv = (np.minimum(V, 0.9999) + tile[1]) * RES
    wrap = tiles > 1
    ch = texture.shape[2]
    out = np.zeros(U.shape + (4,), np.float32)
    # The horizontal screen resolution is close to the texture's, so nearest sampling with supersampling is enough.
    iu = cu.astype(np.int32) % n if wrap else np.clip(cu.astype(np.int32), 0, n - 1)
    iv = cv.astype(np.int32) % n if wrap else np.clip(cv.astype(np.int32), 0, n - 1)
    smp = texture[iu, iv]
    out[..., :3] = smp[..., :3] * (1 + (L[..., None] - 1) * light_scale)
    out[..., 3] = smp[..., 3] if ch == 4 else 255
    if water is not None:
        out = water(out, U, V, Z, iu, iv)
    opaque = out[..., 3] * mask
    prem = out[..., :3] * opaque[..., None]
    h, w = U.shape
    prem = prem.reshape(h // ss, ss, w // ss, ss, 3).sum(axis=(1, 3))
    a = opaque.reshape(h // ss, ss, w // ss, ss).sum(axis=(1, 3))
    cover = mask.reshape(h // ss, ss, w // ss, ss).sum(axis=(1, 3))
    rgb = prem / np.maximum(a, 1e-6)[..., None]
    img = np.zeros((h // ss, w // ss, 4), np.uint8)
    q = quantise
    img[..., :3] = np.clip((rgb + q / 2) // q * q, 1, 255)
    # Tiles must meet without gaps, so partly covered edge pixels keep the full opacity of the texture.
    img[..., 3] = np.where(cover > 0, np.clip(a / np.maximum(cover, 1), 0, 255), 0)
    return img, -128 - XC + 2 + 2 * XC, top - 1


# --- foundations --------------------------------------------------------------------------


def wall(bottom, top, diagonal=False):
    """
    Retaining walls on the two visible sides of a tile, between the heights (N, W, S, E) of the ground
    and of what stands on it. diagonal: also a wall between the W and E corners.
    """
    ss = 2
    w, h, y0 = 260, 170, -36
    ys, xs = np.mgrid[0:h * ss, 0:w * ss]
    px, py = (xs + .5) / ss - 130, (ys + .5) / ss + y0
    out = np.zeros(px.shape + (4,), np.float32)
    _, bw, bs, be = bottom
    _, tw, tsouth, te = top
    left, right = px + 128, px
    faces = [(left / 128, 64 + left / 2, bw, bs, tw, tsouth, 1.0, 1), (right / 128, 128 - right / 2, bs, be, tsouth, te, .72, 1)]
    if diagonal:
        faces.append(((px + 128) / 256, np.full(px.shape, 64.), 0, 0, 1, 1, .9, 2))
    rng = np.random.default_rng(5)
    tint = rng.uniform(.9, 1.06, (8, 64))
    for t, foot, b0, b1, t0, t1, light, length in faces:
        z = (foot - py) / 32
        zb, zt = b0 + (b1 - b0) * t, t0 + (t1 - t0) * t
        inside = (t > -.012) & (t < 1.012) & (z > zb - .03) & (z < zt + .03) & (zt - zb > .02)
        course = np.clip((z * 4).astype(int), 0, 7)
        along = t * 6 * length + (course % 2) * .5
        shade = tint[course, np.clip(along.astype(int), 0, 63)] * light
        joint = (np.abs(z * 4 - np.round(z * 4)) < .07) | (np.abs(along - np.round(along)) < .035)
        shade = np.where(joint, shade * .82, shade)
        shade = np.where(z > zt - .14, light * 1.18, shade)
        shade = shade * np.clip(.78 + .5 * (z - zb), .78, 1)
        for c, v in enumerate((172, 164, 148)):
            out[..., c] = np.where(inside, v * shade, out[..., c])
        out[..., 3] = np.where(inside, 255, out[..., 3])
    prem = (out[..., :3] * out[..., 3:]).reshape(h, ss, w, ss, 3).sum(axis=(1, 3))
    a = out[..., 3].reshape(h, ss, w, ss).sum(axis=(1, 3))
    img = np.zeros((h, w, 4), np.uint8)
    img[..., :3] = np.clip((prem / np.maximum(a, 1e-6)[..., None] + 2) // 4 * 4, 1, 255)
    img[..., 3] = np.where(a > 0, 255, 0)
    return img, -130, y0


# --- textures -----------------------------------------------------------------------------


def noise(size, scale, seed, octaves=4):
    """Smooth periodic noise with zero mean and unit deviation; scale is the feature size in pixels."""
    rng = np.random.default_rng(seed)
    f = np.fft.fft2(rng.standard_normal((size, size)))
    k = np.hypot(*np.meshgrid(np.fft.fftfreq(size), np.fft.fftfreq(size)))
    total = np.zeros((size, size))
    for o in range(octaves):
        s = scale / 2 ** o
        r = np.real(np.fft.ifft2(f * np.exp(-(k * s * 1.8) ** 2)))
        total += r / r.std() / 1.8 ** o
    return total / total.std()


def mix(a, b, t):
    t = np.asarray(t)[..., None]
    return np.asarray(a, np.float32) * (1 - t) + np.asarray(b, np.float32) * t


def smooth(x, lo, hi):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


GRASS = (116, 144, 62)
GRASS_DRY = (146, 156, 78)
GRASS_DARK = (86, 118, 48)
SOIL = (142, 120, 82)


def grass_texture(tiles=4, seed=1):
    n = tiles * RES
    big = noise(n, RES * 0.9, seed, 2)
    mid = noise(n, 26, seed + 1, 3)
    fine = noise(n, 3.2, seed + 2, 2)
    t = mix(GRASS, GRASS_DRY, smooth(big * 0.6 + mid * 0.35, -0.2, 2.4) * 0.6)
    t = mix(t, GRASS_DARK, smooth(-big * 0.5 - mid * 0.6, 0.2, 2.6) * 0.6)
    t = t * (1 + 0.045 * fine + 0.02 * mid)[..., None]
    return t


def bare_texture(grass, amount, seed=20):
    """Grass with worn soil showing through. amount: 0 is only grass, 1 is only soil."""
    n = grass.shape[0]
    m = noise(n, 22, seed, 4)
    fine = noise(n, 3, seed + 1, 2)
    soil = np.asarray(SOIL, np.float32) * (1 + 0.05 * fine + 0.05 * m)[..., None]
    lo = np.quantile(m, 1 - amount) if amount < 1 else -99
    return mix(grass, soil, smooth(m, lo - 0.5, lo + 0.5) * 0.9)


def rough_texture(grass, seed=30):
    n = grass.shape[0]
    tuft = noise(n, 9, seed, 2)
    t = mix(grass, (92, 112, 48), smooth(tuft, 0.4, 1.8) * 0.75)
    return mix(t, (164, 158, 92), smooth(-tuft, 0.8, 2.2) * 0.6)


def rocks_texture(grass, seed=40):
    n = grass.shape[0]
    rng = np.random.default_rng(seed)
    img = Image.fromarray(np.clip(grass, 0, 255).astype(np.uint8))
    sh = Image.new("L", (n, n)); d2 = ImageDraw.Draw(sh)
    stones = []
    for _ in range(26 * (n // RES) ** 2):
        x, y, r = rng.uniform(0, n), rng.uniform(0, n), rng.gamma(2.2, 3.0) + 3
        stones.append((x, y, r, rng.uniform(0.8, 1.15), [rng.uniform(0.7, 1.1) for _ in range(8)]))

    def poly(x, y, r, k):
        return [(x + r * k[i] * np.cos(i * np.pi / 4), y + r * k[i] * np.sin(i * np.pi / 4)) for i in range(8)]

    for x, y, r, b, k in stones:
        for ox in (-n, 0, n):
            for oy in (-n, 0, n):
                d2.polygon(poly(x + ox + r * 0.5, y + oy - r * 0.5, r * 1.1, k), fill=120)
    arr = mix(np.asarray(img), (40, 44, 30), np.asarray(sh.filter(ImageFilter.GaussianBlur(2)), np.float32) / 255)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(img)
    for x, y, r, b, k in stones:
        for ox in (-n, 0, n):
            for oy in (-n, 0, n):
                d.polygon(poly(x + ox, y + oy, r, k), fill=tuple(int(c * b) for c in (128, 124, 114)))
                d.polygon(poly(x + ox - r * 0.12, y + oy + r * 0.12, r * 0.68, k), fill=tuple(int(c * b) for c in (164, 160, 150)))
    return np.asarray(img, np.float32)


def water_texture(tiles=4, seed=50):
    n = tiles * RES
    big = noise(n, RES * 0.8, seed, 2)
    y, x = np.mgrid[0:n, 0:n] / RES
    warp = noise(n, 60, seed + 1, 2) * 0.05
    waves = np.zeros((n, n))
    for i, (kx, ky, a) in enumerate(((3, 5, 1), (5, 2, .8), (7, -4, .5), (2, 9, .5), (11, 6, .35))):
        waves += a * np.sin(2 * np.pi * (kx * x + ky * y + warp * (kx + ky)) + i)
    waves = waves / waves.std()
    fine = noise(n, 5, seed + 2, 2)
    t = mix((44, 104, 130), (58, 124, 146), smooth(big, -2, 2))
    t = t * (1 + 0.03 * waves + 0.015 * fine)[..., None]
    return mix(t, (150, 200, 208), smooth(waves + fine * 0.5, 2.0, 3.4) * 0.45)


SHALLOW = (92, 172, 172)
SAND = (222, 202, 152)


def beach(grass, water, seed=60):
    """Returns a painter that turns a slope's height into water, foam, sand and grass."""
    n = grass.shape[0]
    wob = noise(n, 34, seed, 3) * 0.05
    fine = noise(n, 3, seed + 1, 2)

    def paint(out, U, V, Z, iu, iv):
        # Height decides the material, so neighbouring shore tiles always join up.
        z = Z + wob[iu, iv] * np.clip(np.minimum(Z, 1 - np.minimum(Z, 1)) * 6, 0, 1)
        w = mix(water[iu, iv], SHALLOW, np.full(z.shape, 0.75))
        foam = np.exp(-((z - 0.17) / 0.035) ** 2)
        c = mix(w, (236, 244, 238), foam * 0.8)
        sand = np.asarray(SAND, np.float32) * (1 + 0.035 * fine[iu, iv])[..., None]
        wet = mix(np.asarray((178, 156, 112), np.float32), sand, smooth(z, 0.2, 0.36))
        c = mix(c, wet, smooth(z, 0.17, 0.21))
        g = smooth(z + wob[iu, iv] * 1.2, 0.62, 0.86)
        res = out.copy()
        res[..., :3] = mix(c, out[..., :3], g)
        res[..., 3] = 255
        return res

    return paint


def shallow_overlay(bits):
    """Lighter water near land. bits: which corners (N, W, S, E as 1, 2, 4, 8) touch land."""
    y = (np.arange(RES) + 0.5) / RES
    u, v = np.meshgrid(y, y, indexing="ij")
    c = [1.0 if bits & (1 << i) else 0.0 for i in range(4)]
    f = c[0] * (1 - u) * (1 - v) + c[1] * u * (1 - v) + c[2] * u * v + c[3] * (1 - u) * v
    t = np.zeros((RES, RES, 4), np.float32)
    t[..., :3] = SHALLOW
    t[..., 3] = 255 * 0.75 * f
    return t


def field_texture(kind):
    """Farm fields through the seasons, with crop rows along the X axis."""
    y = (np.arange(RES) + 0.5) / RES
    u, v = np.meshgrid(y, y, indexing="ij")
    fine = noise(RES, 3, 70 + kind, 2)
    mid = noise(RES, 20, 80 + kind, 2)
    soil = np.asarray((126, 96, 64), np.float32)
    crop = [None, (120, 138, 62), (104, 142, 56), (88, 140, 50), (122, 156, 58), (178, 172, 74), (212, 184, 92), (224, 196, 112), (186, 164, 104)][kind]
    rows = np.sin(2 * np.pi * v * 10)
    t = soil * (1 + 0.12 * rows)[..., None]
    if crop is not None:
        cover = [0, .35, .6, .85, .95, .95, .95, .9, .5][kind]
        t = mix(t, np.asarray(crop, np.float32) * (1 + 0.1 * rows)[..., None], smooth(rows + 0.25 * mid, 1.2 - 2.4 * cover, 1.7 - 2.4 * cover))
    return t * (1 + 0.05 * fine + 0.02 * mid)[..., None]


BIG = RES * 4  # Roads and track are painted at four times the size, then scaled down for smooth edges.


def _canvas():
    im = Image.new("RGBA", (BIG, BIG), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def _done(im):
    # Images are indexed [row = v][column = u] by the drawing code; textures are indexed [u][v].
    a = np.asarray(im, np.float32)
    al = a[..., 3:] / 255
    f = 4
    prem = (a[..., :3] * al).reshape(RES, f, RES, f, 3).mean(axis=(1, 3))
    al = al.reshape(RES, f, RES, f, 1).mean(axis=(1, 3))
    out = np.concatenate([prem / np.maximum(al, 1e-6), al * 255], axis=2)
    return out.transpose(1, 0, 2)


ASPHALT = (84, 88, 94, 255)
KERB = (196, 194, 186, 255)
PAVE = (170, 168, 162, 255)
R0, R1 = 0.2, 0.8


def pavement(d):
    d.rectangle((0, 0, BIG, BIG), fill=PAVE)
    n = 12
    for i in range(n + 1):
        p = i * BIG / n
        d.line((p, 0, p, BIG), fill=(154, 152, 146, 255), width=3)
        d.line((0, p, BIG, p), fill=(154, 152, 146, 255), width=3)


def _speckle(tex, seed, amount=0.035):
    s = noise(RES, 2.5, seed, 1) * amount
    m = noise(RES, 30, seed + 1, 2) * amount * 0.6
    tex = tex.copy()
    tex[..., :3] *= (1 + s + m)[..., None]
    return tex


def road_texture(nw, sw, se, ne, paved, markings=True):
    """Road with arms towards the given tile edges."""
    im, d = _canvas()
    B = BIG
    if paved:
        pavement(d)
    a, b, m = R0 * B, R1 * B, 0.5 * B
    k = 0.022 * B
    arms = [(ne, (0, a, m, b)), (sw, (m, a, B, b)), (nw, (a, 0, b, m)), (se, (a, m, b, B))]
    straight = (ne and sw and not nw and not se) or (nw and se and not ne and not sw)
    count = nw + sw + se + ne
    bend = count == 2 and not straight

    def shape(grow, col):
        lo, hi = a - grow, b + grow
        if bend:
            # A quarter ring around the corner between both arms.
            cx = 0 if ne else B
            cy = 0 if nw else B
            r1, r0 = hi, max(0, lo)
            layer = Image.new("L", (B, B)); q = ImageDraw.Draw(layer)
            q.ellipse((cx - r1, cy - r1, cx + r1, cy + r1), fill=255)
            q.ellipse((cx - r0, cy - r0, cx + r0, cy + r0), fill=0)
            im.paste(Image.new("RGBA", (B, B), col), (0, 0), layer)
            return
        for on, (x0, y0, x1, y1) in arms:
            if not on:
                continue
            if y0 == a:
                d.rectangle((x0, lo, x1, hi), fill=col)
            else:
                d.rectangle((lo, y0, hi, y1), fill=col)
        if count == 1 or count > 2:
            d.rounded_rectangle((lo, lo, hi, hi), radius=0.12 * B if count == 1 else 0, fill=col)

    shape(k * (1 if paved else 1.6), KERB if paved else (150, 142, 116, 255))
    shape(0, ASPHALT)
    if count > 2:
        # Rounded kerbs at the inner corners of a junction.
        pass
    if markings:
        white = (226, 226, 218, 255)
        w = int(0.013 * B)
        if straight:
            for i in range(4):
                p0, p1 = (i / 4 + 0.06) * B, (i / 4 + 0.19) * B
                d.line((p0, m, p1, m) if ne else (m, p0, m, p1), fill=white, width=w)
        elif bend:
            cx = 0 if ne else B
            cy = 0 if nw else B
            base = {(0, 0): 0, (B, 0): 90, (B, B): 180, (0, B): 270}[(cx, cy)]
            for i in range(3):
                d.arc((cx - m, cy - m, cx + m, cy + m), base + 8 + i * 30, base + 22 + i * 30, fill=white, width=w)
        elif count > 2 and paved:
            # Zebra crossings.
            z0, z1 = 0.05 * B, 0.15 * B
            for on, side in ((ne, 0), (nw, 1), (sw, 2), (se, 3)):
                if not on:
                    continue
                for i in range(6):
                    p = a + (i + 0.5) * (b - a) / 6
                    q0, q1 = (z0, z1) if side < 2 else (B - z1, B - z0)
                    h = 0.022 * B
                    d.rectangle((q0, p - h, q1, p + h) if side % 2 == 0 else (p - h, q0, p + h, q1), fill=white)
    return _speckle(_done(im), 90 + nw + 2 * sw + 4 * se + 8 * ne)


def _track_line(d, p0, p1, part):
    """Draw one part of a railway track between two points in tile units."""
    p0, p1 = np.array(p0) * BIG, np.array(p1) * BIG
    length = np.linalg.norm(p1 - p0)
    t = (p1 - p0) / length
    n = np.array([-t[1], t[0]])
    gauge = 0.075 * BIG

    def quad(s0, s1, o0, o1, col):
        d.polygon([tuple(p0 + t * s + n * o) for s, o in ((s0, o0), (s1, o0), (s1, o1), (s0, o1))], fill=col)

    ext = 0.02 * BIG
    if part == "ballast":
        quad(-ext, length + ext, -0.19 * BIG, 0.19 * BIG, (150, 138, 116, 150))
        quad(-ext, length + ext, -0.165 * BIG, 0.165 * BIG, (166, 154, 132, 255))
    elif part == "sleepers":
        c = max(1, round(length / BIG * 9))
        for i in range(c):
            s = (i + 0.5) * length / c
            quad(s - 0.02 * BIG, s + 0.03 * BIG, -0.135 * BIG, 0.135 * BIG, (112, 98, 78, 255))
            quad(s - 0.022 * BIG, s + 0.02 * BIG, -0.13 * BIG, 0.13 * BIG, (98, 74, 54, 255))
    elif part == "rails":
        for o in (-gauge, gauge):
            quad(-ext, length + ext, o - 0.020 * BIG, o + 0.022 * BIG, (62, 54, 48, 255))
            quad(-ext, length + ext, o - 0.013 * BIG, o + 0.009 * BIG, (176, 176, 178, 255))


TRACKS = {
    "X": ((0, .5), (1, .5)), "Y": ((.5, 0), (.5, 1)),
    "N": ((0, .5), (.5, 0)), "S": ((1, .5), (.5, 1)),
    "W": ((.5, 0), (1, .5)), "E": ((0, .5), (.5, 1)),
}


def track_texture(tracks, ballast=True):
    im, d = _canvas()
    for part in (("ballast",) if ballast else ()) + ("sleepers", "rails"):
        for t in tracks:
            _track_line(d, *TRACKS[t], part)
    return _speckle(_done(im), 120, 0.05)


def junction_texture():
    """Worn gravel below junctions."""
    y = (np.arange(RES) + 0.5) / RES
    u, v = np.meshgrid(y, y, indexing="ij")
    t = np.zeros((RES, RES, 4), np.float32)
    t[..., :3] = np.asarray((158, 146, 122), np.float32) * (1 + 0.06 * noise(RES, 3, 130, 2))[..., None]
    r = np.maximum(abs(u - .5), abs(v - .5)) * 2
    t[..., 3] = 200 * (1 - smooth(r, 0.45, 0.8))
    return t


def crossing_texture(axis, paved, closed):
    """Level crossing. axis: 0 when the rails run along X (and the road along Y)."""
    road = road_texture(axis == 0, axis == 1, axis == 0, axis == 1, paved, markings=False)
    im, d = _canvas()
    B = BIG
    if axis == 0:
        d.rectangle((R0 * B, .32 * B, R1 * B, .68 * B), fill=(112, 104, 96, 255))
    else:
        d.rectangle((.32 * B, R0 * B, .68 * B, R1 * B), fill=(112, 104, 96, 255))
    _track_line(d, *TRACKS["X" if axis == 0 else "Y"], "rails")
    for i, p in enumerate((.12, .86)):
        q0, q1 = (R0 * B, .5 * B) if i == 0 else (.5 * B, R1 * B)
        col = (214, 60, 48, 255) if closed else (236, 236, 228, 255)
        w = 0.03 * B
        d.rectangle((q0, p * B, q1, p * B + w) if axis == 0 else (p * B, q0, p * B + w, q1), fill=col)
    top = _done(im)
    base = track_texture("X" if axis == 0 else "Y")
    out = _over(road, base) if not paved else road
    out = _over(out, road) if not paved else out
    return _over(out, top)


def _over(bottom, top):
    a = top[..., 3:] / 255
    b = bottom[..., 3:] / 255
    o = a + b * (1 - a)
    rgb = (top[..., :3] * a + bottom[..., :3] * b * (1 - a)) / np.maximum(o, 1e-6)
    return np.concatenate([rgb, o * 255], axis=2)


def concrete_texture():
    im, d = _canvas()
    pavement(d)
    return _speckle(_done(im), 140)
