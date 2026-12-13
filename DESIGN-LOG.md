# L4Dmcp site: design log (2026-12-13)

**Run:** dada, Lite in effect (the person asked for a quick run), Adaptive mode (public audience), Full run type (new site), cost `lean`.
**The panel was not real.** No critic agents were convened. Every check below is a script or a measurement in the rendered page. S2 and S3 are not met.

## Traversal plan
- Brief: a multi-page, Shadw-deployable static site that explains the L4Dmcp MCP server.
- Pages (multi-page because the site has five distinct topics): Home, Tools, Doom, Compile, Learned, Start, plus 404.
- Tools: Python build script (`_src/build_site.py`), `_src/check_site.py`, `_src/palette_check.py`, the built-in browser for measurement. No graph tooling used.

## M1 Palette (BREAK from a house palette)
Source: Doom's own item colours, the yellow, red and blue keycards and green armour. The subject is Doom to L4D2, so the hues come from the thing being converted.
One hue per section: Tools yellow `#F5C518`, Doom red `#E5392B`, Compile blue `#3B82F6`, Learned green `#3DBE5B`. Zones: a near-black hero ground `#14100E`, a tinted wash per section page, bone `#F3EEE6` body ground.
Measured by `_src/palette_check.py`: minimum pairwise ΔE76 between hues is 72.8 (need 30); hues on the night ground are 4.46:1 or better (need 3:1); darkened ink on bone is 4.68:1 or better (need 4.5:1); text on night 16.4:1. Meaning is never by hue alone: every card carries a label and a number.

## M2 Landing graphic (Landing rule)
One composed figure: four keycards, one per section, each with a computed figure and a link, above the path one real level takes (E1M1: wad, vmf, bsp, in-game map). All figures come from `_src/figures.json` and `check_site.py` asserts the pages show them.
Desktop and phone are separate figures, because one cannot fit both. Recorded choice.

## Measurements (rendered, built-in browser)
| Check | Result |
|---|---|
| 1280x800 hero bounding box | top 255, **bottom 676** (fold 800), no sideways scroll |
| 375x812 hero, first build | bottom **902**: FAIL (header, title and lede above it) |
| Fix | lede moved below the figure on phones, shorter figure (viewBox 360x548) |
| 375x812 hero, after fix | top 214, **bottom 736** (fold 812), no sideways scroll, smallest figure text 12.4 px |
| Captions on the phone cards | clipped ("the Authoring Tools that w…"): fixed with shorter phone captions, then looked at |
| Every other page at 375 px | no sideways scroll, text 12.88 px or larger, no standalone target under 44 px |
| Links, favicon, og:image, figures, tool list | `check_site.py`: all good |

## Deploy files
Root `vercel.json`, `site/vercel.json`, `fluid.json` (strict route shape), root `index.html` redirect with favicon, root-anchored `.vercelignore`. `check_site.py` fails if any disagree or if a framework marker appears at the root. Canonical and `og:image` use `https://l4dmcp.shadw.app/`. Not deployed.

## Open frontier (resume here)
- No critic panel was run. Resume with a `full` setting: Krug (five-second test), Debord (claims), Cairo (measurement), Mace (focus visibility).
- Not measured: touch-pointer taps, focus-visible rings, dark colour scheme for the page body (only the favicon has a dark variant).
- `og.svg` is an SVG; some social crawlers want PNG.
- Header nav wraps to two rows on a phone.
- Hero bytes before first use were not recorded (all assets are tiny, no images).

## Second Lite pass: L4D look (2026-12-13)
Request: more L4D feel, green and red accents, zombie feel. Panel not convened (Lite).
- **M3 (BREAK from the keycard-on-bone look):** the whole site goes to a grimy near-black ground with a faint noise layer, infected green for the logo and Learned, blood red for the header edge, footer edge, notes and Doom, hazard yellow for Tools, survivor blue for Compile. Impact stencil headings in capitals, blood drips under the hero and every section banner, a slow light-flicker on the logo (off when reduced motion is requested).
- Palette check rewritten for the dark grounds: min pairwise ΔE76 between hues 55.5 (need 30); every hue and text colour at 4.5:1 or better on every ground it sits on (worst: Doom red 5.10 on panel, Compile blue 5.89 on panel). The first red (#F0483A) failed at 3.86 to 4.43 on some grounds and was lightened to #F6594B.
- Measured after the change: 1280x800 hero bottom 689 of 800; 375x812 hero bottom 744 of 812; no sideways scroll and no text under 12.88 px on all six pages at 375 px. Looked at a screenshot of the desktop home and the phone Doom page.
- Not re-measured: focus rings and touch taps. The drip is decoration with `aria-hidden`.

## Nav pass (2026-12-13)
Site updated for the tenth tool (`l4d_nav_build`) and the nav results; `check_site.py` asserts the tool count against the server and the area counts against `figures.json`. Layout unchanged. Not re-measured in a browser after this text-only change.

## Third pass: less cheese, a real signature visual (2026-12-13)
Request: the L4D look read as cheesy and cheap (a C); improve the theming. Panel not convened (Lite).
- **M4 (BREAK):** the hero's generic keycards-and-arrows path is replaced by the real E1M1 floor plan, drawn from the WAD by `_src/make_plan.py` (walls red, infected green, nav seeds blue rings, start in yellow), beside the four section cards. The counts in its legend come from the plan data and are asserted by `check_site.py`.
- **Removed as cheese:** blood drips, the logo flicker, the noise layer, all-caps navigation and sub-headings. Kept: the dark green ground, the red rule, stencil title type.
- **Added:** a quiet "Chapter N of 5" kicker on each page, and a red-to-section-colour rule under each banner.
- Measured after: 1280x800 hero bottom 691 of 800, smallest figure text 14.4 px; 375x812 hero bottom 755 of 812, smallest figure text 12.4 px (a 11.9 px label was found and fixed); no sideways scroll and no text under 12.88 px on any page at 375 px.
- Open: a screenshot gallery of the maps in the game was not added because the game was not to be run; focus rings and taps still unmeasured.
