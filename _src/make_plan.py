#!/usr/bin/env python3
"""Write _src/plan_e1m1.json: the E1M1 floor plan, its infected, start and nav seeds, from the real WAD and nav script.

Run once after changing the level or converter; the site build reads the JSON (the WAD lives outside this repo).
usage: python _src/make_plan.py <e1m1.wad> <e1m1_nav.cfg>
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from l4dmcp import doom2vmf as d

wad, cfg = sys.argv[1], sys.argv[2]
lv = d.Level(Path(wad).read_bytes(), "E1M1")
V = lv.verts
lines = []
for v1, v2, fl, sp, tag, right, left in lv.lines:
    one = left == 0xFFFF or right == 0xFFFF
    (x1, y1), (x2, y2) = V[v1], V[v2]
    lines.append([x1, y1, x2, y2, 1 if one else 0])
common = set(getattr(d, "COMMON", {3004, 9, 65, 3001, 84, 3006, 58, 3002}))
inf = [[t[0], t[1]] for t in lv.things if t[3] in common and t[4] & 0x02 and not t[4] & 0x10]
start = [[t[0], t[1]] for t in lv.things if t[3] == 1][:1]
import re
xs = [v[0] for v in V]; ys = [v[1] for v in V]
cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2  # the converter recentres the level on the origin
seeds = [[float(x) / 1.5 + cx, float(y) / 1.5 + cy] for x, y, z in re.findall(r"setpos (\S+) (\S+) (\S+);", Path(cfg).read_text())]  # converter scale 1.5 back to Doom units
out = {"lines": lines, "infected": inf, "start": start, "seeds": seeds}
Path(__file__).with_name("plan_e1m1.json").write_text(json.dumps(out, separators=(",", ":")))
print(len(lines), "lines,", len(inf), "infected,", len(seeds), "seeds")
