#!/usr/bin/env python3
# This file is part of OpenTTD. Licensed under the GNU General Public License version 2.
"""
Renders all Reborn artwork and packs it into reborn.grf, together with the table that tells
the game which sprite is which (src/table/reborn_sprites.h).

Needs: pip install bpy numpy pillow scipy, and gcc.
Usage: build.py [--cache DIR] [--jobs N] [--only PATTERN] output.grf
"""
import argparse
import hashlib
import inspect
import os
import pickle
import re
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

# --- what to render -----------------------------------------------------------------------
# Each job is (module, function, arguments, options) and gives a list of sprites.

TEMPERATE_HOUSES = 44
SUBURB = [("suburb", (i,)) for i in range(12)]
TERRACE = [("terrace", (i,)) for i in range(4)]
FLATS = [("flats", (i,)) for i in range(4)]


def shops(n, floors, first=0):
    return [("shops", (first + i, floors + i % 2, ("punch", "punch", "ribbon", "punch")[i % 4])) for i in range(n)]


def office(n, floors, first=0):
    return [("office", (first + i, floors + i, ("ribbon", "glass", "fins", "punch")[(first + i) % 4])) for i in range(n)]


def towers(first, floors):
    kinds = ["glass", "deco", "slab", "round"]
    return [("tower", (first * 4 + i, floors + (i * 3) % 5, kinds[(first + i) % 4])) for i in range(4)]


# House type to four looks. Houses covering more tiles are listed at their first tile, with their size.
HOUSES = {
    0: towers(0, 14), 1: office(4, 7), 2: FLATS, 3: [("church", (i,)) for i in range(4)],
    4: towers(1, 13), 5: towers(2, 15), 6: TERRACE + [], 7: ((1, 2), [("hotel", (i,)) for i in range(4)]),
    9: [("statue", (0,))] * 4, 10: [("park", (1, True)), ("park", (2, True))] * 2, 11: [("park", (i,)) for i in range(4)],
    12: [("park", (i + 4,)) for i in range(4)], 13: office(4, 6, 4), 14: shops(4, 5), 15: shops(4, 3, 4), 16: shops(4, 4, 8),
    17: towers(3, 24), 18: [("warehouse", (i,)) for i in range(4)], 19: office(4, 5, 8),
    20: ((2, 2), [("stadium", (0,))] * 4), 24: SUBURB[0:4], 25: SUBURB[4:8], 26: SUBURB[8:12], 27: FLATS[::-1],
    28: towers(4, 20), 29: office(4, 9, 12), 30: towers(5, 17), 31: [("theatre", (0,))] * 4,
    32: ((2, 2), [("stadium", (0, True))] * 4), 36: towers(6, 22), 37: SUBURB[2:6], 38: SUBURB[6:10],
    39: [("theatre", (0, True))] * 4, 40: ((2, 2), [("mall", (0,)), ("mall", (1,))] * 2),
}

INDUSTRIES = {}
for base, name, count in ((0, "coal_mine", 7), (7, "power", 4), (11, "sawmill", 5), (16, "forest", 2), (18, "refinery", 6),
                          (29, "oil_well", 4), (33, "farm", 6), (52, "steel_mill", 6)):
    for i in range(count):
        INDUSTRIES[base + i] = ((1, 1), (name, (i,)))
INDUSTRIES[39] = ((2, 2), ("factory", ()))
INDUSTRIES[58] = ((2, 1), ("bank", ()))
INDUSTRIES[100] = ((4, 4), ("iron_mine", ()))

# The nineteen kinds of tree in the temperate climate, in sprite order.
TREE_KINDS = ["birch", "oak", "pine", "fir", "beech", "lime", "maple", "poplar", "maple", "spruce",
              "bush", "poplar", "fir", "pine", "beech", "oak", "maple", "lime", "beech"]

ROAD_VEHICLES = ["bus", "coal", "mail", "oil", "livestock", "goods", "grain", "wood", "iron", "steel", "valuables"]
ROAD_BASES = [[0xCD4, 0xCDC, 0xCE4, 0xCEC, 0xCF4, 0xCFC, 0xD0C, 0xD14, 0xD24, 0xD1C, 0xD2C],
              [0xC14, 0xC1C, 0xC24, 0xC2C, 0xC34, 0xC3C, 0xC4C, 0xC54, 0xC64, 0xC5C, 0xC6C],
              [0xD94, 0xD9C, 0xDA4, 0xDAC, 0xDB4, 0xDBC, 0xDCC, 0xDD4, 0xDE4, 0xDDC, 0xDEC]]
