#!/usr/bin/env python3
"""Generates every animated SVG card of the GitHub profile README.

    python profile/render.py            # animated cards -> profile/cards/
    STATIC=1 python profile/render.py   # final frame only (no animation)

Optional env: GITHUB_TOKEN (live data), PROFILE_USER, CARDS_DIR.
Each card is a self-contained SVG that works inside GitHub's image sandbox:
no JavaScript, one inline <style> (CSS keyframes) plus SMIL, fonts subset to the
exact characters used and embedded as base64 WOFF.  Every data-driven card says
"sample data" on itself when the live GitHub API could not be reached.
"""
import base64, datetime as dt, io, json, math, os, random, re, sys, urllib.request
from pathlib import Path
from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ.get("CARDS_DIR") or HERE / "cards")
FONT_DIR = HERE / "fonts"
USER = os.environ.get("PROFILE_USER", "rohaanmangi")
STATIC = os.environ.get("STATIC") == "1"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
DW, MW = 1280, 480                      # desktop / mobile card widths

# ---------------------------------------------------------------- theme ----
BG, BORDER, TEXT, MUTED = "#0B1220", "#1E2D45", "#EAF2FF", "#8FA3BF"
PANEL, INK = "#111C30", "#06101F"
A1, A2, A3, A4 = "#3B9EFF", "#7CC4FF", "#2DD4BF", "#BFDBFE"      # accents
HEAT = ["#141E30", "#12335C", "#1D5A9E", "#2F80D8", "#58AEFF", "#B5DCFF"]
SLICE = ["#3B9EFF", "#2DD4BF", "#7CC4FF", "#1D6FD0", "#BFDBFE", "#38BDF8"]

# -------------------------------------------------------------- content ----
NAME = "Rohaan Mangi"
HEADLINE = "Building Intelligent Applications with Python & AI"
ROLES = ["Building with Python.", "Exploring Artificial Intelligence.",
         "Experimenting with Multi-Agent Systems.", "Turning ideas into working projects."]
STATUS = "building AI agents"
EMAIL = "rohaanmangi16@gmail.com"
LINKEDIN = "https://www.linkedin.com/in/rohaan-mangi-016891347"
FOOTER = "Open to ideas and collaboration. Let's build something intelligent."
CHAT = [("So, who are you?", "I'm Rohaan, a Python developer who turns AI ideas into working software."),
        ("What's your craft?", "Multi-agent systems, RAG assistants and data stories that go from notebook to real product."),
        ("What drives you?", "Taking a messy problem and shipping a clean, intelligent solution."),
        ("What's the mission?", "To engineer AI that is useful, reliable and built to solve real problems.")]
STACK = [("languages · ai & ml", A1, ["Python", "JavaScript", "HTML", "CSS", "PyTorch", "TensorFlow", "Scikit-Learn", "Pandas", "NumPy"]),
         ("ai engineering", A3, ["LangChain", "LangGraph", "MCP", "RAG", "FastAPI"]),
         ("data & tools", A2, ["PostgreSQL", "MySQL", "SQLite", "Git", "GitHub", "Postman", "VS Code", "Figma"])]
ORBIT = ["Python", "PyTorch", "TensorFlow", "Scikit-Learn", "LangChain", "LangGraph", "FastAPI", "PostgreSQL"]
PROJECTS = [
    dict(repo="AI-Development-Agents", lang="Python", flow=["plan", "write", "review"], color=A1,
         desc="Describe a Python program and a supervised team of AI agents plans it, writes it and reviews it, with live progress.",
         tech=["LangGraph", "FastAPI", "Next.js", "PostgreSQL", "MCP"]),
    dict(repo="Xander-Langgraph-Bot", lang="Python", flow=["query", "supervisor", "worker"], color=A3,
         desc="Customer support chatbot for a demo restaurant: a LangGraph supervisor routes menu, complaint and discount questions to worker agents.",
         tech=["LangGraph", "FastAPI", "Next.js", "SQLite"]),
    dict(repo="Xander-Restaurant-AI-Assistant", lang="Jupyter Notebook", flow=["query", "retrieve", "generate"], color=A2,
         desc="Restaurant support assistant built on Retrieval-Augmented Generation: it answers from a knowledge base and uses function calling.",
         tech=["Python", "OpenRouter", "ChromaDB", "RAG"]),
    dict(repo="EDA-Project", lang="Jupyter Notebook", flow=["load", "explore", "visualize"], color=A4,
         desc="What shapes a tip? Exploratory analysis of 244 restaurant bills: tip percentages, correlations and outlier checks, with charts.",
         tech=["Python", "Pandas", "NumPy", "Seaborn", "Jupyter"]),
]
TOOLS = {"Python": "python", "JavaScript": "javascript", "HTML": "html5", "CSS": "css", "PyTorch": "pytorch",
         "TensorFlow": "tensorflow", "Scikit-Learn": "scikitlearn", "Pandas": "pandas", "NumPy": "numpy",
         "LangChain": "langchain", "LangGraph": "langgraph", "MCP": "modelcontextprotocol", "RAG": "rag",
         "FastAPI": "fastapi", "PostgreSQL": "postgresql", "MySQL": "mysql", "SQLite": "sqlite", "Git": "git",
         "GitHub": "github", "Postman": "postman", "VS Code": "vscode", "Figma": "figma", "Next.js": "nextdotjs",
         "OpenRouter": "openrouter", "ChromaDB": "chromadb", "Seaborn": "seaborn", "Jupyter": "jupyter",
         "Gmail": "gmail", "LinkedIn": "linkedin"}
ICONS = json.loads((HERE / "icons.json").read_text())

# -------------------------------------------------------------- helpers ----
def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

def n(x):
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s

def rgb(h):
    h = h.lstrip("#"); h = "".join(ch * 2 for ch in h) if len(h) == 3 else h; return [int(h[i:i + 2], 16) for i in (0, 2, 4)]

def mix(a, b, t):
    A, B = rgb(a), rgb(b); return "#%02X%02X%02X" % tuple(round(A[i] + (B[i] - A[i]) * t) for i in range(3))

def lum(h):
    r, g, b = [v / 255 for v in rgb(h)]; return 0.2126 * r + 0.7152 * g + 0.0722 * b

def brand(h):
    c = "#" + h.lstrip("#"); return c if lum(c) < 0.7 else mix(c, "#000000", 0.45)   # darken very light brand colours

def pct(t, P): return t / P * 100

