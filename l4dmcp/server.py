"""Minimal MCP server (stdio, JSON-RPC 2.0) for Left 4 Dead 2 map modding. No dependencies."""
from __future__ import annotations

import json
import sys
import traceback

from . import l4d, vpk

PROTOCOL = "2024-11-05"

S = lambda **props: {"type": "object", "properties": props}  # noqa: E731
STR = lambda d: {"type": "string", "description": d}  # noqa: E731
INT = lambda d: {"type": "integer", "description": d}  # noqa: E731
NUM = lambda d: {"type": "number", "description": d}  # noqa: E731
BOOL = lambda d: {"type": "boolean", "description": d}  # noqa: E731

TOOLS = {
    "l4d_find_install": (
        "Find the Left 4 Dead 2 install across Steam libraries and report whether vbsp/vvis/vrad are present. "
        "Warns when only the 2017 Beta tools are found (they crash against the current game).",
        {**S(game_dir=STR("Override the game folder (otherwise L4D2_DIR or Steam is searched)"))},
        lambda a: l4d.find_install(a.get("game_dir")),
    ),
    "l4d_validate_vmf": (
        "Cheap structural checks on a .vmf (spawn, finale, duplicate ids, materials). Needs no game install.",
        {**S(vmf=STR("Path to the .vmf")), "required": ["vmf"]},
        lambda a: l4d.validate_vmf(a["vmf"]),
    ),
    "l4d_compile_map": (
        "Compile a .vmf with vbsp, vvis and vrad from the Authoring Tools and install the .bsp into left4dead2/maps. "
        "Returns per-stage exit codes, flagged lines and leak detection.",
        {**S(vmf=STR("Path to the .vmf"), install=BOOL("Copy the .bsp to the game's maps folder (default true)"),
             fast=BOOL("Use -fast for vvis and vrad (default true)"), final=BOOL("vrad -final"),
             skip_vis=BOOL("Skip vvis"), skip_rad=BOOL("Skip vrad (map will be fullbright)"),
             name=STR("Installed map name (default: the vmf's name)"), game_dir=STR("Override the game folder")),
         "required": ["vmf"]},
        lambda a: l4d.compile_map(a["vmf"], a.get("install", True), a.get("fast", True), a.get("final", False),
                                  a.get("skip_vis", False), a.get("skip_rad", False), a.get("name"), a.get("game_dir")),
    ),
    "l4d_run_map": (
        "Launch L4D2 on a map in a window, wait, kill it, and return the interesting console lines. "
        "Opens a real game window on the user's desktop for the duration.",
        {**S(map_name=STR("Map name without .bsp"), seconds=INT("How long to leave the game running (default 75)"),
             mode=STR("Game mode or mutation, e.g. shadwlaststand (default: the map's usual mode)"),
             windowed=BOOL("Windowed 800x600 (default true)"), game_dir=STR("Override the game folder")),
         "required": ["map_name"]},
        lambda a: l4d.run_map(a["map_name"], a.get("seconds", 75), a.get("windowed", True), a.get("game_dir"), a.get("mode")),
    ),
    "l4d_image_to_map": (
        "Turn any picture (file or http/https link) into a playable .vmf with start, finale, supplies and a preview PNG, using "
        "L4D2MapGenerator. Then l4d_compile_map and l4d_nav_build.",
        {**S(generator_dir=STR("Folder of a L4D2MapGenerator clone"), image=STR("Picture file or http(s) link"), outfile=STR("The .vmf to write"),
             mode=STR("auto (default), plan or photo"), invert=BOOL("Swap walls and floor"), max_size=INT("Detail: longest side in cells (default 160)")),
         "required": ["generator_dir", "image"]},
        lambda a: l4d.image_to_map(a["generator_dir"], a["image"], a.get("outfile", "picture.vmf"), a.get("mode", "auto"),
                                   a.get("invert", False), a.get("max_size", 160)),
    ),
    "l4d_install_addon": (
        "Copy an addon .vpk (a mod or game mode) into left4dead2/addons, replacing one of the same name. Then use l4d_run_map with its mode.",
        {**S(vpk=STR("Path to the .vpk"), game_dir=STR("Override the game folder")), "required": ["vpk"]},
        lambda a: l4d.install_addon(a["vpk"], a.get("game_dir")),
    ),
    "l4d_read_console_log": (
        "Read left4dead2/console.log (written when the game runs with -condebug), filtered to errors and map events.",
        {**S(lines=INT("How many lines (default 80)"), all_lines=BOOL("Do not filter"), game_dir=STR("Override the game folder"))},
        lambda a: l4d.read_console_log(a.get("lines", 80), a.get("game_dir"), a.get("all_lines", False)),
    ),
    "l4d_generate_map": (
        "Generate a procedural campaign map with SolutionsAsService/L4D2MapGenerator (clone it and pass its folder). "
        "Writes a .vmf and, optionally, the nav-mesh script.",
        {**S(generator_dir=STR("Folder holding combiner.py"), tilesdir=STR("Tile set, e.g. tiles/corridor"),
             tilecount=INT("Tiles before the finale"), seed=INT("Random seed"), outfile=STR("Output .vmf"),
             no_rotate=BOOL("Disable 90/180/270 degree rotation"), cfgfile=STR("Where to write the nav script")),
         "required": ["generator_dir", "outfile"]},
        lambda a: l4d.generate_map(a["generator_dir"], a.get("tilesdir", "tiles/corridor"), a.get("tilecount", 12),
                                   a.get("seed", 42), a["outfile"], a.get("no_rotate", False), a.get("cfgfile")),
    ),
    "l4d_vpk_list": (
        "List the files in a VPK (an addon, or the game's pak01_dir.vpk split set) without extracting. Needs no game.",
        {**S(vpk=STR("Path to the .vpk (the _dir.vpk of a split set)"), filter=STR("Only names containing this"),
             limit=INT("Most names to return (default 200)")), "required": ["vpk"]},
        lambda a: vpk.list_vpk(a["vpk"], a.get("filter"), a.get("limit", 200)),
    ),
    "l4d_vpk_extract": (
        "Extract files from a VPK into a folder you name, checking each CRC. Existing files are kept unless overwrite is true. "
        "Use a filter on the game's own archives: they hold thousands of files.",
        {**S(vpk=STR("Path to the .vpk"), out=STR("Destination folder"), filter=STR("Only names containing this"),
             overwrite=BOOL("Replace existing files (default false)")), "required": ["vpk", "out"]},
        lambda a: vpk.extract_vpk(a["vpk"], a["out"], a.get("filter"), a.get("overwrite", False)),
    ),
    "l4d_doom_levels": (
        "List the levels in a Doom, Doom II or Freedoom WAD (vanilla format with BSP nodes).",
        {**S(wad=STR("Path to the .wad")), "required": ["wad"]},
        lambda a: l4d.doom_levels(a["wad"]),
    ),
    "l4d_doom_to_vmf": (
        "Convert one Doom level to a Source .vmf for L4D2: floors, ceilings and walls from the BSP, retail materials, "
        "survivor spawns, item spawns, infected, crate stairs against ledges too high to jump, and an optional nav-mesh script.",
        {**S(wad=STR("Path to the .wad"), outfile=STR("Output .vmf"), level=STR("E1M1, MAP01 and so on (default: the first)"),
             sky=BOOL("Open air: no ceilings, a sky brush and a sun. Halves the brushes, for big levels"),
             theme=STR("concrete (retail materials, default) or dev"), scale=NUM("Horizontal scale, default 1.5"),
             brightness=NUM("Light multiplier, default 1"), nav_cfg=STR("Where to write the nav-mesh script")),
         "required": ["wad", "outfile"]},
        lambda a: l4d.doom_to_vmf(a["wad"], a["outfile"], a.get("level"), a.get("sky", False), a.get("theme", "concrete"),
                                  a.get("scale", 1.5), a.get("brightness", 1.0), nav_cfg=a.get("nav_cfg")),
    ),
    "l4d_doom_build": (
        "One call from a Doom level to a playable L4D2 map: convert, compile with vbsp/vvis/vrad (falling back to open-air "
        "and simplified geometry when the level is too big), install the .bsp and the nav script. Returns the console command to load it.",
        {**S(wad=STR("Path to the .wad"), level=STR("E1M1, MAP01 and so on (default: the first)"),
             name=STR("Installed map name (default doom_<level>)"), workdir=STR("Folder for the intermediate files (default: _build next to the wad)"),
             brightness=NUM("Light multiplier, default 1"), theme=STR("concrete or dev"), final=BOOL("vrad -final"),
             game_dir=STR("Override the game folder"),
             nav=BOOL("Also build the nav mesh unattended (opens the game for a minute or two). Default false")),
         "required": ["wad"]},
        lambda a: l4d.doom_build(a["wad"], a.get("level"), a.get("name"), a.get("workdir"), a.get("game_dir"),
                                 a.get("brightness", 1.0), a.get("theme", "concrete"), True, a.get("final", False),
                                 a.get("nav", False)),
    ),
    "l4d_doom_campaign": (
        "Build a whole Doom campaign for L4D2 and put it in the Campaign menu: five levels in a row, each with its exit "
        "turned into a level change to the next map (checkpoint door and all), a Director script that ramps the infected "
        "up map by map, and a radio finale with waves, tanks and an escape vehicle on the last one. Compiles every map, "
        "builds the nav meshes (opens the game; no other copy may run), tags the finale area and writes the mission file, "
        "its menu card and the scripts. Built-in campaigns: ep1, ep2, ep3 (Freedoom episodes) and ep4 (Freedoom Phase 2). Resumable.",
        {**S(campaign=STR("ep1, ep2, ep3 or ep4"), levels_dir=STR("Folder of single-level .wad files, e.g. freedoom/levels"),
             out=STR("Working folder for builds and results (use a big drive)"),
             skip_nav=BOOL("Compile only, no game window (maps load but infected cannot move until the nav pass runs)"),
             force=BOOL("Rebuild maps that are already built"), game_dir=STR("Override the game folder")),
         "required": ["campaign", "levels_dir", "out"]},
        lambda a: __import__("l4dmcp.campaign", fromlist=["build"]).build(a["campaign"], a["levels_dir"], a["out"], a.get("game_dir"),
                                                                           a.get("skip_nav", False), 1.0, a.get("force", False)),
    ),
    "l4d_nav_build": (
        "Build and save the nav mesh for an installed map, unattended: launch the game, mark walkable seeds, run "
        "nav_generate_incremental and nav_analyze, save the .nav. Opens a real game window for a minute or two and needs "
        "no other copy of L4D2 running. Without the .nav, infected and bots cannot move. Seeds come from the converter's "
        "<map>_nav.cfg, or give them as 'x y z' strings.",
        {**S(map_name=STR("Installed map name without .bsp"),
             nav_cfg=STR("Path to <map>_nav.cfg whose setpos lines are the seeds (default: left4dead2/cfg/<map>_nav.cfg)"),
             seeds={"type": "array", "items": {"type": "string"}, "description": "Walkable positions as 'x y z' strings"},
             analyze=BOOL("Also run nav_analyze (default true)"), game_dir=STR("Override the game folder")),
         "required": ["map_name"]},
        lambda a: l4d.nav_build(a["map_name"], a.get("nav_cfg"), a.get("seeds"), a.get("analyze", True), a.get("game_dir")),
    ),
}