# Distance from an empty road vehicle's sprites to the loaded ones: coal, grain, wood, iron ore, steel.
ROAD_FULL = {"coal": 88, "grain": 48, "wood": 48, "iron": 48, "steel": 48}
WAGONS = [("passengers", 0xAAD, 0), ("coal", 0xAB1, 44), ("mail", 0xAB5, 0), ("oil", 0xAB9, 0), ("livestock", 0xABD, 0), ("goods", 0xAC1, 0),
          ("grain", 0xAC9, 24), ("wood", 0xACD, 24), ("iron", 0xAD5, 24), ("steel", 0xAD1, 24), ("valuables", 0xAD9, 0)]
ENGINES = [("steam", (0,), 0xB69, 8), ("steam", (1,), 0xB59, 8), ("steam", (2,), 0xB61, 8), ("diesel", (0,), 0xB71, 4),
           ("diesel", (1,), 0xB75, 4), ("diesel", (2,), 0xB7D, 8), ("diesel", (4,), 0xB85, 8), ("diesel", (4,), 0xB8D, 8), ("diesel", (3,), 0xB79, 4)]


def render(job):
    """Run one job in a worker process. Returns a list or dictionary of (image, xofs, yofs)."""
    module, name, args, opt = job
    import scene
    mod = __import__(module)
    scene.reset()
    getattr(mod, name)(*args)
    if "directions" in opt:
        out = []
        for d in opt["directions"]:
            origin = mod.place(d)
            out.append(scene.shoot(origin=origin, company=True))
        return out
    res = scene.shoot(origin=opt.get("origin", (0, 0, 0)), company=opt.get("company", False), split=opt.get("split"), shadow=0 if "see-through" in opt else .62)
    if "see-through" in opt:
        res[0][..., 3] = (res[0][..., 3] * opt["see-through"]).astype(np.uint8)
    return res


