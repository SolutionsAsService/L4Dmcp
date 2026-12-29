# L4Dmcp

An MCP server for modding Left 4 Dead 2 maps, built from what we learned getting a procedurally generated campaign map to compile and run in the real game. It has no dependencies beyond Python 3.9+.

## Tools

| Tool | What it does |
|---|---|
| `l4d_find_install` | Finds L4D2 across Steam libraries, checks `vbsp`/`vvis`/`vrad`, warns about the wrong (Beta) tools |
| `l4d_validate_vmf` | Structural checks on a `.vmf` without the game: spawn, finale, duplicate ids, materials |
| `l4d_compile_map` | Runs `vbsp`, `vvis`, `vrad`, detects leaks, installs the `.bsp` into `left4dead2/maps` |
| `l4d_run_map` | Launches the game on a map for N seconds and returns the interesting console lines |
| `l4d_image_to_map` | Turns any picture or link into a playable `.vmf` (start, finale, supplies, preview) with L4D2MapGenerator |
| `l4d_install_addon` | Copies an addon `.vpk` into `left4dead2/addons`; `l4d_run_map` takes a `mode` to start it in that mutation |
| `l4d_read_console_log` | Reads `console.log` filtered to errors and map events |
| `l4d_generate_map` | Runs [L4D2MapGenerator](https://github.com/SolutionsAsService/L4D2MapGenerator) to produce a `.vmf` |
| `l4d_vpk_list` | Lists what is in a `.vpk` (an addon, or the game's split `pak01_dir.vpk`) without extracting |
| `l4d_vpk_extract` | Extracts matching files from a `.vpk` into a folder, CRC-checked, never outside it |
| `l4d_doom_levels` | Lists the levels in a Doom, Doom II or Freedoom `.wad` |
| `l4d_doom_to_vmf` | Converts one Doom level to a `.vmf`: BSP floors and walls, retail materials, survivor and item spawns, infected, crate stairs, nav script |
| `l4d_doom_build` | Doom level to playable L4D2 map in one call: convert, compile, fall back to open-air and simplified geometry when vbsp refuses, install the `.bsp` and nav script; with `nav` it also builds the nav mesh |
| `l4d_doom_campaign` | Build a whole Doom campaign (ep1, ep2, ep3 from Freedoom): five maps in a row with level changes, a Director that ramps the infected map by map, a radio finale with waves and an escape, nav meshes, and a Campaign menu entry (`python -m l4dmcp.campaign ep1 <levels> --out <dir> [--verify]`). Opens the game for the nav pass |
| `l4d_nav_build` | Build and save the nav mesh of an installed map unattended (also `python -m l4dmcp.nav <map>`): launches the game, marks walkable seeds, runs `nav_generate_incremental` and `nav_analyze`, saves the `.nav`. Opens the game for a minute or two |

`l4d_run_map` opens a real game window on your desktop for the duration.

## Use it

Add to your MCP client config (for Claude Code, `.mcp.json`):

```json
{
  "mcpServers": {
    "l4d": { "command": "python", "args": ["-m", "l4dmcp.server"], "cwd": "<path to this repo>" }
  }
}
```

Set `L4D2_DIR` if your game is somewhere Steam's library list does not reveal.

## Before you start

You need the **Left 4 Dead 2 Authoring Tools** (Steam app 563) installed on the same Steam library as the game. Read [docs/learnings.md](docs/learnings.md) first: it saves a day of dead ends, such as the Beta tools that crash on start.

## Test

```
python -m unittest discover tests
```

The tests need no game install.

## Site

`site/` is a static, multi-page site that explains the server. It is committed already built, so it deploys on Shadw or Vercel with no build step. To rebuild after editing `_src/`, run `python _src/build_site.py` then `python _src/check_site.py`.