# ---------------------------------------------------------------- fonts ----
class Font:
    def __init__(self, path):
        self.path = path; self.t = TTFont(path); self.cmap = self.t.getBestCmap()
        self.hm = self.t["hmtx"].metrics; self.upm = self.t["head"].unitsPerEm
    def tw(self, text, size):                       # exact advance width from hmtx
        tot = 0
        for ch in text:
            g = self.cmap.get(ord(ch)); tot += self.hm.get(g, self.hm.get(".notdef", (self.upm // 2, 0)))[0]
        return tot * size / self.upm

def _font(pkg, w, fallback):
    p = FONT_DIR / f"{pkg}-latin-{w}-normal.woff"
    if not p.exists():
        try:
            FONT_DIR.mkdir(exist_ok=True)
            url = f"https://cdn.jsdelivr.net/npm/@fontsource/{pkg}@5/files/{pkg}-latin-{w}-normal.woff"
            p.write_bytes(urllib.request.urlopen(url, timeout=25).read())
        except Exception as e:
            print(f"  ! could not fetch {pkg} {w} ({e}); using fallback font", file=sys.stderr)
            return Font(fallback)
    return Font(p)

DJV = "/usr/share/fonts/truetype/dejavu/"
FONTS = {("sans", 500): _font("bricolage-grotesque", 500, DJV + "DejaVuSans.ttf"),
         ("sans", 700): _font("bricolage-grotesque", 700, DJV + "DejaVuSans-Bold.ttf"),
         ("sans", 800): _font("bricolage-grotesque", 800, DJV + "DejaVuSans-Bold.ttf"),
         ("mono", 400): _font("fragment-mono", 400, DJV + "DejaVuSansMono.ttf")}

def subset_b64(font, chars):
    o = subset.Options(); o.flavor = "woff"; o.layout_features = ["kern"]; o.hinting = False
    o.name_IDs = []; o.notdef_outline = True; o.drop_tables += ["FFTM"]
    f = TTFont(font.path); s = subset.Subsetter(o); s.populate(text="".join(sorted(chars) + [" "])); s.subset(f)
    f.flavor = "woff"; b = io.BytesIO(); f.save(b); return base64.b64encode(b.getvalue()).decode()

# ----------------------------------------------------------------- card ----
BASECSS = (".m{font-family:FM,monospace}.t{font-family:BG,sans-serif}.fb{transform-box:fill-box;transform-origin:center}"
           ".fbb{transform-box:fill-box;transform-origin:50% 100%}.still{display:none}"
           "@media (prefers-reduced-motion:reduce){*{animation:none!important}.anim{display:none}.still{display:inline}}")

class Card:
    def __init__(self, name, w, h, label, frame=True):
        self.name, self.w, self.h, self.label, self.frame = name, w, h, label, frame
        self.defs, self.body, self.css, self.used, self.uid = [], [], [], {}, 0
    def id(self, p="i"):
        self.uid += 1; return f"{p}{self.uid}"
    def add(self, *x): self.body.extend(x)
    def tw(self, t, kind="sans", wt=500, size=16): return FONTS[(kind, wt)].tw(t, size)
    def text(self, x, y, t, kind="sans", wt=500, size=16, fill=TEXT, anchor="start", extra=""):
        self.used.setdefault((kind, wt), set()).update(t)
        cls = "m" if kind == "mono" else "t"
        return (f'<text x="{n(x)}" y="{n(y)}" class="{cls}" font-weight="{wt}" font-size="{n(size)}" fill="{fill}" '
                f'text-anchor="{anchor}" {extra}>{esc(t)}</text>')
    def wrap(self, t, kind, wt, size, maxw):
        lines, cur = [], ""
        for w in t.split():
            tr = (cur + " " + w).strip()
            if cur and self.tw(tr, kind, wt, size) > maxw: lines.append(cur); cur = w
            else: cur = tr
        return lines + ([cur] if cur else [])
    def kf(self, name, frames):
        if STATIC: return
        self.css.append("@keyframes %s{%s}" % (name, "".join("%s%%{%s}" % (n(min(max(p, 0), 100)), c) for p, c in frames)))
    def rule(self, sel, decl, always=False):
        if always or not STATIC: self.css.append(sel + "{" + decl + "}")
    def svg(self):
        faces = ""
        for (kind, wt), chars in self.used.items():
            fam = "FM" if kind == "mono" else "BG"
            faces += ("@font-face{font-family:%s;font-weight:%d;src:url(data:font/woff;base64,%s) format('woff')}"
                      % (fam, wt, subset_b64(FONTS[(kind, wt)], chars)))
        fr = (f'<rect x=".5" y=".5" width="{self.w - 1}" height="{self.h - 1}" rx="18" fill="{BG}" stroke="{BORDER}"/>'
              if self.frame else "")
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{n(self.h)}" viewBox="0 0 {self.w} {n(self.h)}" '
                f'role="img" aria-label="{esc(self.label)}"><title>{esc(self.label)}</title>'
                f'<style>{faces}{BASECSS}{"".join(self.css)}</style><defs>{"".join(self.defs)}</defs>{fr}{"".join(self.body)}</svg>')

def twin(anim, still):
    """SMIL cannot be switched off by CSS, so animated parts get a static twin shown under reduced motion."""
    return still if STATIC else f'<g class="anim">{anim}</g><g class="still">{still}</g>'

def animate(attr, vals, times, dur, extra=""):
    if STATIC: return ""
    return (f'<animate attributeName="{attr}" calcMode="discrete" dur="{n(dur)}s" repeatCount="indefinite" '
            f'keyTimes="{";".join("%.5f" % t for t in times)}" values="{";".join(n(v) for v in vals)}"{extra}/>')

def logo(name, x, y, size, fill=None):
    ic = ICONS[TOOLS[name]]; x0, y0, vw, vh = map(float, ic["vb"].split()); s = size / max(vw, vh)
    return (f'<path transform="translate({n(x)} {n(y)}) scale({n(s)}) translate({n(-(x0 + vw / 2))} {n(-(y0 + vh / 2))})" '
            f'd="{ic["d"]}" fill="{fill or brand(ic["hex"])}"/>')

def sample_tag(card, d, x, y, anchor="end"):
    if d["sample"]:
        card.add(card.text(x, y, "sample data", "mono", 400, 12, MUTED, anchor,
                           f'opacity=".8"'))

# ----------------------------------------------------------------- data ----
def http(url, payload=None, headers=None, timeout=25):
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload else None, headers=headers or {})
    return urllib.request.urlopen(req, timeout=timeout).read()

GQL = """query($login:String!){user(login:$login){name avatarUrl createdAt followers{totalCount}
 repositories(ownerAffiliations:OWNER,isFork:false,first:100,orderBy:{field:PUSHED_AT,direction:DESC}){totalCount
  nodes{name stargazerCount primaryLanguage{name} languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}
 repositoriesContributedTo(first:1,contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY]){totalCount}
 pullRequests{totalCount} issues{totalCount}
 contributionsCollection{totalCommitContributions restrictedContributionsCount
  contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""

def notebook_python_bytes(repo):
    """Jupyter notebooks are mostly JSON/outputs; count only code-cell source as Python."""
    h = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json"}
    tree = json.loads(http(f"https://api.github.com/repos/{USER}/{repo}/git/trees/HEAD?recursive=1", headers=h))
    tot = 0
    for t in tree.get("tree", [])[:3000]:
        if t["path"].endswith(".ipynb") and t.get("size", 0) < 4_000_000:
            blob = json.loads(http(t["url"], headers=h)); nb = json.loads(base64.b64decode(blob["content"]))
            tot += sum(len("".join(c.get("source", [])).encode()) for c in nb.get("cells", []) if c.get("cell_type") == "code")
    return tot

def live_data():
    h = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    u = json.loads(http("https://api.github.com/graphql", {"query": GQL, "variables": {"login": USER}}, h))["data"]["user"]
    days = [(x["date"], x["contributionCount"]) for w in u["contributionsCollection"]["contributionCalendar"]["weeks"]
            for x in w["contributionDays"]]
    langs, est = {}, False
    for r in u["repositories"]["nodes"]:
        for e in r["languages"]["edges"]:
            nm = e["node"]["name"]
            if nm == "Jupyter Notebook":
                try:
                    py = notebook_python_bytes(r["name"]); langs["Python"] = langs.get("Python", 0) + py; est = True; continue
                except Exception as ex: print("  ! notebook estimate failed:", ex, file=sys.stderr)
            langs[nm] = langs.get(nm, 0) + e["size"]
    cc = u["contributionsCollection"]
    return dict(sample=False, days=days, langs=sorted(langs.items(), key=lambda x: -x[1]), lang_est=est,
                followers=u["followers"]["totalCount"], stars=sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
                repos=u["repositories"]["totalCount"], contrib=cc["contributionCalendar"]["totalContributions"],
                commits=cc["totalCommitContributions"] + cc["restrictedContributionsCount"], prs=u["pullRequests"]["totalCount"],
                issues=u["issues"]["totalCount"], contributed_to=u["repositoriesContributedTo"]["totalCount"],
                created=u["createdAt"][:10], avatar=u["avatarUrl"])

def sample_data():
    r = random.Random(7); today = dt.date.today(); days = []
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7 + 52 * 7)          # a Sunday, 53 calendar columns
    for i in range((today - start).days + 1):
        dd = start + dt.timedelta(days=i); w = 0.15 if dd.weekday() >= 5 else 0.6
        days.append((dd.isoformat(), 0 if r.random() > w else r.choice([1, 1, 2, 3, 4, 6, 9, 13])))
    return dict(sample=True, days=days, langs=[("Python", 61000), ("TypeScript", 22000), ("HTML", 9000), ("CSS", 5000), ("Shell", 2500)],
                lang_est=False, followers=12, stars=8, repos=15, contrib=sum(c for _, c in days), commits=sum(c for _, c in days) * 7 // 10,
                prs=14, issues=5, contributed_to=3, created="2025-06-01", avatar=None)

def avatar_image(d):
    try:
        raw = http(f"https://avatars.githubusercontent.com/{USER}?s=400"); im = Image.open(io.BytesIO(raw)).convert("RGB"); d["photo"] = True
    except Exception as e:
        print("  ! avatar not reachable, drawing a placeholder silhouette:", e, file=sys.stderr)
        im = Image.new("RGB", (400, 400), "#1E3A66"); g = ImageDraw.Draw(im)
        for y in range(400): g.line([(0, y), (400, y)], fill=mix("#1E3A66", "#0B1220", y / 400))
        g.ellipse([140, 80, 260, 200], fill="#6F93C8"); g.ellipse([60, 230, 340, 520], fill="#6F93C8"); d["photo"] = False
    return im.resize((400, 400), Image.LANCZOS)

def jpeg_b64(im, size, q=80):
    b = io.BytesIO(); im.resize((size, size), Image.LANCZOS).save(b, "JPEG", quality=q, optimize=True)
    return base64.b64encode(b.getvalue()).decode()

def load_data():
    try:
        if not TOKEN: raise RuntimeError("GITHUB_TOKEN not set")
        d = live_data()
    except Exception as e:
        print("  ! using clearly-labelled SAMPLE data:", e, file=sys.stderr); d = sample_data()
    d["img"] = avatar_image(d); d["today"] = dt.date.fromisoformat(d["days"][-1][0]); return d

def streaks(days):
    cnt = [c for _, c in days]; dts = [dt.date.fromisoformat(x) for x, _ in days]
    i = len(cnt) - 1
    if cnt[i] == 0: i -= 1                                   # today may still be empty
    end = i
    while i >= 0 and cnt[i] > 0: i -= 1
    cur = (end - i, dts[i + 1] if end - i else None, dts[end] if end - i else None)
    best = (0, 0, 0); s = None
    for j, c in enumerate(cnt + [0]):
        if c > 0 and s is None: s = j
        if c == 0 and s is not None:
            if j - s > best[0]: best = (j - s, s, j - 1)
            s = None
    return cur, (best[0], dts[best[1]], dts[best[2]]) if best[0] else (0, None, None)

def rng(a, b, short=False):
    f = (lambda x: f"{x:%b} {x.day} '{x:%y}") if short else (lambda x: f"{x:%b} {x.day}, {x.year}")
    return f"{f(a)} - {f(b)}" if a else "no streak yet"

def rank(d):
    ex = lambda x, m: 1 - 2 ** (-x / m); ln = lambda x, m: x / (x + m)
    parts = [(2, ex(d["commits"], 250)), (3, ex(d["prs"], 50)), (1, ex(d["issues"], 25)), (4, ln(d["stars"], 50)), (1, ex(d["followers"], 10))]
    top = (1 - sum(w * v for w, v in parts) / sum(w for w, _ in parts)) * 100
    for lim, lab in [(1, "S"), (12.5, "A+"), (25, "A"), (37.5, "A-"), (50, "B+")]:
        if top <= lim: return lab, max(top, 1)
    return "B", top

def kfmt(v): return f"{v / 1000:.1f}k".replace(".0k", "k") if v >= 1000 else str(v)


# ------------------------------------------------------------ typewriter ----
def typewriter(c, slots, P, size, fill, cursor, kind="mono", wt=400):
    """SMIL typewriter: every slot is text clipped by a rect whose width steps char by char; one block cursor follows."""
    out, ct, cxs, cys = [], [], [], []
    def put(t, x, y):
        if ct and t <= ct[-1]: cxs[-1], cys[-1] = x, y
        else: ct.append(t); cxs.append(x); cys.append(y)
    put(0.0, slots[0]["x"], slots[0]["y"])
    for sl in slots:
        t = sl["text"]; N = len(t); ws = [c.tw(t[:j], kind, wt, size) for j in range(N + 1)]
        times, vals = [0.0], [0.0]
        for j in range(1, N + 1):
            tt = (sl["t0"] + (sl["t1"] - sl["t0"]) * j / N) / P
            if tt > times[-1]: times.append(tt); vals.append(ws[j])
        if sl["end"] < P - 1e-6: times.append(sl["end"] / P); vals.append(0.0)
        cid = c.id("tc")
        c.defs.append(f'<clipPath id="{cid}"><rect x="{n(sl["x"])}" y="{n(sl["y"] - size * 1.05)}" width="0" height="{n(size * 1.5)}">'
                      f'{animate("width", vals, times, P)}</rect></clipPath>')
        out.append(c.text(sl["x"], sl["y"], t, kind, wt, size, fill, extra=f'clip-path="url(#{cid})"'))
        put(sl["t0"] / P, sl["x"], sl["y"])
        for j in range(1, N + 1): put((sl["t0"] + (sl["t1"] - sl["t0"]) * j / N) / P, sl["x"] + ws[j], sl["y"])
    cw = size * .62
    out.append(f'<rect class="blink" x="{n(cxs[0])}" y="{n(cys[0] - size * .98)}" width="{n(cw)}" height="{n(size * 1.2)}" rx="1" fill="{cursor}">'
               f'{animate("x", cxs, ct, P)}{animate("y", [v - size * .98 for v in cys], ct, P)}</rect>')
    return "".join(out)

# ---------------------------------------------------------------- header ----
def header(d, m):
    W = MW if m else DW; k = .68 if m else 1.0
    D = 280 * k; R = D / 2; cx = W / 2 if m else 272; cy = 190 if m else 262
    orb = R + 88 * k; dr = 20 * k
    c = Card("header-m" if m else "header", W, 0, f"{NAME}: GitHub profile header")
    wk = [sum(x for _, x in d["days"][-364:][i * 7:i * 7 + 7]) for i in range(52)]; mx = max(wk) or 1
    # gradients / clip
    c.defs.append(f'<clipPath id="av"><circle cx="{n(cx)}" cy="{n(cy)}" r="{n(R)}"/></clipPath>'
                  f'<linearGradient id="rg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{A1}"/><stop offset=".5" stop-color="{A2}"/><stop offset="1" stop-color="{A3}"/></linearGradient>'
                  f'<linearGradient id="swg"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    # halo of 52 radial bars (weekly contributions, heat colours)
    rb = R + 15 * k + 6; bars = []
    for i, v in enumerate(wk):
        ln = (5 + 38 * v / mx) * k; f = v / mx
        col = HEAT[1] if v == 0 else HEAT[2] if f < .25 else HEAT[3] if f < .5 else HEAT[4] if f < .75 else HEAT[5]
        bars.append(f'<g transform="translate({n(cx)} {n(cy)}) rotate({n(i * 360 / 52)})"><rect class="hb fbb" x="{n(-1.9 * k - .3)}" y="{n(-rb - ln)}" '
                    f'width="{n(3.8 * k + .6)}" height="{n(ln)}" rx="{n(1.9 * k)}" fill="{col}" style="animation-delay:{n(i * .035)}s"/></g>')
    c.add("".join(bars))
    c.add(f'<circle class="ring" cx="{n(cx)}" cy="{n(cy)}" r="{n(R + 8 * k)}" fill="none" stroke="url(#rg)" stroke-width="{n(5 * k)}" style="transform-origin:{n(cx)}px {n(cy)}px"/>')
    # photo: ~450 tiles assemble, cross-fade into the real photo, scan sweep, scatter, rebuild
    N = 24; s = D / N; r = random.Random(3); small = d["img"].resize((N, N), Image.BOX); tiles = []
    for j in range(N):
        for i in range(N):
            ox, oy = (i + .5) * s - R, (j + .5) * s - R
            if math.hypot(ox, oy) <= R - s * .15:
                a = r.uniform(0, 6.283); dist = r.uniform(240, 520) * (k + .3)
                tiles.append(f'<rect class="tl fb" x="{n(cx + ox - s / 2)}" y="{n(cy + oy - s / 2)}" width="{n(s + .5)}" height="{n(s + .5)}" '
                             f'fill="#%02X%02X%02X" style="--dx:{n(math.cos(a) * dist)}px;--dy:{n(math.sin(a) * dist)}px;--r:{n(r.uniform(-540, 540))}deg;animation-delay:{n(r.uniform(0, .9))}s"/>' % small.getpixel((i, j)))
    c.add(f'<image class="ph" href="data:image/jpeg;base64,{jpeg_b64(d["img"], int(D * 1.5))}" x="{n(cx - R)}" y="{n(cy - R)}" width="{n(D)}" height="{n(D)}" clip-path="url(#av)" preserveAspectRatio="xMidYMid slice"/>')
    if not STATIC:
        c.add(f'<g clip-path="url(#av)">{"".join(tiles)}<rect class="sw" x="{n(cx - R - 70)}" y="{n(cy - R)}" width="70" height="{n(D)}" fill="url(#swg)"/></g>')
    c.rule(".tl", "animation:tl 14s cubic-bezier(.2,.8,.2,1) infinite"); c.rule(".ph", "animation:ph 14s linear infinite")
    c.rule(".sw", "animation:sw 14s ease-in-out infinite;opacity:0"); c.rule(".ring", "animation:spin 9s linear infinite")
    c.rule(".hb", "animation:hb 14s ease-out infinite")
    hide = "opacity:0;transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.3)"
    c.kf("tl", [(0, hide), (13, "opacity:1;transform:none"), (24, "opacity:1;transform:none"), (30, "opacity:0;transform:none"), (74, "opacity:0;transform:none"),
                (78, "opacity:1;transform:none"), (84, "opacity:1;transform:none"), (96, hide), (100, hide)])
    c.kf("ph", [(0, "opacity:0"), (18, "opacity:0"), (28, "opacity:1"), (74, "opacity:1"), (80, "opacity:0"), (100, "opacity:0")])
    c.kf("sw", [(0, "opacity:0;transform:translateX(0)"), (34, "opacity:0;transform:translateX(0)"), (35, f"opacity:1;transform:translateX(0)"),
                (50, f"opacity:1;transform:translateX({n(D + 80)}px)"), (51, "opacity:0"), (100, "opacity:0")])
    c.kf("spin", [(0, "transform:rotate(0)"), (100, "transform:rotate(360deg)")]); c.kf("spinr", [(0, "transform:rotate(0)"), (100, "transform:rotate(-360deg)")])
    c.kf("hb", [(0, "transform:scaleY(.05)"), (9, "transform:scaleY(1.12)"), (13, "transform:scaleY(1)"), (90, "transform:scaleY(1)"), (97, "transform:scaleY(.05)"), (100, "transform:scaleY(.05)")])
    # orbiting tech logos on a dashed circle
    ol = []
    for i, nm in enumerate(ORBIT):
        a = 2 * math.pi * i / len(ORBIT) - math.pi / 2
        ol.append(f'<g transform="translate({n(cx + orb * math.cos(a))} {n(cy + orb * math.sin(a))})"><g class="cr fb"><circle r="{n(dr)}" fill="#F3EEE6" stroke="{BORDER}" stroke-width="1.5"/>{logo(nm, 0, 0, dr * 1.12)}</g></g>')
    c.add(f'<circle cx="{n(cx)}" cy="{n(cy)}" r="{n(orb)}" fill="none" stroke="{MUTED}" stroke-opacity=".4" stroke-dasharray="3 8" stroke-linecap="round"/>'
          f'<g class="orb" style="transform-origin:{n(cx)}px {n(cy)}px">{"".join(ol)}</g>')
    c.rule(".orb", "animation:spin 48s linear infinite"); c.rule(".cr", "animation:spinr 48s linear infinite")
    # status bubble
    fs = 12 if m else 13; bw = c.tw(STATUS, "mono", 400, fs) + 46; by = cy + R - 6
    c.add(f'<g class="fl"><rect x="{n(cx - bw / 2)}" y="{n(by)}" width="{n(bw)}" height="{n(30 * (.9 if m else 1))}" rx="15" fill="{PANEL}" stroke="{A1}" stroke-opacity=".6"/>'
          f'<circle class="pulse fb" cx="{n(cx - bw / 2 + 17)}" cy="{n(by + 15 * (.9 if m else 1))}" r="4.5" fill="{A3}"/>'
          + c.text(cx - bw / 2 + 30, by + 19.5 * (.9 if m else 1), STATUS, "mono", 400, fs, TEXT) + "</g>")
    c.rule(".fl", "animation:fl 4.5s ease-in-out infinite"); c.kf("fl", [(0, "transform:translateY(0)"), (50, "transform:translateY(-4px)"), (100, "transform:translateY(0)")])
    c.rule(".pulse", "animation:pu 2s ease-in-out infinite"); c.kf("pu", [(0, "opacity:1;transform:scale(1)"), (50, "opacity:.45;transform:scale(1.5)"), (100, "opacity:1;transform:scale(1)")])
    c.rule(".blink", "animation:bl 1s steps(1) infinite"); c.kf("bl", [(0, "opacity:1"), (50, "opacity:0"), (100, "opacity:1")])
    # right / lower text block
    x0 = 600; ty = cy + orb + dr + 40 if m else 0
    def centre(t, kind, wt, size): return (W - c.tw(t, kind, wt, size)) / 2
    if m:
        y1, ns, y2, y3, ys = ty, 40, ty + 54, ty + 94, ty + 164; mono = 15
        segs = [("~/github", A3), ("$", MUTED), ("whoami", TEXT)]; tot = sum(c.tw(t, "mono", 400, 15) + c.tw(" ", "mono", 400, 15) for t, _ in segs) - c.tw(" ", "mono", 400, 15); xx = (W - tot) / 2
    else:
        y1, ns, y2, y3, ys = 186, 70, 272, 322, 452; mono = 20; segs = [("~/github", A3), ("$", MUTED), ("whoami", TEXT)]; xx = x0
    gapw = c.tw(" ", "mono", 400, 15 if m else 20)
    for t, col in segs:
        t = t.strip(); c.add(c.text(xx, y1, t, "mono", 400, 15 if m else 20, col)); xx += c.tw(t, "mono", 400, 15 if m else 20) + gapw
    ns = min(ns, ns * ((W - 48 if m else W - x0 - 40) / c.tw(NAME, "sans", 800, ns)))
    c.add(c.text(W / 2 if m else x0 - 2, y2, NAME, "sans", 800, ns, TEXT, "middle" if m else "start"))
    hs = 17 if m else 26
    lines = c.wrap(HEADLINE, "sans", 500, hs, W - 56 if m else W - x0 - 40)
    for li, ln in enumerate(lines): c.add(c.text(W / 2 if m else x0, y3 + li * hs * 1.35, ln, "sans", 500, hs, A4, "middle" if m else "start"))
    yt = (y3 + len(lines) * hs * 1.35 + 22) if m else 380; tsz = 14 if m else 24; P = len(ROLES) * 4.4
    pw = c.tw("> ", "mono", 400, tsz)
    slots = []
    for ri, role in enumerate(ROLES):
        tw0 = c.tw(role, "mono", 400, tsz); sx = ((W - tw0 - pw) / 2 + pw) if m else x0 + pw
        slots.append(dict(text=role, x=sx, y=yt, t0=ri * 4.4, t1=ri * 4.4 + 2.4, end=ri * 4.4 + 4.4))
    c.add(c.text(slots[0]["x"] - pw if not m else (W - c.tw(ROLES[0], "mono", 400, tsz) - pw) / 2, yt, ">", "mono", 400, tsz, A3))
    first = slots[0]; stillw = c.tw(first["text"], "mono", 400, tsz)
    still = (c.text(first["x"], yt, first["text"], "mono", 400, tsz, A2) +
             f'<rect x="{n(first["x"] + stillw + 2)}" y="{n(yt - tsz * .98)}" width="{n(tsz * .62)}" height="{n(tsz * 1.2)}" rx="1" fill="{A1}"/>')
    c.add(twin(typewriter(c, slots, P, tsz, A2, A1), still))
    if m: ys = yt + 66
    stats = [(kfmt(d["followers"]), "followers"), (kfmt(d["stars"]), "stars"), (kfmt(d["repos"]), "repos"), (kfmt(d["contrib"]), "contributions / yr")]
    for i, (v, lab) in enumerate(stats):
        if m: sx, vs, ls, vy, ly, anc = W * (i + .5) / 4, 26, 10, ys, ys + 22, "middle"
        else: sx, vs, ls, vy, ly, anc = x0 + i * 168, 46, 14, ys, ys + 30, "start"
        c.add(c.text(sx, vy, v, "sans", 800, vs, TEXT, anc), c.text(sx, ly, lab, "mono", 400, ls, MUTED, anc))
    c.h = (ys + 52) if m else 524
    sample_tag(c, d, W - 24, 32)
    return c

# ----------------------------------------------------------------- about ----
def about(d, m):
    W = MW if m else DW; pad = 22 if m else 40; fs = 15 if m else 21; lh = fs * 1.45; px = 14 if m else 20; py = 11 if m else 14
    maxbw = (W - 2 * pad) * (.84 if m else .62); gap = 12 if m else 16; P = 22.0
    c = Card("about-m" if m else "about", W, 0, "About me, as a chat")
    rr = 20 if m else 28; hy = pad
    c.defs.append(f'<clipPath id="mini"><circle cx="{n(pad + rr)}" cy="{n(hy + rr)}" r="{rr}"/></clipPath>')
    c.add(f'<image href="data:image/jpeg;base64,{jpeg_b64(d["img"], 120)}" x="{pad}" y="{hy}" width="{rr * 2}" height="{rr * 2}" clip-path="url(#mini)" preserveAspectRatio="xMidYMid slice"/>'
          f'<circle cx="{n(pad + rr)}" cy="{n(hy + rr)}" r="{rr}" fill="none" stroke="{A1}" stroke-width="2"/>'
          f'<circle cx="{n(pad + rr * 2 - 3)}" cy="{n(hy + rr * 2 - 3)}" r="{n(rr * .22)}" fill="{A3}" stroke="{BG}" stroke-width="2"/>')
    c.add(c.text(pad + rr * 2 + 14, hy + rr - 3, NAME, "sans", 800, 18 if m else 24, TEXT))
    c.add(c.text(pad + rr * 2 + 14, hy + rr + (16 if m else 21), "online · usually replies in a commit", "mono", 400, 11 if m else 14, A3))
    dy = hy + rr * 2 + 16; c.add(f'<line x1="{pad}" x2="{W - pad}" y1="{dy}" y2="{dy}" stroke="{BORDER}"/>'); y = dy + 22
    c.rule(".dt", "animation:dotb .9s ease-in-out infinite"); c.kf("dotb", [(0, "transform:translateY(0);opacity:.5"), (30, "transform:translateY(-5px);opacity:1"), (60, "transform:translateY(0);opacity:.5"), (100, "transform:translateY(0);opacity:.5")])
    items = [(q, False) if j == 0 else (a, True) for (q, a) in CHAT for j in (0, 1)]
    for i, (t, ans) in enumerate(items):
        lines = c.wrap(t, "sans", 500, fs, maxbw - 2 * px); bw = max(c.tw(l, "sans", 500, fs) for l in lines) + 2 * px; bh = len(lines) * lh + 2 * py
        bx = W - pad - bw if ans else pad; Ti = 1.5 + i * 2.5
        fill, tc = (A1, INK) if ans else ("#16233A", TEXT)
        g = f'<rect x="{n(bx)}" y="{n(y)}" width="{n(bw)}" height="{n(bh)}" rx="{n(min(20, bh / 2))}" fill="{fill}"/>'
        for li, l in enumerate(lines): g += c.text(bx + px, y + py + fs * .95 + li * lh, l, "sans", 500, fs, tc)
        c.add(f'<g class="cb{i}">{g}</g>')
        iw, ih = (52, 34) if m else (64, 40); ix = W - pad - iw if ans else pad
        dots = "".join(f'<circle class="dt" cx="{n(ix + iw * (.28 + .22 * q))}" cy="{n(y + ih / 2)}" r="{3.4 if m else 4}" fill="{TEXT if not ans else INK}" style="animation-delay:{q * .15}s"/>' for q in range(3))
        c.add(f'<g class="ty{i}" opacity="0"><rect x="{n(ix)}" y="{n(y)}" width="{iw}" height="{ih}" rx="{ih / 2}" fill="{fill}"/>{dots}</g>')
        c.rule(f".cb{i}", f"animation:cb{i} {P}s ease-out infinite"); c.rule(f".ty{i}", f"animation:ty{i} {P}s linear infinite")
        c.kf(f"cb{i}", [(0, "opacity:0;transform:translateY(10px)"), (pct(Ti - .01, P), "opacity:0;transform:translateY(10px)"), (pct(Ti + .35, P), "opacity:1;transform:translateY(0)"),
                        (pct(21.2, P), "opacity:1"), (pct(21.8, P), "opacity:0"), (100, "opacity:0")])
        c.kf(f"ty{i}", [(0, "opacity:0"), (pct(Ti - 1.2, P), "opacity:0"), (pct(Ti - 1.1, P), "opacity:1"), (pct(Ti - .02, P), "opacity:1"), (pct(Ti, P), "opacity:0"), (100, "opacity:0")])
        y += bh + gap
    c.h = y - gap + pad
    return c

# ------------------------------------------------------------ tech stack ----
def stack(d, m):
    W = MW if m else DW; k = .72 if m else .92; R = 30 * k; S = 40
    c = Card("stack-m" if m else "stack", W, 0, "Tech stack on three rotating 3D rings")
    c.defs.append('<radialGradient id="ballg" cx=".35" cy=".3" r=".8"><stop offset="0" stop-color="#fff"/><stop offset=".5" stop-color="#E6DFD2"/><stop offset="1" stop-color="#B7AD9E"/></radialGradient>'
                  '<radialGradient id="rim" cx=".5" cy=".5" r=".5"><stop offset=".68" stop-color="#46371F" stop-opacity="0"/><stop offset="1" stop-color="#46371F" stop-opacity=".42"/></radialGradient>'
                  '<radialGradient id="shg"><stop offset="0" stop-color="#000" stop-opacity=".55"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>')
    c.add(c.text(36 if not m else 24, 56 if not m else 46, "Tech Stack", "sans", 800, 30 if not m else 24, TEXT))
    allnames = [nm for _, _, L in STACK for nm in L]
    for idx, nm in enumerate(allnames):
        c.defs.append(f'<g id="b{idx}"><ellipse cx="0" cy="{n(R * 1.1)}" rx="{n(R * .95)}" ry="{n(R * .26)}" fill="url(#shg)"/>'
                      f'<circle r="{n(R)}" fill="url(#ballg)"/><circle r="{n(R)}" fill="url(#rim)"/>{logo(nm, 0, 0, R * 1.08)}'
                      f'<ellipse cx="{n(-R * .34)}" cy="{n(-R * .46)}" rx="{n(R * .3)}" ry="{n(R * .15)}" fill="#fff" opacity=".85" transform="rotate(-32 {n(-R * .34)} {n(-R * .46)})"/></g>')
    back, front, still, lines = [], [], [], []
    periods, dirs = [30, 24, 28], [1, -1, 1]; base = 0; H = 0
    for ri, (title, col, names) in enumerate(STACK):
        if m: rcx, ty = W / 2, 92 + ri * 214; rx, ry = 170, 44; rcy = ty + 28 + R + ry
        else: rcx, rcy = W * (2 * ri + 1) / 6, 262; rx, ry = 178, 70; ty = 132
        c.add(c.text(rcx, ty, title, "mono", 400, 13 if m else 15, col, "middle"))
        lines.append(f'<ellipse cx="{n(rcx)}" cy="{n(rcy)}" rx="{rx}" ry="{ry}" fill="none" stroke="{col}" stroke-opacity=".35" stroke-dasharray="2 7" stroke-linecap="round"/>')
        cid = c.id("cl")
        c.defs.append(f'<clipPath id="{cid}b"><rect x="0" y="0" width="{W}" height="{n(rcy)}"/></clipPath><clipPath id="{cid}f"><rect x="0" y="{n(rcy)}" width="{W}" height="2000"/></clipPath>')
        bg, fg, st = [], [], []
        for i, nm in enumerate(names):
            th0 = 2 * math.pi * i / len(names) + ri * .6; P = periods[ri]; tr, sc, op = [], [], []
            for s in range(S + 1):
                th = th0 + dirs[ri] * 2 * math.pi * s / S; dep = (math.sin(th) + 1) / 2
                tr.append(f"{n(rcx + rx * math.cos(th))},{n(rcy + ry * math.sin(th))}"); sc.append(n(.74 + .46 * dep)); op.append(n(.5 + .5 * dep))
            gi = allnames.index(nm); lab = c.text(0, R * 1.62 + 3, nm, "mono", 400, 11 if m else 12, TEXT, "middle")
            body = (f'<animateTransform attributeName="transform" type="translate" values="{";".join(tr)}" dur="{P}s" repeatCount="indefinite"/>'
                    f'<animateTransform attributeName="transform" type="scale" additive="sum" values="{";".join(sc)}" dur="{P}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values="{";".join(op)}" dur="{P}s" repeatCount="indefinite"/><use href="#b{gi}"/>{lab}')
            bg.append(f"<g>{body}</g>"); fg.append(f"<g>{body}</g>")
            th = th0; dep = (math.sin(th) + 1) / 2
            st.append((dep, f'<g transform="translate({n(rcx + rx * math.cos(th))} {n(rcy + ry * math.sin(th))}) scale({n(.74 + .46 * dep)})" opacity="{n(.5 + .5 * dep)}"><use href="#b{gi}"/>{lab}</g>'))
        back.append(f'<g clip-path="url(#{cid}b)">{"".join(bg)}</g>'); front.append(f'<g clip-path="url(#{cid}f)">{"".join(fg)}</g>')
        still += [s for _, s in sorted(st)]; H = rcy + ry + R * 1.62 + 36
    c.add("".join(lines)); c.add(twin("".join(back) + "".join(front), "".join(still))); c.h = H
    return c


# ------------------------------------------------- stats + languages row ----
def panel_frame(c, x, y, w, h): c.add(f'<rect x="{n(x + .5)}" y="{n(y + .5)}" width="{n(w - 1)}" height="{n(h - 1)}" rx="18" fill="{BG}" stroke="{BORDER}"/>')

def stats_panel(c, d, x, y, w, h, m):
    panel_frame(c, x, y, w, h)
    c.add(c.text(x + 28, y + 50, "GitHub Stats", "sans", 800, 22 if m else 26, TEXT)); sample_tag(c, d, x + w - 24, y + 34)
    vals = [("commits", d["commits"], A1), ("PRs", d["prs"], A2), ("issues", d["issues"], A3), ("stars", d["stars"], A4), ("repos", d["repos"], "#2F80D8")]
    mx = max(v for _, v, _ in vals) or 1
    if m: base, Hh, bw, x00, gapx, ccx, ccy, cr = y + h - 62, 150, 22, x + 52, (w - 104) / 4, x + w - 62, y + 100, 38
    else: base, Hh, bw, x00, gapx, ccx, ccy, cr = y + h - 70, 170, 30, x + 58, 72, x + w - 112, y + 200, 62
    a, b = bw * .87, bw * .5
    fx0, fx1 = x00 - 40, x00 + gapx * 4 + 40
    c.add(f'<polygon points="{n(fx0)},{n(base + b + 8)} {n(fx1)},{n(base + b + 8)} {n(fx1 + 22)},{n(base - b - 8)} {n(fx0 + 22)},{n(base - b - 8)}" fill="#0E1829" stroke="{BORDER}"/>')
    P = 12.0
    for i, (lab, v, col) in enumerate(vals):
        px = x00 + i * gapx; hh = 28 + math.log10(v + 1) / math.log10(mx + 1) * Hh; ty_ = base - hh
        g = (f'<polygon points="{n(px - a)},{n(ty_)} {n(px)},{n(ty_ + b)} {n(px)},{n(base + b)} {n(px - a)},{n(base)}" fill="{mix(col, "#000", .42)}"/>'
             f'<polygon points="{n(px)},{n(ty_ + b)} {n(px + a)},{n(ty_)} {n(px + a)},{n(base)} {n(px)},{n(base + b)}" fill="{mix(col, "#000", .2)}"/>'
             f'<polygon points="{n(px)},{n(ty_ - b)} {n(px + a)},{n(ty_)} {n(px)},{n(ty_ + b)} {n(px - a)},{n(ty_)}" fill="{mix(col, "#fff", .22)}"/>')
        c.add(f'<g class="ib{i} fbb">{g}</g>', f'<g class="vp{i} fb">{c.text(px, ty_ - b - 10, kfmt(v), "sans", 800, 16 if m else 20, TEXT, "middle")}</g>',
              c.text(px, base + b + 26, lab, "mono", 400, 11 if m else 12, MUTED, "middle"))
        s0 = 4 + i * 2.2
        c.rule(f".ib{i}", f"animation:ib{i} {P}s ease-out infinite"); c.rule(f".vp{i}", f"animation:vp{i} {P}s ease-out infinite")
        c.kf(f"ib{i}", [(0, "transform:scaleY(0)"), (s0, "transform:scaleY(0)"), (s0 + 9, "transform:scaleY(1.05)"), (s0 + 12, "transform:scaleY(1)"), (90, "transform:scaleY(1)"), (96, "transform:scaleY(0)"), (100, "transform:scaleY(0)")])
        c.kf(f"vp{i}", [(0, "opacity:0;transform:scale(.3)"), (s0 + 9, "opacity:0;transform:scale(.3)"), (s0 + 13, "opacity:1;transform:scale(1.25)"), (s0 + 17, "opacity:1;transform:scale(1)"), (90, "opacity:1;transform:scale(1)"), (95, "opacity:0;transform:scale(.3)"), (100, "opacity:0")])
    lab, top = rank(d)
    c.defs.append('<radialGradient id="coin" cx=".35" cy=".3" r=".95"><stop offset="0" stop-color="#F4FAFF"/><stop offset=".5" stop-color="#8EC5FF"/><stop offset="1" stop-color="#1F6FD0"/></radialGradient>')
    face = (f'<circle cx="{n(ccx)}" cy="{n(ccy + cr * .13)}" r="{n(cr)}" fill="#123A66"/><circle cx="{n(ccx)}" cy="{n(ccy)}" r="{n(cr)}" fill="url(#coin)" stroke="#CFE6FF" stroke-width="2"/>'
            f'<circle cx="{n(ccx)}" cy="{n(ccy)}" r="{n(cr - 8)}" fill="none" stroke="#fff" stroke-opacity=".55" stroke-dasharray="2 5" stroke-width="1.6"/>')
    fa = c.text(ccx, ccy + cr * .34, lab, "sans", 800, cr * .95, INK, "middle")
    fb = c.text(ccx, ccy - cr * .16, "TOP", "mono", 400, cr * .24, INK, "middle") + c.text(ccx, ccy + cr * .38, f"{top:.0f}%", "sans", 800, cr * .62, INK, "middle")
    c.add(f'<g class="coin fb">{face}<g class="fa">{fa}</g><g class="fbk" opacity="0">{fb}</g></g>')
    c.rule(".coin", "animation:coin 12s ease-in-out infinite"); c.rule(".fa", "animation:fa 12s linear infinite"); c.rule(".fbk", "animation:fbk 12s linear infinite")
    c.kf("coin", [(0, "transform:scaleX(1)"), (20, "transform:scaleX(1)"), (25, "transform:scaleX(.02)"), (30, "transform:scaleX(1)"), (70, "transform:scaleX(1)"), (75, "transform:scaleX(.02)"), (80, "transform:scaleX(1)"), (100, "transform:scaleX(1)")])
    c.kf("fa", [(0, "opacity:1"), (24.9, "opacity:1"), (25, "opacity:0"), (74.9, "opacity:0"), (75, "opacity:1"), (100, "opacity:1")])
    c.kf("fbk", [(0, "opacity:0"), (24.9, "opacity:0"), (25, "opacity:1"), (74.9, "opacity:1"), (75, "opacity:0"), (100, "opacity:0")])

def ept(cx, cy, rx, ry, t): return cx + rx * math.cos(t), cy + ry * math.sin(t)

def lang_panel(c, d, x, y, w, h, m):
    panel_frame(c, x, y, w, h)
    c.add(c.text(x + 28, y + 50, "Most Used Languages", "sans", 800, 22 if m else 26, TEXT)); sample_tag(c, d, x + w - 24, y + 34)
    tot = sum(v for _, v in d["langs"]) or 1; top = d["langs"][:5]; other = tot - sum(v for _, v in top)
    rows = [(nm, v) for nm, v in top] + ([("Other", other)] if other > 0 else [])
    if m: cx, cy, rxo, ryo, dep = x + w / 2, y + 168, 118, 62, 24
    else: cx, cy, rxo, ryo, dep = x + 200, y + 205, 148, 80, 30
    rxi, ryi = rxo * .56, ryo * .56; ang = -math.pi / 2; P = 10.0
    for i, (nm, v) in enumerate(rows):
        t0, t1 = ang, ang + min(v / tot * 2 * math.pi, 2 * math.pi - .002); ang = t1
        col = SLICE[i % len(SLICE)]; lg = 1 if t1 - t0 > math.pi else 0
        p0, p1, q1, q0 = ept(cx, cy, rxo, ryo, t0), ept(cx, cy, rxo, ryo, t1), ept(cx, cy, rxi, ryi, t1), ept(cx, cy, rxi, ryi, t0)
        top_ = (f'M{n(p0[0])} {n(p0[1])}A{rxo} {ryo} 0 {lg} 1 {n(p1[0])} {n(p1[1])}L{n(q1[0])} {n(q1[1])}A{n(rxi)} {n(ryi)} 0 {lg} 0 {n(q0[0])} {n(q0[1])}Z')
        walls = ""
        for kk in range(-1, 3):
            for (lo, hi, rxw, ryw, shade) in ((2 * math.pi * kk, 2 * math.pi * kk + math.pi, rxo, ryo, .4), (2 * math.pi * kk + math.pi, 2 * math.pi * (kk + 1), rxi, ryi, .6)):
                a_, b_ = max(t0, lo), min(t1, hi)
                if b_ - a_ > 1e-3:
                    A_, B_ = ept(cx, cy, rxw, ryw, a_), ept(cx, cy, rxw, ryw, b_)
                    fw = 1 if shade == .4 else 0
                    walls += (f'<path d="M{n(A_[0])} {n(A_[1])}A{n(rxw)} {n(ryw)} 0 0 1 {n(B_[0])} {n(B_[1])}L{n(B_[0])} {n(B_[1] + dep)}A{n(rxw)} {n(ryw)} 0 0 0 {n(A_[0])} {n(A_[1] + dep)}Z" '
                              f'fill="{mix(col, "#000", shade)}"/>')
        c.add(f'<g class="sl{i}">{walls}<path d="{top_}" fill="{col}" stroke="{BG}" stroke-width="1.5" stroke-linejoin="round"/></g>')
        s0 = 4 + i * 3.5; hide = "opacity:0;transform:translateY(-70px)"; fr = [(0, hide), (s0, hide), (s0 + 5, "opacity:1;transform:translateY(0)"), (s0 + 7, "opacity:1;transform:translateY(-7px)"), (s0 + 9, "opacity:1;transform:translateY(0)")]
        if i == 0: fr += [(48, "opacity:1;transform:translateY(0)"), (56, "opacity:1;transform:translateY(-16px)"), (72, "opacity:1;transform:translateY(-16px)"), (80, "opacity:1;transform:translateY(0)")]
        fr += [(92, "opacity:1;transform:translateY(0)"), (97, hide), (100, hide)]
        c.rule(f".sl{i}", f"animation:sl{i} {P}s ease-out infinite"); c.kf(f"sl{i}", fr)
    if m: lx, ly, rowh, rw = x + 36, y + 290, 30, w - 72
    else: lx, ly, rowh, rw = x + 378, y + 120, 42, w - 378 - 30
    for i, (nm, v) in enumerate(rows):
        yy = ly + i * rowh; col = SLICE[i % len(SLICE)]
        c.add(f'<rect x="{lx}" y="{n(yy - 13)}" width="14" height="14" rx="4" fill="{col}"/>', c.text(lx + 24, yy, nm, "sans", 500, 17 if m else 19, TEXT),
              c.text(lx + rw, yy, f"{v / tot * 100:.1f}%", "mono", 400, 14 if m else 15, MUTED, "end"))
    if d["lang_est"]: c.add(c.text(x + 28, y + h - 18, "estimate: notebook code cells counted as Python", "mono", 400, 10 if m else 11, MUTED))

def statsrow(d, m):
    if m:
        c = Card("statsrow-m", MW, 0, "GitHub stats and most used languages", frame=False); h1, h2 = 372, 452
        stats_panel(c, d, 0, 0, MW, h1, True); lang_panel(c, d, 0, h1 + 14, MW, h2, True); c.h = h1 + 14 + h2
    else:
        c = Card("statsrow", DW, 380, "GitHub stats and most used languages", frame=False)
        stats_panel(c, d, 0, 0, 630, 380, False); lang_panel(c, d, 650, 0, 630, 380, False)
    return c

# ----------------------------------------------------------------- streak ----
def streak(d, m):
    W = MW if m else DW; H = 214 if m else 280; c = Card("streak-m" if m else "streak", W, H, "Contribution streak")
    cur, best = streaks(d["days"]); total_rng = rng(dt.date.fromisoformat(d["days"][0][0]), d["today"], m)
    ny, ly, ry_ = (118, 156, 178) if m else (150, 216, 244); ns, ls, rs = (38, 13, 10) if m else (72, 22, 14)
    rr = 40 if m else 62; rcy = 78 if m else 112
    for i in (1, 2): c.add(f'<line x1="{n(W * i / 3)}" x2="{n(W * i / 3)}" y1="{n(H * .2)}" y2="{n(H * .8)}" stroke="{BORDER}"/>')
    cols = [(W / 6, kfmt(d["contrib"]), "Total Contributions", total_rng), (W / 2, str(cur[0]), "Current Streak", rng(cur[1], cur[2], m)), (5 * W / 6, str(best[0]), "Longest Streak", rng(best[1], best[2], m))]
    for i, (cx, num, lab, rg) in enumerate(cols):
        if i != 1: c.add(c.text(cx, ny, num, "sans", 800, ns, TEXT, "middle"))
        c.add(c.text(cx, ly, lab, "sans", 700, ls, A4 if i != 1 else A2, "middle"), c.text(cx, ry_, rg, "mono", 400, rs, MUTED, "middle"))
    cx = W / 2; C = 2 * math.pi * rr; prog = min(1, cur[0] / best[0]) if best[0] else 0
    c.defs.append(f'<linearGradient id="fl" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{A1}"/><stop offset="1" stop-color="{A4}"/></linearGradient>')
    c.add(f'<circle cx="{n(cx)}" cy="{n(rcy)}" r="{rr}" fill="none" stroke="{BORDER}" stroke-width="{8 if not m else 6}"/>'
          f'<circle class="pr" cx="{n(cx)}" cy="{n(rcy)}" r="{rr}" fill="none" stroke="{A1}" stroke-width="{8 if not m else 6}" stroke-linecap="round" transform="rotate(-90 {n(cx)} {n(rcy)})" '
          f'stroke-dasharray="{n(C)}" stroke-dashoffset="{n(C * (1 - prog))}"/>')
    fs_ = rr * .6; fy = rcy - rr * .52
    c.add(f'<g class="fire fbb" transform="translate({n(cx - fs_ / 2)} {n(fy - fs_ / 2)}) scale({n(fs_ / 24)})"><path d="M12 1C12 1 4.5 8 4.5 14.5a7.5 7.5 0 0015 0c0-3.4-2-6-3.2-7.6 0 2.2-1 3.8-2.6 4.6C13.8 8.6 13 4.6 12 1z" fill="url(#fl)"/>'
          f'<path d="M12 12.5c-2 2-3 3.4-3 5a3 3 0 006 0c0-1.6-1-3-3-5z" fill="#fff" opacity=".85"/></g>')
    c.add(c.text(cx, rcy + rr * .5, str(cur[0]), "sans", 800, rr * .72, TEXT, "middle"))
    c.rule(".pr", f"animation:pr 8s ease-out infinite"); c.kf("pr", [(0, f"stroke-dashoffset:{n(C)}"), (22, f"stroke-dashoffset:{n(C * (1 - prog))}"), (100, f"stroke-dashoffset:{n(C * (1 - prog))}")])
    c.rule(".fire", "animation:fire 1.1s ease-in-out infinite alternate"); c.kf("fire", [(0, "transform:translate(0,0) scale(1,1)"), (100, "transform:translate(0,0) scale(.94,1.1)")])
    sample_tag(c, d, W - 24, 30)
    return c

# --------------------------------------------------------------- tetris ----
def cal_columns(days):
    first = dt.date.fromisoformat(days[0][0]); sun = first - dt.timedelta(days=(first.weekday() + 1) % 7); cells = {}
    for ds, cnt in days:
        dd = dt.date.fromisoformat(ds); off = (dd - sun).days; cells[(off // 7, off % 7)] = (dd, cnt)
    return cells, max(k[0] for k in cells) + 1

def tetris(d, m):
    W = MW if m else DW; pad = 20 if m else 40; lblw = 26 if m else 40
    cells, ncol = cal_columns(d["days"]); c0 = max(0, ncol - 26) if m else 0; weeks = ncol - c0
    p = (W - 2 * pad - lblw) / weeks; cs = p - (2.2 if m else 3); gx0 = pad + lblw
    gy0 = 150 if m else 172; gh = 7 * p; mxc = max(v for _, v in cells.values()) or 1
    c = Card("tetris-m" if m else "tetris", W, gy0 + gh + (92 if m else 104), "Contribution Tetris: a year of contributions dropped as blocks by a crane")
    P = 16.0; t_start, t_end = .8, 8.4; dtk = (t_end - t_start) / weeks
    c.add(c.text(pad, 50 if m else 58, "Contribution Tetris", "sans", 800, 22 if m else 30, TEXT)); sample_tag(c, d, W - pad, 36 if m else 40)
    lvl = lambda v: 0 if v == 0 else min(5, 1 + int(v / mxc * 4.999))
    cellsvg, mask, cols = {}, [], []
    best = max(cells.items(), key=lambda kv: kv[1][1]); last_key = max(cells)
    for (ci, ri), (dd, cnt) in sorted(cells.items()):
        if ci < c0: continue
        x = gx0 + (ci - c0) * p; y = gy0 + ri * p
        cellsvg.setdefault(ci, []).append(f'<rect class="ce fb" x="{n(x)}" y="{n(y)}" width="{n(cs)}" height="{n(cs)}" rx="{n(cs * .18)}" fill="{HEAT[lvl(cnt)]}"/>')
        mask.append(f'<rect x="{n(x)}" y="{n(y)}" width="{n(cs)}" height="{n(cs)}" rx="{n(cs * .18)}"/>')
    c.defs.append(f'<mask id="mk" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{n(c.h)}"><g fill="#fff">{"".join(mask)}</g></mask>'
                  f'<linearGradient id="sg"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".6"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    for ri, nm in ((1, "Mon"), (3, "Wed"), (5, "Fri")): c.add(c.text(pad, gy0 + ri * p + cs * .78, nm, "mono", 400, 10 if m else 12, MUTED))
    seen = -9
    for ci in range(c0, ncol):                                           # month labels
        for ri in range(7):
            if (ci, ri) in cells and cells[(ci, ri)][0].day <= 7 and ri == 0 or ((ci, ri) in cells and cells[(ci, ri)][0].day == 1):
                if ci - seen >= 3: c.add(c.text(gx0 + (ci - c0) * p, gy0 + gh + 18, cells[(ci, ri)][0].strftime("%b"), "mono", 400, 10 if m else 12, MUTED)); seen = ci
                break
    for ci in range(c0, ncol):                                           # one falling piece per column
        k = ci - c0; s = t_start + k * dtk; hide = "opacity:0;transform:translateY(-80px)"
        c.add(f'<g class="cw{k}">{"".join(cellsvg.get(ci, []))}</g>'); c.rule(f".cw{k}", f"animation:cw{k} {P}s ease-out infinite")
        c.kf(f"cw{k}", [(0, hide), (pct(s, P), hide), (pct(s + .2, P), "opacity:1;transform:translateY(0)"), (pct(s + .34, P), "opacity:1;transform:translateY(-9px)"),
                        (pct(s + .48, P), "opacity:1;transform:translateY(0)"), (pct(14.0, P), "opacity:1;transform:translateY(0)"), (pct(14.2, P), "opacity:0"), (100, "opacity:0")])
    c.rule(".ce", f"animation:sw {P}s ease-in infinite")
    c.kf("sw", [(0, "transform:scale(1)"), (pct(12.4, P), "transform:scale(1)"), (pct(13.2, P), "transform:scale(1.5)"), (pct(14.0, P), "transform:scale(0)"), (100, "transform:scale(0)")])
    # light sweep through the squares
    c.add(f'<g mask="url(#mk)"><rect class="sp" x="{n(gx0 - 160)}" y="{n(gy0 - 4)}" width="150" height="{n(gh + 8)}" fill="url(#sg)" opacity="0" transform="skewX(-18)"/></g>')
    c.rule(".sp", "animation:sp 16s ease-in-out infinite")
    c.kf("sp", [(0, "opacity:0;transform:translateX(0)"), (pct(8.6, P), "opacity:1;transform:translateX(0)"), (pct(10.4, P), f"opacity:1;transform:translateX({n(weeks * p + 330)}px)"), (pct(10.5, P), "opacity:0"), (100, "opacity:0")])
    # busiest-day tooltip and today pulse
    (bci, bri), (bdd, bcnt) = best
    if bci >= c0:
        tt = f"{bcnt} contribution{'' if bcnt == 1 else 's'} on {bdd:%b} {bdd.day}"; fs = 11 if m else 13; tw_ = c.tw(tt, "mono", 400, fs) + 22; tx = min(max(gx0 + (bci - c0) * p + cs / 2 - tw_ / 2, pad), W - pad - tw_); ty0 = gy0 - 40
        c.add(f'<g class="tip"><rect x="{n(tx)}" y="{n(ty0)}" width="{n(tw_)}" height="26" rx="8" fill="{PANEL}" stroke="{A1}"/>'
              f'<path d="M{n(gx0 + (bci - c0) * p + cs / 2 - 5)} {n(ty0 + 26)}l5 6 5-6z" fill="{A1}"/>' + c.text(tx + 11, ty0 + 17.5, tt, "mono", 400, fs, TEXT) + '</g>')
        c.rule(".tip", "animation:tip 16s ease-out infinite;opacity:0")
        c.kf("tip", [(0, "opacity:0"), (pct(9.6, P), "opacity:0"), (pct(9.9, P), "opacity:1"), (pct(11.4, P), "opacity:1"), (pct(11.8, P), "opacity:0"), (100, "opacity:0")])
    lc, lr = last_key; tx_, ty_ = gx0 + (lc - c0) * p, gy0 + lr * p
    c.add(f'<rect class="today fb" x="{n(tx_ - 1)}" y="{n(ty_ - 1)}" width="{n(cs + 2)}" height="{n(cs + 2)}" rx="{n(cs * .25)}" fill="none" stroke="{A4}" stroke-width="1.6" opacity="{.95 if STATIC else 0}"/>')
    c.rule(".today", "animation:today 16s ease-out infinite")
    fr = [(0, "opacity:0")]
    for t in (8.8, 9.6, 10.4): fr += [(pct(t, P), "opacity:.95;transform:scale(1)"), (pct(t + .7, P), "opacity:0;transform:scale(2)")]
    c.kf("today", fr + [(100, "opacity:0")])
    # gantry crane: rail, posts, yellow-ish trolley, cable, claw and held block
    ry = 76 if m else 90
    c.add(f'<line x1="{n(gx0 - 14)}" x2="{n(gx0 + weeks * p + 8)}" y1="{ry}" y2="{ry}" stroke="{MUTED}" stroke-width="3" stroke-linecap="round"/>'
          f'<rect x="{n(gx0 - 18)}" y="{ry - 6}" width="8" height="26" rx="2" fill="{BORDER}"/><rect x="{n(gx0 + weeks * p)}" y="{ry - 6}" width="8" height="26" rx="2" fill="{BORDER}"/>')
    clawy = ry + (30 if m else 34); tw0 = 34 if m else 46; x0c = gx0 + cs / 2
    crane = (f'<g transform="translate({n(x0c + ((weeks - 1) * p if STATIC else 0))} 0)"><rect x="{n(-tw0 / 2)}" y="{ry - 9}" width="{tw0}" height="16" rx="4" fill="{A4}"/><rect x="{n(-tw0 / 2 + 5)}" y="{ry - 5}" width="{n(tw0 - 10)}" height="4" rx="2" fill="{INK}" opacity=".5"/>'
             f'<line x1="0" x2="0" y1="{ry + 7}" y2="{n(clawy)}" stroke="{MUTED}" stroke-width="2"/>'
             f'<path d="M{n(-cs / 2 - 3)} {n(clawy + 9)}V{n(clawy)}H{n(cs / 2 + 3)}V{n(clawy + 9)}" fill="none" stroke="{A2}" stroke-width="2.5" stroke-linejoin="round"/>'
             f'<rect class="held" {'display="none" ' if STATIC else ''}x="{n(-cs / 2)}" y="{n(clawy + 5)}" width="{n(cs)}" height="{n(cs)}" rx="{n(cs * .18)}" fill="{HEAT[4]}"/></g>')
    c.add(f'<g class="crane">{crane}</g>'); c.rule(".crane", "animation:crane 16s linear infinite"); c.rule(".held", "animation:held 16s linear infinite")
    fr = [(0, "transform:translateX(0)")]
    for k in range(weeks): fr.append((pct(t_start + k * dtk, P), f"transform:translateX({n(k * p)}px)"))
    fr += [(pct(t_end + .1, P), f"transform:translateX({n((weeks - 1) * p)}px)"), (pct(15.0, P), f"transform:translateX({n((weeks - 1) * p)}px)"), (pct(15.9, P), "transform:translateX(0)"), (100, "transform:translateX(0)")]
    c.kf("crane", fr)
    c.kf("held", [(0, "opacity:1"), (pct(t_end, P), "opacity:1"), (pct(t_end + .2, P), "opacity:0"), (pct(15.8, P), "opacity:0"), (pct(15.95, P), "opacity:1"), (100, "opacity:1")])
    ly = gy0 + gh + (52 if m else 56); lx = W - pad; sq = 11 if m else 14
    x = lx - c.tw("More", "mono", 400, 11 if m else 12) - 0
    c.add(c.text(lx, ly + sq - 2, "More", "mono", 400, 11 if m else 12, MUTED, "end")); x = lx - c.tw("More", "mono", 400, 11 if m else 12) - 8
    for col in reversed(HEAT): x -= sq + 4; c.add(f'<rect x="{n(x)}" y="{ly}" width="{sq}" height="{sq}" rx="3" fill="{col}"/>')
    c.add(c.text(x - 8, ly + sq - 2, "Less", "mono", 400, 11 if m else 12, MUTED, "end"))
    return c

# --------------------------------------------------------------- activity ----
def activity(d, m):
    W = MW if m else DW; days = d["days"][-60:]; vals = [v for _, v in days]; mx = max(vals) or 1
    x0, x1 = (30, W - 62) if m else (70, W - 120); base = 262 if m else 340; Hm = 110 if m else 150; dx, dy = (20, -14) if m else (34, -24)
    c = Card("activity-m" if m else "activity", W, base + (62 if m else 66), "Contribution activity, last 60 days, as a 3D ribbon")
    pitch = (x1 - x0) / 59; pad = 24 if m else 36
    c.add(c.text(pad, 48 if m else 56, "Contribution Activity", "sans", 800, 22 if m else 30, TEXT),
          c.text(pad, 72 if m else 84, f"last 60 days · {sum(vals)} contributions", "mono", 400, 11 if m else 14, MUTED)); sample_tag(c, d, W - pad, 36 if m else 40)
    F = [(x0 + i * pitch, base - (6 + v / mx * Hm)) for i, v in enumerate(vals)]; B = [(x + dx, y + dy) for x, y in F]
    c.defs.append(f'<linearGradient id="fg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{A1}"/><stop offset="1" stop-color="{HEAT[1]}"/></linearGradient>')
    fl = f'<polygon points="{n(x0)},{n(base)} {n(x1)},{n(base)} {n(x1 + dx)},{n(base + dy)} {n(x0 + dx)},{n(base + dy)}" fill="#0E1829" stroke="{BORDER}"/>'
    for g in range(0, 60, 10): fl += f'<line x1="{n(x0 + g * pitch)}" y1="{n(base)}" x2="{n(x0 + g * pitch + dx)}" y2="{n(base + dy)}" stroke="{BORDER}"/>'
    fl += f'<line x1="{n(x0 + dx / 2)}" y1="{n(base + dy / 2)}" x2="{n(x1 + dx / 2)}" y2="{n(base + dy / 2)}" stroke="{BORDER}"/>'
    c.add(fl)
    rib = ""
    for i in range(59):
        r = (vals[i] + vals[i + 1]) / 2 / mx
        rib += f'<polygon points="{n(F[i][0])},{n(F[i][1])} {n(F[i + 1][0])},{n(F[i + 1][1])} {n(B[i + 1][0])},{n(B[i + 1][1])} {n(B[i][0])},{n(B[i][1])}" fill="{mix(HEAT[2], HEAT[5], r)}" stroke="{mix(HEAT[2], HEAT[5], r)}" stroke-width=".6"/>'
    line = " ".join(f"{n(x)},{n(y)}" for x, y in F)
    rib = (f'<polygon points="{line} {n(F[-1][0])},{n(base)} {n(F[0][0])},{n(base)}" fill="url(#fg)"/><polyline points="{line}" fill="none" stroke="{A2}" stroke-width="2.4" stroke-linejoin="round"/>'
           f'<polygon points="{n(F[-1][0])},{n(F[-1][1])} {n(B[-1][0])},{n(B[-1][1])} {n(B[-1][0])},{n(base + dy)} {n(F[-1][0])},{n(base)}" fill="{HEAT[2]}"/>') + rib
    # keep the roof above the front face: front face first, roof after
    front, roof = rib[:rib.index('<polygon points="' + n(F[-1][0]))], rib[rib.index('<polygon points="' + n(F[-1][0])):]
    c.add(f'<g class="rib fbb">{roof}{front}</g>'); c.rule(".rib", "animation:rise 10s ease-out infinite")
    c.kf("rise", [(0, "transform:scaleY(.02);opacity:.2"), (25, "transform:scaleY(1.04);opacity:1"), (30, "transform:scaleY(1)"), (92, "transform:scaleY(1);opacity:1"), (98, "transform:scaleY(.02);opacity:.2"), (100, "transform:scaleY(.02);opacity:.2")])
    ridge = [((F[i][0] + B[i][0]) / 2, (F[i][1] + B[i][1]) / 2) for i in range(60)]; pk = vals.index(max(vals))
    dot = lambda: f'<circle r="{5 if m else 7}" fill="#fff" stroke="{A1}" stroke-width="3"/>'
    anim = (f'<g class="dotg"><path id="ridge" d="M{" L".join(f"{n(x)},{n(y)}" for x, y in ridge)}" fill="none"/><g>{dot()}<animateMotion dur="10s" repeatCount="indefinite" calcMode="linear"><mpath href="#ridge"/></animateMotion></g></g>')
    c.add(twin(anim, f'<g transform="translate({n(ridge[pk][0])} {n(ridge[pk][1])})">{dot()}</g>')); c.rule(".dotg", "animation:dg 10s linear infinite")
    c.kf("dg", [(0, "opacity:0"), (30, "opacity:0"), (32, "opacity:1"), (92, "opacity:1"), (96, "opacity:0"), (100, "opacity:0")])
    pdd = dt.date.fromisoformat(days[pk][0]); tt = f"peak {vals[pk]} · {pdd:%b} {pdd.day}"; fs = 11 if m else 14; tw_ = c.tw(tt, "mono", 400, fs) + 22
    tx = min(max(ridge[pk][0] - tw_ / 2, pad), W - pad - tw_); ty0 = ridge[pk][1] - (48 if m else 56)
    c.add(f'<g class="pk"><rect x="{n(tx)}" y="{n(ty0)}" width="{n(tw_)}" height="26" rx="8" fill="{PANEL}" stroke="{A2}"/><path d="M{n(ridge[pk][0] - 5)} {n(ty0 + 26)}l5 7 5-7z" fill="{A2}"/>' + c.text(tx + 11, ty0 + 17.5, tt, "mono", 400, fs, TEXT) + "</g>")
    c.rule(".pk", "animation:pk 10s linear infinite;opacity:0"); c.kf("pk", [(0, "opacity:0"), (32, "opacity:0"), (36, "opacity:1"), (92, "opacity:1"), (96, "opacity:0"), (100, "opacity:0")])
    for i in (0, 20, 40, 59):
        dd = dt.date.fromisoformat(days[i][0]); c.add(c.text(x0 + i * pitch, base + 26, f"{dd:%b} {dd.day}", "mono", 400, 10 if m else 12, MUTED, "middle"))
    return c


# --------------------------------------------------------------- projects ----
def chip_row(c, items, x, y, maxw, h, fs, gap=8):
    """Tech chips with a real logo on a light disc; returns (svg, total height)."""
    out, cx, cy = [], x, y
    for nm in items:
        wd = c.tw(nm, "mono", 400, fs) + h * 1.05 + 18
        if cx + wd > x + maxw and cx > x: cx = x; cy += h + gap
        out.append(f'<rect x="{n(cx)}" y="{n(cy)}" width="{n(wd)}" height="{h}" rx="{h / 2}" fill="#16233A" stroke="{BORDER}"/>')
        if nm in TOOLS: out.append(f'<circle cx="{n(cx + h / 2)}" cy="{n(cy + h / 2)}" r="{n(h * .36)}" fill="#F3EEE6"/>' + logo(nm, cx + h / 2, cy + h / 2, h * .46))
        out.append(c.text(cx + h * 1.0 + 6, cy + h / 2 + fs * .35, nm, "mono", 400, fs, TEXT)); cx += wd + gap
    return "".join(out), cy + h - y

def project(d, m, i):
    pr = PROJECTS[i]; W = MW if m else DW; col = pr["color"]; pad = 22 if m else 36
    c = Card(f"project-{i + 1}" + ("-m" if m else ""), W, 0, f"Project {pr['repo']}")
    barh = 38 if m else 44; fs_name = 22 if m else 32
    c.defs.append(f'<linearGradient id="shg2"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".07"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    body = [f'<rect width="{W}" height="{barh}" fill="#0F1A2E"/><rect width="{W}" height="3" fill="{col}"/>']
    for q in range(3): body.append(f'<circle cx="{22 + q * 18}" cy="{barh / 2 + 1}" r="5" fill="#2A3D5C"/>')
    body.append(c.text(86, barh / 2 + 5, f"~/{USER}/{pr['repo']}", "mono", 400, 11 if m else 13, MUTED))
    nsz = min(fs_name, fs_name * (W - 2 * pad - (0 if m else 120)) / c.tw(pr["repo"], "sans", 800, fs_name)); y = barh + (40 if m else 52)
    body.append(c.text(pad, y, pr["repo"], "sans", 800, nsz, TEXT))
    pw = c.tw("Public", "mono", 400, 11 if m else 12) + 22
    if m: cx_, cy_ = pad, y + 12
    else: cx_, cy_ = pad + c.tw(pr["repo"], "sans", 800, nsz) + 16, y - 21
    body.append(f'<rect x="{n(cx_)}" y="{n(cy_)}" width="{n(pw)}" height="24" rx="12" fill="none" stroke="{MUTED}" stroke-opacity=".7"/>' + c.text(cx_ + 11, cy_ + 16.5, "Public", "mono", 400, 11 if m else 12, MUTED))
    y = cy_ + 24 + (30 if m else 32) if m else y + 38
    fs = 15 if m else 18; lh = fs * 1.5; lines = c.wrap(pr["desc"], "sans", 500, fs, (W - 2 * pad) if m else 700)
    if not m: lines = lines[:2]
    for li, l in enumerate(lines): body.append(c.text(pad, y + li * lh, l, "sans", 500, fs, "#B8C7DC"))
    y += len(lines) * lh - lh + (22 if m else 30)
    # pipeline diagram (query -> ... -> result) with a travelling pulse
    nw, nh = (92, 34) if m else (132, 46)
    if m: px0, py0, span = pad, y, (W - 2 * pad - nw) / 2
    else: px0, py0, span = 830, barh + 62, 140
    fl = ""
    for j, nm in enumerate(pr["flow"]):
        nx = px0 + j * span; fl += f'<rect x="{n(nx)}" y="{n(py0)}" width="{nw}" height="{nh}" rx="9" fill="#0B1220" stroke="{col}" stroke-opacity=".55"/>'
        fl += f'<rect class="nd nd{j}" x="{n(nx)}" y="{n(py0)}" width="{nw}" height="{nh}" rx="9" fill="{col}" opacity="0"/>' + c.text(nx + nw / 2, py0 + nh / 2 + 4.5, nm, "mono", 400, 11.5 if m else 14, TEXT, "middle")
        if j < 2:
            ax = nx + nw; fl += f'<line x1="{n(ax + 4)}" x2="{n(ax + span - nw - 8)}" y1="{n(py0 + nh / 2)}" y2="{n(py0 + nh / 2)}" stroke="{col}" stroke-width="1.6" stroke-dasharray="3 4"/>'
            fl += f'<path d="M{n(ax + span - nw - 14)} {n(py0 + nh / 2 - 5)}l7 5-7 5" fill="none" stroke="{col}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    if not STATIC: fl += f'<circle class="pulse2" cx="{n(px0 + nw / 2)}" cy="{n(py0 + nh / 2)}" r="4.5" fill="{col}"/>'
    body.append(fl); c.rule(".pulse2", f"animation:tr 3.6s ease-in-out infinite"); c.kf("tr", [(0, "transform:translateX(0);opacity:0"), (6, "opacity:1"), (90, f"transform:translateX({n(span * 2)}px);opacity:1"), (100, f"transform:translateX({n(span * 2)}px);opacity:0")])
    for j in range(3):
        c.rule(f".nd{j}", f"animation:nd{j} 3.6s linear infinite"); a0 = 6 + j * 40
        c.kf(f"nd{j}", [(0, "opacity:0"), (max(a0 - 6, 0), "opacity:0"), (a0, "opacity:.28"), (a0 + 14, "opacity:0"), (100, "opacity:0")])
    y = (py0 + nh + (26 if m else 0)) if m else y + 24
    svg_, chh = chip_row(c, pr["tech"], pad, y, (W - 2 * pad) if m else 740, 28 if m else 34, 11 if m else 13)
    body.append(svg_); yb = y + chh
    lang = pr["lang"]; lw = c.tw(lang, "mono", 400, 12 if m else 14) + 38
    if m: lx, ly = pad, yb + 18
    else: lx, ly = W - pad - lw, yb - 34
    body.append(f'<rect x="{n(lx)}" y="{n(ly)}" width="{n(lw)}" height="{30 if not m else 26}" rx="15" fill="#16233A" stroke="{BORDER}"/><circle cx="{n(lx + 16)}" cy="{n(ly + (15 if not m else 13))}" r="5" fill="{A3}"/>'
                + c.text(lx + 28, ly + (20 if not m else 17.5), lang, "mono", 400, 12 if m else 14, TEXT))
    c.h = (ly + 26 + 22) if m else yb + 28
    body.append(f'<rect class="shn" x="-200" y="0" width="160" height="{n(c.h)}" fill="url(#shg2)" transform="skewX(-16)"/>'); c.rule(".shn", "animation:shn 8s ease-in-out infinite"); c.kf("shn", [(0, "transform:translateX(0) skewX(-16deg)"), (35, f"transform:translateX({W + 400}px) skewX(-16deg)"), (100, f"transform:translateX({W + 400}px) skewX(-16deg)")])
    c.defs.append(f'<clipPath id="cc"><rect width="{W}" height="{n(c.h)}" rx="18"/></clipPath>')
    c.add(f'<g clip-path="url(#cc)">{"".join(body)}</g>', f'<rect x=".5" y=".5" width="{W - 1}" height="{n(c.h - 1)}" rx="18" fill="none" stroke="{BORDER}"/>')
    return c

# ---------------------------------------------------------------- buttons ----
def button(kind):
    W, H = 360, 92; email = kind == "email"
    c = Card("btn-" + kind, W, H, "Email me" if email else "Connect on LinkedIn")
    lab, sub, nm, col = ("Email", EMAIL, "Gmail", ICONS["gmail"]["hex"]) if email else ("LinkedIn", "linkedin.com/in/rohaan-mangi", "LinkedIn", "0A66C2")
    c.defs.append(f'<linearGradient id="ug" x1="0" x2="1"><stop offset="0" stop-color="{A3}"/><stop offset=".5" stop-color="{A1}"/><stop offset="1" stop-color="{A2}"/></linearGradient><filter id="gl" x="-20%" y="-300%" width="140%" height="700%"><feGaussianBlur stdDeviation="4"/></filter>')
    c.add(f'<circle cx="52" cy="44" r="25" fill="#F3EEE6"/>' + logo(nm, 52, 44, 28, "#" + col.lstrip("#")),
          c.text(94, 44, lab, "sans", 700, 28, TEXT), c.text(94, 66, sub, "mono", 400, 12, MUTED),
          f'<rect class="gw" x="30" y="{H - 14}" width="{W - 60}" height="4" rx="2" fill="url(#ug)" filter="url(#gl)"/><rect x="30" y="{H - 14}" width="{W - 60}" height="3" rx="1.5" fill="url(#ug)"/>')
    c.rule(".gw", "animation:gw 2.8s ease-in-out infinite"); c.kf("gw", [(0, "opacity:.35"), (50, "opacity:1"), (100, "opacity:.35")])
    return c

# ----------------------------------------------------------------- footer ----
def footer(d, m):
    W = MW if m else DW; fs = 13 if m else 21; lines = c_wrap = None
    c = Card("footer-m" if m else "footer", W, 0, "Thanks for stopping by", frame=False)
    lines = c.wrap(FOOTER, "mono", 400, fs, W - 40); P = 11.0; slots = []; tcur = .6; y0 = 34 if m else 50
    for li, ln in enumerate(lines):
        dur = .045 * len(ln) + .2; slots.append(dict(text=ln, x=(W - c.tw(ln, "mono", 400, fs)) / 2, y=y0 + li * fs * 1.7, t0=tcur, t1=tcur + dur, end=P - .8)); tcur += dur + .15
    last = slots[-1]; still = "".join(c.text(s["x"], s["y"], s["text"], "mono", 400, fs, A2) for s in slots)
    still += f'<rect x="{n(last["x"] + c.tw(last["text"], "mono", 400, fs) + 2)}" y="{n(last["y"] - fs * .98)}" width="{n(fs * .62)}" height="{n(fs * 1.2)}" rx="1" fill="{A1}"/>'
    c.add(twin(typewriter(c, slots, P, fs, A2, A1), still)); c.rule(".blink", "animation:bl 1s steps(1) infinite"); c.kf("bl", [(0, "opacity:1"), (50, "opacity:0"), (100, "opacity:1")])
    c.h = y0 + (len(lines) - 1) * fs * 1.7 + (24 if m else 34)
    return c

# ----------------------------------------------------------------- readme ----
def pic(name, alt, w="100%"):
    return (f'<picture><source media="(max-width: 600px)" srcset="profile/cards/{name}-m.svg"><img src="profile/cards/{name}.svg" width="{w}" alt="{esc(alt)}"></picture>')

def write_readme():
    p = lambda inner: f'<p align="center">\n  {inner}\n</p>\n'
    parts = [p(pic("header", f"{NAME}, GitHub profile")),
             p(f'<img src="https://komarev.com/ghpvc/?username={USER}&label=Profile%20views&color=3B9EFF&style=flat-square" alt="Profile views">'),
             p(pic("about", "About me")), p(pic("stack", "Tech stack")), p(pic("statsrow", "GitHub stats and most used languages")),
             p(pic("streak", "Contribution streak")), p(pic("tetris", "Contribution Tetris")), p(pic("activity", "Contribution activity, last 60 days"))]
    for i, pr in enumerate(PROJECTS):
        parts.append(p(f'<a href="https://github.com/{USER}/{pr["repo"]}">{pic(f"project-{i + 1}", pr["repo"])}</a>'))
    parts.append(p(f'<a href="mailto:{EMAIL}"><img src="profile/cards/btn-email.svg" width="46%" alt="Email"></a>\n  <a href="{LINKEDIN}"><img src="profile/cards/btn-linkedin.svg" width="46%" alt="LinkedIn"></a>'))
    parts.append(p(pic("footer", FOOTER)))
    (HERE.parent / "README.md").write_text("<!-- Generated by profile/render.py; edit the content constants at the top of that file. -->\n" + "\n".join(parts))

# ------------------------------------------------------------------- main ----
def main():
    OUT.mkdir(parents=True, exist_ok=True); d = load_data()
    print("data:", "SAMPLE" if d["sample"] else "live GitHub", "| photo:", "real" if d.get("photo") else "placeholder", "| static" if STATIC else "| animated")
    cards = []
    for m in (False, True):
        cards += [header(d, m), about(d, m), stack(d, m), statsrow(d, m), streak(d, m), tetris(d, m), activity(d, m), footer(d, m)]
        cards += [project(d, m, i) for i in range(len(PROJECTS))]
    cards += [button("email"), button("linkedin")]
    for c in cards:
        s = c.svg(); (OUT / f"{c.name}.svg").write_text(s); print(f"  {c.name + '.svg':26}{len(s) / 1024:7.1f} KB  {c.w}x{n(c.h)}")
    if not STATIC: write_readme()

if __name__ == "__main__":
    main()
    
