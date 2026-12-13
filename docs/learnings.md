# What we learned

Everything here was observed on Windows 10 with the Steam build of L4D2 (build 10097) in December 2026, compiling maps made by [L4D2MapGenerator](https://github.com/SolutionsAsService/L4D2MapGenerator).

## Toolchain

- **Install the right tools.** "Left 4 Dead 2 Authoring Tools" is Steam app 563 (`steam://install/563`). It puts `vbsp.exe`, `vvis.exe`, `vrad.exe` and `hammer.exe` into the game's own `bin` folder, so it has to be installed on the same Steam library as the game. A library that is full blocks it.
- **Do not use the Beta tools.** "Left 4 Dead 2 Beta Authoring Tools" (app 223540) installs a 2017 `vbsp.exe` into a separate `Left 4 Dead 2 Beta` folder with no engine DLLs. With no DLLs it exits with `0xC0000135`. With the current game's DLLs copied beside it, it crashes with `0xC0000005` before reading the input file, even when the file does not exist. The Beta "Win32 Dedicated Server" (app 227040) does not supply the DLLs either.
- **Run the tools from the game's `bin` folder** with `-game <game>\left4dead2`. `vbsp -game <dir> map.vmf`, then `vvis -game <dir> [-fast] map`, then `vrad -game <dir> [-fast] [-final] map` (no extension for the last two). Outputs land beside the `.vmf`.
- **Copy the `.bsp` to `left4dead2\maps\`.** Then `map <name>` in the console loads it.
- A clean `vbsp` run prints `Cannot build Physics2 data`. That is normal.
- A leak shows as `**** leaked ****` in the `vbsp` output. Without a sealed map, `vvis` has nothing to do and `vrad` lights nothing.

## Seeing what the game thinks

- Launch with `-condebug` and read `left4dead2\console.log`. Most of it is noise (`SCRIPT PERF WARNING`, missing fonts, cheat cvars). A map that loads shows `Host_NewGame on map <name>`.
- `Map <name> missing stringtable dictionary, don't ship this way!!!` is harmless for local maps.
- The game says `The nav mesh needs a full nav_analyze` for any map without a `.nav` file.
- `left4dead2.exe -dedicated` does not start a server on the current build. Use the client with `+sv_lan 1 +map <name>` for load tests.

## Nav meshes

L4D2 needs a nav mesh for infected and bots to work. Generate it in game: `sv_cheats 1`, `exec <nav script>`, press numpad `+` repeatedly to step the script through the marker positions, then `nav_analyze`. L4D2MapGenerator writes the script (`--cfgfile`). The `.cfg` must be inside `left4dead2\cfg` for `exec` to find it.

## Generated maps

- Dev textures (`DEV/DEV_MEASUREGENERIC01B`, `DEV/DEV_MEASUREWALL01D`) render as flat white or grey tiles. That is expected, not a bug. Themed materials are the next step.
- Walls, floors and doors from a generated `corridor` map were walkable end to end in game.
- The finale tile has markers and a spawn only. A real finale needs `trigger_finale`, a rescue vehicle and the Director script.
- `DEV/DEV_BLENDMEASURE` sides are open-portal markers that `vbsp` turns into a displacement patch. A couple of them are normal.

## Open questions

- Whether every tile set compiles, not only `corridor`.
- Which retail materials and props can safely replace dev textures.
- A working `trigger_finale` and rescue vehicle built from generated geometry.
