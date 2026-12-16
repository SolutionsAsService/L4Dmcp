"""Build a Doom campaign for Left 4 Dead 2: several maps in a row, each harder than the last, ending in a radio finale.

Each map is converted from a Doom level with its exit turned into a level change to the next map (the last one gets a
radio finale with an escape vehicle), gets a Director script that ramps the infected up, and gets a nav mesh. A mission
file puts the campaign in the game's Campaign menu. Everything lands under left4dead2/ (maps/doom/ is the usual junction
to a big drive).

    python -m l4dmcp.campaign ep1 H:/L4D2-sources/freedoom/levels --out H:/L4D2-doom/campaigns
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

from . import doom_batch, l4d, nav

CAMPAIGNS = {
    "ep1": {"title": "Knee-Deep in the Dead", "levels": ["e1m1", "e1m2", "e1m3", "e1m4", "e1m8"],
            "blurb": "Five Freedoom levels from the first episode: out of the base, through the toxic plant, to the last stand."},
    "ep2": {"title": "The Shores of Hell", "levels": ["e2m1", "e2m2", "e2m3", "e2m4", "e2m8"],
            "blurb": "Five Freedoom levels from the second episode, harder than the first."},
    "ep3": {"title": "Inferno", "levels": ["e3m1", "e3m2", "e3m3", "e3m4", "e3m8"],
            "blurb": "Five Freedoom levels from the third episode, the worst of it."},
    "ep4": {"title": "Hell on Earth", "levels": ["map01", "map02", "map03", "map05", "map08"],
            "blurb": "Five Freedoom Phase 2 levels: the city above ground, built tight and mean."},
}


def map_name(key: str, level: str) -> str:
    return f"doom/{key}_{level}"


def ramp(i: int, n: int) -> dict:
    """Director settings for map i of n (1-based): a straight climb from a light first map to a hard last one."""
    r = (i - 1) / max(1, n - 1)
    return {"common": round(14 + 18 * r), "mega": round(18 + 22 * r), "mobmin": round(8 + 10 * r), "mobmax": round(14 + 16 * r),
            "mobmint": round(100 - 55 * r), "mobmaxt": round(160 - 70 * r), "maxsp": 2 + round(3 * r), "dom": 1 + round(2 * r),
            "resp": round(50 - 25 * r), "tank": 0 if i < n - 1 else 1, "witch": 1 if i >= 2 else 0}


def ramp_script(key: str, i: int, n: int, next_map: str = "") -> str:
    p = ramp(i, n)
    return f"""// Doom campaign {key}, map {i} of {n}: Director settings. Written by l4dmcp.campaign.
