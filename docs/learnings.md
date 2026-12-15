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

## Doom levels (doom2vmf)

- **Use the BSP, not the sectors.** A Doom level's subsectors are already convex, so floors and ceilings come from walking the NODES tree and clipping each leaf by its own segs. Sectors themselves can be concave with holes.
- **Seal with slabs.** A base slab under everything, a lid over everything and wall slabs pushed outward from one-sided linedefs. Add a perimeter wall too: a gap in a thin wall then opens into a sealed pocket instead of leaking the whole map.
- **vbsp has a face limit.** `Too many t-junctions to fix up ... max 65536 indices` kills big levels. What helps, in order: floors and ceilings as `func_detail`; merging neighbouring convex pieces that share a height and material; open-air mode with no ceilings; raising the merge tolerance and dropping tiny pieces. Of 68 Freedoom levels, 59 compile indoors, 7 need open-air and 2 need open-air plus simplifying.
- **Scale the heights.** Doom's 24-unit steps times 0.75 are L4D2's 18. Give every room at least 112 units of headroom. Closed doors (ceiling at floor) become open doorways.
- **Ledges.** L4D2 jumps about 40 units, so any higher ledge gets crate stairs on its low side (each step at most 34 high).
- **Lighting.** L4D2 light entities are far hotter than Doom's light levels. Brightness 30 to 85 with `_fifty_percent_distance 220` and `_zero_percent_distance 720` looks right; the first version at 120 to 260 was blinding. Big sectors need several lights.
- **Nav mesh from a script.** Stand over a few walkable spots looking straight down (`setpos x y z; setang 90 0 0`), run `nav_mark_walkable` on each, then `nav_generate_incremental`, `nav_analyze`, `nav_save`. Each console step needs an engine frame, so the script binds numpad `+` to the next step. The seeds flood-fill, so ten are enough.
- **Infected.** Common infected placed directly (`infected`) wait for the survivors and chase once they see them. Specials and tanks go through `info_zombie_spawn` with a `population`. None of them move without a nav mesh.
- **Only one game at a time.** A second launch shows "Only one instance of the game can be running at one time". If the game is already open, type `map <name>` in its console instead of launching it again.

## Driving the game without key presses (nav.py)

- **You cannot send console commands to a running game, but it will re-read a file.** Start it with `+exec l4dmcp_pump`, where the cfg holds `alias l4dmcp_loop "exec l4dmcp_feed; wait 20; l4dmcp_loop"` and `l4dmcp_loop`. The driver rewrites `cfg/l4dmcp_feed.cfg` with a batch of commands ending in `echo <unique tag>`, then watches `console.log` for the tag. `wait` works from a config in this build. No key presses, no window focus.
- **A batch runs several times before the driver clears the file.** The pump re-reads every 20 frames, so keep batches idempotent (`setpos`, `nav_mark_walkable` and similar are).
- **Nav build, unattended:** `sv_cheats 1`, `z_debug 1`, `director_stop`, `nb_delete_all`, `nav_edit 1`; per seed `setpos x y z`, `setang 90 0 0`, pause a second, `nav_mark_walkable`; then `nav_generate_incremental` (E1M1 finished in about 9 s: "Generation complete!"), then `nav_analyze`, then `nav_save`. Each seed needs its own batch so the move lands before the mark.
- **Result.** E1M1 gave 2,553 areas and MAP12 gave 4,702, both analysed. The area count is read from the .nav file two bytes after the place name; it matches the game's "Selected N areas" line.
- **A semicolon ends a console command**, so VScript one-liners with `;` break. Put the script in `scripts/vscripts/<name>.nut` and run it with `script_execute <name>`.
- **`z_spawn_old zombie` fails on these maps** ("Couldn't find a zombie Spawn position in 5 tries"): its spawn rules want hidden, out-of-sight spots. Place `infected` entities in the map instead.
- **Not proven:** an infected chasing a human player across the mesh. Survivor bots do walk it.

