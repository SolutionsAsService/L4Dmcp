"""Core helpers for modding Left 4 Dead 2 maps: find the install, compile, install, run, read logs.

Standard library only, so the MCP server needs no dependencies.
"""
from __future__ import annotations

import collections
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

L4D2_APPID = "550"
AUTHORING_APPID = "563"

# Console lines that are noise for a map author.
NOISE = re.compile(r"SCRIPT PERF WARNING|Couldn't find custom font|Can't use cheat cvar|CDynamicFunction|FCVAR_")
INTERESTING = re.compile(
    r"rror|arning|issing|ailed|Couldn't|Couldn’t|leak|nav|Host_NewGame|Map:|spawn|finale|overflow|Unable|Cannot|Can't find|SHADW|AN ERROR HAS OCCUR|CALLSTACK|\*FUNCTION|vscript",
    re.I,
)


def _steam_roots() -> list[Path]:
    roots = []
    for env in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
        base = os.environ.get(env)
        if base:
            roots.append(Path(base) / "Steam")
    roots += [Path.home() / ".steam" / "steam", Path.home() / ".local" / "share" / "Steam"]
    try:  # the registry knows a relocated Steam
        import winreg  # type: ignore

        for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),):
            with winreg.OpenKey(hive, key) as k:
                roots.insert(0, Path(winreg.QueryValueEx(k, "SteamPath")[0]))
    except Exception:
        pass
    return [r for r in roots if r.exists()]


def _library_dirs() -> list[Path]:
    libs: list[Path] = []
    for root in _steam_roots():
        libs.append(root)
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if not vdf.exists():
            vdf = root / "config" / "libraryfolders.vdf"
        if vdf.exists():
            for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(errors="replace")):
                libs.append(Path(m.group(1).replace("\\\\", "\\")))
    seen, out = set(), []
    for lib in libs:
        key = str(lib).lower()
        if key not in seen:
            seen.add(key)
            out.append(lib)
    return out


def find_install(override: str | None = None) -> dict:
    """Locate L4D2 and report whether the compile tools are present and usable."""
    game = None
    override = override or os.environ.get("L4D2_DIR")
    if override:
        game = Path(override)
    else:
        for lib in _library_dirs():
            if (lib / "steamapps" / f"appmanifest_{L4D2_APPID}.acf").exists():
                cand = lib / "steamapps" / "common" / "Left 4 Dead 2"
                if cand.exists():
                    game = cand
                    break
    if game is None or not game.exists():
        return {"found": False, "hint": "Set L4D2_DIR or pass game_dir. Libraries searched: %s" % [str(x) for x in _library_dirs()]}
    bindir = game / "bin"
    content = game / "left4dead2"
    tools = {n: (bindir / f"{n}.exe").exists() for n in ("vbsp", "vvis", "vrad", "hammer")}
    other = []
    for lib in _library_dirs():
        beta = lib / "steamapps" / "common" / "Left 4 Dead 2 Beta" / "bin" / "vbsp.exe"
        if beta.exists():
            other.append(str(beta))
    info = {
        "found": True,
        "game_dir": str(game),
        "content_dir": str(content),
        "bin_dir": str(bindir),
        "gameinfo": (content / "gameinfo.txt").exists(),
        "tools": tools,
        "tools_ready": all(tools[n] for n in ("vbsp", "vvis", "vrad")),
        "maps_dir": str(content / "maps"),
        "cfg_dir": str(content / "cfg"),
    }
    if other:
        info["warning"] = (
            "Found Beta Authoring Tools (%s). Their 2017 vbsp.exe crashes against the current game's DLLs "
            "(0xC0000005 at startup). Use the current 'Left 4 Dead 2 Authoring Tools' (Steam app %s), which installs "
            "into the game's own bin folder." % (other[0], AUTHORING_APPID)
        )
    if not info["tools_ready"]:
        info["hint"] = "Install the Authoring Tools: steam://install/%s (they must be on the same Steam library as the game)." % AUTHORING_APPID
    return info


