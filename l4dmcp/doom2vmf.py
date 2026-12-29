#!/usr/bin/env python3
"""Convert a Doom / Doom II level (vanilla WAD with built BSP nodes) into a Source .vmf for Left 4 Dead 2.

How it works
  * The BSP tree gives convex polygons: every subsector is clipped from the node partition lines and the
    half-planes of its own segs, which cuts away the void around the map.
  * Each polygon becomes a floor slab (down to the lowest floor) and a ceiling slab (up to the highest ceiling).
    Steps and ceiling drops fall out of that for free.
  * One-sided linedefs become wall slabs pushed outward. A base slab under everything and a lid over
    everything close the map, so it does not leak.
  * Doom player start 1 becomes info_player_start; four ordered info_survivor_position sit around it, deathmatch
    starts add more, and an info_director is added. Weapon, health and grenade pickups become L4D2 item spawns.
  * Doors, lifts and crushers are not simulated: a closed door sector (ceiling at floor) is opened to the
    minimum headroom, so every door is a doorway.

Heights: Doom floors are scaled by --vscale (default 0.75, so Doom's 24-unit steps become L4D2's 18-unit steps).
Ceilings are floor + max(doom height, --headroom) so the L4D2 player (72 units tall) always fits.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

# Retail L4D2 materials (all present in pak01): each distinct Doom flat or texture name maps to one of these, consistently
PALETTES = {
    "floor": ["CONCRETE/CONCRETE_FLOOR_01", "CONCRETE/CONCRETE_FLOOR_02", "CONCRETE/CONCRETE_FLOOR_03",
              "CONCRETE/CONCRETE_FLOOR_04", "CONCRETE/CONCRETE_FLOOR_05", "CONCRETE/CONCRETE_FLOOR_06",
              "METAL/METALFLOOR001A", "BRICK/BRICK_FLOOR_01"],
    "wall": ["CONCRETE/CONCRETEWALL007A", "CONCRETE/CONCRETEWALL040A", "CONCRETE/CINDERWALL02", "METAL/METALWALL003A",
             "METAL/METALWALL026A", "BRICK/BRICKWALL_MILL01", "BRICK/BRICK_EXT_01", "METAL/MILWALL005"],
    "ceil": ["CONCRETE/CONCRETECEILING003A", "CONCRETE/CONCRETECEILING004A", "METAL/CEILING_GREY01"],
}


def pick(role: str, name: bytes, theme: str) -> str:
    """Stable material for a Doom flat / texture name. The dev theme uses one material per role."""
    if theme == "dev":
        return THEMES["dev"][{"floor": 0, "wall": 1, "ceil": 2}[role]]
    key = name.rstrip(b"\0").upper()
    h = 0
    for ch in key:
        h = (h * 131 + ch) & 0xFFFFFF
    pal = PALETTES[role]
    return pal[h % len(pal)]


THEMES = {
    "dev": ("DEV/DEV_MEASUREGENERIC01B", "DEV/DEV_MEASUREWALL01D", "DEV/DEV_MEASUREGENERIC01B"),
    "concrete": ("CONCRETE/CONCRETE_FLOOR_01", "CONCRETE/CONCRETEWALL007A", "CONCRETE/CONCRETECEILING003A"),
}


# ---------------------------------------------------------------- WAD reading
class Level:
    def __init__(self, wad: bytes, name: str | None):
        kind, n, off = struct.unpack("<4sii", wad[:12])
        if kind not in (b"IWAD", b"PWAD"):
            raise ValueError("not a WAD file")
        dirents = [struct.unpack("<ii8s", wad[off + 16 * i:off + 16 * i + 16]) for i in range(n)]
        names = [e[2].rstrip(b"\0").decode("ascii", "replace").upper() for e in dirents]
        marker = None
        for i, nm in enumerate(names):
            if (name and nm == name.upper()) or (not name and (len(nm) == 4 and nm[0] == "E" and nm[2] == "M" or nm.startswith("MAP") and len(nm) == 5)):
                marker = i
                break
        if marker is None:
            raise ValueError("level %s not found; levels in this wad: %s" % (name, ", ".join(x for x in names if x.startswith(("MAP", "E")))[:200]))
        self.name = names[marker]
        lumps = {}
        for j in range(marker + 1, min(marker + 12, n)):
            lumps[names[j]] = wad[dirents[j][0]:dirents[j][0] + dirents[j][1]]

        def table(lump, fmt):
            size = struct.calcsize(fmt)
            data = lumps[lump]
            return [struct.unpack_from(fmt, data, i * size) for i in range(len(data) // size)]

        self.things = table("THINGS", "<hhhhh")  # x y angle type flags
        self.verts = table("VERTEXES", "<hh")
        self.lines = table("LINEDEFS", "<HHHHHHH")  # v1 v2 flags special tag right left
        self.sides = table("SIDEDEFS", "<hh8s8s8sH")  # xoff yoff upper lower mid sector
        self.sectors = table("SECTORS", "<hh8s8sHHH")  # floor ceil floortex ceiltex light special tag
        self.segs = table("SEGS", "<HHhHhh")  # v1 v2 angle linedef dir offset
        self.ssectors = table("SSECTORS", "<HH")  # count first
        self.nodes = table("NODES", "<hhhhhhhhhhhhHH")  # x y dx dy rbox(4) lbox(4) rchild lchild
        if not self.nodes or not self.ssectors:
            raise ValueError("this level has no BSP nodes; rebuild the wad with a node builder (e.g. glbsp or zdbsp)")


# ---------------------------------------------------------------- geometry
def clip(poly, a, b, c):
    """Keep the part of poly with a*x + b*y + c <= 0 (Sutherland-Hodgman)."""
    out = []
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        fp, fq = a * p[0] + b * p[1] + c, a * q[0] + b * q[1] + c
        if fp <= 0:
            out.append(p)
        if (fp < 0 < fq) or (fq < 0 < fp):
            t = fp / (fp - fq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def right_of(x, y, dx, dy):
    """Half-plane 'right of the directed line through (x, y) with direction (dx, dy)': cross <= 0."""
    # cross = dx*(py-y) - dy*(px-x)  ->  -dy*px + dx*py + (dy*x - dx*y) <= 0
    return -dy, dx, dy * x - dx * y


def hull(points):
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]  # counter-clockwise


def area(poly):
    return abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))) / 2


def _bbox(p):
    xs = [q[0] for q in p]
    ys = [q[1] for q in p]
    return min(xs), min(ys), max(xs), max(ys)


JUMP_MAX = 36   # a ledge higher than this needs help (L4D2 steps 18 and jumps about 40)
STEP_H = 34     # each crate stair is at most this high
STEP_D = 40     # and this deep
CRATE_MAT = "WOOD/BOARDWALKS01"


def sector_at_side(lv, line, side_index):
    return lv.sides[line[side_index]][5]


def merge_convex(polys, tol=0.002, min_area=0.0):
    """Greedily merge polygons whose union is still convex (the hull has the area of both)."""
    polys = [hull(p) for p in polys]
    polys = [p for p in polys if len(p) >= 3]
    boxes = [_bbox(p) for p in polys]
    areas = [area(p) for p in polys]
    changed = True
    while changed:
        changed = False
        i = 0
        while i < len(polys):
            j = i + 1
            while j < len(polys):
                bi, bj = boxes[i], boxes[j]
                if bi[0] <= bj[2] + 1 and bj[0] <= bi[2] + 1 and bi[1] <= bj[3] + 1 and bj[1] <= bi[3] + 1:
                    h = hull(polys[i] + polys[j])
                    ah = area(h) if len(h) >= 3 else 0
                    if ah and abs(ah - areas[i] - areas[j]) <= tol * ah:
                        polys[i], boxes[i], areas[i] = h, _bbox(h), ah
                        del polys[j], boxes[j], areas[j]
                        changed = True
                        continue
                j += 1
            i += 1
    return [p for p in polys if area(p) >= min_area]


def leaf_polygons(lv: Level, bound: float):
    """Yield (subsector index, polygon) for every subsector."""
    box = [(-bound, -bound), (bound, -bound), (bound, bound), (-bound, bound)]
    result = {}

    def walk(ref, poly):
        if not poly:
            return
        if ref & 0x8000:
            result[ref & 0x7FFF] = poly
            return
        x, y, dx, dy = lv.nodes[ref][:4]
        a, b, c = right_of(x, y, dx, dy)
        walk(lv.nodes[ref][12], clip(poly, a, b, c))
        walk(lv.nodes[ref][13], clip(poly, -a, -b, -c))

    root = len(lv.nodes) - 1
    walk(root, box)
    for idx, poly in result.items():
        count, first = lv.ssectors[idx]
        for s in lv.segs[first:first + count]:
            v1, v2 = lv.verts[s[0]], lv.verts[s[1]]
            a, b, c = right_of(v1[0], v1[1], v2[0] - v1[0], v2[1] - v1[1])
            poly = clip(poly, a, b, c)
            if not poly:
                break
        if poly and area(poly) > 1:
            yield idx, poly


def sector_of_subsector(lv: Level, idx: int) -> int:
    count, first = lv.ssectors[idx]
    seg = lv.segs[first]
    line = lv.lines[seg[3]]
    side = line[6] if seg[4] else line[5]
    return lv.sides[side][5]


# ---------------------------------------------------------------- VMF writing
FINALE_SCRIPT = """// Waves, tanks and pauses, then the vehicle arrives.
PANIC <- 0
TANK <- 1
DELAY <- 2

