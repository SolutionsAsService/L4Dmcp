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

# Doom's own item colours: yellow, red and blue keycards, green armour
HUES = {"tools": "#F5C518", "doom": "#E5392B", "compile": "#3B82F6", "learned": "#3DBE5B"}
# the same hues, darkened until they read as text on the bone ground
INK = {"tools": "#7A5C00", "doom": "#B3261A", "compile": "#1D4FBF", "learned": "#1E7A34"}
NIGHT, BONE = "#14100E", "#F3EEE6"
PANEL, TEXT_D, TEXT_L = "#221C19", "#F3EEE6", "#1A1512"

def main():
    bad = 0
    print("min pairwise dE76 between category hues:")
    for (a,ha),(b,hb) in itertools.combinations(HUES.items(),2):
        d=de(ha,hb); print(f"  {a:8s} {b:8s} {d:5.1f}", "" if d>=30 else "  <-- FAIL"); bad += d<30
    print("hue vs night ground (marks and large text need 3:1):")
    for k,h in HUES.items():
        c=contrast(h,NIGHT); print(f"  {k:8s} {c:5.2f}", "" if c>=3 else "  <-- FAIL"); bad += c<3
    print("ink vs bone ground (small text needs 4.5:1):")
    for k,h in INK.items():
        c=contrast(h,BONE); print(f"  {k:8s} {c:5.2f}", "" if c>=4.5 else "  <-- FAIL"); bad += c<4.5
    for name,(fg,bg) in {"body on bone":(TEXT_L,BONE),"text on night":(TEXT_D,NIGHT),"text on panel":(TEXT_D,PANEL)}.items():
        c=contrast(fg,bg); print(f"  {name:14s} {c:5.2f}", "" if c>=4.5 else "  <-- FAIL"); bad += c<4.5
    return bad
if __name__=="__main__": sys.exit(1 if main() else 0)