## Batch nav lessons (68 Freedoom levels)
- **A command batch must run exactly once.** The pump re-reads the feed every few frames, so a plain batch can run several times before it is cleared. `nav_generate_incremental` run twice overwrote a good mesh with an empty one ("Selected 0 areas"). Fix: store each batch in an alias that rebinds itself to a no-op when it runs.
- **Analysis ends with "Finding light intensity...DONE" then "Navigation map ... saved."** There is no map reload. Waiting for a reload hangs forever.
- **Trust the game's "Selected N areas" line**, not a parse of the .nav header, which varies with the place table.
- **Do not compile while the game builds a mesh.** Background `vbsp`/`vrad` slows the game's frames and the seed timing breaks: 9 of the first 20 levels came out empty, while E2M1 gave 1,759 analysed areas when run alone. Compile everything first, then run the nav pass alone. The driver also retries once with slower pacing when a mesh is empty.
- **First command after a map change can be lost** while a big map is still loading; retry it.
- **Result of the full run:** all 68 Freedoom levels compile (59 indoor, 7 open-air, 2 simplified) and all 68 have an analysed nav mesh (about 500 to 4,800 areas each). A mesh with only a handful of areas (E3M2 gave 2) means the seeds were marked before the game settled: the driver now retries when fewer than 50 areas come back, and the batch treats such a level as not done.

## Campaigns: transitions, the Director ramp and the finale (`l4dmcp/campaign.py`)
Everything here was measured in the game, not read from documentation.
- **Mission file.** `left4dead2/missions/<name>.txt` with `Name`, `Version`, `Author`, `DisplayTitle`, `Description`, `Image` and `modes > coop > "1".."n" > Map`. The map names can sit in a subfolder (`doom/ep1_e1m1`). The Campaign menu card is `materials/vgui/maps/<Image>.vmt` plus a `.vtf`; an uncompressed BGRA8888 VTF with one mip level is accepted (written by `campaign.menu_art`, which needs Pillow).
- **Level change.** An `info_changelevel` brush (`map`, `landmark`) around the exit, an `info_landmark` of the same name in both maps, and a `prop_door_rotating_checkpoint` with a `trigger_multiple` (`entireteam 2`) that closes it. With every survivor inside the brush and the door shut the game runs `Host_Changelevel`. Without the door, standing in the brush does nothing (tested with all four survivors inside for 90 seconds). `Director.IsAnySurvivorInExitCheckpoint()` reports whether the brush counts.
- **A map script cannot reach the Director by itself.** A `logic_script` runs its file in its own scope, so a `DirectorOptions` table there is ignored. Copy the keys into the Director's table: `foreach (k, v in DirectorOptions) DirectorScript.DirectorOptions[k] <- v`. Do it at load, again from the `info_director`'s `OnGameplayStart` output (the Director resets it), and once more on a delay. Measured: with `CommonLimit 4` a panic event produced exactly 4 common infected, against 30 with the default.
- **Finale.** `trigger_finale` (type 2, custom) with `FinaleEscapeStarted` to a hidden vehicle and an escape `trigger_multiple` (`entireteam 2`, starts disabled) whose `OnEntireTeamStartTouch` calls `FinaleEscapeFinished`. The Director takes the stages from `A_CustomFinaleN` keys in the finale script (PANIC 0, TANK 1, DELAY 2); we ship the same script as `doom_finale.nut` and as `<map name>_finale.nut`.
- **The finale only starts where the nav mesh has FINALE areas.** Without them `ForceFinaleStart` does nothing (`Director.IsFinale()` stays false). Those are spawn attributes, not nav attributes: `nav_mark_attribute` only knows the generic ones (CROUCH, JUMP, STOP, ...). The spawn ones are set with the plain commands `mark finale`, `select_with_attribute`, `clear_attribute` and `wipe_attributes`. And the waves spawn out of sight of the survivors (`z_finale_spawn_safety_range`), so tag the whole mesh: `nav_flood_select` selects one connected piece, so select from every seed, then `mark finale`, then `nav_save`. Tagging only the 46 areas around the radio started the finale and then spawned nothing for ten minutes.
- **Testing helpers.** `warp_all_survivors_to_finale`, `director_short_finale 1`, `director_force_panic_event`, `ent_fire <name> <input>`. Count infected from a script file run with `script_execute`.
- **Models.** `models/props_misc/german_radio.mdl` (the FGD default) does not exist in L4D2; `models/props/terror/hamradio.mdl` does. `models/props_doors/checkpoint_door_01.mdl` is the exit door.
- **Result.** In one session the finale went wave after wave (32 commons, up to 7 specials at once), the escape started, the vehicle trigger enabled and `FinaleWon` fired. Map 1 to map 2 changed level and the ramp went from a common cap of 14 to 18.
- **Workshop addons load in test runs.** A `director_base_addon.nut` and `scriptedmode_addon.nut` from the user's subscribed addons run before our scripts, so the Director is not stock. Test on a clean profile if a result looks odd.

