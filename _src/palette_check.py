"""Measure the site palette: CIE76 distance between category hues, WCAG contrast per zone."""
import itertools, math, sys

def rgb(h): h=h.lstrip('#'); return [int(h[i:i+2],16)/255 for i in (0,2,4)]
def lin(c): return c/12.92 if c<=0.04045 else ((c+0.055)/1.055)**2.4
def lum(h): r,g,b=[lin(c) for c in rgb(h)]; return 0.2126*r+0.7152*g+0.0722*b
def contrast(a,b): la,lb=sorted((lum(a),lum(b)),reverse=True); return (la+0.05)/(lb+0.05)
def lab(h):
    r,g,b=[lin(c) for c in rgb(h)]
    x=(0.4124*r+0.3576*g+0.1805*b)/0.95047; y=0.2126*r+0.7152*g+0.0722*b; z=(0.0193*r+0.1192*g+0.9505*b)/1.08883
    f=lambda t: t**(1/3) if t>0.008856 else 7.787*t+16/116
    return 116*f(y)-16, 500*(f(x)-f(y)), 200*(f(y)-f(z))
def de(a,b): return math.dist(lab(a),lab(b))

# L4D look: hazard yellow, blood red, survivor blue, infected green on grimy near-black
HUES = {"tools": "#F5C518", "doom": "#F6594B", "compile": "#4C9BFF", "learned": "#7ED13B"}
GROUNDS = {"ground": "#0E120D", "panel": "#1A2018", "tools wash": "#262107", "doom wash": "#2D0F0D",
           "compile wash": "#0E1B2E", "learned wash": "#13240D", "note": "#1F1210", "code": "#252D21"}
TEXT, MUTED = "#E9E6DC", "#D5D6C8"

def main():
    bad = 0
    print("min pairwise dE76 between category hues (need 30):")
    for (a,ha),(b,hb) in itertools.combinations(HUES.items(),2):
        d=de(ha,hb); print(f"  {a:8s} {b:8s} {d:5.1f}", "" if d>=30 else "  <-- FAIL"); bad += d<30
    print("every hue and text colour against every ground it sits on (need 4.5:1):")
    worst={}
    for gname,g in GROUNDS.items():
        own = gname.split()[0]
        for k,h in {**HUES,"text":TEXT,"muted":MUTED}.items():
            if k in HUES and gname.endswith("wash") and k != own: continue  # a hue only sits on its own wash
            if k in HUES and gname in ("note","code"): continue            # note and code blocks carry text, not hues
            c=contrast(h,g)
            if k not in worst or c<worst[k][0]: worst[k]=(c,gname)
            if c<4.5: print(f"  FAIL {k} on {gname}: {c:.2f}"); bad+=1
    for k,(c,g) in worst.items(): print(f"  {k:8s} worst {c:5.2f} on {g}")
    return bad
if __name__=="__main__": sys.exit(1 if main() else 0)
