import struct
import tempfile
import unittest
from pathlib import Path

from l4dmcp import nav


def fake_nav(areas: int, analysed: bool = True) -> bytes:
    # the layout seen in a real L4D2 file: header, analysed flag, then the place table with one name, then the area count
    head = struct.pack("<IIII", 0xFEEDFACE, 16, 14, 1234) + bytes([1 if analysed else 0])
    return head + b"\x00\x00\x01" + b"default\x00" + b"\x00\x00" + struct.pack("<I", areas) + b"\x00" * 40


class NavInfo(unittest.TestCase):
    def test_reads_area_count_and_flag(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.nav"
            p.write_bytes(fake_nav(2553))
            i = nav.nav_info(p)
            self.assertEqual((i["version"], i["areas"], i["analyzed"]), (16, 2553, True))

    def test_rejects_other_files(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.nav"
            p.write_bytes(b"not a nav file at all, just text")
            self.assertEqual(nav.nav_info(p)["error"], "not a nav file")
            self.assertFalse(nav.nav_info(Path(d) / "missing.nav")["exists"])

    def test_seeds_from_cfg(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m_nav.cfg"
            p.write_text('alias "a" "setpos -2532 -570 52;setang 90 0 0;bind KP_PLUS b"\nalias "b" "setpos 612 -1722 150;setang 90 0 0"\n')
            self.assertEqual(nav.seeds_from_cfg(p), [("-2532", "-570", "52"), ("612", "-1722", "150")])

    def test_no_seeds_is_an_error_not_a_launch(self):
        self.assertFalse(nav.build_nav("nomap", [])["ok"])


if __name__ == "__main__":
    unittest.main()