def job_list():
    jobs = {}

    def add(key, *job):
        jobs[key] = job

    for h, entry in HOUSES.items():
        size, looks = entry if isinstance(entry, tuple) else ((1, 1), entry)
        for fn, args in looks:
            add((fn, args), "buildings", fn, args, {"split": size} if size != (1, 1) else {})
    for stage in (0, 1):
        for tall in (0, 1):
            add(("site", stage, tall), "buildings", "site", (stage, tall), {})
    for kind in sorted(set(TREE_KINDS)):
        for s in range(7):
            add(("tree", kind, s), "buildings", "tree_sprite", (kind, s), {})
    for g, (size, (fn, args)) in INDUSTRIES.items():
        add(("industry", g), "transport", fn, args, {"split": size} if size != (1, 1) else {})
    for era in range(3):
        for c in ROAD_VEHICLES:
            for full in ((0, 1) if c in ROAD_FULL else (0,)):
                job = ("bus", (era,)) if c == "bus" else ("truck", (c, era, full))
                add(("rv", c, era, full), "transport", *job, {"directions": range(8)})
    for c, _, full in WAGONS:
        for f in ((0, 1) if full else (0,)):
            add(("wagon", c, f), "transport", "wagon", (c, f), {"directions": range(4)})
    for fn, args, base, n in ENGINES:
        add(("engine", base), "transport", fn, args, {"directions": range(n)})

    co = {"company": True}
    for sprite, axis, side, kind, origin in (
            (1069, "y", "front", "plain", (11, 0)), (1070, "x", "rear", "plain", (0, 0)), (1071, "y", "rear", "plain", (0, 0)), (1072, "x", "front", "plain", (0, 11)),
            (1073, "x", "rear", "building", (0, 0)), (1074, "y", "rear", "building", (0, 0)),
            (1075, "y", "front", "pillars", (11, 0)), (1076, "x", "rear", "pillars", (0, 0)), (1077, "y", "rear", "pillars", (0, 0)), (1078, "x", "front", "pillars", (0, 11))):
        add(("base", sprite), "transport", "platform", (axis, side, kind), dict(co, origin=(origin[0] / 16, origin[1] / 16, 0)))
    z16 = 16 * 4 / (128 * 2 ** .5 * 0.8660254)
    for sprite, axis, half in ((1079, "x", "A"), (1080, "y", "A"), (1081, "x", "B"), (1082, "y", "B")):
        add(("base", sprite), "transport", "station_roof", (axis, half), dict(co, origin=(0, 0, z16), **{"see-through": .72}))
    for kind, sprites in (("rail", [(1063, "SE", "inside", 2, 2), (1064, "SE", "outside", 13, 2), (1065, "SW", "inside", 2, 2),
                                    (1066, "SW", "outside", 2, 13), (1067, "NE", "outside", 2, 13), (1068, "NW", "outside", 13, 2)]),
                          ("road", [(0x580, "SE", "inside", 0, 0), (0x581, "SE", "outside", 15, 0), (0x582, "SW", "inside", 0, 0),
                                    (0x583, "SW", "outside", 0, 15), (0x584, "NE", "outside", 0, 15), (0x585, "NW", "outside", 15, 0)])):
        for sprite, facing, part, ox, oy in sprites:
            add(("base", sprite), "transport", "depot", (kind, facing, part), dict(co, origin=(ox / 16, oy / 16, 0)))
    for sprite, kind, axis, side, ox, oy in (
            (2696, "bus", "x", "rear", 2, 0), (2700, "bus", "x", "end-near", 13, 0), (2704, "bus", "x", "front", 0, 13),
            (2697, "bus", "y", "rear", 0, 3), (2701, "bus", "y", "end-far", 0, 0), (2705, "bus", "y", "front", 13, 3),
            (2698, "bus", "x", "front", 3, 15), (2702, "bus", "x", "end-far", 0, 0), (2706, "bus", "x", "rear", 3, 0),
            (2699, "bus", "y", "front", 15, 2), (2703, "bus", "y", "end-near", 0, 13), (2707, "bus", "y", "rear", 0, 0),
            (2712, "truck", "x", "front", 0, 15), (2716, "truck", "x", "end-near", 13, 0), (2720, "truck", "x", "rear", 2, 0),
            (2713, "truck", "y", "front", 15, 3), (2717, "truck", "y", "end-far", 0, 0), (2721, "truck", "y", "rear", 0, 3),
            (2714, "truck", "x", "rear", 3, 0), (2718, "truck", "x", "end-far", 0, 0), (2722, "truck", "x", "front", 3, 15),
            (2715, "truck", "y", "rear", 0, 0), (2719, "truck", "y", "end-near", 0, 13), (2723, "truck", "y", "front", 15, 2)):
        add(("base", sprite), "transport", "stop", (kind, axis, side), dict(co, origin=(ox / 16, oy / 16, 0)))
    for i, (kind, axis, side, ox, oy) in enumerate((("bus", "y", "front", 13, 0), ("bus", "y", "rear", 0, 0), ("bus", "x", "rear", 0, 0), ("bus", "x", "front", 0, 13),
                                                    ("truck", "y", "front", 13, 0), ("truck", "y", "rear", 0, 0), ("truck", "x", "rear", 0, 0), ("truck", "x", "front", 0, 13))):
        add(("drivethrough", i), "transport", "stop", (kind, axis, side), dict(co, origin=(ox / 16, oy / 16, 0)))
    return jobs


def source_key(job):
    """Changes whenever the code that draws this job changes."""
    import buildings
    import scene
    import transport
    mod = {"buildings": buildings, "transport": transport}[job[0]]
    text = inspect.getsource(scene) + inspect.getsource(getattr(mod, job[1])) + repr(job)
    return hashlib.sha1(text.encode()).hexdigest()


def render_all(jobs, cache, workers, only):
    os.makedirs(cache, exist_ok=True)
    os.environ["REBORN_THREADS"] = "1"
    results, todo = {}, {}
    for key, job in jobs.items():
        path = os.path.join(cache, source_key(job) + ".pickle")
        if os.path.exists(path):
            with open(path, "rb") as f:
                results[key] = pickle.load(f)
        elif only is None or re.search(only, repr(key)):
            todo[key] = path
    print(f"{len(results)} models from the cache, {len(todo)} to render", flush=True)
    with ProcessPoolExecutor(workers) as pool:
        futures = {key: pool.submit(render, jobs[key]) for key in todo}
        for i, (key, fut) in enumerate(futures.items()):
            results[key] = fut.result()
            with open(todo[key] + ".tmp", "wb") as f:
                pickle.dump(results[key], f)
            os.replace(todo[key] + ".tmp", todo[key])
            if i % 20 == 0:
                print(f"  {i}/{len(todo)} {key}", flush=True)
    return results