### Campaign level changes: do not rely on the engine's alone (measured on 15 maps)
- The native transition (`info_changelevel` plus a closed checkpoint door) fired on one map (`ep1_e1m1`) and not on `ep1_e1m2`, `ep2_e2m1` or `ep2_e2m2`, with the team standing in the volume for 60 to 90 seconds. Entity lumps, brush bounds, landmarks, nav attributes (CHECKPOINT cleared and saved) and the mission file were identical or ruled out; the cause was not found.
- What does work everywhere: the `trigger_multiple` with `entireteam 2` fires `OnEntireTeamStartTouch`, so the map script reacts to it: it prints, waits 6 seconds and calls `SendToServerConsole("changelevel <next map>")`. The cost: weapons and health do not carry over, because there is no landmark transition. `campaign.ramp_script` writes this as `DoomExitTeam` and `DoomExitGo`.
- A VMF connection value cannot contain double quotes (`RunScriptCode` with `printl("x")` makes `vbsp` stop with "unexpected symbol"); call a named function with `CallScriptFunction` instead. A failed compile leaves the previous `.bsp` in place, so check the compile result before testing.
- Teleporting survivors with `SetOrigin` only counts if they have settled: wait about 4 seconds after `director_start`, and after a level change about 20 (the bots join late). A 2 x 2 grid of 24 units, 4 units above the floor, keeps all four inside the trigger; a row of four left one outside.
- Result of `python -m l4dmcp.campaign <ep> <levels> --out <dir> --verify`, which plays a built campaign unattended: ep1, ep2 and ep3 all pass (every ramp applied, four level changes each, the finale started and spawned waves: 1, 12 and 14 infected seen at the first check). The finale was driven by `ForceFinaleStart` after `warp_all_survivors_to_finale`, not by a player using the radio.

## Judging a finale by its peak, not its first sample

`campaign --verify` used to stop sampling at the first nonzero infected count, so Episode 1's finale showed "1" while it was
really fine. It now samples the whole window (every 6 s for 120 s) and judges the peak (`--min-peak`, default 8).
Measured: ep1's finale series is 0, 21, 6, 2, 4, 29, 7, 4 ... with a peak of 29. Waves come in bursts, so one sample says little.
`--finale-only` loads the last map directly and checks only the finale (about 3 minutes instead of the whole playthrough).

## Carrying health and gear across a script level change

The script `changelevel` drops the survivors' gear. `DoomSave()` (run just before `changelevel`) stores each survivor's health
and inventory by name with `SaveTable("doom_carry", t)`; the next map's script calls `RestoreTable` at 12 s and 30 s (bots join late)
and `GiveItem`s into empty slots, lowering health to the saved value. Measured on ep2, all four changes: "saved 4 survivors",
"restored 4 survivors" every time (2, 2, 0 and 3 items given; the test bots rarely pick anything up). The table survives `changelevel`.
`--verify` now requires `DOOMCARRY restored` on every map after the first. Not measured: a human's weapon upgrades and temp health.