printl("DOOMRAMP {key} map {i} of {n}")
DirectorOptions <-
{{
	CommonLimit = {p['common']}
	MegaMobSize = {p['mega']}
	MobMinSize = {p['mobmin']}
	MobMaxSize = {p['mobmax']}
	MobSpawnMinTime = {p['mobmint']}
	MobSpawnMaxTime = {p['mobmaxt']}
	MaxSpecials = {p['maxsp']}
	DominatorLimit = {p['dom']}
	SpecialRespawnInterval = {p['resp']}
	TankLimit = {p['tank']}
	WitchLimit = {p['witch']}
	ProhibitBosses = false
}}
// the Director reads its own table, not the one in this script's scope, and it starts after this script has run:
// copy the settings across now, again when its game starts (the map's info_director calls this) and once more after a delay
function DoomApply()
{{
	foreach (k, v in DirectorOptions)
		DirectorScript.DirectorOptions[k] <- v
	printl("DOOMRAMP applied common=" + DirectorScript.DirectorOptions.CommonLimit)
}}
DoomApply()
EntFire("doom_ramp", "CallScriptFunction", "DoomApply", 8)
function DoomExitTouch() {{ printl("DOOMEXIT one touched the exit") }}
NEXT_MAP <- "{next_map}"
function DoomExitTeam()
{{
	printl("DOOMEXIT whole team in the exit, door closing")
	// the game's own level change (info_changelevel plus the checkpoint door) does not fire on every map, so after a
	// grace period change the level from here: the team is in the exit and the door is shut
	EntFire("doom_ramp", "CallScriptFunction", "DoomExitGo", 6)
}}
// carry the survivors' health and gear to the next map (a script level change does not do it by itself)
function DoomSave()
{{
	local t = {{}}
	local p = null
	while ((p = Entities.FindByClassname(p, "player")) != null)
	{{
		if (!p.IsValid() || p.GetZombieType() != 9) continue
		local gear = {{}}
		local inv = {{}}
		GetInvTable(p, inv)
		foreach (slot, ent in inv)
			if (ent != null && ent.IsValid()) gear[slot] <- ent.GetClassname()
		t[p.GetPlayerName()] <- {{ hp = p.GetHealth(), gear = gear }}
	}}
	SaveTable("doom_carry", t)
	printl("DOOMCARRY saved " + t.len() + " survivors")
}}
DONE <- {{}}
function DoomRestore()
{{
	local t = {{}}
	RestoreTable("doom_carry", t)
	if (t.len() == 0) return
	local p = null
	local n = 0
	local gave = 0
	while ((p = Entities.FindByClassname(p, "player")) != null)
	{{
		if (!p.IsValid() || p.GetZombieType() != 9) continue
		local name = p.GetPlayerName()
		if (name in DONE || !(name in t)) continue
		local inv = {{}}
		GetInvTable(p, inv)
		foreach (slot, cls in t[name].gear)
		{{
			if (slot in inv && inv[slot] != null) continue  // already holds something there (the map's starting pistol)
			p.GiveItem(cls.slice(7))  // "weapon_rifle" -> "rifle"
			gave++
		}}
		if (t[name].hp > 0 && t[name].hp < p.GetHealth()) p.SetHealth(t[name].hp)
		DONE[name] <- true
		n++
	}}
	if (n > 0) printl("DOOMCARRY restored " + n + " survivors, gave " + gave + " items")
}}
EntFire("doom_ramp", "CallScriptFunction", "DoomRestore", 12)
EntFire("doom_ramp", "CallScriptFunction", "DoomRestore", 30)
function DoomExitGo()
{{
	if (NEXT_MAP != "")
	{{
		DoomSave()
		printl("DOOMEXIT changing level to " + NEXT_MAP)
		SendToServerConsole("changelevel " + NEXT_MAP)
	}}
}}
function DoomFin(n)
{{
	printl("DOOMFINALE step " + n)
}}
"""


FINALE_SCRIPT = """// The Doom finale: waves, tanks and pauses, then the vehicle arrives. Written by l4dmcp.campaign.
PANIC <- 0
TANK <- 1
DELAY <- 2

