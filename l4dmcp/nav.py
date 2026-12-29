"""Drive a running L4D2 from outside: a command channel over a polled config file, and an unattended nav-mesh build.

The game cannot be sent console commands from another process, but it can re-read a config file. The channel
starts the game with `alias pump "exec l4dmcp_feed; wait 30; pump"`; the driver then rewrites `l4dmcp_feed.cfg`
with one batch of commands, waits for the game to run it (each batch ends by echoing a unique tag), and reads
`console.log` to see the result. No key presses, no window focus, no desktop control.
"""
from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

from .l4d import find_install

FEED = "l4dmcp_feed"
PUMP = "l4dmcp_pump"


class Channel:
    def __init__(self, game_dir: str | None = None, map_name: str | None = None, windowed: bool = True,
                 extra_args: list[str] | None = None):
        inst = find_install(game_dir)
        if not inst.get("found"):
            raise RuntimeError("L4D2 not found")
        self.game = Path(inst["game_dir"])
        self.content = Path(inst["content_dir"])
        self.cfg = self.content / "cfg"
        self.log = self.content / "console.log"
        self.map_name = map_name
        self.windowed = windowed
        self.extra = extra_args or []
        self.proc: subprocess.Popen | None = None
        self._n = 0
        self._pos = 0
        self.max_seconds = 20 * 60  # hard cap on one game session
        self.deadline = float("inf")
        self.expired = False

    def start(self) -> None:
        # Only one copy of the game can use a Steam account at a time: starting a second one makes Steam drop the
        # player's own session ("no Steam login"). So never start while any copy is already running.
        if game_running():
            raise RuntimeError("left4dead2.exe is already running: close the game first (a second copy would kick the "
                               "player's own session off their Steam account)")
        self.deadline = time.time() + self.max_seconds
        self.cfg.mkdir(parents=True, exist_ok=True)
        (self.cfg / f"{FEED}.cfg").write_text("")
        (self.cfg / f"{PUMP}.cfg").write_text(
            f'alias l4dmcp_loop "exec {FEED}; wait 20; l4dmcp_loop"\nl4dmcp_loop\n')
        if self.log.exists():
            self.log.unlink()
        args = ["-novid", "-console", "-condebug", "-insecure", "+sv_lan", "1", "+sv_cheats", "1"]
        if self.windowed:
            args = ["-windowed", "-w", "800", "-h", "600"] + args
        args += ["+exec", PUMP]
        if self.map_name:
            args += ["+map", self.map_name]
        args += self.extra
        self.proc = subprocess.Popen([str(self.game / "left4dead2.exe"), *args], cwd=str(self.game))

    def alive(self) -> bool:
        if self.proc is not None and self.proc.poll() is None and time.time() > self.deadline:
            self.proc.kill()  # hard wall-clock cap: never leave a game window running for no reason
            self.expired = True
        return self.proc is not None and self.proc.poll() is None

    def text(self) -> str:
        try:
            return self.log.read_text(errors="replace")
        except OSError:
            return ""

    def wait_for(self, pattern: str, timeout: float, since: int | None = None) -> str | None:
        rx = re.compile(pattern)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if not self.alive():
                return None
            body = self.text()
            m = rx.search(body[since or 0:])
            if m:
                return m.group(0)
            time.sleep(0.5)
        return None

    def send(self, commands: list[str], timeout: float = 30) -> bool:
        """Run one batch of console commands in the game, exactly once. Returns True once the game has run it.

        The pump re-reads the feed file every few frames, so a plain batch can run several times before the driver
        clears it, which breaks commands like nav_generate_incremental. So the batch is stored in an alias that
        rebinds itself to a no-op when it runs: defining it again is harmless, calling it again does nothing.
        Commands must not contain double quotes.
        """
        self._n += 1
        name = f"l4dmcp_go_{self._n}"
        tag = f"L4DMCP_DONE_{self._n}"
        feed = self.cfg / f"{FEED}.cfg"
        before = len(self.text())
        feed.write_text('alias l4dmcp_noop ""\n'
                        f'alias {name} "{";".join(commands)};echo {tag};alias {name} l4dmcp_noop"\n'
                        f"echo {tag}_DEF\n")
        if not self.wait_for(re.escape(tag + "_DEF"), timeout, before):
            feed.write_text("")
            return False
        before = len(self.text())
        feed.write_text(f"{name}\n")
        ok = self.wait_for(re.escape(tag) + r"(?!_)", timeout, before)
        feed.write_text("")
        return ok is not None

    def wait_ready(self, timeout: float = 240) -> bool:
        """Wait until the game's console is up and running the pump."""
        t0 = time.time()
        while time.time() - t0 < timeout and self.alive():
            if self.send(["echo l4dmcp_ready"], 8):
                return True
        return False

    def stop(self) -> None:
        if self.alive():
            self.proc.kill()


