#!/usr/bin/env python3
"""Build the L4Dmcp site into ../site. Plain static output, committed; the host runs no build.

Every figure on the pages comes from figures.json, so check_site.py can prove the pages and the data agree.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "site"
FIG = json.loads((HERE / "figures.json").read_text())
ADDR = "https://l4dmcp.shadw.app"
REPO = "https://github.com/SolutionsAsService/L4Dmcp"
GEN = "https://github.com/SolutionsAsService/L4D2MapGenerator"

# L4D look: infected green, blood red, hazard yellow, survivor blue, on grimy near-black (see palette_check.py)
HUES = {"tools": "#F5C518", "doom": "#F6594B", "compile": "#4C9BFF", "learned": "#7ED13B"}
WASH = {"tools": "#262107", "doom": "#2D0F0D", "compile": "#0E1B2E", "learned": "#13240D"}
GROUND, PANEL = "#0E120D", "#1A2018"


PAGES = [  # file, nav label, category, title, description
    ("index.html", "Home", None, "L4Dmcp: build Left 4 Dead 2 maps from code", "An MCP server that finds, converts, compiles and runs Left 4 Dead 2 maps, and turns Doom levels into playable L4D2 maps."),
    ("tools.html", "Tools", "tools", "The fifteen tools", "Every L4Dmcp tool, what it takes and what it returns."),
    ("doom.html", "Doom", "doom", "Doom levels in L4D2", "How a Doom WAD becomes an L4D2 map: floors, walls, spawns, enemies, crate stairs, lights and a nav script."),
    ("compile.html", "Compile", "compile", "Compile and run", "vbsp, vvis and vrad from one call, then the game and its console log."),
    ("learned.html", "Learned", "learned", "What we learned", "The dead ends and the fixes: tools that crash, vbsp limits, lighting, nav meshes."),
    ("start.html", "Start", None, "Get started", "Install the Authoring Tools, add the server to your MCP client and build your first map."),
]
CAT_OF = {p[0]: p[2] for p in PAGES}


def e(s: str) -> str:
    return html.escape(s, quote=True)


def n(x: int) -> str:
    return f"{x:,}"


# ------------------------------------------------------------------ the hero figure
def keycard(x, y, w, h, cat, kicker, big, small, href, notch=22):
    hue = HUES[cat]
    d = f"M{x},{y} h{w-notch} l{notch},{notch} v{h-notch} h{-w} z"
    return (f'<a href="{href}" class="tile t-{cat}"><path d="{d}" fill="#1A2018" stroke="{hue}" stroke-width="4"/>'
            f'<rect x="{x}" y="{y}" width="{w-notch}" height="10" fill="{hue}"/>'
            f'<text x="{x+16}" y="{y+40}" class="k" fill="{hue}">{e(kicker)}</text>'
            f'<text x="{x+16}" y="{y+h*0.66:.0f}" class="big" fill="{hue}">{e(big)}</text>'
            f'<text x="{x+16}" y="{y+h-18}" class="sm" fill="#F3EEE6">{e(small)}</text></a>')


SHORT = {"tools": "MCP tools", "doom": "levels compile", "compile": "one call", "learned": "tools that work"}


PLAN = json.loads((HERE / "plan_e1m1.json").read_text())


def plan_svg(x0: float, y0: float, w: float, h: float, small: bool) -> str:
    """The real E1M1 floor plan, fitted into the box: walls red, two-sided lines faint, infected green, nav seeds blue."""
    ls = PLAN["lines"]
    xs = [l[0] for l in ls] + [l[2] for l in ls]
    ys = [l[1] for l in ls] + [l[3] for l in ls]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    k = min(w / (maxx - minx), h / (maxy - miny))
    ox = x0 + (w - (maxx - minx) * k) / 2
    oy = y0 + (h - (maxy - miny) * k) / 2

    def pt(x, y):
        return ox + (x - minx) * k, oy + (maxy - y) * k

    solid, thin = [], []
    for x1, y1, x2, y2, one in ls:
        a, b = pt(x1, y1), pt(x2, y2)
        (solid if one else thin).append(f"M{a[0]:.1f},{a[1]:.1f}L{b[0]:.1f},{b[1]:.1f}")
    r = 3.2 if small else 3.8
    out = [f'<path d="{"".join(thin)}" stroke="#4B5A43" stroke-width="0.7" fill="none"/>',
           f'<path d="{"".join(solid)}" stroke="{HUES["doom"]}" stroke-width="{1.3 if small else 1.6}" fill="none" stroke-linecap="round"/>']
    for x, y in PLAN["infected"]:
        c = pt(x, y)
        out.append(f'<circle cx="{c[0]:.1f}" cy="{c[1]:.1f}" r="{r}" fill="{HUES["learned"]}"/>')
    for x, y in PLAN["seeds"]:
        c = pt(x, y)
        out.append(f'<circle cx="{c[0]:.1f}" cy="{c[1]:.1f}" r="{r*2.1:.1f}" fill="none" stroke="{HUES["compile"]}" stroke-width="2"/>')
    sx, sy = pt(*PLAN["start"][0])
    out.append(f'<path d="M{sx:.1f},{sy-r*2.6:.1f} l{r*2.2:.1f},{r*4.4:.1f} h{-r*4.4:.1f}z" fill="{HUES["tools"]}"/>')
    return "".join(out)




def hero_svg(mobile: bool) -> str:
    f = FIG
    ex = f["e1m1"]
    tiles = [
        ("tools", "TOOLS", str(f["tools"]), "MCP tools, one call each", "tools.html"),
        ("doom", "DOOM", f"{f['levels_ok']}/{f['levels']}", "Freedoom levels compile", "doom.html"),
        ("compile", "COMPILE", "3→1", "vbsp, vvis, vrad in one call", "compile.html"),
        ("learned", "LEARNED", str(f["authoring_app"]), "the Authoring Tools that work", "learned.html"),
    ]
    legend = [("doom", "walls"), ("learned", f"{len(PLAN['infected'])} infected"), ("compile", f"{len(PLAN['seeds'])} nav seeds"), ("tools", "start")]
    cap = f"E1M1 as built: {n(ex['sectors'])} sectors, {n(f['nav']['e1m1'])} nav areas"
    if not mobile:
        parts = ['<svg class="hero-fig desk" viewBox="0 0 1200 440" role="img" aria-labelledby="hf-t hf-d" xmlns="http://www.w3.org/2000/svg">'
                 '<title id="hf-t">L4Dmcp at a glance</title><desc id="hf-d">The real floor plan of Doom level E1M1 as converted for Left 4 Dead 2, with its infected and nav seeds marked, beside four cards, one per section of the site.</desc>']
        parts.append('<rect x="0" y="0" width="640" height="440" fill="#0A0E09" stroke="#2F382B" stroke-width="2"/>')
        parts.append(f'<text x="18" y="32" class="k" fill="#E9E6DC">{e(cap.upper())}</text>')
        parts.append(plan_svg(20, 46, 600, 336, False))
        lx = 20
        for cat, lbl in legend:
            parts.append(f'<rect x="{lx}" y="404" width="12" height="12" fill="{HUES[cat]}"/><text x="{lx+18}" y="415" class="sm" fill="#D5D6C8">{e(lbl)}</text>')
            lx += 40 + len(lbl) * 9
        w, h, gap = 252, 204, 12
        for i, (cat, k_, big, small, href) in enumerate(tiles):
            parts.append(keycard(668 + (i % 2) * (w + gap), 0 + (i // 2) * (h + gap), w, h, cat, k_, big, small, href))
        parts.append("</svg>")
        return "".join(parts)
    w, h, gap = 168, 122, 12
    parts = ['<svg class="hero-fig mob" viewBox="0 0 360 560" role="img" aria-labelledby="hm-t hm-d" xmlns="http://www.w3.org/2000/svg">'
             '<title id="hm-t">L4Dmcp at a glance</title><desc id="hm-d">Four cards, one per section of the site, above the real floor plan of Doom level E1M1 as converted for Left 4 Dead 2.</desc>']
    for i, (cat, k_, big, small, href) in enumerate(tiles):
        card = keycard(6 + (i % 2) * (w + gap), 6 + (i // 2) * (h + gap), w, h, cat, k_, big, SHORT[cat], href, notch=16)
        parts.append(card.replace('class="big"', 'class="big m"').replace('class="sm"', 'class="sm m"'))
    py = 278
    parts.append(f'<rect x="6" y="{py}" width="348" height="276" fill="#0A0E09" stroke="#2F382B" stroke-width="2"/>')
    parts.append(f'<text x="16" y="{py+22}" class="k" fill="#E9E6DC" style="font-size:13.3px">{e("E1M1 AS BUILT: " + str(ex["sectors"]) + " SECTORS")}</text>')
    parts.append(plan_svg(14, py + 30, 332, 210, True))
    lx = 14
    for cat, lbl in legend:
        short = lbl.replace(" nav seeds", " seeds")
        parts.append(f'<rect x="{lx}" y="{py+252}" width="10" height="10" fill="{HUES[cat]}"/><text x="{lx+15}" y="{py+261}" class="sm m" fill="#D5D6C8">{e(short)}</text>')
        lx += 30 + len(short) * 7
    parts.append("</svg>")
    return "".join(parts)


# ------------------------------------------------------------------ page shell
CSS = f"""
:root{{--bg:{GROUND};--panel:{PANEL};--text:#E9E6DC;--muted:#B5B8A8;--blood:#C1121F;--green:#7ED13B;
--tools:{HUES['tools']};--doom:{HUES['doom']};--compile:{HUES['compile']};--learned:{HUES['learned']};
--wash:{WASH['tools']};--accent:var(--tools)}}
*{{box-sizing:border-box}}
html{{-webkit-text-size-adjust:100%;background:var(--bg)}}
body{{margin:0;background:var(--bg);color:var(--text);font:17px/1.65 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
}}
a{{color:var(--accent);text-underline-offset:3px}}
a:focus-visible,button:focus-visible{{outline:3px solid var(--accent);outline-offset:2px}}
code,pre,.mono{{font-family:ui-monospace,SFMono-Regular,Consolas,Menlo,monospace}}
code{{background:#252D21;padding:.1em .35em;border-radius:3px;font-size:.92em;overflow-wrap:anywhere;color:#F1EEE3}}
pre{{background:#080B07;color:#E9E6DC;padding:16px 18px;overflow-x:auto;font-size:14px;line-height:1.55;border-left:6px solid var(--accent);margin:1.2em 0}}
pre code{{background:none;padding:0;color:inherit;overflow-wrap:normal}}
.skip{{position:absolute;left:-999px;top:0;background:var(--bg);color:var(--text);padding:12px 16px;z-index:10}}
.skip:focus{{left:8px;top:8px}}
header.bar{{background:#080B07;position:sticky;top:0;z-index:5;border-bottom:4px solid var(--blood)}}
.bar .in{{max-width:1180px;margin:0 auto;padding:0 16px;display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-height:56px}}
.brand{{color:var(--text);font:900 24px/1 Impact,"Arial Black",system-ui,sans-serif;letter-spacing:.04em;text-decoration:none;padding:12px 8px 12px 0;min-height:44px;display:inline-flex;align-items:center;text-transform:uppercase}}
.brand b{{color:var(--green);text-shadow:0 0 10px #4f8a1f}}
nav.main{{display:flex;flex-wrap:wrap;gap:2px;margin-left:auto}}
nav.main a{{color:var(--text);text-decoration:none;padding:10px 12px;min-height:44px;display:inline-flex;align-items:center;font-size:15px;border-bottom:4px solid transparent;letter-spacing:.02em;font-weight:600}}
nav.main a[aria-current=page]{{border-bottom-color:var(--accent);color:var(--accent)}}
nav.main a:hover{{background:#1B2417}}
.hero{{position:relative;background:linear-gradient(180deg,#16200F 0%,#0E120D 70%);color:var(--text);padding:22px 0 34px;border-bottom:3px solid var(--blood)}}
.drip{{display:none;position:absolute;left:0;right:0;bottom:-1px;height:30px;background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='240' height='30' preserveAspectRatio='none' viewBox='0 0 240 30'%3E%3Cpath d='M0 0h240v6c-8 0-10 4-12 10s-3 14-8 14-6-8-7-14-4-10-10-10-8 5-9 12-3 12-7 12-5-8-6-14-5-10-12-10-9 3-10 9-3 15-8 15-6-9-7-15-3-9-9-9-10 6-11 14-3 12-8 12-5-8-6-14-4-12-12-12z' fill='%23C1121F'/%3E%3C/svg%3E") repeat-x;background-size:240px 30px;pointer-events:none}}
.wrap{{max-width:1180px;margin:0 auto;padding:0 16px}}
.hero h1{{font:900 clamp(38px,7vw,70px)/1 Impact,"Arial Black",system-ui,sans-serif;margin:0 0 8px;letter-spacing:.03em;text-transform:uppercase}}
.hero h1 em{{font-style:normal;color:var(--green);text-shadow:0 0 18px #4f8a1f}}
.hero p.lede{{margin:0 0 16px;max-width:60ch;font-size:clamp(16px,2.2vw,19px);color:#D5D6C8}}
.hero-fig{{display:block;width:100%;height:auto}}
.hero-fig .k{{font:700 15px/1 system-ui,sans-serif;letter-spacing:.14em}}
.hero-fig .big{{font:900 64px/1 Impact,"Arial Black",system-ui,sans-serif}}
.hero-fig .sm{{font:600 16px/1.2 system-ui,sans-serif}}
.hero-fig .mono{{font:600 19px/1 ui-monospace,Consolas,monospace}}
.hero-fig .big.m{{font-size:48px}} .hero-fig .sm.m{{font-size:13px}} .hero-fig .mono.m{{font-size:14.5px}}
.hero-fig a:focus-visible{{outline:3px solid var(--text)}}
.hero-fig a:hover path{{fill:#26301F}}
.mob{{display:none}}
.hero .wrap{{display:flex;flex-direction:column}}
@media (max-width:760px){{.desk{{display:none}}.mob{{display:block}}.hero{{padding-top:14px}}.hero p.lede{{order:3;margin:14px 0 0}}.hero h1{{margin-bottom:10px}}}}
main.page{{max-width:820px;margin:0 auto;padding:30px 16px 56px}}
.band{{position:relative;background:linear-gradient(180deg,var(--wash),var(--bg));padding-bottom:6px}}
.band .wrap{{padding-top:34px;padding-bottom:18px}}
.band h1{{font:900 clamp(32px,5vw,48px)/1.05 Impact,"Arial Black",system-ui,sans-serif;margin:0 0 8px;color:var(--text);letter-spacing:.01em}}
.band .kick{{font:700 13px/1 system-ui,sans-serif;letter-spacing:.18em;color:var(--accent);margin:0 0 12px;text-transform:uppercase}}
.band{{border-bottom:3px solid var(--accent)}}
.band p{{margin:0;max-width:62ch;font-size:18px;color:#D5D6C8}}
h2{{font:800 26px/1.2 "Arial Narrow",Impact,system-ui,sans-serif;letter-spacing:.01em;margin:2em 0 .5em;border-top:3px solid var(--accent);padding-top:14px;color:#F3F0E6}}
h3{{font:700 18px/1.3 system-ui,sans-serif;margin:1.4em 0 .3em}}
table{{border-collapse:collapse;width:100%;font-size:15.5px;margin:1em 0}}
th,td{{text-align:left;vertical-align:top;padding:9px 10px;border-bottom:1px solid #2F382B}}
th{{background:#1A2018;font-size:14px;color:var(--accent)}}
.tw{{overflow-x:auto;-webkit-overflow-scrolling:touch}}
.note{{border-left:6px solid var(--blood);background:#1F1210;padding:10px 16px;margin:1.2em 0}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:14px;margin:1.4em 0}}
.card{{display:block;background:var(--panel);border-top:8px solid var(--c);padding:14px 16px 16px;text-decoration:none;color:var(--text);min-height:44px}}
.card b{{display:block;font-size:19px;color:var(--c);margin-bottom:4px;text-transform:uppercase;letter-spacing:.04em}}
.card:hover{{background:#232C1F}}
footer{{background:#080B07;color:#C9CBBB;padding:28px 0;font-size:15px;border-top:4px solid var(--blood)}}
footer a{{color:var(--green)}}
footer .wrap{{display:flex;flex-wrap:wrap;gap:12px 28px;justify-content:space-between}}
footer a{{min-height:44px;display:inline-flex;align-items:center}}
@media (max-width:600px){{body{{font-size:17px}}main.page{{padding-top:20px}}th,td{{padding:8px 6px}}}}
@media (prefers-reduced-motion:no-preference){{.card{{transition:background .15s}}
}}
"""

FAVICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<style>.c{fill:#0E120D}.n{fill:#C1121F}.b1{fill:#F5C518}.b2{fill:#4C9BFF}.b3{fill:#7ED13B}
@media (prefers-color-scheme:dark){.c{fill:#E9E6DC}}</style>
<path class="c" d="M6 6h38l14 14v38H6z"/>
<rect class="n" x="6" y="6" width="38" height="9"/>
<rect class="b1" x="14" y="26" width="10" height="26"/><rect class="b2" x="27" y="34" width="10" height="18"/><rect class="b3" x="40" y="42" width="10" height="10"/>
</svg>
"""


DRIP = '<div class="drip" aria-hidden="true"></div>'


def shell(file: str, title: str, desc: str, cat: str | None, body: str, hero: str | None = None) -> str:
    accent = cat or "tools"
    style_vars = (f":root{{--accent:var(--{accent});--wash:{WASH[accent]}}}")
    nav = "".join(f'<a href="{f}"{" aria-current=\"page\"" if f == file else ""}>{e(lbl)}</a>' for f, lbl, *_ in PAGES)
    canon = ADDR + "/" + ("" if file == "index.html" else file[:-5])
    ogt = e(title)
    num = [p[0] for p in PAGES].index(file) if file in [p[0] for p in PAGES] else 0
    kick = f"Chapter {num} of {len(PAGES) - 1} · {e(dict((p[0], p[1]) for p in PAGES).get(file, 'Lost'))}"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title if file != 'index.html' else 'L4Dmcp: build Left 4 Dead 2 maps from code')}</title>
<meta name="description" content="{e(desc)}">
<meta name="theme-color" content="#0E120D">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="canonical" href="{canon}">
<meta property="og:type" content="website"><meta property="og:title" content="{ogt}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{canon}"><meta property="og:image" content="{ADDR}/og.svg">
<meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="style.css">
<style>{style_vars}</style>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="bar"><div class="in"><a class="brand" href="index.html">L4D<b>mcp</b></a><nav class="main" aria-label="Main">{nav}</nav></div></header>
{hero if hero else f'<div class="band"><div class="wrap"><p class="kick">{kick}</p><h1>{e(title)}</h1><p>{e(desc)}</p></div></div>'}
<main class="page" id="main">
{body}
</main>
<footer><div class="wrap"><span>L4Dmcp is MIT licensed. It is not made by or affiliated with Valve.</span>
<span><a href="{REPO}">L4Dmcp on GitHub</a> · <a href="{GEN}">L4D2MapGenerator</a></span></div></footer>
</body>
</html>
"""


# ------------------------------------------------------------------ pages
def page_index() -> str:
    f = FIG
    hero = f"""<section class="hero"><div class="wrap">
<h1>L4D<em>mcp</em></h1>
<p class="lede">Build Left 4 Dead 2 maps from code. Find the game, compile with vbsp, vvis and vrad, run it, read the log, and turn Doom levels into playable L4D2 maps.</p>
{hero_svg(False)}{hero_svg(True)}
</div></section>"""
    body = f"""
<h2>What it is</h2>
<p>L4Dmcp is a Model Context Protocol server for modding Left 4 Dead 2 maps. An AI assistant, or any MCP client, can call its fifteen tools to do what used to take a day of dead ends: find the install, check the compile tools, build a map, load it in the game and read what the engine thought of it.</p>
<p>It grew out of getting a procedurally generated campaign map to compile and run in the real game, then pointing the same pipeline at Doom. It has no dependencies beyond Python and runs over standard input and output.</p>
<h2>Where to go</h2>
<div class="cards">
<a class="card" style="--c:var(--tools)" href="tools.html"><b>Tools</b>The fifteen tools, their inputs and what they return.</a>
<a class="card" style="--c:var(--doom)" href="doom.html"><b>Doom</b>How a WAD becomes a map, and how {f['levels_ok']} of {f['levels']} Freedoom levels compiled.</a>
<a class="card" style="--c:var(--compile)" href="compile.html"><b>Compile</b>One call from a VMF to a map you can load.</a>
<a class="card" style="--c:var(--learned)" href="learned.html"><b>Learned</b>The tools that crash, the limits that bite, and the fixes.</a>
</div>
<h2>What is proven, and what is not</h2>
<p>Proven on one Windows machine with the Steam build of L4D2: the generated corridor map compiled, loaded and could be walked end to end; the Doom E1M1 level compiled, loaded and was lit and viewed in game; and {f['levels_ok']} of {f['levels']} Freedoom levels passed vbsp and vvis without a leak.</p>
<p>Also proven in the running game: the nav mesh builds unattended for E1M1 ({f['nav']['e1m1']:,} areas) and MAP12 ({f['nav']['map12']:,} areas), and survivor bots walk it. Not yet proven: infected chasing a player across it, and the crate stairs against high ledges. The site says so on the pages that depend on them.</p>
<p><a href="start.html">Get started →</a></p>
"""
    return shell("index.html", "L4Dmcp: build Left 4 Dead 2 maps from code", PAGES[0][4], None, body, hero)


def page_tools() -> str:
    rows = [
        ("l4d_image_to_map", "generator_dir, image, outfile?", "Turns a picture or a link into a playable map."),
        ("l4d_install_addon", "vpk, game_dir?", "Copies an addon VPK into the game’s addons folder."),
        ("l4d_vpk_list", "vpk, filter?, limit?", "Lists the files in a VPK without extracting."),
        ("l4d_vpk_extract", "vpk, out, filter?, overwrite?", "Extracts matching files into a folder you name, CRC-checked."),
        ("l4d_find_install", "game_dir?", "Where L4D2 is, whether vbsp, vvis, vrad and hammer are present, and a warning if only the 2017 Beta tools are found."),
        ("l4d_validate_vmf", "vmf", "Spawn, finale, duplicate ids and materials, with no game needed. Flags a map that can never end."),
        ("l4d_compile_map", "vmf, install?, fast?, final?, skip_vis?, skip_rad?, name?", "Runs vbsp, vvis and vrad, reports each exit code, flagged lines and leaks, and copies the .bsp into the game’s maps folder."),
        ("l4d_run_map", "map_name, seconds?, windowed?", "Launches the game on the map, waits, closes it and returns the interesting console lines. Opens a real window on your desktop."),
        ("l4d_read_console_log", "lines?, all_lines?", "Reads console.log (the game writes it with -condebug) and filters out the noise."),
        ("l4d_generate_map", "generator_dir, outfile, tilesdir?, tilecount?, seed?", "Runs L4D2MapGenerator to make a procedural campaign map and its nav script."),
        ("l4d_doom_levels", "wad", "Lists the levels in a Doom, Doom II or Freedoom WAD and whether it has the BSP nodes the converter needs."),
        ("l4d_doom_to_vmf", "wad, outfile, level?, sky?, theme?, scale?, brightness?, nav_cfg?", "Converts one level to a VMF with spawns, items, infected, crate stairs and lights."),
        ("l4d_doom_build", "wad, level?, name?, brightness?, theme?, final?, nav?", "Level to playable map in one call, falling back to open-air and simplified geometry when vbsp refuses. With nav it also builds the nav mesh."),
        ("l4d_nav_build", "map_name, nav_cfg?, seeds?, analyze?", "Builds and saves the nav mesh of an installed map, unattended. Opens the game for a minute or two."),
        ("l4d_doom_campaign", "campaign, levels_dir, out, skip_nav?, force?", "Builds a five-map Doom campaign: level changes, a ramping Director, a radio finale with an escape, nav meshes, and a Campaign menu entry."),
    ]
    tr = "".join(f"<tr><td><code>{a}</code></td><td>{e(b)}</td><td>{e(c)}</td></tr>" for a, b, c in rows)
    body = f"""
<p>All fifteen tools take and return JSON over the standard MCP protocol. A <code>?</code> marks an optional input. Paths are Windows or POSIX paths on the machine that runs the server.</p>
<div class="tw"><table><thead><tr><th>Tool</th><th>Inputs</th><th>What you get</th></tr></thead><tbody>{tr}</tbody></table></div>
<div class="note"><b>Two tools touch the outside world.</b> <code>l4d_compile_map</code> and <code>l4d_doom_build</code> write the compiled map into the game’s <code>left4dead2/maps</code> folder, and <code>l4d_doom_build</code> also writes a nav script into <code>left4dead2/cfg</code>. <code>l4d_run_map</code> starts the game. Nothing else leaves the folders you name.</div>
<h2>Calling them</h2>
<p>From any MCP client the call is an ordinary <code>tools/call</code>. The server answers with one text block of JSON:</p>
<pre><code>{{"name": "l4d_doom_build",
 "arguments": {{"wad": "H:/L4D2-sources/freedoom/levels/e1m1.wad"}}}}</code></pre>
<p>The result names the mode that worked (<code>indoor</code>, <code>open-air</code> or <code>open-air, simplified</code>), the installed map, and the console command to load it.</p>
"""
    return shell("tools.html", PAGES[1][3], PAGES[1][4], "tools", body)


def page_doom() -> str:
    f = FIG
    ex = f["e1m1"]
    body = f"""
<h2>How a WAD becomes a map</h2>
<p>A Doom level is a flat plan: vertices, lines, sectors with a floor and ceiling height. The converter reads the level’s own BSP tree, where every leaf is already a convex polygon, clips each leaf by the lines that bound it, and extrudes the result into Source brushes.</p>
<ol>
<li><b>Floors and ceilings.</b> One slab per polygon, merged with neighbours of the same height and material while they stay convex. They are <code>func_detail</code>, which keeps visibility cheap.</li>
<li><b>Walls.</b> Every one-sided line becomes a slab pushed outward, chained where lines run straight on.</li>
<li><b>Seal.</b> A base under everything, a lid over everything, and a perimeter wall, so a gap in a thin Doom wall opens into a sealed pocket and not a leak.</li>
<li><b>Heights.</b> Doom’s 24-unit steps are scaled to L4D2’s 18, and every room gets at least 112 units of headroom. A closed Doom door becomes an open doorway.</li>
</ol>
<h2>What it adds for the game</h2>
<ul>
<li><b>Spawns.</b> Player 1 is <code>info_player_start</code>. Four ordered <code>info_survivor_position</code> sit around it, Doom’s deathmatch starts add more, and an <code>info_director</code> is placed.</li>
<li><b>Items.</b> Shotguns, rifles, medkits, pills, pipe bombs and the chainsaw become L4D2 item spawns.</li>
<li><b>Enemies.</b> Weak monsters become <code>infected</code>, which wait and give chase once they see you. Big ones become director-spawned specials and tanks.</li>
<li><b>Crate stairs.</b> Doom has no jump and L4D2 jumps about 40 units, so any ledge higher than that gets a stair of crates on its low side, each step at most 34 high.</li>
<li><b>Lights.</b> One light per room, more in big rooms, dim with a falloff, green over damaging floors and blinking where Doom blinked. The first version was blinding.</li>
<li><b>Materials.</b> Each Doom flat and wall texture maps to one of several retail L4D2 concrete, metal and brick materials, always the same one.</li>
</ul>
<h2>E1M1, measured</h2>
<div class="tw"><table><tbody>
<tr><th>Sectors in the level</th><td>{n(ex['sectors'])}</td></tr>
<tr><th>Floor and ceiling slabs</th><td>{n(ex['slabs'])}</td></tr>
<tr><th>Wall slabs</th><td>{n(ex['walls'])}</td></tr>
<tr><th>Crate stairs</th><td>{ex['stairs']}</td></tr>
<tr><th>Infected and special spawns</th><td>{ex['enemies']}</td></tr>
<tr><th>Item spawns</th><td>{ex['items']}</td></tr>
<tr><th>Lights</th><td>{ex['lights']}</td></tr>
</tbody></table></div>
<h2>All {f['levels']} Freedoom levels</h2>
<p>Each level ran through the converter, vbsp and vvis, with no leak allowed. The converter tries indoor first, then open-air (no ceilings, a sky brush and a sun), then open-air with simpler geometry, because vbsp stops at about 65,000 t-junction indices.</p>
<div class="tw"><table><thead><tr><th>Mode that worked</th><th>Levels</th><th>Which</th></tr></thead><tbody>
<tr><td>Indoor</td><td>{f['indoor']}</td><td>Everything else</td></tr>
<tr><td>Open-air</td><td>{f['open_air']}</td><td>{e(', '.join(f['open_air_levels']))}</td></tr>
<tr><td>Open-air, simplified</td><td>{f['simplified']}</td><td>{e(', '.join(f['simplified_levels']))}</td></tr>
</tbody></table></div>
<h2>Nav mesh</h2>
<p>Infected and bots cannot move without a nav mesh, so <code>l4d_nav_build</code> makes one. It starts the game on the map, marks the converter’s walkable seeds one by one, runs <code>nav_generate_incremental</code> and <code>nav_analyze</code>, saves the <code>.nav</code> and closes the game. It talks to the game through a config file the game re-reads every few frames, so there are no key presses and no window focus.</p>
<div class="tw"><table><thead><tr><th>Level</th><th>Nav areas</th><th>Analysed</th></tr></thead><tbody>
<tr><td>E1M1</td><td>{f['nav']['e1m1']:,}</td><td>yes</td></tr>
<tr><td>MAP12</td><td>{f['nav']['map12']:,}</td><td>yes</td></tr>
</tbody></table></div>
<p>Counts are read from the saved <code>.nav</code> files and match the game’s own “Selected N areas” line.</p>
<div class="note"><b>Not yet proven in game.</b> Survivor bots walk the new mesh, but I have not shown infected chasing a human player across it, and the crate stairs against high ledges are unwalked. Doors, lifts and crushers are not simulated.</div>
<h2>Try it</h2>
<pre><code>python doom2vmf.py freedoom/levels/e1m1.wad e1m1.vmf --level E1M1 --nav-cfg e1m1_nav.cfg
python doom2vmf.py freedoom/levels/map10.wad map10.vmf --sky</code></pre>
<p>Or call <code>l4d_doom_build</code> and let it pick the mode, then <code>l4d_nav_build</code> for the nav mesh. The converter lives in <a href="{GEN}">L4D2MapGenerator</a> and is vendored into L4Dmcp. Freedoom’s levels are under a modified BSD license.</p>
"""
    return shell("doom.html", PAGES[2][3], PAGES[2][4], "doom", body)


def page_compile() -> str:
    body = f"""
<h2>One call</h2>
<p><code>l4d_compile_map</code> runs the three Source compile tools from the game’s own <code>bin</code> folder, in order, and stops at the first failure. Each stage reports its exit code, how long it took, the lines that matter and whether the map leaked.</p>
<ol>
<li><b>vbsp</b> turns the VMF into a BSP. A line reading <code>**** leaked ****</code> means the map is not sealed.</li>
<li><b>vvis</b> works out what can see what. With a leak it has nothing to read.</li>
<li><b>vrad</b> bakes the lighting. <code>-fast</code> is the default; <code>-final</code> is slower and prettier.</li>
</ol>
<p>On success the BSP is copied into <code>left4dead2/maps</code> and the result carries the map name, so <code>map &lt;name&gt;</code> loads it.</p>
<pre><code>{{"name": "l4d_compile_map",
 "arguments": {{"vmf": "C:/maps/corridor.vmf", "name": "gen_corridor"}}}}</code></pre>
<h2>Run and read</h2>
<p><code>l4d_run_map</code> starts the game on the map with <code>-condebug</code>, waits, closes it and returns the console lines worth reading. A map that loaded shows <code>Host_NewGame on map</code>. If the game is already open the second launch is refused, so type <code>map &lt;name&gt;</code> into the running console instead.</p>
<p><code>l4d_read_console_log</code> reads the same file at any time, filtered to errors and map events. The noise it hides is real: script performance warnings, missing fonts and cheat-variable complaints.</p>
<h2>Before the first compile</h2>
<p>You need the <b>Left 4 Dead 2 Authoring Tools</b> (Steam app {FIG['authoring_app']}) installed on the same Steam library as the game. They put <code>vbsp.exe</code>, <code>vvis.exe</code>, <code>vrad.exe</code> and Hammer into the game’s <code>bin</code> folder. <code>l4d_find_install</code> checks all of this and tells you what is missing.</p>
<div class="note"><b>The Beta tools do not work.</b> The older “Left 4 Dead 2 Beta Authoring Tools” (app {FIG['beta_app']}) install a 2017 <code>vbsp.exe</code> with no engine DLLs. It exits with a missing-DLL error on its own and crashes on start when given the current game’s DLLs.</div>
"""
    return shell("compile.html", PAGES[3][3], PAGES[3][4], "compile", body)


def page_learned() -> str:
    body = f"""
<h2>The toolchain</h2>
<ul>
<li>The tools that work are app {FIG['authoring_app']}, in the game’s <code>bin</code>. The Beta tools (app {FIG['beta_app']}) crash. The Beta “Win32 Dedicated Server” (app {FIG['beta_server_app']}) does not supply the missing DLLs.</li>
<li>Run the tools from the game’s <code>bin</code> folder with <code>-game &lt;game&gt;\\left4dead2</code>. Outputs land beside the VMF.</li>
<li><code>Cannot build Physics2 data</code> on a clean vbsp run is normal.</li>
<li>Only one copy of the game can run at a time.</li>
</ul>
<h2>Limits that bite</h2>
<ul>
<li><b>vbsp’s face limit.</b> <code>Too many t-junctions to fix up … max 65536 indices</code> kills big levels. What helps, in order: floors and ceilings as <code>func_detail</code>; merging neighbouring convex pieces; open-air mode; raising the merge tolerance and dropping tiny pieces.</li>
<li><b>Leaks.</b> A map that leaks writes no portal file, so vvis fails. Walls, a lid, a base and a perimeter wall seal it.</li>
<li><b>Steps and jumps.</b> L4D2 steps 18 units and jumps about 40. Scale Doom’s steps by 0.75 and add crate stairs against anything higher.</li>
</ul>
<h2>Lighting</h2>
<p>L4D2 lights are far hotter than Doom’s. A light brightness of 120 to 260 was blinding; 30 to 85 with a fifty-percent distance of 220 and a zero-percent distance of 720 reads well. Big rooms need several lights.</p>
<h2>Nav meshes</h2>
<p>Infected and bots need one. <code>l4d_nav_build</code> makes it unattended; the notes below are how it works and why.</p>
<p>The by-hand route is a script: stand over a few walkable spots looking straight down, run <code>nav_mark_walkable</code> on each, then <code>nav_generate_incremental</code>, <code>nav_analyze</code> and <code>nav_save</code>. Each console step needs an engine frame, so the script binds numpad <code>+</code> to the next step and you press it until it prints <code>Finished</code>. A handful of seeds flood-fills the rest.</p>
<h2>Generated maps</h2>
<ul>
<li>Dev textures render as flat white tiles. That is expected, not a bug.</li>
<li><code>left4dead2.exe -dedicated</code> does not start a server on the current build. Use the client with <code>+sv_lan 1 +map &lt;name&gt;</code>.</li>
<li>The finale needs <code>trigger_finale</code>, a rescue vehicle and Director script. The generated finale tile only has markers and a spawn.</li>
</ul>
<p>The full notes, with the evidence for each, are in <a href="{REPO}/blob/main/docs/learnings.md">docs/learnings.md</a>.</p>
"""
    return shell("learned.html", PAGES[4][3], PAGES[4][4], "learned", body)


def page_start() -> str:
    body = f"""
<h2>1. Install the tools</h2>
<p>On Steam, install <b>Left 4 Dead 2</b> and then <b>Left 4 Dead 2 Authoring Tools</b> (<code>steam://install/{FIG['authoring_app']}</code>) on the <i>same library drive</i>. If that drive is nearly full the install is refused, so make room first.</p>
<h2>2. Get the server</h2>
<pre><code>git clone {REPO}.git
cd L4Dmcp
python -m unittest discover tests</code></pre>
<p>It needs Python 3.9 or newer and nothing else. The tests need no game install.</p>
<h2>3. Add it to your MCP client</h2>
<pre><code>{{
  "mcpServers": {{
    "l4d": {{ "command": "python", "args": ["-m", "l4dmcp.server"], "cwd": "C:/path/to/L4Dmcp" }}
  }}
}}</code></pre>
<p>Set <code>L4D2_DIR</code> if the game lives somewhere Steam’s library list does not show.</p>
<h2>4. Build something</h2>
<p>Ask your assistant to run <code>l4d_find_install</code> first. Then try a Doom level: download <a href="https://github.com/freedoom/freedoom">Freedoom</a>, and call <code>l4d_doom_build</code> on <code>levels/e1m1.wad</code> with <code>nav</code> on. Close any open copy of L4D2 first, because the nav build launches its own. When it finishes, type the <code>map</code> command it returns into the game’s console.</p>
<h2>5. Nav mesh by hand</h2>
<p>If you would rather build it yourself: <code>sv_cheats 1</code>, load the map, <code>exec &lt;map&gt;_nav</code>, then press numpad <code>+</code> until it prints <code>Finished</code>. Or run <code>python -m l4dmcp.nav &lt;map&gt;</code>, which does the same unattended.</p>
"""
    return shell("start.html", PAGES[5][3], PAGES[5][4], None, body)


def page_404() -> str:
    body = '<p>That page does not exist. <a href="index.html">Back to the start</a>.</p>'
    return shell("404.html", "Page not found", "That page does not exist.", None, body)


def main():
    OUT.mkdir(exist_ok=True)
    (OUT / "style.css").write_text(CSS.strip() + "\n")
    (OUT / "favicon.svg").write_text(FAVICON)
    (OUT / "og.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630"><rect width="1200" height="630" fill="#0E120D"/>'
        f'<text x="60" y="220" font-family="Arial Black,Impact,sans-serif" font-size="150" font-weight="900" fill="#F3EEE6">L4D<tspan fill="#7ED13B">mcp</tspan></text>'
        f'<text x="64" y="300" font-family="system-ui,sans-serif" font-size="38" fill="#E6DFD3">Build Left 4 Dead 2 maps from code</text>'
        + "".join(f'<rect x="{64+i*270}" y="380" width="250" height="170" fill="#1A2018" stroke="{h}" stroke-width="6"/><rect x="{64+i*270}" y="380" width="250" height="14" fill="{h}"/>' for i, h in enumerate(HUES.values()))
        + "</svg>")
    (OUT / "vercel.json").write_text(json.dumps({"framework": None, "installCommand": "", "buildCommand": "", "outputDirectory": ".", "cleanUrls": True, "fluid": True}, indent=2) + "\n")
    builders = {"index.html": page_index, "tools.html": page_tools, "doom.html": page_doom, "compile.html": page_compile,
                "learned.html": page_learned, "start.html": page_start, "404.html": page_404}
    for name, fn in builders.items():
        (OUT / name).write_text(fn())
    print("wrote", len(builders), "pages to", OUT)


if __name__ == "__main__":
    main()