DirectorOptions <-
{
	A_CustomFinale_StageCount = 9

	A_CustomFinale1 = PANIC
	A_CustomFinaleValue1 = 1
	A_CustomFinale2 = DELAY
	A_CustomFinaleValue2 = 12
	A_CustomFinale3 = PANIC
	A_CustomFinaleValue3 = 1
	A_CustomFinale4 = TANK
	A_CustomFinaleValue4 = 1
	A_CustomFinale5 = DELAY
	A_CustomFinaleValue5 = 10
	A_CustomFinale6 = PANIC
	A_CustomFinaleValue6 = 2
	A_CustomFinale7 = TANK
	A_CustomFinaleValue7 = 2
	A_CustomFinale8 = DELAY
	A_CustomFinaleValue8 = 15
	A_CustomFinale9 = PANIC
	A_CustomFinaleValue9 = 2

	CommonLimit = 30
	MegaMobSize = 40
	MaxSpecials = 6
	DominatorLimit = 3
	SpecialRespawnInterval = 20
	TankLimit = 2
	WitchLimit = 0
	ProhibitBosses = false
}
"""


def mission_text(key: str, spec: dict) -> str:
    maps = "".join(f'\t\t\t"{i}"\n\t\t\t{{\n\t\t\t\t"Map" "{map_name(key, lv)}"\n\t\t\t\t"DisplayName" "{lv.upper()}"\n\t\t\t\t"Image" "maps/doom_{key}"\n\t\t\t}}\n\n'
                   for i, lv in enumerate(spec["levels"], 1))
    return f'''"mission"
{{
	"Name"		"Doom{key.upper()}"
	"Version"	"1"
	"Author"	"SolutionsAsService"
	"Website"	"https://github.com/SolutionsAsService/L4Dmcp"

	"Image"		"maps/doom_{key}"
	"DisplayTitle"	"Doom: {spec["title"]}"
	"Description"	"{spec["blurb"]}"

	"modes"
	{{
		"coop"
		{{
{maps}		}}
	}}
}}
'''


ART = {"ep1": ((120, 255, 90), (40, 12, 8)), "ep2": ((255, 120, 70), (50, 8, 8)), "ep3": ((200, 110, 255), (30, 8, 28)), "ep4": ((255, 220, 70), (34, 22, 6))}


def vtf_bgra(width: int, height: int, rgba: bytes) -> bytes:
    """A minimal uncompressed VTF 7.2 (BGRA8888, one mip level, no thumbnail) for the Campaign menu card."""
    import struct
    px = bytearray(len(rgba))
    for i in range(0, len(rgba), 4):
        px[i], px[i + 1], px[i + 2], px[i + 3] = rgba[i + 2], rgba[i + 1], rgba[i], rgba[i + 3]
    head = struct.pack("<4sIIIHHIHH4s3f4sfIBIBBH", b"VTF\0", 7, 2, 80, width, height, 0x2000 | 0x100 | 0x200 | 0x4 | 0x8, 1, 0, b"\0" * 4,
                       0.5, 0.5, 0.5, b"\0" * 4, 1.0, 12, 1, 0xFFFFFFFF, 0, 0, 1)
    return head.ljust(80, b"\0") + bytes(px)


def menu_art(key: str, spec: dict, content: Path) -> list[str]:
    """The card shown in the Campaign menu: the game looks for materials/vgui/maps/<Image>.vmt."""
    from PIL import Image, ImageDraw, ImageFont
    accent, ground = ART.get(key, ART["ep1"])
    w, h = 256, 128
    im = Image.new("RGBA", (w, h), ground + (255,))
    d = ImageDraw.Draw(im)
    for y in range(h):  # a dark fade from the top, a blood-red glow along the bottom
        t = y / (h - 1)
        d.line([(0, y), (w, y)], fill=(int(ground[0] + 90 * t * t), int(ground[1] * (1 - t)), int(ground[2] * (1 - t)), 255))
    grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))  # a grid of floor tiles in perspective, blended in behind the text
    gd = ImageDraw.Draw(grid)
    for x in range(-w, 2 * w, 16):
        gd.line([(w / 2 + (x - w / 2) * 0.15, h * 0.66), (x, h)], fill=accent + (48,))
    for y in range(84, h, 9):
        gd.line([(0, y), (w, y)], fill=accent + (34,))
    im = Image.alpha_composite(im, grid)
    d = ImageDraw.Draw(im)
    big, small = ImageFont.load_default(size=58), ImageFont.load_default(size=15)
    d.text((w / 2 + 3, 40 + 3), "DOOM", font=big, fill=(0, 0, 0, 255), anchor="mm")
    d.text((w / 2, 40), "DOOM", font=big, fill=accent + (255,), anchor="mm")
    d.rectangle([(16, 76), (w - 16, 78)], fill=accent + (255,))
    d.text((w / 2, 95), spec["title"].upper(), font=small, fill=(235, 235, 225, 255), anchor="mm")
    d.text((w / 2, 116), f"{len(spec['levels'])} MAPS", font=ImageFont.load_default(size=11), fill=accent + (255,), anchor="mm")
    out = content / "materials" / "vgui" / "maps"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"doom_{key}.vtf").write_bytes(vtf_bgra(w, h, im.tobytes()))
    (out / f"doom_{key}.vmt").write_text('UnlitGeneric\n{\n$baseTexture "vgui\\maps\\doom_%s"\n$translucent 1\n$ignorez 1\n$vertexcolor 1\n$vertexalpha 1\n}\n' % key)
    return [str(out / f"doom_{key}.vtf"), str(out / f"doom_{key}.vmt")]


def write_support_files(key: str, content: Path) -> list[str]:
    spec = CAMPAIGNS[key]
    n = len(spec["levels"])
    vs = content / "scripts" / "vscripts"
    ms = content / "missions"
    vs.mkdir(parents=True, exist_ok=True)
    ms.mkdir(parents=True, exist_ok=True)
    written = []
    for i in range(1, n + 1):
        f = vs / f"doom_{key}_{i}.nut"
        f.write_text(ramp_script(key, i, n, map_name(key, spec["levels"][i]) if i < n else ""))
        written.append(str(f))
    (vs / "doom_finale.nut").write_text(FINALE_SCRIPT)
    written.append(str(vs / "doom_finale.nut"))
    last = map_name(key, spec["levels"][-1])  # the Director also looks for <map name>_finale.nut
    fin = vs / (last + "_finale.nut")
    fin.parent.mkdir(parents=True, exist_ok=True)
    fin.write_text(FINALE_SCRIPT)
    written.append(str(fin))
    try:
        written += menu_art(key, spec, content)
    except Exception as e:  # the art is a nicety: a missing Pillow must not stop a campaign build
        print("menu art skipped:", e)
    mf = ms / f"doom_{key}.txt"
    mf.write_text(mission_text(key, spec))
    written.append(str(mf))
    return written


def level_campaign(key: str, i: int, n: int, levels: list[str]) -> dict:
    last = i == n
    return {"index": i, "total": n, "finale": last, "ramp": f"doom_{key}_{i}", "finale_script": "doom_finale",
            "lm_in": f"{key}_lm{i - 1}" if i > 1 else None, "lm_out": None if last else f"{key}_lm{i}",
            "next_map": None if last else map_name(key, levels[i])}


def build(key: str, levels_dir: str, out: str, game_dir: str | None = None, skip_nav: bool = False, brightness: float = 1.0,
          force: bool = False, only: list[str] | None = None) -> dict:
    spec = CAMPAIGNS[key]
    levels = spec["levels"]
    n = len(levels)
    inst = l4d.find_install(game_dir)
    content = Path(inst["cfg_dir"]).parent
    outp = Path(out) / key
    work = outp / "build"
    work.mkdir(parents=True, exist_ok=True)
    log = outp / "results.jsonl"
    prior: dict[str, dict] = {}
    if log.exists():
        for ln in log.read_text().splitlines():
            r = json.loads(ln)
            prior[r["level"]] = {**prior.get(r["level"], {}), **r}

    def record(r: dict) -> None:
        with log.open("a") as f:
            f.write(json.dumps(r) + "\n")
        prior[r["level"]] = {**prior.get(r["level"], {}), **r}
        print(r["level"], "ok" if r.get("ok") else "FAIL", r.get("mode", ""), r.get("areas", ""), flush=True)

    write_support_files(key, content)
    wad_dir = Path(levels_dir)
    for i, lv in enumerate(levels, 1):
        name = f"{key}_{lv}"
        if (only and lv not in only) or (prior.get(name, {}).get("compiled") and not force):
            continue
        c = doom_batch.compile_level(wad_dir / f"{lv}.wad", work, brightness, game_dir, name=name,
                                     campaign=level_campaign(key, i, n, levels))
        record({**c, "stage": "compile"})
    if not skip_nav:
        ch = nav.Channel(game_dir, None, True)
        ch.start()
        try:
            if not ch.wait_ready(300):
                raise RuntimeError("the game's console never came up")
            for lv in levels:
                name = f"{key}_{lv}"
                c = prior.get(name, {})
                if not c.get("compiled") or (c.get("areas") or 0) >= 50 and not force:
                    continue
                mapn = map_name(key, lv)
                navfile = ch.content / "maps" / f"{mapn}.nav"
                if navfile.exists():
                    navfile.unlink()
                loaded = False
                for _ in range(2):
                    mark = len(ch.text())
                    ch.send([f"map {mapn}"], 30)
                    if ch.wait_for(r"Host_NewGame on map " + re.escape(mapn), 300, mark):
                        loaded = True
                        break
                if not loaded:
                    record({"level": name, "ok": False, "error": "map did not load"})
                    ch.stop(); ch.start(); ch.wait_ready(300)
                    continue
                time.sleep(10)
                res = nav.nav_steps(ch, nav.seeds_from_cfg(c["cfg"]))
                if lv == levels[-1] and res["areas_log"]:
                    # the Director only runs a finale where the nav mesh has FINALE areas, and it spawns the waves out of
                    # sight of the survivors, so the whole mesh is tagged. The mesh comes in separate connected pieces:
                    # flood-select from every seed, then mark.
                    ch.send(["nav_edit 1", "nav_clear_selected_set"], 30)
                    for sx_, sy_, sz_ in nav.seeds_from_cfg(c["cfg"]):
                        ch.send([f"setpos {sx_} {sy_} {sz_}", "setang 90 0 0"], 30)
                        time.sleep(1.5)
                        ch.send(["nav_flood_select"], 30)
                        time.sleep(1.5)
                    ch.send(["mark finale"], 30)
                    time.sleep(1)
                    ch.send(["nav_save"], 30)
                    time.sleep(3)
                    res["steps"].append("finale area marked")
                info = nav.nav_info(navfile)
                record({"level": name, "ok": bool(res["areas_log"]) and bool(info.get("analyzed")), "steps": res["steps"],
                        "areas": res["areas_log"], "analyzed": info.get("analyzed")})
        finally:
            ch.stop()
    ok = all(prior.get(f"{key}_{lv}", {}).get("compiled") and (skip_nav or (prior[f"{key}_{lv}"].get("areas") or 0) >= 50) for lv in levels)
    return {"campaign": key, "title": spec["title"], "maps": [map_name(key, lv) for lv in levels], "ok": ok,
            "mission": str(content / "missions" / f"doom_{key}.txt")}


PROBE_SCRIPT = """local common = 0
local e = null
while ((e = Entities.FindByClassname(e, "infected")) != null) common++
local special = 0
local p = null
while ((p = Entities.FindByClassname(p, "player")) != null)
	if (p.IsValid() && p.GetZombieType() != 9) special++