def _run(exe: Path, args: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
    p = subprocess.run([str(exe), *args], cwd=str(cwd), capture_output=True, text=True, errors="replace", timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _summarise(text: str, tail: int = 12) -> dict:
    lines = [ln for ln in text.splitlines() if ln.strip() and not NOISE.search(ln)]
    flagged = [ln for ln in lines if re.search(r"leak|rror|issing|not found|overflow|WARNING|Cannot|invalid", ln, re.I)]
    return {"flagged": flagged[:25], "tail": lines[-tail:]}


def compile_map(vmf: str, install: bool = True, fast: bool = True, final: bool = False, skip_vis: bool = False,
                skip_rad: bool = False, name: str | None = None, game_dir: str | None = None, timeout: int = 1800) -> dict:
    """Run vbsp, vvis and vrad on a VMF and optionally install the BSP into the game's maps folder."""
    inst = find_install(game_dir)
    if not inst.get("found"):
        return {"ok": False, "error": "L4D2 not found", "detail": inst}
    if not inst["tools_ready"]:
        return {"ok": False, "error": "compile tools missing", "detail": inst}
    vmf_path = Path(vmf).resolve()
    if not vmf_path.exists():
        return {"ok": False, "error": f"{vmf_path} does not exist"}
    base = vmf_path.with_suffix("")
    bindir, content = Path(inst["bin_dir"]), inst["content_dir"]
    result: dict = {"ok": True, "stages": {}}
    stages = [("vbsp", ["-game", content, str(vmf_path)])]
    if not skip_vis:
        stages.append(("vvis", ["-game", content] + (["-fast"] if fast else []) + [str(base)]))
    if not skip_rad:
        stages.append(("vrad", ["-game", content] + (["-fast"] if fast else []) + (["-final"] if final else []) + [str(base)]))
    for tool, args in stages:
        t0 = time.time()
        try:
            code, out = _run(bindir / f"{tool}.exe", args, bindir, timeout)
        except subprocess.TimeoutExpired:
            result["ok"] = False
            result["stages"][tool] = {"exit": None, "error": f"timed out after {timeout}s"}
            break
        s = {"exit": code, "seconds": round(time.time() - t0, 1), **_summarise(out)}
        if "**** leaked ****" in out or "leaked" in out.lower():
            s["leak"] = True
        result["stages"][tool] = s
        if code != 0:
            result["ok"] = False
            if code in (-1073741819, 3221225477):
                s["hint"] = "Access violation at startup: you are probably running the Beta (2017) tools. See find_install."
            break
    bsp = base.with_suffix(".bsp")
    result["bsp"] = str(bsp) if bsp.exists() else None
    if result["ok"] and install and bsp.exists():
        dest = Path(inst["maps_dir"]) / ((name or base.name) + ".bsp")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bsp, dest)
        result["installed"] = str(dest)
        result["map_name"] = dest.stem
        script = vmf_path.with_name(base.name + "_finale.nut")
        if script.exists():  # a generated map's finale script; nav_build marks FINALE areas when it is there
            scripts = Path(content) / "scripts" / "vscripts"
            scripts.mkdir(parents=True, exist_ok=True)
            shutil.copy2(script, scripts / script.name)
            result["finale_script"] = str(scripts / script.name)
    return result


def validate_vmf(vmf: str) -> dict:
    """Cheap structural checks on a VMF that need no game install."""
    text = Path(vmf).read_text(errors="replace")
    classes = collections.Counter(re.findall(r'"classname"\s+"([^"]+)"', text))
    ids = re.findall(r'^\s*"id"\s+"(\d+)"', text, re.M)
    dup = [i for i, n in collections.Counter(ids).items() if n > 1]
    materials = collections.Counter(re.findall(r'"material"\s+"([^"]+)"', text))
    problems = []
    if not (classes.get("info_player_start") or classes.get("info_survivor_position")):
        problems.append("no info_player_start or info_survivor_position: nobody can spawn")
    if not classes.get("info_remarkable") and not classes.get("trigger_finale") and not classes.get("info_changelevel"):
        problems.append("no trigger_finale or info_changelevel: the campaign has no way to end")
    if dup:
        problems.append(f"{len(dup)} duplicate ids, first: {dup[:5]}")
    open_portals = sum(n for m, n in materials.items() if "blendmeasure" in m.lower())
    return {
        "ok": not problems,
        "problems": problems,
        "entity_counts": dict(classes.most_common(20)),
        "brush_sides": sum(materials.values()),
        "materials": dict(materials.most_common(15)),
        "blendmeasure_sides": open_portals,
    }


def _console_log(inst: dict) -> Path:
    return Path(inst["content_dir"]) / "console.log"


def read_console_log(lines: int = 80, game_dir: str | None = None, all_lines: bool = False) -> dict:
    inst = find_install(game_dir)
    if not inst.get("found"):
        return {"error": "L4D2 not found"}
    p = _console_log(inst)
    if not p.exists():
        return {"error": "console.log not found; launch the game with -condebug (run_map does)"}
    rows = p.read_text(errors="replace").splitlines()
    rows = [r for r in rows if r.strip() and not NOISE.search(r)]
    if not all_lines:
        rows = [r for r in rows if INTERESTING.search(r)]
    return {"path": str(p), "lines": rows[-lines:]}


def install_addon(vpk: str, game_dir: str | None = None) -> dict:
    """Copy an addon .vpk into left4dead2/addons (replaces a file of the same name)."""
    inst = find_install(game_dir)
    if not inst.get("found"):
        return {"ok": False, "error": "L4D2 not found", "detail": inst}
    source = Path(vpk)
    if source.suffix.lower() != ".vpk" or not source.is_file():
        return {"ok": False, "error": f"{vpk} is not a .vpk file"}
    addons = Path(inst["content_dir"]) / "addons"
    addons.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, addons / source.name)
    return {"ok": True, "installed": str(addons / source.name)}


