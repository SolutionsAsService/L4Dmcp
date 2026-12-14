"""Turn a folder of Doom level WADs into playable L4D2 maps with nav meshes, unattended and resumable.

Maps are installed under left4dead2/maps/doom/ (make that a junction to a big drive if the game drive is full) and
load as `map doom/<level>`. One game session stays open and changes map between levels, while the next level compiles
in the background. Progress is appended to <out>/results.jsonl; a level already recorded as ok is skipped on rerun.
"""
from __future__ import annotations

import argparse
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import l4d, nav

LEVEL_RE = re.compile(r"^(e\dm\d|map\d\d)$", re.I)
MODES = [("indoor", dict(sky=False)),
         ("open-air", dict(sky=True)),
         ("open-air, simplified", dict(sky=True, merge_tol=0.03, min_area=900.0))]


def compile_level(wad: Path, work: Path, brightness: float, game_dir: str | None, name: str | None = None,
                  campaign: dict | None = None) -> dict:
    lvl = l4d.doom_levels(str(wad))["levels"][0]
    name = name or lvl.lower()
    vmf, cfg = work / f"{name}.vmf", work / f"{name}_nav.cfg"
    tried = []
    for label, opts in MODES:
        try:
            info = l4d.doom_to_vmf(str(wad), str(vmf), lvl, theme="concrete", brightness=brightness, nav_cfg=str(cfg), campaign=campaign, **opts)
        except Exception as e:  # a converter failure is a result, not a crash of the batch
            tried.append({"mode": label, "error": str(e)[:200]})
            continue
        res = l4d.compile_map(str(vmf), install=True, fast=True, name="doom/" + name, game_dir=game_dir)
        vb = res.get("stages", {}).get("vbsp", {})
        tried.append({"mode": label, "ok": res.get("ok"), "vbsp_exit": vb.get("exit"), "leak": bool(vb.get("leak"))})
        if res.get("ok") and not vb.get("leak"):
            return {"level": name, "compiled": True, "mode": label, "attempts": tried, "cfg": str(cfg), "convert": info}
    return {"level": name, "compiled": False, "attempts": tried}


def run(levels_dir: str, out: str, only: list[str] | None = None, skip_nav: bool = False, brightness: float = 1.0,
        game_dir: str | None = None) -> list[dict]:
    outp = Path(out)
    work = outp / "build"
    work.mkdir(parents=True, exist_ok=True)
    log = outp / "results.jsonl"
    done, compiled = set(), {}
    if log.exists():
        for ln in log.read_text().splitlines():
            r = json.loads(ln)
            if r.get("compiled"):
                compiled[r["level"]] = {k: r[k] for k in ("level", "compiled", "mode", "attempts", "cfg", "convert") if k in r}
            if ((r.get("areas") or 0) >= 50 if not skip_nav else r.get("compiled")):
                done.add(r["level"])
    wads = sorted(p for p in Path(levels_dir).glob("*.wad") if LEVEL_RE.match(p.stem))
    if only:
        wads = [p for p in wads if p.stem.lower() in {o.lower() for o in only}]
    wads = [p for p in wads if p.stem.lower() not in done]
    results: list[dict] = []
    lock = threading.Lock()

    def record(r: dict) -> None:
        with lock:
            with log.open("a") as f:
                f.write(json.dumps(r) + "\n")
        results.append(r)
        print(r["level"], "ok" if r.get("ok") else "FAIL", r.get("mode", ""), r.get("areas", ""), flush=True)

    ch = None if skip_nav else nav.Channel(game_dir, None, True)
    if ch:
        ch.start()
        if not ch.wait_ready(300):
            raise RuntimeError("the game's console never came up")
    try:
        with ThreadPoolExecutor(max_workers=1) as ex:
            def get(w: Path) -> dict:
                prior = compiled.get(w.stem.lower())
                if prior and Path(prior["cfg"]).exists() and (Path(l4d.find_install(game_dir)["maps_dir"]) / "doom" / f"{w.stem.lower()}.bsp").exists():
                    return prior  # already compiled and installed: only the nav pass is missing
                return compile_level(w, work, brightness, game_dir)
            futures = [(w, ex.submit(get, w)) for w in wads]
            for w, fut in futures:
                try:
                    c = fut.result()
                except Exception as e:
                    record({"level": w.stem.lower(), "ok": False, "error": f"compile crashed: {e}"[:300]})
                    continue
                if not c["compiled"] or skip_nav:
                    record({**c, "ok": bool(c["compiled"]) and skip_nav, "stage": "compile"})
                    continue
                name = c["level"]
                mapn = "doom/" + name
                navfile = ch.content / "maps" / f"{mapn}.nav"
                if navfile.exists():
                    navfile.unlink()
                try:
                    if not ch.alive():
                        ch.start()
                        ch.wait_ready(300)
                    loaded = False
                    for attempt in range(2):
                        mark = len(ch.text())
                        ch.send([f"map {mapn}"], 30)
                        if ch.wait_for(r"Host_NewGame on map " + re.escape(mapn), 300, mark):
                            loaded = True
                            break
                    if not loaded:
                        record({**c, "ok": False, "error": "map did not load"})
                        ch.stop()
                        continue
                    time.sleep(10)
                    res = nav.nav_steps(ch, nav.seeds_from_cfg(c["cfg"]))
                    info = nav.nav_info(navfile)
                    ok = bool(res["areas_log"]) and bool(info.get("analyzed"))
                    record({**c, "ok": ok, "steps": res["steps"], "areas": res["areas_log"], "analyzed": info.get("analyzed")})
                except Exception as e:
                    record({**c, "ok": False, "error": f"nav crashed: {e}"[:300]})
                    ch.stop()
    finally:
        if ch:
            ch.stop()
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("levels_dir", help="folder of single-level .wad files (for example freedoom/levels)")
    ap.add_argument("--out", required=True, help="working folder for builds and results.jsonl (use a big drive)")
    ap.add_argument("--only", help="comma-separated level names, e.g. e1m1,map01")
    ap.add_argument("--skip-nav", action="store_true", help="compile only")
    ap.add_argument("--brightness", type=float, default=1.0)
    ap.add_argument("--game-dir")
    a = ap.parse_args(argv)
    r = run(a.levels_dir, a.out, a.only.split(",") if a.only else None, a.skip_nav, a.brightness, a.game_dir)
    print(json.dumps({"done": len(r), "ok": sum(1 for x in r if x.get("ok"))}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