printl("DOOMPROBE common=" + common + " special=" + special)
"""


def verify(key: str, out: str, game_dir: str | None = None, finale_wait: int = 120, finale_only: bool = False,
           min_peak: int = 8, start: int = 1, max_minutes: int = 25) -> dict:
    """Play a built campaign through in the game, unattended: walk the survivors into each map's exit and check the game
    changes level, that the Director script sets the ramp on each map, and that the finale starts and spawns waves.
    The finale is sampled for the whole window and judged on its peak infected count (min_peak), not on the first sighting.
    finale_only loads the last map directly and checks just the finale."""
    spec = CAMPAIGNS[key]
    levels = spec["levels"]
    n = len(levels)
    first = n if finale_only else max(1, start)
    exits = {}
    for ln in (Path(out) / key / "results.jsonl").read_text().splitlines():
        r = json.loads(ln)
        if (r.get("convert") or {}).get("exit"):
            exits[r["level"]] = r["convert"]["exit"]
    ch = nav.Channel(game_dir, map_name(key, levels[first - 1]), True)
    ch.max_seconds = max_minutes * 60
    vs = ch.content / "scripts" / "vscripts"
    (vs / "doom_probe.nut").write_text(PROBE_SCRIPT)
    res: list[dict] = []
    ch.start()
    try:
        if not ch.wait_for(r"Host_NewGame on map", 300):
            return {"ok": False, "error": "the first map did not load", "maps": res}
        time.sleep(12)
        ch.wait_ready(120)
        mark = 0
        for i, lv in list(enumerate(levels, 1))[first - 1:]:
            row: dict = {"map": map_name(key, lv)}
            want = ramp(i, n)["common"]
            row["ramp_ok"] = bool(ch.wait_for(rf"DOOMRAMP applied common={want}\b", 60, mark))
            if i > 1:
                row["carry_ok"] = bool(ch.wait_for(r"DOOMCARRY restored [1-9]", 60, mark))
            ch.send(["sv_cheats 1", "director_start"], 30)
            time.sleep(4)  # let the survivors settle before moving them
            ex = exits.get(f"{key}_{lv}")
            if i < n and ex:
                (vs / "doom_vtele.nut").write_text(
                    'local p = null\nlocal n = 0\nwhile ((p = Entities.FindByClassname(p, "player")) != null)\n'
                    f'\tif (p.IsValid() && p.GetZombieType() == 9) {{ p.SetOrigin(Vector({ex["x"]} + (n % 2) * 24 - 12, {ex["y"]} + (n / 2) * 24, {ex["z"] + 4})); n++ }}\n')
                mark = len(ch.text())
                time.sleep(8 if i == 1 else 20)  # after a level change the bots take a while to join
                row["level_change_ok"] = False
                t_try = time.time()
                for _try in range(4):  # move the team into the exit; if a bot joined late, move them again
                    ch.send(["script_execute doom_vtele"], 30)
                    if ch.wait_for(r"Host_Changelevel", 40, mark):
                        row["level_change_ok"] = True
                        break
                if not row["level_change_ok"]:  # a heavy map can be slow to act on the exit: give it one more wait
                    row["level_change_ok"] = bool(ch.wait_for(r"Host_Changelevel", 120, mark))
                row["change_seconds"] = round(time.time() - t_try)
                if not row["level_change_ok"]:
                    res.append(row)
                    break
                time.sleep(8)
            elif i == n:
                mark = len(ch.text())
                ch.send(["warp_all_survivors_to_finale"], 30)
                time.sleep(3)
                ch.send(["ent_fire doom_finale ForceFinaleStart"], 30)
                row["finale_started"] = bool(ch.wait_for(r"DOOMFINALE step 1", 40, mark))
                series, t0 = [], time.time()
                while time.time() - t0 < finale_wait:
                    time.sleep(6)
                    m2 = len(ch.text())
                    ch.send(["script_execute doom_probe"], 30)
                    time.sleep(1.5)
                    found = re.findall(r"DOOMPROBE common=(\d+) special=(\d+)", ch.text()[m2:])
                    if found:
                        series.append(int(found[-1][0]) + int(found[-1][1]))
                row["finale_series"] = series
                row["finale_spawns"] = max(series, default=0)  # the peak over the whole window
            res.append(row)
        ok = len(res) == n - first + 1 and all(r.get("ramp_ok") and r.get("level_change_ok", True) and r.get("carry_ok", True) for r in res) and \
            res[-1].get("finale_started") and res[-1].get("finale_spawns", 0) >= min_peak
        return {"ok": bool(ok), "campaign": key, "maps": res}
    finally:
        ch.stop()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("campaign", choices=sorted(CAMPAIGNS))
    ap.add_argument("levels_dir", help="folder of single-level .wad files (for example freedoom/levels)")
    ap.add_argument("--out", required=True, help="working folder for builds and results (use a big drive)")
    ap.add_argument("--skip-nav", action="store_true", help="compile only (no game window)")
    ap.add_argument("--brightness", type=float, default=1.0)
    ap.add_argument("--force", action="store_true", help="rebuild even maps already built")
    ap.add_argument("--verify", action="store_true", help="after building (or instead, if all is built), play the campaign through in the game and report")
    ap.add_argument("--only", help="comma-separated levels to (re)build, e.g. e1m8")
    ap.add_argument("--finale-only", action="store_true", help="with --verify: load the last map and check only the finale")
    ap.add_argument("--min-peak", type=int, default=8, help="with --verify: infected the finale must reach at its peak")
    ap.add_argument("--start", type=int, default=1, help="with --verify: first map to play (1 to 5)")
    ap.add_argument("--max-minutes", type=int, default=25, help="with --verify: hard cap on the game session")
    ap.add_argument("--game-dir")
    a = ap.parse_args(argv)
    r = build(a.campaign, a.levels_dir, a.out, a.game_dir, a.skip_nav, a.brightness, a.force, a.only.split(",") if a.only else None)
    print(json.dumps(r, indent=2))
    if a.verify and r["ok"]:
        v = verify(a.campaign, a.out, a.game_dir, finale_only=a.finale_only, min_peak=a.min_peak,
                   start=a.start, max_minutes=a.max_minutes)
        print(json.dumps(v, indent=2))
        return 0 if v["ok"] else 1
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
