import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from l4dmcp import vpk


def make(folder: Path, files, version=1):
    """files: (ext, dir, stem, data, preload_len, archive). Writes pak01_dir.vpk and any numbered archives."""
    tree, embedded, archives = b"", b"", {}
    for ext, sub, stem, data, pre, archive in files:
        rest = data[pre:]
        store = embedded if archive == vpk.EMBEDDED else archives.get(archive, b"")
        entry = vpk.ENTRY.pack(zlib.crc32(data), pre, archive, len(store), len(rest), 0xFFFF) + data[:pre]
        tree += b"".join(s.encode() + b"\0" for s in (ext, sub, stem)) + entry + b"\0\0"
        if archive == vpk.EMBEDDED:
            embedded += rest
        else:
            archives[archive] = store + rest
    tree += b"\0"
    header = struct.pack("<III", vpk.SIGNATURE, version, len(tree))
    if version == 2:
        header += struct.pack("<IIII", len(embedded), 0, 0, 0)
    (folder / "pak01_dir.vpk").write_bytes(header + tree + embedded)
    for index, blob in archives.items():
        (folder / f"pak01_{index:03d}.vpk").write_bytes(blob)
    return folder / "pak01_dir.vpk"


class Vpk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_split_preload_and_embedded_in_both_versions(self):
        for version in (1, 2):
            path = make(self.dir, [("vmt", "materials", "wall", b"LightmappedGeneric", 5, 0),
                                   ("txt", " ", "addoninfo", b"info", 0, vpk.EMBEDDED),
                                   ("nut", "scripts", "small", b"abc", 3, 1)], version)
            listing = vpk.list_vpk(str(path))
            self.assertEqual([f["name"] for f in listing["files"]], ["addoninfo.txt", "materials/wall.vmt", "scripts/small.nut"])
            out = self.dir / f"out{version}"
            self.assertEqual(vpk.extract_vpk(str(path), str(out))["written"], 3)
            self.assertEqual((out / "materials/wall.vmt").read_bytes(), b"LightmappedGeneric")
            self.assertEqual((out / "addoninfo.txt").read_bytes(), b"info")
            self.assertEqual((out / "scripts/small.nut").read_bytes(), b"abc")

    def test_traversal_is_skipped_and_existing_files_are_kept(self):
        path = make(self.dir, [("txt", "../..", "evil", b"x", 0, vpk.EMBEDDED), ("txt", " ", "ok", b"new", 0, vpk.EMBEDDED)])
        out = self.dir / "a" / "out"
        out.mkdir(parents=True)
        (out / "ok.txt").write_bytes(b"old")
        result = vpk.extract_vpk(str(path), str(out))
        self.assertEqual(result["written"], 0)
        self.assertEqual(sorted(s["why"] for s in result["skipped"]), ["exists", "unsafe path"])
        self.assertFalse((self.dir / "evil.txt").exists())
        self.assertEqual((out / "ok.txt").read_bytes(), b"old")

    def test_bad_crc_and_not_a_vpk(self):
        path = make(self.dir, [("txt", " ", "a", b"hello", 0, vpk.EMBEDDED)])
        path.write_bytes(path.read_bytes()[:-1] + b"!")
        self.assertEqual(vpk.extract_vpk(str(path), str(self.dir / "o"))["skipped"][0]["why"], "CRC mismatch")
        (self.dir / "junk.vpk").write_bytes(b"nope")
        with self.assertRaises(ValueError):
            vpk.entries(self.dir / "junk.vpk")


if __name__ == "__main__":
    unittest.main()
