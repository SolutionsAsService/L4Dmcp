"""Read Source VPK archives (v1 and v2), including split sets like pak01_dir.vpk + pak01_000.vpk. Read-only.

Format: header (signature 0x55AA1234, version, tree size; v2 adds four section sizes), then a tree of
extension / folder / name strings, each file followed by crc32, preload length, archive index (0x7FFF = data
follows the tree), offset, length, 0xFFFF and the preload bytes. A file is its preload bytes plus its data.
Archives and mods are other people's data: names are checked before anything is written.
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

SIGNATURE = 0x55AA1234
EMBEDDED = 0x7FFF
ENTRY = struct.Struct("<IHHIIH")


def entries(path: str | Path) -> dict[str, dict]:
    """{name: {crc, preload, archive, offset, length}} for every file in the directory VPK."""
    path = Path(path)
    with path.open("rb") as f:
        head = f.read(12)
        if len(head) < 12 or struct.unpack_from("<I", head)[0] != SIGNATURE:
            raise ValueError(f"{path.name} is not a VPK directory file (for a split set, open the _dir.vpk)")
        _, version, tree_size = struct.unpack("<III", head)
        if version not in (1, 2):
            raise ValueError(f"unsupported VPK version {version}")
        start = 12
        if version == 2:
            f.read(16)
            start = 28
        tree = f.read(tree_size)
    pos = 0

    def cstr() -> str:
        nonlocal pos
        end = tree.index(b"\0", pos)
        text = tree[pos:end].decode("utf-8", "surrogateescape")
        pos = end + 1
        return text

    out: dict[str, dict] = {}
    try:
        while ext := cstr():
            while folder := cstr():
                while stem := cstr():
                    crc, preload, archive, offset, length, term = ENTRY.unpack_from(tree, pos)
                    pos += ENTRY.size
                    if term != 0xFFFF or pos + preload > len(tree):
                        raise ValueError("bad entry")
                    name = stem if ext == " " else f"{stem}.{ext}"
                    out[name if folder == " " else f"{folder}/{name}"] = {
                        "crc": crc, "preload": tree[pos:pos + preload], "archive": archive,
                        "offset": offset + (start + tree_size if archive == EMBEDDED else 0), "length": length}
                    pos += preload
    except (ValueError, struct.error) as e:
        raise ValueError(f"{path.name}: damaged file tree ({e})") from None
    return out


def read_file(path: str | Path, entry: dict) -> bytes:
    """One file's bytes, checked against its CRC."""
    path = Path(path)
    data = entry["preload"]
    if entry["length"]:
        source = path
        if entry["archive"] != EMBEDDED:
            if not path.name.lower().endswith("_dir.vpk"):
                raise ValueError(f"{path.name} points at a numbered archive but is not a _dir.vpk")
            source = path.with_name(f"{path.name[:-8]}_{entry['archive']:03d}.vpk")
        with source.open("rb") as f:
            f.seek(entry["offset"])
            data += f.read(entry["length"])
    if zlib.crc32(data) != entry["crc"]:
        raise ValueError("CRC mismatch")
    return data


def _match(name: str, pattern: str | None) -> bool:
    return not pattern or pattern.lower() in name.lower()


def list_vpk(path: str, filter: str | None = None, limit: int = 200) -> dict:
    found = entries(path)
    names = sorted(n for n in found if _match(n, filter))
    return {"total": len(found), "matched": len(names), "truncated": len(names) > limit,
            "files": [{"name": n, "size": len(found[n]["preload"]) + found[n]["length"]} for n in names[:limit]]}


def extract_vpk(path: str, out: str, filter: str | None = None, overwrite: bool = False) -> dict:
    """Extract matching files under `out`. Unsafe names, existing files and failures are reported, not fatal."""
    found = entries(path)
    root = Path(out).resolve()
    written, skipped = 0, []
    for name in sorted(n for n in found if _match(n, filter)):
        target = (root / name).resolve()
        if "\\" in name or ":" in name or not target.is_relative_to(root) or target == root:
            skipped.append({"name": name, "why": "unsafe path"})
            continue
        if target.exists() and not overwrite:
            skipped.append({"name": name, "why": "exists"})
            continue
        try:
            data = read_file(path, found[name])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            written += 1
        except (OSError, ValueError) as e:
            skipped.append({"name": name, "why": str(e)})
    return {"written": written, "skipped_count": len(skipped), "skipped": skipped[:50], "out": str(root)}