def game_running() -> bool:
    """True when any left4dead2.exe is running (ours or the player's)."""
    import subprocess as sp
    out = sp.run(["tasklist", "/FI", "IMAGENAME eq left4dead2.exe", "/NH"], capture_output=True, text=True).stdout
    return "left4dead2.exe" in out.lower()


def nav_info(path: str | Path) -> dict:
    """Read the header of a .nav file: version, analysed flag, area count. Returns an error key if it is not a nav file."""
    import struct
    p = Path(path)
    if not p.exists():
        return {"exists": False}
    d = p.read_bytes()
    if len(d) < 24 or struct.unpack_from("<I", d, 0)[0] != 0xFEEDFACE:
        return {"exists": True, "error": "not a nav file", "bytes": len(d)}
    ver = struct.unpack_from("<I", d, 4)[0]
    sub = struct.unpack_from("<I", d, 8)[0] if ver >= 10 else 0
    analysed = bool(d[16]) if ver >= 14 else None
    # L4D2's place table is not the Source SDK layout; the area count sits 2 bytes after the end of the place names.
    # Verified against the game's own "Selected N areas" line (2553 for doom_e1m1).
    end = d.find(b"\x00", 20)
    while end != -1 and end + 1 < len(d) and d[end + 1] != 0:  # step over consecutive names
        end = d.find(b"\x00", end + 1)
    areas = struct.unpack_from("<I", d, end + 3)[0] if end != -1 else None
    if areas is not None and areas > 5_000_000:
        areas = None
    return {"exists": True, "version": ver, "subversion": sub, "analyzed": analysed, "areas": areas, "bytes": len(d)}


def seeds_from_cfg(cfg: str | Path) -> list[tuple[str, str, str]]:
    """The walkable seeds a converter wrote into its nav script (the setpos lines)."""
    return re.findall(r"setpos (\S+) (\S+) (\S+);", Path(cfg).read_text())


def nav_steps(ch: Channel, seeds: list[tuple[str, str, str]], analyze: bool = True, step_timeout: int = 900,
              finale: bool = False) -> dict:
    """Mark the seeds, generate, analyse and save the nav mesh of the map the channel's game is currently in.

    Returns {"steps": [...], "areas_log": N}: N is the game's own "Selected N areas" line, the number to trust.
    """
    steps: list[str] = []
    start = len(ch.text())
    # a big map can still be loading when the first command arrives: retry before giving up
    if not any(ch.send(["sv_cheats 1", "z_debug 1", "director_stop", "nb_delete_all", "nav_edit 1"], 60) for _ in range(4)):
        return {"steps": ["command channel did not answer"], "areas_log": None}
    areas_log = None
    saved = None
    for attempt, pause in enumerate((1.2, 3.0)):  # a loaded machine needs slower pacing: retry once if the mesh is empty
        start = len(ch.text())
        for x, y, z in seeds:
            ch.send([f"setpos {x} {y} {z}", "setang 90 0 0"], 30)
            time.sleep(pause)
            ch.send(["nav_mark_walkable"], 30)
            time.sleep(pause * 0.7)
        steps.append(f"marked {len(seeds)} seeds" + (" (slow retry)" if attempt else ""))
        mark = len(ch.text())
        ch.send(["nav_generate_incremental"], 30)
        done = ch.wait_for(r"Generation complete!", step_timeout, mark)
        saved = done and ch.wait_for(r"Navigation map .* saved\.", 120, mark)
        steps.append("generated" if saved else "generate: no completion message")
        m = re.findall(r"Selected (\d+) areas", ch.text()[start:])
        areas_log = int(m[-1]) if m else None
        if areas_log and areas_log >= 50:  # a handful of areas means the seeds were marked before the game settled
            break
        ch.send(["nb_delete_all", "nav_edit 1"], 30)
    if analyze and saved and areas_log:
        mark = len(ch.text())
        ch.send(["nav_analyze"], 30)
        # analysis ends with "Finding light intensity...DONE" and then the mesh is saved
        done2 = ch.wait_for(r"(?s)Finding light intensity\.\.\.DONE.*?Navigation map .* saved\.", step_timeout, mark)
        steps.append("analysed" if done2 else "analyze: no completion message")
        time.sleep(3)
    elif not analyze:
        ch.send(["nav_save"], 30)
        time.sleep(3)
    if finale and areas_log:
        mark_finale(ch, seeds)
        steps.append("finale area marked")
    return {"steps": steps, "areas_log": areas_log}