DirectorOptions <-
{
	A_CustomFinale_StageCount = 9

	A_CustomFinale1 = PANIC
	A_CustomFinaleValue1 = 1
	A_CustomFinale2 = DELAY
	A_CustomFinaleValue2 = 12
	A_CustomFinale3 = PANIC
	A_CustomFinaleValue3 = 1
	A_CustomFinale4 = TANK
	A_CustomFinaleValue4 = 1
	A_CustomFinale5 = DELAY
	A_CustomFinaleValue5 = 10
	A_CustomFinale6 = PANIC
	A_CustomFinaleValue6 = 2
	A_CustomFinale7 = TANK
	A_CustomFinaleValue7 = 2
	A_CustomFinale8 = DELAY
	A_CustomFinaleValue8 = 15
	A_CustomFinale9 = PANIC
	A_CustomFinaleValue9 = 2

	CommonLimit = 30
	MegaMobSize = 40
	MaxSpecials = 6
	DominatorLimit = 3
	SpecialRespawnInterval = 20
	TankLimit = 2
	WitchLimit = 0
	ProhibitBosses = false
}
"""


class Vmf:
    def __init__(self, theme):
        self.next_id = 1
        self.solids = []
        self.detail = []
        self.entities = []
        self.floor_mat, self.wall_mat, self.ceil_mat = theme

    def nid(self):
        i = self.next_id
        self.next_id += 1
        return i

    @staticmethod
    def _plane(pts):
        return "(%d %d %d) (%d %d %d) (%d %d %d)" % tuple(c for p in pts for c in p)

    def _side(self, pts, mat):
        # u/v axes: pick the two world axes most perpendicular to the face normal
        (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = pts
        ux, uy, uz = x2 - x1, y2 - y1, z2 - z1
        vx, vy, vz = x3 - x1, y3 - y1, z3 - z1
        nx, ny, nz = abs(uy * vz - uz * vy), abs(uz * vx - ux * vz), abs(ux * vy - uy * vx)
        if nz >= nx and nz >= ny:
            u, v = "[1 0 0 0]", "[0 -1 0 0]"
        elif nx >= ny:
            u, v = "[0 1 0 0]", "[0 0 -1 0]"
        else:
            u, v = "[1 0 0 0]", "[0 0 -1 0]"
        return ('\t\t\tside\n\t\t\t{\n\t\t\t\t"id" "%d"\n\t\t\t\t"plane" "%s"\n\t\t\t\t"material" "%s"\n'
                '\t\t\t\t"uaxis" "%s 0.25"\n\t\t\t\t"vaxis" "%s 0.25"\n\t\t\t\t"rotation" "0"\n'
                '\t\t\t\t"lightmapscale" "16"\n\t\t\t\t"smoothing_groups" "0"\n\t\t\t}\n') % (self.nid(), self._plane(pts), mat, u, v)

    def prism(self, poly, z0, z1, top_mat, side_mat, bottom_mat, detail=False, ret=False):
        """A convex prism from a counter-clockwise polygon (viewed from above)."""
        poly = hull([(round(x), round(y)) for x, y in poly])
        if len(poly) < 3 or z1 <= z0 or area(poly) < 1:
            return False
        z0, z1 = round(z0), round(z1)
        out = "\t\tsolid\n\t\t{\n\t\t\t\"id\" \"%d\"\n" % self.nid()
        # Source lists plane points clockwise as seen from outside.
        top = [(x, y, z1) for x, y in reversed(poly)]
        out += self._side(top[:3], top_mat)
        bottom = [(x, y, z0) for x, y in poly]
        out += self._side(bottom[:3], bottom_mat)
        n = len(poly)
        for i in range(n):
            (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
            # outward face of a CCW polygon edge a->b; clockwise as seen from outside is a-top, b-top, b-bottom
            out += self._side([(ax, ay, z1), (bx, by, z1), (bx, by, z0)], side_mat)
        out += "\t\t}\n"
        if ret:
            return out
        (self.detail if detail else self.solids).append(out)
        return True

    def entity(self, classname, origin, conns=None, brush=None, **kv):
        """A point entity, or a brush entity when `brush` (text from prism(ret=True)) is given. `conns` is a list of
        (output, target, input, param, delay, refire) tuples written as a connections block."""
        s = '\tentity\n\t{\n\t\t"id" "%d"\n\t\t"classname" "%s"\n' % (self.nid(), classname)
        for k, v in kv.items():
            s += '\t\t"%s" "%s"\n' % (k, v)
        if origin is not None:
            s += '\t\t"origin" "%d %d %d"\n' % tuple(round(c) for c in origin)
        if conns:
            s += '\t\tconnections\n\t\t{\n'
            for o, tgt, inp, par, dly, ref in conns:
                s += '\t\t\t"%s" "%s,%s,%s,%s,%s"\n' % (o, tgt, inp, par, dly, ref)
            s += '\t\t}\n'
        if brush:
            s += brush
        s += '\t}\n'
        self.entities.append(s)

    def write(self, path):
        head = ('versioninfo\n{\n\t"editorversion" "400"\n\t"editorbuild" "5782"\n\t"mapversion" "1"\n'
                '\t"formatversion" "100"\n\t"prefab" "0"\n}\nvisgroups\n{\n}\nviewsettings\n{\n\t"bSnapToGrid" "1"\n'
                '\t"bShowGrid" "1"\n\t"nGridSpacing" "4"\n}\nworld\n{\n\t"id" "0"\n\t"mapversion" "1"\n'
                '\t"classname" "worldspawn"\n\t"skyname" "sky_day01_01"\n')
        det = ""
        if self.detail:
            det = '\tentity\n\t{\n\t\t"id" "%d"\n\t\t"classname" "func_detail"\n' % self.nid() + "".join(self.detail) + "\t}\n"
        Path(path).write_text(head + "".join(self.solids) + "}\n" + det + "".join(self.entities))


# ---------------------------------------------------------------- conversion
def convert(lv: Level, out: str, scale: float, vscale: float, headroom: float, theme: str, max_lights: int, wall: float, merge: bool = True, detail: bool = True, sky: bool = False, chain_walls: bool = True, brightness: float = 1.0, climb_help: bool = True, merge_tol: float = 0.002, min_area: float = 0.0,
            enemies: bool = True, nav_cfg: str | None = None, nav_seeds: int = 10, campaign: dict | None = None, finale: bool = True):
    if campaign is None and finale:  # a level on its own ends in a radio finale at the Doom exit
        stem = Path(out).stem
        campaign = {"index": 1, "total": 1, "finale": True, "finale_script": stem + "_finale"}
        Path(out).with_name(stem + "_finale.nut").write_text(FINALE_SCRIPT)
    xs = [v[0] for v in lv.verts]
    ys = [v[1] for v in lv.verts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    span = max(max(xs) - min(xs), max(ys) - min(ys)) * scale
    if span > 30000:
        scale *= 30000 / span
        print("map is huge; scaling horizontally by %.2f to fit the 32768-unit world" % scale, file=sys.stderr)

    def P(x, y):
        return ((x - cx) * scale, (y - cy) * scale)

    sec_floor = [s[0] * vscale for s in lv.sectors]
    sec_ceil = [sec_floor[i] + max((s[1] - s[0]), headroom) for i, s in enumerate(lv.sectors)]
    base = min(sec_floor) - 128
    lid = max(sec_ceil) + 128
    floor_min = min(sec_floor) - 16
    ceil_max = max(sec_ceil) + 16
    vm = Vmf(THEMES[theme])
    bound = max(abs(v) for v in xs + ys) * 4 + 1000

    by_sector = {}
    for idx, poly in leaf_polygons(lv, bound):
        by_sector.setdefault(sector_of_subsector(lv, idx), []).append([P(*p) for p in poly])
    leaves = sum(len(v) for v in by_sector.values())
    biggest = {}
    floors, ceils = {}, {}  # polygons grouped by height, so neighbouring sectors at the same height merge too
    for sec, polys in by_sector.items():
        for pts in polys:
            a = area(pts)
            if sec not in biggest or a > biggest[sec][0]:
                biggest[sec] = (a, pts)
            floors.setdefault((round(sec_floor[sec]), pick("floor", lv.sectors[sec][2], theme)), []).append(pts)
            ceils.setdefault((round(sec_ceil[sec]), pick("ceil", lv.sectors[sec][3], theme)), []).append(pts)
    slabs = 0
    for (z, mat), polys in floors.items():
        for pts in (merge_convex(polys, merge_tol, min_area) if merge else polys):
            slabs += vm.prism(pts, floor_min, z, mat, mat, mat, detail)
    for (z, mat), polys in (() if sky else ceils.items()):
        for pts in (merge_convex(polys, merge_tol, min_area) if merge else polys):
            slabs += vm.prism(pts, z, ceil_max, mat, mat, mat, detail)

    walls = 0
    # one-sided linedefs, chained where consecutive ones are collinear (Doom curves and long walls are cut into many pieces)
    def wall_mat_of(l):
        sd = lv.sides[l[5]]
        name = next((t for t in (sd[4], sd[3], sd[2]) if t.rstrip(b"\0") not in (b"-", b"")), sd[4])
        return pick("wall", name, theme)

    segs = [(P(*lv.verts[l[0]]), P(*lv.verts[l[1]]), l[0], l[1], wall_mat_of(l)) for l in lv.lines if l[6] == 0xFFFF]
    by_start = {}
    for sg in segs:
        by_start.setdefault(sg[2], []).append(sg)
    used = set()
    chains = []
    for sg in segs:
        if id(sg) in used:
            continue
        chain = [sg]
        used.add(id(sg))
        while True:
            cur = chain[-1]
            dx, dy = cur[1][0] - cur[0][0], cur[1][1] - cur[0][1]
            nxt = None
            for cand in by_start.get(cur[3], []):
                if id(cand) in used:
                    continue
                ex, ey = cand[1][0] - cand[0][0], cand[1][1] - cand[0][1]
                if chain_walls and cand[4] == cur[4] and abs(dx * ey - dy * ex) <= 1e-3 * math.hypot(dx, dy) * math.hypot(ex, ey) and dx * ex + dy * ey > 0:
                    nxt = cand
                    break
            if nxt is None:
                break
            chain.append(nxt)
            used.add(id(nxt))
        chains.append(((chain[0][0]), (chain[-1][1]), chain[0][4]))
    for (x1, y1), (x2, y2), wmat in chains:
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length < 1:
            continue
        nx, ny = -dy / length * wall, dx / length * wall  # left of the line = outward
        quad = [(x1, y1), (x2, y2), (x2 + nx, y2 + ny), (x1 + nx, y1 + ny)]
        if vm.prism(quad, base, lid, wmat, wmat, wmat):
            walls += 1

    # closing slabs: below everything and above everything
    half = (span / 2 + 512)
    box = [(-half, -half), (half, -half), (half, half), (-half, half)]
    # a perimeter wall around the whole footprint, so a gap in a thin Doom wall opens into a sealed pocket, not a leak
    t = 64
    for rect in ([(-half - t, -half - t), (half + t, -half - t), (half + t, -half), (-half - t, -half)],
                 [(-half - t, half), (half + t, half), (half + t, half + t), (-half - t, half + t)],
                 [(-half - t, -half), (-half, -half), (-half, half), (-half - t, half)],
                 [(half, -half), (half + t, -half), (half + t, half), (half, half)]):
        vm.prism(rect, base, lid, vm.wall_mat, vm.wall_mat, vm.wall_mat)
    vm.prism(box, base, floor_min + 1, vm.floor_mat, vm.floor_mat, vm.floor_mat)
    if sky:  # an open-air map: the lid is a sky brush, only its underside is drawn as sky
        vm.prism(box, ceil_max - 1, lid, "TOOLS/TOOLSNODRAW", "TOOLS/TOOLSNODRAW", "TOOLS/TOOLSSKYBOX")
        vm.entity("light_environment", (0, 0, lid - 8), _light="255 244 224 %d" % int(130 * brightness), _lightHDR="-1 -1 -1 1", _lightscaleHDR="1",
                  _ambient="190 205 230 %d" % int(40 * brightness), _ambientHDR="-1 -1 -1 1", _AmbientScaleHDR="1", pitch="-50", angles="-50 40 0",
                  SunSpreadAngle="5")
    else:
        vm.prism(box, ceil_max - 1, lid, vm.ceil_mat, vm.ceil_mat, vm.ceil_mat)

    starts = {t[3]: t for t in lv.things if t[3] in (1, 2, 3, 4)}
    if 1 not in starts:
        raise ValueError("level has no player 1 start (thing type 1)")

    def sector_at(x, y):
        # find the subsector polygon containing the point by walking the BSP
        ref = len(lv.nodes) - 1
        while not ref & 0x8000:
            nx_, ny_, ndx, ndy = lv.nodes[ref][:4]
            cross = ndx * (y - ny_) - ndy * (x - nx_)
            ref = lv.nodes[ref][12] if cross <= 0 else lv.nodes[ref][13]
        return sector_of_subsector(lv, ref & 0x7FFF)

    # Ledges the survivors cannot jump (Doom's player has no jump, L4D2's reaches about 40 units): add crate stairs
    stairs = 0
    if climb_help:
        done_pairs = set()
        ledges = []
        for l in lv.lines:
            if l[6] == 0xFFFF:
                continue
            fa, fb = sector_at_side(lv, l, 5), sector_at_side(lv, l, 6)
            if fa == fb:
                continue
            d = abs(sec_floor[fa] - sec_floor[fb])
            if d <= JUMP_MAX:
                continue
            ledges.append((math.hypot(*[a - b for a, b in zip(lv.verts[l[0]], lv.verts[l[1]])]), l, fa, fb, d))
        for length, l, fa, fb, d in sorted(ledges, key=lambda t: -t[0]):
            key = tuple(sorted((fa, fb)))
            if key in done_pairs or d > 330 or length < 24:
                continue
            low_is_front = sec_floor[fa] < sec_floor[fb]
            (x1, y1), (x2, y2) = P(*lv.verts[l[0]]), P(*lv.verts[l[1]])
            dx, dy = x2 - x1, y2 - y1
            ln = math.hypot(dx, dy)
            ux, uy = dx / ln, dy / ln
            nx, ny = (uy, -ux) if low_is_front else (-uy, ux)  # points into the lower sector
            low_sec = fa if low_is_front else fb
            low_z = sec_floor[low_sec]
            n = math.ceil(d / STEP_H) - 1
            w = min(72, ln * 0.9)
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            rects = []
            ok = True
            for j in range(n):  # j = 0 is the step against the ledge
                a0, a1 = j * STEP_D - 2, (j + 1) * STEP_D
                quad = [(mx - ux * w / 2 + nx * a0, my - uy * w / 2 + ny * a0), (mx + ux * w / 2 + nx * a0, my + uy * w / 2 + ny * a0),
                        (mx + ux * w / 2 + nx * a1, my + uy * w / 2 + ny * a1), (mx - ux * w / 2 + nx * a1, my - uy * w / 2 + ny * a1)]
                for qx, qy in quad[2:] + [((quad[0][0] + quad[2][0]) / 2, (quad[0][1] + quad[2][1]) / 2)]:
                    if sector_at(cx + qx / scale, cy + qy / scale) != low_sec:
                        ok = False
                rects.append(quad)
            if not ok or not rects:
                continue
            done_pairs.add(key)
            for j, quad in enumerate(rects):
                h = d * (n - j) / (n + 1)
                vm.prism(quad, floor_min, low_z + h, CRATE_MAT, CRATE_MAT, CRATE_MAT, True)
            stairs += 1

    # Survivor spawns: player 1 is info_player_start; four ordered info_survivor_position around it
    p1 = starts[1]
    sx, sy = P(p1[0], p1[1])
    sz = sec_floor[sector_at(p1[0], p1[1])] + 4
    vm.entity("info_player_start", (sx, sy, sz + 4), angles="0 %d 0" % p1[2])
    ring = [(0, 0), (40, 0), (-40, 0), (0, 40)]
    for n_, (ox, oy) in enumerate(ring, 1):
        t = starts.get(n_ if n_ > 1 else 1)
        if t is not None and n_ > 1:  # Doom's own co-op starts, when the level has them
            x, y = P(t[0], t[1])
        else:
            x, y = sx + ox, sy + oy
            if sector_at(cx + (x) / scale, cy + (y) / scale) != sector_at(p1[0], p1[1]):
                x, y = sx, sy  # a narrow spot: stack them on the start rather than put one in a wall
        vm.entity("info_survivor_position", (x, y, sz), Order=str(n_))
    for t in lv.things:  # deathmatch starts become extra survivor positions (used for scavenge and versus)
        if t[3] == 11:
            x, y = P(t[0], t[1])
            vm.entity("info_survivor_position", (x, y, sec_floor[sector_at(t[0], t[1])] + 4))
    if campaign and campaign.get("ramp"):  # the Director starts its game after the map script ran: apply the ramp again then
        vm.entity("info_director", (sx, sy, sz + 64), targetname="doom_director",
                  conns=[("OnGameplayStart", "doom_ramp", "CallScriptFunction", "DoomApply", 0, -1)])
    else:
        vm.entity("info_director", (sx, sy, sz + 64))

    # (campaign block is placed after the sector tables it needs: see below)


    # Campaign pieces: where the level ends, a level change into the next map (or a radio finale on the last one),
    # supplies, and the script that sets how hard this map is.
    exit_info = None
    if campaign:
        def inside(px, py, sec):
            for poly in by_sector.get(sec, []):
                sg = [(poly[(i + 1) % len(poly)][0] - poly[i][0]) * (py - poly[i][1]) - (poly[(i + 1) % len(poly)][1] - poly[i][1]) * (px - poly[i][0])
                      for i in range(len(poly))]
                if all(v >= -1e-6 for v in sg) or all(v <= 1e-6 for v in sg):
                    return True
            return False

        cands = []
        for l in lv.lines:
            if l[3] in (11, 52):  # Doom's normal exits: a switch (S1) or a line you walk over (W1)
                (x1_, y1_), (x2_, y2_) = lv.verts[l[0]], lv.verts[l[1]]
                mx_, my_ = (x1_ + x2_) / 2, (y1_ + y2_) / 2
                dxl, dyl = x2_ - x1_, y2_ - y1_
                ln_ = math.hypot(dxl, dyl) or 1
                if l[6] == 0xFFFF:  # a switch on a wall: step into the room on its right side
                    mx_, my_ = mx_ + dyl / ln_ * 48, my_ - dxl / ln_ * 48
                sec_ = sector_at(mx_, my_)
                if not inside(*P(mx_, my_), sec_):
                    sec_ = sector_at_side(lv, l, 5)
                    pts_ = biggest[sec_][1] if sec_ in biggest else None
                    if pts_ is None:
                        continue
                    hx_, hy_ = sum(q[0] for q in pts_) / len(pts_), sum(q[1] for q in pts_) / len(pts_)
                    mx_, my_ = cx + hx_ / scale, cy + hy_ / scale
                cands.append((math.hypot(mx_ - p1[0], my_ - p1[1]), mx_, my_, sec_))
        if cands:
            _, ex_d, ey_d, esec = max(cands)
            how = "exit line"
        else:  # no exit line: the middle of the biggest room farthest from the start
            def centre(k_):
                q_ = biggest[k_][1]
                return sum(q[0] for q in q_) / len(q_), sum(q[1] for q in q_) / len(q_)
            roomy = [k_ for k_ in biggest if biggest[k_][0] > 20000] or list(biggest)
            far = max(roomy, key=lambda k_: math.hypot(centre(k_)[0] - sx, centre(k_)[1] - sy))
            ex_d, ey_d = cx + centre(far)[0] / scale, cy + centre(far)[1] / scale
            esec = far
            how = "far room"
        ex, ey = P(ex_d, ey_d)
        ez = sec_floor[esec]
        exit_info = {"x": round(ex), "y": round(ey), "z": round(ez), "how": how}
        TRIG = "TOOLS/TOOLSTRIGGER"

        def box(half, z0, z1):
            return vm.prism([(ex - half, ey - half), (ex + half, ey - half), (ex + half, ey + half), (ex - half, ey + half)], z0, z1, TRIG, TRIG, TRIG, ret=True)

        if campaign.get("lm_in"):
            vm.entity("info_landmark", (sx, sy, sz), targetname=campaign["lm_in"])
        if campaign.get("ramp"):
            vm.entity("logic_script", (sx, sy, sz + 96), targetname="doom_ramp", vscripts=campaign["ramp"])
        # supplies near the start; the first map hands out the guns
        sup = [("weapon_ammo_spawn", 70, 0), ("weapon_pain_pills_spawn", -70, 0), ("weapon_first_aid_kit_spawn", 0, 70)]
        if campaign.get("index", 1) == 1:
            sup += [("weapon_smg_spawn", 0, -70), ("weapon_pumpshotgun_spawn", 70, 70)]
        for cls, ox, oy in sup:
            vm.entity(cls, (sx + ox, sy + oy, sz + 8), count="1")
        vm.entity("weapon_ammo_spawn", (ex + 90, ey, ez + 8), count="1")
        if campaign.get("finale"):
            vm.entity("trigger_finale", (ex, ey, ez + 4), targetname="doom_finale", type="2", ScriptFile=campaign.get("finale_script", "doom_finale"),
                      model="models/props/terror/hamradio.mdl", angles="0 0 0",
                      conns=[("FinaleStart", "doom_ramp", "RunScriptCode", "DoomFin(1)", 0, -1),
                             ("FinaleEscapeStarted", "doom_ramp", "RunScriptCode", "DoomFin(2)", 0, -1),
                             ("FinaleEscapeStarted", "doom_vehicle", "Alpha", "255", 0, -1),
                             ("FinaleEscapeStarted", "doom_escape_zone", "Enable", "", 0, -1),
                             ("FinaleWon", "doom_ramp", "RunScriptCode", "DoomFin(3)", 0, -1)])
            vm.entity("prop_dynamic", (ex + 140, ey, ez), targetname="doom_vehicle", model="models/props_vehicles/hmmwv.mdl", solid="0",
                      rendermode="1", renderamt="0", angles="0 90 0")
            vm.entity("trigger_multiple", None, targetname="doom_escape_zone", spawnflags="1", StartDisabled="1", entireteam="2", wait="1",
                      brush=box(240, ez - 8, ez + 160),
                      conns=[("OnEntireTeamStartTouch", "doom_finale", "FinaleEscapeFinished", "", 0, -1)])
        else:
            if campaign.get("lm_out"):
                vm.entity("info_landmark", (ex, ey, ez + 8), targetname=campaign["lm_out"])
            vm.entity("info_changelevel", None, map=campaign["next_map"], landmark=campaign.get("lm_out", ""), brush=box(112, ez - 8, ez + 128))
            # the game ends a chapter when every survivor is in the exit area and its checkpoint door is shut
            vm.entity("prop_door_rotating_checkpoint", (ex, ey + 130, ez), targetname="doom_exit_door",
                      model="models/props_doors/checkpoint_door_01.mdl", spawnpos="0", distance="90", speed="200", returndelay="-1", hardware="1",
                      angles="0 0 0")
            vm.entity("trigger_multiple", None, targetname="doom_exit_close", spawnflags="1", entireteam="2", wait="1", brush=box(112, ez - 8, ez + 128),
                      conns=[("OnEntireTeamStartTouch", "doom_exit_door", "Close", "", 0, -1),
                             ("OnEntireTeamStartTouch", "doom_ramp", "CallScriptFunction", "DoomExitTeam", 0, -1),
                             ("OnStartTouch", "doom_ramp", "CallScriptFunction", "DoomExitTouch", 0, -1)])

    # Doom pickups become L4D2 item spawns (medium skill, not multiplayer-only things)
    ITEMS = {2001: "weapon_pumpshotgun_spawn", 82: "weapon_autoshotgun_spawn", 2002: "weapon_smg_spawn",
             2003: "weapon_grenade_launcher_spawn", 2004: "weapon_rifle_spawn", 2006: "weapon_rifle_ak47_spawn",
             2005: "weapon_chainsaw_spawn", 2011: "weapon_pain_pills_spawn", 2012: "weapon_first_aid_kit_spawn",
             2013: "weapon_adrenaline_spawn", 2010: "weapon_pipe_bomb_spawn"}
    items = 0
    for t in lv.things:
        cls = ITEMS.get(t[3])
        if cls and (t[4] & 0x02) and not (t[4] & 0x10):
            x, y = P(t[0], t[1])
            vm.entity(cls, (x, y, sec_floor[sector_at(t[0], t[1])] + 6), count="1", angles="0 %d 0" % t[2])
            items += 1

    # Enemies. Weak Doom monsters become common infected, placed directly so they wait for you and give chase once
    # they see you; big ones become director-spawned specials and tanks. All of it needs a nav mesh to move.
    enemy_count = 0
    if enemies:
        COMMON = {3004, 9, 65, 3001, 84, 3006, 58, 3002}
        SPECIAL = {3005: "boomer", 66: "hunter", 67: "spitter", 68: "smoker", 71: "jockey", 3003: "charger", 69: "charger",
                   64: "witch", 16: "tank", 7: "tank"}
        for t in lv.things:
            if not (t[4] & 0x02) or (t[4] & 0x10):
                continue
            x, y = P(t[0], t[1])
            z = sec_floor[sector_at(t[0], t[1])] + 4
            if t[3] in COMMON:
                vm.entity("infected", (x, y, z), angles="0 %d 0" % t[2])
                enemy_count += 1
            elif t[3] in SPECIAL:
                vm.entity("info_zombie_spawn", (x, y, z), population=SPECIAL[t[3]], offer_tank="1" if SPECIAL[t[3]] == "tank" else "0")
                enemy_count += 1

    # Lights. Big sectors get several, one per ~450x450 units; Doom's light level sets the brightness, kept low
    # with a falloff because L4D2's lighting is far hotter than Doom's. Damaging floors glow green, blinking
    # sectors blink.
    lit = []
    if not sky:
        for sec, polys in by_sector.items():
            polys = sorted(polys, key=lambda pl: -area(pl))
            total = sum(area(pl) for pl in polys)
            count = max(1, min(8, round(total / (450 * 450))))
            spec = lv.sectors[sec][5]
            level = lv.sectors[sec][4]
            color = "120 255 120" if spec in (4, 5, 7, 16) else "255 240 215"
            style = "1" if spec in (1, 2, 3, 4, 12, 13, 17) else ("2" if spec == 8 else "0")
            bright = int((30 + level * 55 // 255) * brightness / (1 + 0.25 * (count > 1)))
            for pts in polys[:count]:
                mx = sum(q[0] for q in pts) / len(pts)
                my = sum(q[1] for q in pts) / len(pts)
                lit.append(sec)
                vm.entity("light", (mx, my, sec_ceil[sec] - 20), _light="%s %d" % (color, bright),
                          _lightHDR="-1 -1 -1 1", _lightscaleHDR="1", _distance="0", _fifty_percent_distance="220",
                          _zero_percent_distance="720", style=style)
                if len(lit) >= max_lights:
                    break
            if len(lit) >= max_lights:
                break

    # Nav mesh seed script: stand over a few walkable spots, mark them, then let the game flood-fill and analyse.
    if nav_cfg:
        seeds = [(sx, sy, sz)]
        bigs = sorted(biggest.items(), key=lambda kv: -kv[1][0])
        for sec, (a_, pts) in bigs:
            if len(seeds) >= nav_seeds:
                break
            mx = sum(q[0] for q in pts) / len(pts)
            my = sum(q[1] for q in pts) / len(pts)
            if all(math.hypot(mx - q[0], my - q[1]) > 400 for q in seeds):
                seeds.append((mx, my, sec_floor[sec]))
        lines = [["sv_cheats 1", "z_debug 1", "director_stop", "nb_delete_all", "nav_edit 1"]]
        for x, y, z in seeds:
            lines.append(["setpos %d %d %d" % (x, y, z + 48), "setang 90 0 0"])
            lines.append(["nav_mark_walkable"])
        lines += [["nav_generate_incremental"], ["nav_analyze"], ["nav_save"], ["director_start", "sv_cheats 0"]]
        txt = "bind KP_PLUS navgen000\n"
        for num, ln in enumerate(lines):
            txt += 'alias "navgen%03i" "%s;bind KP_PLUS navgen%03i"\n' % (num, ";".join(ln), num + 1)
        txt += 'alias "navgen%03i" "echo Finished"\n' % len(lines)
        Path(nav_cfg).write_text(txt)

    vm.write(out)
    return {"level": lv.name, "floor_ceiling_slabs": slabs, "wall_slabs": walls, "sectors": len(lv.sectors),
            "leaf_polygons": leaves, "lights": len(lit), "items": items, "stairs": stairs, "enemies": enemy_count, "scale": round(scale, 3), "brushes": len(vm.solids), "exit": exit_info}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wad", help="a vanilla Doom/Doom II/Freedoom WAD with BSP nodes")
    ap.add_argument("outfile", help="the .vmf to write")
    ap.add_argument("--level", help="level marker, e.g. E1M1 or MAP01 (default: the first level in the wad)")
    ap.add_argument("--scale", type=float, default=1.5, help="horizontal scale, Doom unit to Hammer unit (default 1.5)")
    ap.add_argument("--vscale", type=float, default=0.75, help="floor height scale (default 0.75: Doom's 24-unit steps become 18)")
    ap.add_argument("--headroom", type=float, default=112, help="minimum floor-to-ceiling height in Hammer units (default 112)")
    ap.add_argument("--wall", type=float, default=24, help="wall slab thickness (default 24)")
    ap.add_argument("--theme", choices=sorted(THEMES), default="concrete", help="material set (default concrete: retail L4D2 materials)")
    ap.add_argument("--no-merge", action="store_true", help="keep one slab per BSP leaf (many more brushes; big levels can hit vbsp's t-junction limit)")
    ap.add_argument("--no-detail", action="store_true", help="make floors and ceilings structural instead of func_detail (slower vis, may hit limits)")
    ap.add_argument("--sky", action="store_true", help="open-air map: no ceilings, a sky brush and a sun instead. About half the brushes, so big levels compile")
    ap.add_argument("--no-chain", action="store_true", help="do not merge collinear one-sided linedefs into one wall slab")
    ap.add_argument("--brightness", type=float, default=1.0, help="multiplier for every light (default 1.0, already much dimmer than the first version)")
    ap.add_argument("--merge-tol", type=float, default=0.002, help="how non-convex a merged floor may be (fraction of area); raise for fewer faces")
    ap.add_argument("--min-area", type=float, default=0.0, help="drop floor and ceiling pieces smaller than this many square units (leaves small pits); use on levels vbsp cannot take")
    ap.add_argument("--no-climb-help", action="store_true", help="do not add crate stairs against ledges the survivors cannot jump")
    ap.add_argument("--no-enemies", action="store_true", help="do not turn Doom monsters into infected")
    ap.add_argument("--nav-cfg", help="also write the in-game nav mesh script here (exec it, then press numpad + repeatedly)")
    ap.add_argument("--nav-seeds", type=int, default=10, help="how many walkable seeds the nav script marks (default 10)")
    ap.add_argument("--campaign-json", help="make this level one map of a campaign: a JSON file with index, total, finale, next_map, lm_in, lm_out, ramp "
                                            "(the exit becomes a level change with a checkpoint door; a finale map gets a radio, an escape vehicle and its zone)")
    ap.add_argument("--no-finale", action="store_true", help="a single level: do not add the finale radio, escape vehicle and script")
    ap.add_argument("--max-lights", type=int, default=900)
    a = ap.parse_args()
    lv = Level(Path(a.wad).read_bytes(), a.level)
    info = convert(lv, a.outfile, a.scale, a.vscale, a.headroom, a.theme, a.max_lights, a.wall, not a.no_merge, not a.no_detail, a.sky, not a.no_chain, a.brightness, not a.no_climb_help, a.merge_tol, a.min_area,
                  not a.no_enemies, a.nav_cfg, a.nav_seeds, json.loads(Path(a.campaign_json).read_text()) if a.campaign_json else None, not a.no_finale)
    print(info)


if __name__ == "__main__":
    main()
