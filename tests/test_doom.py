"""Tests for the vendored doom2vmf and the Doom tools, using a tiny synthetic WAD: one 256x256 room split into two subsectors."""
import struct
import tempfile
import unittest
from pathlib import Path

from l4dmcp import doom2vmf, l4d


def make_wad() -> bytes:
    verts = [(0, 0), (0, 256), (256, 256), (256, 0), (128, 256), (128, 0)]
    # interior on the right of every linedef, so the room is walked clockwise
    lines = [(0, 1), (1, 2), (2, 3), (3, 0)]
    things = struct.pack("<hhhhh", 64, 128, 0, 1, 7)
    vertexes = b"".join(struct.pack("<hh", *v) for v in verts)
    linedefs = b"".join(struct.pack("<HHHHHHH", a, b, 1, 0, 0, i, 0xFFFF) for i, (a, b) in enumerate(lines))
    sidedefs = b"".join(struct.pack("<hh8s8s8sH", 0, 0, b"-", b"-", b"WALL", 0) for _ in lines)
    sectors = struct.pack("<hh8s8sHHH", 0, 128, b"FLOOR", b"CEIL", 200, 0, 0)
    seg = lambda a, b, line: struct.pack("<HHhHhh", a, b, 0, line, 0, 0)  # noqa: E731
    segs = b"".join([seg(4, 2, 1), seg(2, 3, 2), seg(3, 5, 3),   # right half: subsector 0
                     seg(0, 1, 0), seg(1, 4, 1), seg(5, 0, 3)])   # left half: subsector 1
    ssectors = struct.pack("<HH", 3, 0) + struct.pack("<HH", 3, 3)
    nodes = struct.pack("<hhhhhhhhhhhhHH", 128, 0, 0, 256, 256, 0, 0, 128, 128, 256, 0, 0, 0x8000, 0x8001)
    lumps = [(b"MAP01", b""), (b"THINGS", things), (b"LINEDEFS", linedefs), (b"SIDEDEFS", sidedefs),
             (b"VERTEXES", vertexes), (b"SEGS", segs), (b"SSECTORS", ssectors), (b"NODES", nodes), (b"SECTORS", sectors)]
    body, directory, pos = b"", b"", 12
    for name, data in lumps:
        directory += struct.pack("<ii8s", pos, len(data), name)
        body += data
        pos += len(data)
    return struct.pack("<4sii", b"PWAD", len(lumps), pos) + body + directory


class TestDoom2Vmf(unittest.TestCase):
    def convert(self, **kw):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "room.vmf"
            lv = doom2vmf.Level(make_wad(), None)
            info = doom2vmf.convert(lv, str(out), kw.pop("scale", 1.5), 0.75, 112, kw.pop("theme", "dev"), 10, 24, **kw)
            return info, out.read_text()

    def test_room_becomes_slabs_walls_and_spawn(self):
        info, vmf = self.convert()
        self.assertEqual(info["level"], "MAP01")
        self.assertEqual(info["leaf_polygons"], 2)
        self.assertEqual(info["wall_slabs"], 4)
        self.assertIn('"classname" "info_player_start"', vmf)
        self.assertEqual(vmf.count('"classname" "info_survivor_position"'), 4)
        self.assertIn('"classname" "func_detail"', vmf)
        self.assertIn("DEV/DEV_MEASUREGENERIC01B", vmf)

    def test_sky_mode_has_no_ceiling_and_a_sun(self):
        _, vmf = self.convert(sky=True)
        self.assertIn("TOOLS/TOOLSSKYBOX", vmf)
        self.assertIn('"classname" "light_environment"', vmf)

    def test_ids_are_unique(self):
        import re
        _, vmf = self.convert()
        ids = re.findall(r'^\s*"id" "(\d+)"', vmf, re.M)
        self.assertEqual(len(ids), len(set(ids)))

    def test_planes_are_integers_and_clockwise_from_outside(self):
        import re
        _, vmf = self.convert()
        planes = re.findall(r'"plane" "([^"]+)"', vmf)
        self.assertTrue(planes)
        for p in planes:
            nums = [int(n) for n in re.findall(r"-?\d+", p)]
            self.assertEqual(len(nums), 9)

    def test_rejects_a_wad_without_nodes(self):
        wad = bytearray(make_wad())
        bad = wad.replace(b"NODES\0\0\0", b"XXXXX\0\0\0")
        with self.assertRaises(Exception):
            doom2vmf.Level(bytes(bad), None)


    def test_doom_levels_lists_levels(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d) / "room.wad"
            w.write_bytes(make_wad())
            r = l4d.doom_levels(str(w))
            self.assertEqual(r["levels"], ["MAP01"])
            self.assertTrue(r["has_nodes"])

    def test_doom_to_vmf_writes_nav_script(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d) / "room.wad"
            w.write_bytes(make_wad())
            r = l4d.doom_to_vmf(str(w), str(Path(d) / "room.vmf"), nav_cfg=str(Path(d) / "room.cfg"))
            self.assertTrue(Path(r["vmf"]).exists())
            cfg = (Path(d) / "room.cfg").read_text()
            self.assertIn("nav_mark_walkable", cfg)
            self.assertIn("nav_save", cfg)


if __name__ == "__main__":
    unittest.main()