def run_map(map_name: str, seconds: int = 75, windowed: bool = True, game_dir: str | None = None,
            mode: str | None = None) -> dict:
    """Launch L4D2 on a map (optionally in a game mode or mutation), wait, kill it, and return the interesting console lines.

    This opens a real game window on the user's desktop for the given time.
    """
    inst = find_install(game_dir)
    if not inst.get("found"):
        return {"ok": False, "error": "L4D2 not found"}
    if not all(re.fullmatch(r"[\w-]+", n) for n in (map_name, mode or "coop")):
        return {"ok": False, "error": "map and mode names are letters, digits, _ and -"}
    from .nav import game_running

    if game_running():
        return {"ok": False, "error": "Left 4 Dead 2 is already running; a second copy is never started"}
    game = Path(inst["game_dir"])
    log = _console_log(inst)
    if log.exists():
        log.unlink()
    args = ["-novid", "-console", "-condebug", "-insecure", "+sv_lan", "1", "+map", map_name] + ([mode] if mode else [])
    if windowed:
        args = ["-windowed", "-w", "800", "-h", "600"] + args
    p = subprocess.Popen([str(game / "left4dead2.exe"), *args], cwd=str(game))
    time.sleep(max(10, seconds))
    alive = p.poll() is None
    if alive:
        p.kill()
    out = read_console_log(60, game_dir)
    out.update({"ok": True, "survived": alive, "loaded": any("Host_NewGame on map" in r for r in out.get("lines", []))})
    return out


def generate_map(generator_dir: str, tilesdir: str = "tiles/corridor", tilecount: int = 12, seed: int = 42,
                 outfile: str = "generated.vmf", no_rotate: bool = False, cfgfile: str | None = None) -> dict:
    """Run SolutionsAsService/L4D2MapGenerator's combiner.py (clone it and pass its folder)."""
    gen = Path(generator_dir)
    if not (gen / "combiner.py").exists():
        return {"ok": False, "error": f"{gen}\\combiner.py not found. Clone https://github.com/SolutionsAsService/L4D2MapGenerator"}
    if not (gen / tilesdir).exists() and (gen / "make_tiles.py").exists():
        subprocess.run([sys.executable, "make_tiles.py"], cwd=gen, capture_output=True)
    args = [sys.executable, "combiner.py", "--tilesdir", tilesdir, "--tilecount", str(tilecount), "--seed", str(seed),
            "--outfile", str(Path(outfile).resolve())]
    if no_rotate:
        args.append("--no-rotate")
    if cfgfile:
        args += ["--cfgfile", cfgfile]
    p = subprocess.run(args, cwd=gen, capture_output=True, text=True, errors="replace")
    return {"ok": p.returncode == 0 and Path(outfile).exists(), "outfile": str(Path(outfile).resolve()),
            "log": (p.stdout + p.stderr).strip().splitlines()[-8:]}


def image_to_map(generator_dir: str, image: str, outfile: str = "picture.vmf", mode: str = "auto", invert: bool = False,
                 max_size: int = 160) -> dict:
    """Run L4D2MapGenerator's image2vmf.py: a picture file or http(s) link becomes a playable .vmf."""
    script = Path(generator_dir) / "image2vmf.py"
    if not script.exists():
        return {"ok": False, "error": f"{script} not found. Clone https://github.com/SolutionsAsService/L4D2MapGenerator"}
    if not re.match(r"(?i)https?://", image):
        image = str(Path(image).resolve())
        if not Path(image).is_file():
            return {"ok": False, "error": f"{image} is not a file or an http(s) link"}
    out = Path(outfile).resolve()
    args = [sys.executable, str(script.resolve()), "--mode", mode, "--max-size", str(int(max_size))]
    args += (["--invert"] if invert else []) + ["--", image, str(out)]
    p = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=600)
    ok = p.returncode == 0 and out.exists()
    result = {"ok": ok, "log": (p.stdout + p.stderr).strip().splitlines()[-6:]}
    if ok:
        stem = out.with_suffix("")
        result.update(outfile=str(out), preview=f"{stem}_preview.png", nav_cfg=f"{stem}_nav.cfg")
    return result


# ---------------------------------------------------------------- Doom levels
def doom_levels(wad: str) -> dict:
    """List the levels in a Doom, Doom II or Freedoom WAD and whether each has BSP nodes (needed to convert)."""
    import struct
    d = Path(wad).read_bytes()
    kind, n, off = struct.unpack("<4sii", d[:12])
    names = [struct.unpack("<ii8s", d[off + 16 * i:off + 16 * i + 16])[2].rstrip(b"\0").decode("ascii", "replace").upper() for i in range(n)]
    levels = [nm for nm in names if re.fullmatch(r"E\dM\d|MAP\d\d", nm)]
    return {"wad": str(wad), "type": kind.decode(), "levels": levels, "has_nodes": "NODES" in names}