# --- packing ------------------------------------------------------------------------------


def paint_ground(add):
    """All ground sprites. add(name, index, sprite) stores one and names its place."""
    import ground as g
    grass, water = g.grass_texture(), g.water_texture()
    small = g.grass_texture(2, 11)
    bare = [g.bare_texture(small, a) for a in (1.0, .66, .3)]
    rough = g.rough_texture(small)
    rocks = g.rocks_texture(small)
    shore = g.beach(grass, water)
    for i, slope in enumerate(g.SLOPES):
        for t in range(16):
            add("GRASS", i * 16 + t, g.project(grass, slope, (t >> 2, t & 3)))
    for d, tex in enumerate(bare + [rough, rocks]):
        for i, slope in enumerate(g.SLOPES):
            for t in range(4):
                add("LAND", (d * 19 + i) * 4 + t, g.project(tex, slope, (t >> 1, t & 1)))
    for i, slope in enumerate(g.SLOPES):
        for t in range(16):
            if slope:
                add("SHORE", i * 16 + t, g.project(grass, slope, (t >> 2, t & 3), water=shore))
            else:
                add("SHORE", i * 16 + t, g.project(water, 0, (t >> 2, t & 3)))
    for t in range(16):
        add("WATER", t, g.project(water, 0, (t >> 2, t & 3)))
    for b in range(16):
        add("SHALLOW", b, g.project(g.shallow_overlay(b), 0))

    # Foundations: flat for each slope (W, S, E, N have bits 1, 2, 4, 8), sloped and half tile for each corner.
    bits = {"N": 8, "W": 1, "S": 2, "E": 4}
    corners = lambda s: tuple(int(bool(s & bits[c])) for c in "NWSE")
    walls = [g.wall(corners(s), (1, 1, 1, 1)) for s in range(1, 15)]
    for c in "WSEN":
        for high in ("WS" if c in "WS" else "NE", "NW" if c in "NW" else "SE"):
            walls.append(g.wall(corners(bits[c]), corners(sum(bits[x] for x in high))))
    for c in "WSEN":
        half = {"W": "NWS", "S": "WSE", "E": "NSE", "N": "NWE"}[c]
        if c == "N":
            walls.append(g.wall((0, 0, 0, 0), (0, 0, 0, 0), diagonal=True))
        else:
            walls.append(g.wall(corners(bits[c]), corners(sum(bits[x] for x in half))))
    for i, sprite in enumerate(walls):
        add("FOUNDATION", i, sprite)
    add("EMPTY", 0, (np.zeros((1, 1, 4), np.uint8), 0, 0))

    # Everything below replaces a sprite of the original set, given by its number.
    for k in range(9):
        for i, slope in enumerate(g.SLOPES):
            add(None, 4126 + k * 19 + i, g.project(g.field_texture(k), slope))
    add(None, 1420, g.project(g.concrete_texture(), 0))

    NW, SW, SE, NE = 1, 2, 4, 8
    shapes = [NW | SE, SW | NE, 15, 15 - NW, 15 - NE, 15 - SE + 0, 15 - SW]
    # Offsets in the road sprite block for each combination of road pieces.
    offset = {1: 18, 2: 17, 3: 7, 4: 16, 5: 0, 6: 10, 7: 5, 8: 15, 9: 8, 10: 1, 11: 4, 12: 9, 13: 3, 14: 6, 15: 2}
    for paved, base in ((True, 1313), (False, 1332)):
        tex = {b: g.road_texture(bool(b & NW), bool(b & SW), bool(b & SE), bool(b & NE), paved) for b in offset}
        for b, o in offset.items():
            add(None, base + o, g.project(tex[b], 0))
        for o, slope, b in ((11, g.N | g.E, 10), (12, g.E | g.S, 5), (13, g.S | g.W, 10), (14, g.W | g.N, 5)):
            add(None, base + o, g.project(tex[b], slope))

    for sprite, t in ((1005, "X"), (1006, "Y"), (1007, "N"), (1008, "S"), (1009, "E"), (1010, "W"),
                      (1011, "Y"), (1012, "X"), (1013, "N"), (1014, "S"), (1015, "E"), (1016, "W"), (1017, "XY"), (1035, "NS"), (1036, "EW")):
        add(None, sprite, g.project(g.track_texture(t), 0))
    for sprite in range(1018, 1023):
        add(None, sprite, g.project(g.junction_texture(), 0))
    for sprite, t, slope in ((1023, "S", g.N), (1024, "W", g.E), (1025, "E", g.W), (1026, "N", g.S), (1027, "E", 14), (1028, "S", 7), (1029, "W", 11), (1030, "N", 13),
                             (1031, "X", 12), (1032, "Y", 6), (1033, "X", 3), (1034, "Y", 9)):
        add(None, sprite, g.project(g.track_texture(t), slope))
    for paved in (0, 1):
        for closed in (0, 1):
            for axis in (0, 1):
                add(None, 1370 + axis + 2 * closed + 4 * paved, g.project(g.crossing_texture(axis, paved, closed), 0))

    # Road stops: tarmac to the open end, with the bays between the platforms.
    for i, b in enumerate((NE, SE, SW, NW)):
        tex = g.road_texture(b & NW, b & SW, b & SE, b & NE, True, markings=False)
        for base in (2692, 2708):
            add(None, base + i, g.project(tex, 0))
    del shapes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("output")
    ap.add_argument("--cache", default=os.path.join(HERE, ".cache"))
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--only", help="render only models whose name matches")
    ap.add_argument("--header", default=os.path.join(HERE, "..", "..", "src", "table", "reborn_sprites.h"))
    opt = ap.parse_args()

    import grfwriter
    jobs = job_list()
    art = render_all(jobs, opt.cache, opt.jobs, opt.only)
    writer = grfwriter.GrfWriter()
    replace, starts, blocks = [], {}, {}
    ground = []
    paint_ground(lambda name, index, sprite: ground.append((name, index, sprite)))
    for name, index, sprite in ground:
        n = writer.add(*sprite)
        if name is None:
            replace.append((index, n))
        else:
            starts.setdefault(name, n - index)
            assert starts[name] + index == n, (name, index)
            blocks[name] = index + 1

    def base(sprite, img):
        replace.append((sprite, writer.add(*img)))

    for key, img in art.items():
        if key[0] == "base":
            base(key[1], img)
    for i, kind in enumerate(TREE_KINDS):
        for s in range(7):
            if ("tree", kind, s) in art:
                img, x, y = art[("tree", kind, s)]
                base(1576 + i * 7 + s, (img, x, y + 24))
    for era, bases in enumerate(ROAD_BASES):
        for c, b in zip(ROAD_VEHICLES, bases):
            for full in (0, 1):
                for d, img in enumerate(art.get(("rv", c, era, full), ())):
                    base(b + d + (road_full(b) if full else 0), img)
    for c, b, full in WAGONS:
        for f in (0, 1):
            for d, img in enumerate(art.get(("wagon", c, f), ())):
                base(b + d + (full if f else 0), img)
    for _, _, b, n in ENGINES:
        for d, img in enumerate(art.get(("engine", b), ())):
            base(b + d, img)
    # The glass of the original station roofs is part of the new canopies already.
    for s in (1083, 1084, 1085, 1086):
        base(s, (np.zeros((1, 1, 4), np.uint8), 0, 0))

    dt = [writer.add(*art[("drivethrough", i)]) if ("drivethrough", i) in art else -1 for i in range(8)]
    sites = [writer.add(*art[("site", s, t)]) if ("site", s, t) in art else -1 for s in (0, 1) for t in (0, 1)]

    placed = {}

    def tile(key, i, j):
        if key not in art:
            return -1
        if (key, i, j) not in placed:
            a = art[key]
            placed[(key, i, j)] = writer.add(*(a[(i, j)] if isinstance(a, dict) else a))
        return placed[(key, i, j)]

    houses = [[-1] * 4 for _ in range(TEMPERATE_HOUSES)]
    height = [0] * TEMPERATE_HOUSES
    for h, entry in HOUSES.items():
        (nx, ny), looks = entry if isinstance(entry, tuple) else ((1, 1), entry)
        for n, (i, j) in enumerate((i, j) for i in range(nx) for j in range(ny)):
            for v, look in enumerate(looks):
                houses[h + n][v] = s = tile(look, i, j)
                if s >= 0:
                    a = art[look]
                    y = (a[(i, j)] if isinstance(a, dict) else a)[2]
                    height[h + n] = max(height[h + n], min(200, -y // 4 + 16))
    industry = {}
    for g, ((nx, ny), _) in INDUSTRIES.items():
        for n, (i, j) in enumerate((i, j) for i in range(nx) for j in range(ny)):
            industry[g + n] = tile(("industry", g), i, j)

    writer.write(opt.output)
    md5 = hashlib.md5(open(opt.output, "rb").read()).hexdigest()
    write_header(opt.header, writer, starts, blocks, sorted(replace), houses, height, industry, sites, dt)
    print(f"{len(writer.sprites)} sprites, {os.path.getsize(opt.output) / 1e6:.1f} MB, md5 {md5}")


def road_full(b):
    """How far the loaded sprites are from the empty ones; read from the game's own table."""
    text = open(os.path.join(HERE, "..", "..", "src", "roadveh_cmd.cpp")).read()
    grab = lambda name: [int(x, 0) for x in re.findall(r"0x[0-9A-F]+|\d+", text.split(name + "[] = {")[1].split("}")[0])]
    return grab("_roadveh_full_adder")[grab("_roadveh_images").index(b)]


def write_header(path, writer, starts, blocks, replace, houses, height, industry, sites, dt):
    out = ["""/*
 * This file is part of OpenTTD.
 * OpenTTD is free software; you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, version 2.
 * OpenTTD is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU General Public License for more details. You should have received a copy of the GNU General Public License along with OpenTTD. If not, see <https://www.gnu.org/licenses/old-licenses/gpl-2.0>.
 */

/** @file reborn_sprites.h Positions of the sprites in reborn.grf. Generated by tools/reborn/build.py; do not edit. */

#ifndef TABLE_REBORN_SPRITES_H
#define TABLE_REBORN_SPRITES_H
"""]
    out.append(f"static constexpr uint REBORN_SPRITE_COUNT = {len(writer.sprites)}; ///< Number of sprites in the file.\n")
    names = {"GRASS": "Full grass: 19 slopes, 16 positions each.", "LAND": "Bare, 1/3 and 2/3 grass, rough and rocky land: 19 slopes, 4 positions each.",
             "SHORE": "Beaches: 19 slopes, 16 positions each.", "WATER": "Flat water: 16 positions.", "SHALLOW": "Shallow water overlay for each combination of corners near land.",
             "FOUNDATION": "Foundations: 14 flat ones, 8 sloped ones and 4 half tiles.", "EMPTY": "Nothing at all."}
    for n, doc in names.items():
        out.append(f"static constexpr uint REBORN_{n} = {starts[n]}; ///< {doc}")
    out.append("\n/** Sprites of the original set and the sprites in the file that replace them. */")
    out.append("static constexpr std::pair<uint16_t, uint16_t> _reborn_replacements[] = {")
    out += ["\t" + " ".join(f"{{{a}, {b}}}," for a, b in replace[i:i + 8]) for i in range(0, len(replace), 8)]
    out.append("};\n\n/** Four looks for each house type of the temperate climate; -1 when there is none. */")
    out.append("static constexpr std::array<int16_t, 4> _reborn_houses[] = {")
    out += ["\t{" + ", ".join(map(str, h)) + "}," for h in houses]
    out.append("};\n\n/** Heights of the houses in pixels at normal zoom. */\nstatic constexpr uint8_t _reborn_house_heights[] = {")
    out += ["\t" + ", ".join(map(str, height[i:i + 16])) + "," for i in range(0, len(height), 16)]
    out.append("};\n\n/** Building sites: just started and under construction, each for low and tall buildings. */")
    out.append("static constexpr int16_t _reborn_sites[] = {" + ", ".join(map(str, sites)) + "};")
    out.append("\n/** Drive-through road stops, in the order of SPR_ROADSTOP_BASE. */")
    out.append("static constexpr int16_t _reborn_drive_through[] = {" + ", ".join(map(str, dt)) + "};")
    n = max(industry) + 1
    table = [industry.get(i, -1) for i in range(n)]
    out.append("\n/** Finished industry tiles; -1 when there is none. */\nstatic constexpr int16_t _reborn_industries[] = {")
    out += ["\t" + ", ".join(map(str, table[i:i + 16])) + "," for i in range(0, n, 16)]
    out.append("};\n\n#endif /* TABLE_REBORN_SPRITES_H */\n")
    with open(path, "w") as f:
        f.write("\n".join(out))


if __name__ == "__main__":
    main()