def mark_finale(ch: Channel, seeds: list[tuple[str, str, str]]) -> None:
    """The Director only runs a finale where the nav mesh has FINALE areas, and it spawns the waves out of sight of the
    survivors, so the whole mesh is tagged. The mesh comes in separate pieces: flood-select from every seed, then mark."""
    ch.send(["nav_edit 1", "nav_clear_selected_set"], 30)
    for x, y, z in seeds:
        ch.send([f"setpos {x} {y} {z}", "setang 90 0 0"], 30)
        time.sleep(1.5)
        ch.send(["nav_flood_select"], 30)
        time.sleep(1.5)
    ch.send(["mark finale"], 30)
    time.sleep(1)
    ch.send(["nav_save"], 30)
    time.sleep(3)


def build_nav(map_name: str, seeds: list[tuple[str, str, str]], game_dir: str | None = None, analyze: bool = True,
              windowed: bool = True, load_timeout: int = 180, step_timeout: int = 600,
              keep_open: bool = False) -> dict:
    """Generate and save the nav mesh for an installed map, unattended. Opens the game for a minute or two.

    Marks each seed walkable, runs nav_generate_incremental (flood fill from the seeds), then nav_analyze, then saves.
    Needs the map's .bsp already in left4dead2/maps and no other copy of the game running.
    """
    if not seeds:
        return {"ok": False, "error": "no seeds: give at least one walkable position (x, y, z)"}
    ch = Channel(game_dir, map_name, windowed)
    nav = ch.content / "maps" / f"{map_name}.nav"
    if nav.exists():
        nav.unlink()
    try:
        ch.start()
        if not ch.wait_for(r"Host_NewGame on map", load_timeout):
            return {"ok": False, "error": "the map did not load", "log": ch.text()[-1500:]}
        time.sleep(10)  # let the player spawn and the first frames run
        script = ch.content / "scripts" / "vscripts" / f"{map_name}_finale.nut"
        res = nav_steps(ch, seeds, analyze, step_timeout, finale=script.exists())
        info = nav_info(nav)
        areas = res["areas_log"] or info.get("areas")
        ok = bool(res["areas_log"]) and (info.get("analyzed") or not analyze)
        return {"ok": ok, "nav": str(nav), "steps": res["steps"], **{**info, "areas": areas}}
    finally:
        if not keep_open:
            ch.stop()


def main(argv: list[str] | None = None) -> int:
    import argparse, json
    ap = argparse.ArgumentParser(description="Build the nav mesh of an installed L4D2 map, unattended.")
    ap.add_argument("map_name")
    ap.add_argument("--cfg", help="converter nav script whose setpos lines are the seeds (default: left4dead2/cfg/<map>_nav.cfg)")
    ap.add_argument("--no-analyze", action="store_true")
    ap.add_argument("--game-dir")
    a = ap.parse_args(argv)
    from .l4d import nav_build
    r = nav_build(a.map_name, a.cfg, None, not a.no_analyze, a.game_dir)
    print(json.dumps(r, indent=2))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