def _schema(props: dict) -> dict:
    props = dict(props)
    required = props.pop("required", [])
    schema = {"type": "object", "properties": props.get("properties", {})}
    if required:
        schema["required"] = required
    return schema


def _reply(id_, result=None, error=None) -> None:
    msg = {"jsonrpc": "2.0", "id": id_}
    if error is not None:
        msg["error"] = error
    else:
        msg["result"] = result
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def handle(req: dict) -> None:
    method, id_ = req.get("method"), req.get("id")
    if method == "initialize":
        _reply(id_, {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                     "serverInfo": {"name": "l4dmcp", "version": "0.1.0"}})
    elif method == "tools/list":
        _reply(id_, {"tools": [{"name": n, "description": d, "inputSchema": _schema(p)} for n, (d, p, _) in TOOLS.items()]})
    elif method == "tools/call":
        params = req.get("params", {})
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in TOOLS:
            _reply(id_, error={"code": -32602, "message": f"unknown tool {name}"})
            return
        try:
            out = TOOLS[name][2](args)
            _reply(id_, {"content": [{"type": "text", "text": json.dumps(out, indent=2)}], "isError": False})
        except Exception:  # report as a tool error, not a protocol error
            _reply(id_, {"content": [{"type": "text", "text": traceback.format_exc()}], "isError": True})
    elif method == "ping":
        _reply(id_, {})
    elif id_ is not None:
        _reply(id_, error={"code": -32601, "message": f"method not found: {method}"})
    # notifications (no id), such as notifications/initialized, need no reply


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if line:
            try:
                handle(json.loads(line))
            except json.JSONDecodeError:
                _reply(None, error={"code": -32700, "message": "parse error"})


if __name__ == "__main__":
    main()