def doom_to_vmf(wad: str, outfile: str, level: str | None = None, sky: bool = False, theme: str = "concrete",
                scale: float = 1.5, brightness: float = 1.0, headroom: float = 112, merge_tol: float = 0.002,
                min_area: float = 0.0, climb_help: bool = True, enemies: bool = True, nav_cfg: str | None = None,
                nav_seeds: int = 10, campaign: dict | None = None) -> dict:
    """Convert a Doom level to a Source .vmf (see l4dmcp/doom2vmf.py for what it does)."""
    from . import doom2vmf

    lv = doom2vmf.Level(Path(wad).read_bytes(), level)
    info = doom2vmf.convert(lv, outfile, scale, 0.75, headroom, theme, 900, 24, True, True, sky, True, brightness, climb_help,
                            merge_tol, min_area, enemies, nav_cfg, nav_seeds, campaign)
    info["vmf"] = str(Path(outfile).resolve())
    return info


def nav_path_of(work: Path, mapname: str) -> Path:
    return work / f"{mapname}_nav.cfg"


def doom_build(wad: str, level: str | None = None, name: str | None = None, workdir: str | None = None,
               game_dir: str | None = None, brightness: float = 1.0, theme: str = "concrete", install_nav_cfg: bool = True,
               final: bool = False, nav: bool = False) -> dict:
    """Convert a Doom level and compile it for L4D2. Tries indoor, then open-air, then open-air simplified, until
    vbsp accepts it (big levels exceed vbsp's t-junction limit). Installs the map and its nav script."""
    inst = find_install(game_dir)
    if not inst.get("found") or not inst["tools_ready"]:
        return {"ok": False, "error": "L4D2 or its Authoring Tools not found", "detail": inst}
    lvl = level or doom_levels(wad)["levels"][0]
    mapname = name or ("doom_" + lvl.lower())
    work = Path(workdir or (Path(wad).resolve().parent / "_build"))
    work.mkdir(parents=True, exist_ok=True)
    attempts = [("indoor", dict(sky=False)),
                ("open-air", dict(sky=True)),
                ("open-air, simplified", dict(sky=True, merge_tol=0.03, min_area=900.0))]
    tried = []
    for label, opts in attempts:
        vmf = work / f"{mapname}.vmf"
        nav = work / f"{mapname}_nav.cfg"
        info = doom_to_vmf(wad, str(vmf), lvl, theme=theme, brightness=brightness, nav_cfg=str(nav), **opts)
        res = compile_map(str(vmf), install=True, fast=True, final=final, name=mapname, game_dir=game_dir)
        vb = res["stages"].get("vbsp", {})
        tried.append({"mode": label, "ok": res["ok"], "vbsp_exit": vb.get("exit")})
        if res["ok"] and not vb.get("leak"):
            out = {"ok": True, "mode": label, "map_name": mapname, "installed": res.get("installed"), "convert": info,
                   "attempts": tried, "load": f"map {mapname}"}
            if install_nav_cfg:
                dest = Path(inst["cfg_dir"]) / f"{mapname}_nav.cfg"
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(nav, dest)
                out["nav_script"] = str(dest)
                out["nav_howto"] = f"In the console: sv_cheats 1, map {mapname}, exec {mapname}_nav, then press numpad + until it prints Finished"
                if nav:
                    from . import nav as navmod
                    out["nav_build"] = navmod.build_nav(mapname, navmod.seeds_from_cfg(nav_path_of(work, mapname)), game_dir)
            return out
    return {"ok": False, "error": "vbsp rejected every mode", "attempts": tried}


def nav_build(map_name: str, nav_cfg: str | None = None, seeds: list[str] | None = None, analyze: bool = True,
              game_dir: str | None = None) -> dict:
    """Unattended nav mesh build for an installed map. See nav.build_nav."""
    from . import nav as navmod
    inst = find_install(game_dir)
    if not inst.get("found"):
        return {"ok": False, "error": "L4D2 not found"}
    if seeds:
        pts = [tuple(x.replace(",", " ").split()[:3]) for x in seeds]
    else:
        cfg = Path(nav_cfg) if nav_cfg else Path(inst["cfg_dir"]) / f"{map_name}_nav.cfg"
        if not cfg.exists():
            return {"ok": False, "error": f"no seeds: {cfg} not found; pass seeds or nav_cfg"}
        pts = navmod.seeds_from_cfg(cfg)
    return navmod.build_nav(map_name, pts, game_dir, analyze)
