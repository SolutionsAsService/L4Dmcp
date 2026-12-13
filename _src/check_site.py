#!/usr/bin/env python3
"""Check the built site: deploy files, links, favicon, figures, tool list, palette. Exits 1 on any failure."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
FIG = json.loads((ROOT / "_src" / "figures.json").read_text())
bad = []
def need(ok, msg):
    if not ok: bad.append(msg)

# --- deploy files
v = json.loads((ROOT / "vercel.json").read_text())
need(v == {"framework": None, "installCommand": "", "buildCommand": "", "outputDirectory": "site", "cleanUrls": True, "fluid": True}, "root vercel.json wrong")
vi = json.loads((SITE / "vercel.json").read_text())
need(vi.get("outputDirectory") == "." and vi.get("framework") is None and vi.get("cleanUrls") is True, "site/vercel.json wrong")
fl = json.loads((ROOT / "fluid.json").read_text())
need(fl == {"project": "l4dmcp", "static_dir": "site", "routes": [{"pattern": "/", "target": "static"}]}, "fluid.json wrong (only the pattern/target route shape is accepted)")
need("site/index.html" in (ROOT / "index.html").read_text() and "favicon.svg" in (ROOT / "index.html").read_text(), "root redirect or its favicon missing")
need(all(l.startswith("/") for l in (ROOT / ".vercelignore").read_text().split()), ".vercelignore entries must be root-anchored")
for marker in ("package.json", "next.config.js", "vite.config.js"):
    need(not (ROOT / marker).exists(), f"{marker} at the root would make the host pick a framework")

# --- pages
pages = sorted(SITE.glob("*.html"))
names = {p.name for p in pages}
tools_in_server = set(re.findall(r'^    "(l4d_[a-z_]+)": \(', (ROOT / "l4dmcp" / "server.py").read_text(), re.M))
need(len(tools_in_server) == FIG["tools"], f"figures.json says {FIG['tools']} tools, server has {len(tools_in_server)}")
for p in pages:
    t = p.read_text()
    need('rel="icon" href="favicon.svg"' in t, f"{p.name}: favicon link")
    need('<meta name="viewport"' in t and "<title>" in t and 'name="description"' in t, f"{p.name}: head")
    need(re.search(r'og:image" content="https://l4dmcp\.shadw\.app/', t) is not None, f"{p.name}: og:image must be absolute on the shadw.app address")
    for href in re.findall(r'href="([^"#]+)"', t):
        if href.startswith(("http://", "https://", "mailto:")):
            continue
        need(not href.startswith("/"), f"{p.name}: absolute path {href}")
        need((SITE / href).exists(), f"{p.name}: broken link {href}")
    # figures
    if p.name == "index.html":
        for key in ("levels_ok", "levels", "tools", "authoring_app"):
            need(str(FIG[key]) in t, f"index: missing figure {key}")
        plan = json.loads((ROOT / "_src" / "plan_e1m1.json").read_text())
        need(f'{FIG["e1m1"]["sectors"]:,} sectors' in t.replace("SECTORS", "sectors") or f'{FIG["e1m1"]["sectors"]:,}' in t, "index: sector count not shown")
        need(f'{FIG["nav"]["e1m1"]:,} nav areas' in t.lower(), "index: nav area count not shown")
        need(f'{len(plan["infected"])} infected' in t and f'{len(plan["seeds"])} nav seeds' in t, "index: plan legend counts drifted from plan_e1m1.json")
    if p.name == "doom.html":
        for k in ("e1m1", "map12"):
            need(f'{FIG["nav"][k]:,}' in t, f"doom: nav area count for {k}")
    if p.name == "tools.html":
        for tool in tools_in_server:
            need(tool in t, f"tools: {tool} not documented")
    if p.name == "doom.html":
        need(f'<td>{FIG["indoor"]}</td>' in t and f'<td>{FIG["open_air"]}</td>' in t and f'<td>{FIG["simplified"]}</td>' in t, "doom: mode counts")
        need(FIG["indoor"] + FIG["open_air"] + FIG["simplified"] == FIG["levels"] == FIG["levels_ok"], "figures: modes do not sum to levels")
        need(len(FIG["open_air_levels"]) == FIG["open_air"] and len(FIG["simplified_levels"]) == FIG["simplified"], "figures: level lists do not match counts")
need({"index.html", "tools.html", "doom.html", "compile.html", "learned.html", "start.html", "404.html"} <= names, "a page is missing")
need((SITE / "favicon.svg").exists() and "prefers-color-scheme:dark" in (SITE / "favicon.svg").read_text(), "favicon needs a dark variant")

# --- palette
sys.path.insert(0, str(Path(__file__).parent))
import palette_check
need(palette_check.main() == 0, "palette check failed")

print("\nFAIL:\n  " + "\n  ".join(bad) if bad else "\nsite check: all good")
sys.exit(1 if bad else 0)
