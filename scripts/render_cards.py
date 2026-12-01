#!/usr/bin/env python3
"""Render the profile README as animated SVG cards.

    python scripts/render_cards.py                    # animated cards -> cards/
    STATIC=1 python scripts/render_cards.py           # final frames   -> preview/
    DESIGN=ocean STATIC=1 python scripts/render_cards.py

Designs: terminal-ocean (default), terminal, ocean, paper. To keep one, set DEFAULT_DESIGN below.

Optional: DATA=path/to/file.json overrides data/contributions.json;
OUT=folder overrides the output folder.
Needs fonttools (for pyftsubset).
"""
import base64
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from collections import OrderedDict
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
STATIC = os.environ.get("STATIC") == "1"
DATA = Path(os.environ.get("DATA", ROOT / "data" / "contributions.json"))
OUT = ROOT / os.environ.get("OUT", "preview" if STATIC else "cards")
DEFAULT_DESIGN = "terminal-ocean"
DESIGN = os.environ.get("DESIGN") or DEFAULT_DESIGN

# ---------------------------------------------------------------- content
NAME = "Rohaan Mangi"
ABOUT = "BS Information Technology student building with Python, AI and machine learning."
HEADLINE = "PYTHON  |  ARTIFICIAL INTELLIGENCE  |  MACHINE LEARNING"
TYPING = [
    "Building with Python",
    "Exploring Artificial Intelligence",
    "Learning LLMs, RAG & AI Agents",
    "Experimenting with Multi-Agent Systems",
    "Turning ideas into working projects",
]
ABOUT_POINTS = [  # (emoji, title, detail)
    ("\U0001F40D", "Current focus", "Python for AI"),
    ("\U0001F916", "Exploring", "LLMs, RAG, AI agents, multi-agent systems"),
    ("\U0001F9E0", "Learning", "LangChain, LangGraph, MCP, FastAPI"),
    ("\U0001F5C4\uFE0F", "Working with", "PostgreSQL and vector databases"),
    ("\U0001F680", "Building", "Practical projects and AI experiments"),
    ("\U0001F4DA", "Always", "Learning and sharpening problem solving"),
]
STACK = [
    ("Languages", ["Python", "JavaScript", "HTML", "CSS"]),
    ("AI & ML", ["PyTorch", "TensorFlow", "Scikit-learn", "Pandas", "NumPy"]),
    ("AI Engineering", ["LangChain", "LangGraph", "FastAPI", "MCP", "RAG"]),
    ("Data & Tools", ["PostgreSQL", "MySQL", "SQLite", "Git", "GitHub", "Postman", "VS Code", "Figma"]),
]
TILES = [  # (file, label, detail) -- the links themselves live in README.md
    ("tile-linkedin", "LinkedIn", "let's connect"),
    ("tile-email", "Email", "say hello"),
    ("tile-github", "GitHub", "all my repos"),
]
PROJECTS = [  # (file, repo, description, tags)
    ("project-ai-development-agents", "AI-Development-Agents",
     "Describe a Python program and a supervised team of AI agents plans it, "
     "writes it and reviews it, with live progress.",
     ["LangGraph", "FastAPI", "Next.js", "PostgreSQL", "MCP"]),
    ("project-xander-bot", "Xander-Langgraph-Bot",
     "Customer support chatbot for a demo restaurant: a LangGraph supervisor routes "
     "menu, complaint and discount questions to worker agents.",
     ["LangGraph", "FastAPI", "Next.js", "SQLite"]),
]

# ---------------------------------------------------------------- designs
FACES = {  # key: (css family, weight, file)
    "mono": ("M", 400, "JetBrainsMono-Regular.ttf"),
    "monob": ("M", 700, "JetBrainsMono-Bold.ttf"),
    "sans": ("S", 400, "Inter-Regular.otf"),
    "sansb": ("S", 600, "Inter-SemiBold.otf"),
    "serif": ("R", 700, "CrimsonText-Bold.ttf"),
}
THEMES = {
    # Modelled on bun.com: near-black, pink to violet, JetBrains Mono + Inter.
    "terminal": dict(
        BG="#0d0e11", PANEL="#14151a", LINE="#282a36", TEXT="#ffffff", SOFT="#d1d5db",
        MUTED="#9ca3af", BRAND="#f472b6", MID="#c084fc", DEEP="#a855f7", ALT="#06b6d4",
        HEAT=["#1e2028", "#552642", "#93406e", "#db62a2", "#fbbfdc"],
        SNAKE="#22d3ee", HEAD="monob", RADIUS=14),
    # The colours of the previous README: deep navy and electric cyan.
    "ocean": dict(
        BG="#050816", PANEL="#0b1530", LINE="#123c69", TEXT="#ffffff", SOFT="#d6f3ff",
        MUTED="#8ba3c4", BRAND="#00d4ff", MID="#9be7ff", DEEP="#005f99", ALT="#38bdf8",
        HEAT=["#101b3d", "#0c3f66", "#006f9e", "#00a6d6", "#6ee7ff"],
        SNAKE="#ffffff", HEAD="monob", RADIUS=22),
    # Light editorial: warm paper, serif headings, burnt orange.
    "paper": dict(
        BG="#fbf7f0", PANEL="#ffffff", LINE="#ded4c2", TEXT="#1f1b16", SOFT="#3f382f",
        MUTED="#6f6558", BRAND="#b83c0a", MID="#d97706", DEEP="#4338ca", ALT="#0f766e",
        HEAT=["#ece5d8", "#f6cfae", "#eb9a66", "#cf5f27", "#8f2d06"],
        SNAKE="#4338ca", HEAD="serif", RADIUS=4),
}
# The chosen mix: Terminal layout with Ocean Neon's colours and line chart.
THEMES["terminal-ocean"] = dict(THEMES["ocean"], RADIUS=THEMES["terminal"]["RADIUS"])
if DESIGN not in THEMES:
    sys.exit(f"Unknown DESIGN {DESIGN!r}. Choose from: {', '.join(THEMES)}")
T = THEMES[DESIGN]
LAYOUT = "terminal" if DESIGN == "terminal-ocean" else DESIGN
AREA_CHART = DESIGN in ("ocean", "terminal-ocean")
BG, PANEL, LINE, TEXT, SOFT, MUTED = (T[k] for k in ("BG", "PANEL", "LINE", "TEXT", "SOFT", "MUTED"))
BRAND, MID, DEEP, ALT, HEAT, HEAD = (T[k] for k in ("BRAND", "MID", "DEEP", "ALT", "HEAT", "HEAD"))
_fonts = {}


def font(key):
    if key not in _fonts:
        _fonts[key] = TTFont(ROOT / "assets" / "fonts" / FACES[key][2])
    return _fonts[key]


def width(s, face, size):
    f = font(face)
    cmap, hmtx = f.getBestCmap(), f["hmtx"]
    units = sum(hmtx[cmap.get(ord(c), ".notdef")][0] for c in s)
    return units * size / f["head"].unitsPerEm


def wrap(s, face, size, limit):
    lines, cur = [], ""
    for word in s.split():
        trial = f"{cur} {word}".strip()
        if cur and width(trial, face, size) > limit:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur]


def woff_uri(face, chars):
    """Subset one font to the characters a card uses; return a WOFF data URI."""
    with tempfile.TemporaryDirectory() as tmp:
        text, out = Path(tmp, "chars.txt"), Path(tmp, "subset.woff")
        text.write_text("".join(sorted(chars)), encoding="utf-8")
        subprocess.run(
            ["pyftsubset", str(ROOT / "assets" / "fonts" / FACES[face][2]),
             f"--text-file={text}", "--flavor=woff", f"--output-file={out}"],
            check=True)
        return "data:font/woff;base64," + base64.b64encode(out.read_bytes()).decode()


# ---------------------------------------------------------------- SVG builder
KEYFRAMES = """
@keyframes rise{from{opacity:0;transform:translateY(12px)}}
@keyframes fade{from{opacity:0}}
@keyframes grow{from{transform:scaleY(0)}}
@keyframes wipe{from{transform:scaleX(0)}}
@keyframes pop{from{opacity:0;transform:scale(.2)}}
.rise{animation:rise .6s cubic-bezier(.2,.7,.2,1) both}
.fade{animation:fade .7s ease-out both}
.grow{animation:grow .7s cubic-bezier(.2,.7,.2,1) both;transform-box:fill-box;transform-origin:50% 100%}
.wipe{animation:wipe .8s cubic-bezier(.2,.7,.2,1) both;transform-box:fill-box;transform-origin:0 50%}
.pop{animation:pop .35s ease-out both;transform-box:fill-box;transform-origin:center}
@keyframes type{0%{opacity:1;clip-path:inset(0 100% 0 0)}7%,18%{opacity:1;clip-path:inset(0 0 0 0)}19.8%{opacity:1}20%,100%{opacity:0}}
@keyframes twinkle{50%{opacity:.12}}
@keyframes drift{to{transform:translateX(-420px)}}
.type{animation:type 15s linear infinite both}
.twinkle{animation:twinkle 3s ease-in-out infinite}
.drift{animation:drift 12s linear infinite}
@media (prefers-reduced-motion:reduce){*{animation:none!important}.mo{display:none}}
"""


def anim(cls, delay):
    return "" if STATIC else f' class="{cls}" style="animation-delay:{delay:.2f}s"'


class Card:
    def __init__(self, w, h, title, inset=1):
        self.w, self.h, self.title = w, h, title
        self.body, self.chars = [], OrderedDict()
        self.add(f'<rect x="{inset}" y="1" width="{w-2*inset}" height="{h-2}" rx="{T["RADIUS"]}" '
                 f'fill="{BG}" stroke="{LINE}" stroke-width="1.5"/>')

    def add(self, markup):
        self.body.append(markup)

    def motion(self, markup):
        """SMIL decoration. CSS cannot stop SMIL, so it is hidden under
        reduced motion and left out of STATIC renders. Never put content here."""
        if not STATIC:
            self.add(f'<g class="mo" aria-hidden="true">{markup}</g>')

    def text(self, x, y, s, face="sans", size=14, fill=TEXT, anchor="start", extra=""):
        self.chars.setdefault(face, set()).update(s)
        family, weight, _ = FACES[face]
        fallback = "monospace" if family == "M" else "sans-serif"
        self.add(f'<text x="{x:g}" y="{y:g}" font-family="{family},{fallback}" '
                 f'font-weight="{weight}" font-size="{size}" fill="{fill}" '
                 f'text-anchor="{anchor}"{extra}>{escape(s)}</text>')

    def group(self, cls, delay):
        self.add(f"<g{anim(cls, delay)}>")

    def end(self):
        self.add("</g>")

    def chips(self, x, y, labels, delay, step=0.08):
        for i, label in enumerate(labels):
            w = width(label, "mono", 12) + 20
            self.group("rise", delay + i * step)
            self.add(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="26" rx="13" '
                     f'fill="{PANEL}" stroke="{LINE}"/>')
            self.text(x + w / 2, y + 17.5, label, "mono", 12, SOFT, "middle")
            self.end()
            x += w + 8

    def heading(self, s, y=46, x=32):
        """Section title in the current design's voice."""
        if LAYOUT == "terminal":
            self.text(x, y, "$", "monob", 18, BRAND)
            self.text(x + width("$ ", "monob", 18), y, s, "monob", 18)
        elif LAYOUT == "ocean":
            self.text(x, y, s, "monob", 19)
            self.add(f'<rect x="{x}" y="{y+9}" width="44" height="3" rx="1.5" fill="url(#g)"/>')
        else:
            self.text(x, y + 2, s, "serif", 26)

    def typing(self, x, y, size, delay, anchor="start"):
        """Cycle through TYPING. Still frames show the first phrase."""
        for i, phrase in enumerate(TYPING[:1] if STATIC else TYPING):
            hidden = ' opacity="0"' if i else ""
            self.add(f"<g{anim('type', delay + i * 3)}{hidden}>")
            self.text(x, y, phrase, "mono", size, BRAND, anchor)
            self.end()

    def flow(self, x, y, limit, labels, delay):
        """Chips that wrap onto new rows."""
        cx = x
        for i, label in enumerate(labels):
            w = width(label, "mono", 12) + 20
            if cx + w > x + limit and cx > x:
                cx, y = x, y + 34
            self.chips(cx, y, [label], delay + i * 0.05)
            cx += w + 8

    def render(self):
        faces = "".join(
            f"@font-face{{font-family:{FACES[k][0]};font-weight:{FACES[k][1]};"
            f"src:url({woff_uri(k, c)}) format('woff')}}" for k, c in self.chars.items())
        css = faces + ("" if STATIC else KEYFRAMES)
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{escape(self.title, {chr(34): "&quot;"})}">'
            f"<title>{escape(self.title)}</title><style>{css}</style>"
            '<defs><linearGradient id="g" x1="0" x2="1">'
            f'<stop offset="0" stop-color="{BRAND}"/><stop offset=".55" stop-color="{MID}"/>'
            f'<stop offset="1" stop-color="{DEEP}"/></linearGradient>'
            f'<radialGradient id="glow"><stop offset="0" stop-color="{DEEP}" stop-opacity=".28"/>'
            f'<stop offset="1" stop-color="{DEEP}" stop-opacity="0"/></radialGradient></defs>'
            + "".join(self.body) + "</svg>\n")


# ---------------------------------------------------------------- cards
# Delays are absolute from page load so the stack plays top to bottom:
# hero 0s, tiles 1.2s, about 1.9s, stack 2.8s, chart 3.8s,
# projects 5.0s and 5.4s, graph 6.0s, footer 7.2s.
def portrait_uri():
    for ext, mime in (("png", "png"), ("jpg", "jpeg"), ("jpeg", "jpeg")):
        p = ROOT / "assets" / f"portrait.{ext}"
        if p.exists():
            if p.stat().st_size > 300_000:
                print(f"warning: {p.name} is over 300 KB; a 400x400 crop is plenty", file=sys.stderr)
            return f"data:image/{mime};base64," + base64.b64encode(p.read_bytes()).decode()
    return None


def avatar(c, photo, x, y, r):
    c.group("fade", 0.35)
    c.add(f'<clipPath id="p"><circle cx="{x}" cy="{y}" r="{r}"/></clipPath>'
          f'<image href="{photo}" x="{x-r}" y="{y-r}" width="{2*r}" height="{2*r}" '
          'preserveAspectRatio="xMidYMid slice" clip-path="url(#p)"/>'
          f'<circle cx="{x}" cy="{y}" r="{r+4}" fill="none" stroke="url(#g)" stroke-width="3"/>')
    c.end()


def fitted(s, face, size, room):
    while size > 8 and width(s, face, size) > room:
        size -= 1
    return size


def waves(c, base, layers):
    """Seamless waves with a 420px period; they drift unless motion is off."""
    c.add(f'<clipPath id="w"><rect x="2" y="2" width="{c.w-4}" height="{c.h-4}" rx="{T["RADIUS"]-1}"/></clipPath>'
          '<g clip-path="url(#w)">')
    for i, (colour, opacity, dy, amp) in enumerate(layers):
        d = f"M0 {base+dy}q105 {-amp} 210 0" + " t210 0" * 5 + f" V{c.h} H0 Z"
        style = "" if STATIC else f' class="drift" style="animation-duration:{12 + i * 5}s"'
        c.add(f'<path{style} d="{d}" fill="{colour}" opacity="{opacity}"/>')
    c.add("</g>")


def hero():
    photo = portrait_uri()
    intro = "" if LAYOUT == "terminal" else f"{ABOUT} "
    alt = f"{NAME}. {intro}{', '.join(TYPING)}."
    if LAYOUT == "ocean":
        top = 130 if photo else 0
        c = Card(840, 290 + top, alt)
        for i in range(70):  # fixed pseudo-random star field, same on every run
            x, y = 20 + (i * 197) % 800, 14 + (i * 83) % (150 + top)
            if 165 < x < 675 and 45 + top < y < 215 + top:
                continue  # keep stars off the text
            twinkle = "" if STATIC else f' class="twinkle" style="animation-delay:{(i % 11) * 0.27:.2f}s"'
            c.add(f'<circle{twinkle} cx="{x}" cy="{y}" r="{0.7 + (i % 3) * 0.45:.2f}" fill="{MID}" opacity=".7"/>')
        waves(c, 250 + top, [(DEEP, .35, 0, 38), (BRAND, .16, 10, 30), (LINE, .9, 22, 24)])
        if photo:
            avatar(c, photo, 420, 90, 56)
        c.group("rise", 0.15)
        c.text(420, 98 + top, NAME.upper(), "monob", 58, TEXT, "middle", ' letter-spacing="3"')
        c.end()
        c.group("fade", 0.55)
        c.text(420, 136 + top, HEADLINE, "mono", 13, MID, "middle")
        c.add(f'<rect x="360" y="{156+top}" width="120" height="3" rx="1.5" fill="url(#g)"/>')
        c.end()
        c.typing(420, 198 + top, 19, 0.9, "middle")
        return c
    room = 540 if photo else 756
    c = Card(840, 240 if LAYOUT == "terminal" else 290, alt)
    if LAYOUT == "terminal":
        c.add(f'<path d="M1.5 42H838.5" stroke="{LINE}"/>')
        for i, colour in enumerate((BRAND, MID, ALT)):
            c.add(f'<circle cx="{28 + i * 20}" cy="22" r="5.5" fill="{colour}"/>')
        c.text(420, 27, "rohaanmangi : ~/profile", "mono", 12, MUTED, "middle")
        c.add('<ellipse cx="690" cy="100" rx="145" ry="55" fill="url(#glow)"/>')
        c.group("fade", 0.0)
        c.text(40, 82, "$ whoami", "mono", 15, MUTED)
        c.end()
        c.group("rise", 0.15)
        c.text(38, 142, NAME, "monob", fitted(NAME, "monob", 54, room))
        c.end()
        c.text(40, 196, ">", "monob", 20, ALT)
        c.typing(66, 196, 20, 0.8)
        cx = 40 + width("$ whoami", "mono", 15) + 6
        c.motion(f'<rect x="{cx:.1f}" y="69" width="9" height="16" fill="{BRAND}" opacity="0">'
                 '<animate attributeName="opacity" values="1;0" calcMode="discrete" '
                 'begin="0.6s" dur="1.1s" repeatCount="indefinite"/></rect>')
        if photo:
            avatar(c, photo, 700, 138, 72)
    else:  # paper
        c.group("fade", 0.0)
        c.text(42, 48, HEADLINE, "mono", 12, BRAND)
        c.add(f'<path d="M42 66H798" stroke="{TEXT}" stroke-width="2"/>')
        c.end()
        c.group("rise", 0.15)
        c.text(38, 152, NAME, "serif", fitted(NAME, "serif", 88, room))
        c.end()
        c.group("rise", 0.45)
        for i, line in enumerate(wrap(ABOUT, "sans", 17, room)):
            c.text(42, 192 + i * 24, line, "sans", 17, SOFT)
        c.end()
        c.add(f'<rect{anim("wipe", 0.7)} x="42" y="233" width="756" height="1.5" fill="{LINE}"/>')
        c.typing(42, 264, 16, 0.9)
        if photo:
            avatar(c, photo, 710, 150, 66)
    return c


def tile(i, label, detail):
    c = Card(272, 96, f"{label}: {detail}", inset=4)
    d = 1.2 + i * 0.15
    accent = [BRAND, MID, ALT][i]
    c.group("rise", d)
    if LAYOUT == "terminal":
        c.add(f'<rect x="20" y="24" width="4" height="48" rx="2" fill="{accent}"/>')
        c.text(40, 46, label, "monob", 24)
        c.text(40, 71, detail, "sans", 15, MUTED)
        c.text(248, 56, "\u2192", "mono", 20, BRAND, "end")
    elif LAYOUT == "ocean":
        c.text(136, 46, label, "monob", 24, TEXT, "middle")
        c.text(136, 70, detail, "sans", 15, MID, "middle")
        c.add('<rect x="86" y="82" width="100" height="3" rx="1.5" fill="url(#g)"/>')
    else:
        c.text(22, 36, f"0{i + 1}", "mono", 13, BRAND)
        c.text(60, 48, label, "serif", 31)
        c.text(60, 72, detail, "sans", 15, MUTED)
        c.text(248, 40, "\u2192", "mono", 18, BRAND, "end")
    c.end()
    c.motion(f'<rect x="40" y="3" width="192" height="3" rx="1.5" fill="{accent}" opacity="0">'
             f'<animate attributeName="opacity" values="0;1;0;0" keyTimes="0;.08;.18;1" '
             f'begin="{8 + i * 0.4:.1f}s" dur="6s" repeatCount="indefinite"/></rect>')
    return c


def emoji(c, x, y, glyph, size):
    c.add(f'<text x="{x}" y="{y}" font-size="{size}" font-family="Apple Color Emoji,Segoe UI Emoji,'
          f'Noto Color Emoji,sans-serif" aria-hidden="true">{glyph}</text>')


def about():
    alt = "About me. " + " ".join(f"{t}: {d}." for _, t, d in ABOUT_POINTS)
    c = Card(840, {"terminal": 292, "ocean": 328, "paper": 280}[LAYOUT], alt)
    c.group("fade", 1.9)
    c.heading("cat about.md" if LAYOUT == "terminal" else "About Me")
    c.end()
    for i, (glyph, title, detail) in enumerate(ABOUT_POINTS):
        c.group("rise", 2.05 + i * 0.1)
        if LAYOUT == "terminal":
            y = 90 + i * 34
            emoji(c, 34, y, glyph, 17)
            c.text(70, y, title.lower().replace(" ", "_") + ":", "mono", 14, BRAND)
            c.text(230, y, detail, "sans", 16, SOFT)
        elif LAYOUT == "ocean":
            x, y = 32 + (i % 2) * 394, 74 + (i // 2) * 80
            c.add(f'<rect x="{x}" y="{y}" width="382" height="68" rx="14" fill="{PANEL}" stroke="{LINE}"/>')
            emoji(c, x + 16, y + 43, glyph, 25)
            c.text(x + 60, y + 28, title, "monob", 14, BRAND)
            c.text(x + 60, y + 50, detail, "sans", fitted(detail, "sans", 14, 308), SOFT)
        else:
            x, y = 32 + (i % 2) * 398, 76 + (i // 2) * 62
            c.add(f'<path d="M{x} {y}h376" stroke="{LINE}"/>')
            c.text(x, y + 38, str(i + 1), "serif", 30, BRAND)
            c.text(x + 34, y + 24, title.upper(), "mono", 11, MUTED)
            c.text(x + 34, y + 46, detail, "sans", fitted(detail, "sans", 15, 342), SOFT)
        c.end()
    return c


def stack():
    alt = "Tech stack. " + " ".join(f"{g}: {', '.join(v)}." for g, v in STACK)
    c = Card(840, {"terminal": 246, "ocean": 340, "paper": 336}[LAYOUT], alt)
    c.group("fade", 2.8)
    c.heading("ls ./tech-stack" if LAYOUT == "terminal" else "Tech Stack & Tools")
    c.end()
    for i, (group, tools) in enumerate(STACK):
        d = 2.95 + i * 0.18
        if LAYOUT == "terminal":
            y = 74 + i * 40
            c.group("fade", d)
            c.text(32, y + 17.5, group, "mono", 13, [BRAND, MID, ALT, BRAND][i])
            c.end()
            c.flow(180, y, 640, tools, d)
        elif LAYOUT == "ocean":
            x, y = 32 + (i % 2) * 394, 76 + (i // 2) * 126
            c.group("fade", d)
            c.add(f'<rect x="{x}" y="{y}" width="382" height="114" rx="14" fill="{PANEL}" stroke="{LINE}"/>')
            c.text(x + 16, y + 27, group, "monob", 14, BRAND)
            c.end()
            c.flow(x + 16, y + 40, 354, tools, d)
        else:  # four magazine columns
            x = 32 + i * 198
            c.group("rise", d)
            c.add(f'<path d="M{x} 74h180" stroke="{TEXT}" stroke-width="2"/>')
            c.text(x, 100, group, "serif", 20, BRAND)
            for j, tool in enumerate(tools):
                c.text(x, 126 + j * 26, tool, "sans", 15, SOFT)
            c.end()
    return c


def load_days():
    """Return ([(date, count)...], is_sample) or (None, False) before the first fetch."""
    if not DATA.exists():
        return None, False
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    cal = raw["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = sorted((dt.date.fromisoformat(d["date"]), int(d["contributionCount"]))
                  for w in cal["weeks"] for d in w["contributionDays"])
    if not days:
        raise ValueError("contribution calendar has no days")
    return days, bool(raw.get("sample"))


def stats(days):
    last = days[-1][0]
    months = []
    y, m = last.year, last.month
    for _ in range(12):
        months.append((y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    months.reverse()
    totals = OrderedDict((k, 0) for k in months)
    window = [(d, n) for d, n in days if (d.year, d.month) in totals]
    for d, n in window:
        totals[(d.year, d.month)] += n
    # An empty *today* does not break the streak: the day is not over yet.
    run = list(days)
    if run[-1][1] == 0:
        run.pop()
    streak = 0
    for _, n in reversed(run):
        if n == 0:
            break
        streak += 1
    best = max(window, key=lambda p: (p[1], p[0]))
    return {"months": totals, "total": sum(totals.values()), "streak": streak,
            "active": sum(n > 0 for _, n in window), "best": best, "last": last}


def pending(c, heading):
    c.heading(heading)
    c.text(c.w / 2, c.h / 2 + 18, "Waiting for the first data refresh from GitHub Actions.",
           "sans", 15, MUTED, "middle")
    return c


def sample_badge(c):
    c.add(f'<rect x="{c.w/2-70}" y="8" width="140" height="22" rx="4" fill="#facc15"/>')
    c.text(c.w / 2, 23.5, "SAMPLE DATA", "monob", 12, "#111111", "middle")


def chart(days, sample):
    if days is None:
        return pending(Card(840, 360, "Contributions per month: waiting for data"),
                       "Contributions per month")
    s = stats(days)
    names = [dt.date(y, m, 1).strftime("%b") for y, m in s["months"]]
    bd, bn = s["best"]
    busiest = f"{bd.day} {bd.strftime('%b %Y')}" if bn else "none yet"
    summary = ", ".join(f"{dt.date(y, m, 1):%b %Y}: {n}" for (y, m), n in s["months"].items())
    c = Card(840, 360, f"{s['total']} contributions in the last 12 calendar months. "
                       f"Current streak {s['streak']} days, {s['active']} active days, "
                       f"busiest day {busiest} with {bn}. By month: {summary}.")
    c.group("fade", 3.8)
    c.heading("Contributions per month")
    c.text(808, 46, f"{s['total']:,} total · to {s['last'].day} {s['last']:%b %Y}",
           "mono", 12, MUTED, "end")
    c.end()
    boxes = [("CURRENT STREAK", f"{s['streak']} day{'s' * (s['streak'] != 1)}", "consecutive"),
             ("ACTIVE DAYS", f"{s['active']}", "in these 12 months"),
             ("BUSIEST DAY", f"{bn:,}", f"on {busiest}" if bn else busiest)]
    for i, (label, value, note) in enumerate(boxes):
        x = 32 + i * 262
        c.group("rise", 3.9 + i * 0.12)
        c.add(f'<rect x="{x}" y="66" width="252" height="86" rx="{min(T["RADIUS"], 12)}" fill="{PANEL}" stroke="{LINE}"/>')
        c.text(x + 16, 90, label, "mono", 11, MUTED)
        c.text(x + 16, 120, value, HEAD, 30 if HEAD == "serif" else 26, BRAND if i == 0 else TEXT)
        c.text(x + 16, 140, note, "sans", 12, MUTED)
        c.end()
    base, tall, slot = 322, 132, 776 / 12
    peak = max(s["months"].values()) or 1
    c.add(f'<line x1="32" y1="{base}.5" x2="808" y2="{base}.5" stroke="{LINE}"/>')
    if AREA_CHART:
        pts = [(32 + i * slot + slot / 2, base - n / peak * tall) for i, n in enumerate(s["months"].values())]
        line = " L".join(f"{px:.1f} {py:.1f}" for px, py in pts)
        c.add(f'<g{anim("grow", 4.0)}><path d="M{pts[0][0]:.1f} {base} L{line} L{pts[-1][0]:.1f} {base}Z" '
              f'fill="{BRAND}" opacity=".18"/><path d="M{line}" fill="none" stroke="{BRAND}" stroke-width="3" '
              'stroke-linejoin="round"/></g>')
        for i, (px, py) in enumerate(pts):
            c.add(f'<circle{anim("pop", 4.5 + i * 0.05)} cx="{px:.1f}" cy="{py:.1f}" r="4" '
                  f'fill="{BG}" stroke="{MID}" stroke-width="2"/>')
    for i, (((y, m), n), name) in enumerate(zip(s["months"].items(), names)):
        x, d = 32 + i * slot + 11, 4.0 + i * 0.07
        h = max(n / peak * tall, 3) if n else 0
        label_y = base - h - (11 if AREA_CHART else 8)
        current = i == 11  # month still in progress: drawn lighter
        if h and not AREA_CHART:
            c.add(f'<rect{anim("grow", d)} x="{x:.1f}" y="{base-h:.1f}" width="{slot-22:.1f}" '
                  f'height="{h:.1f}" rx="{min(4, h/2):.1f}" fill="{BRAND}" opacity="{0.55 if current else 1}"/>')
        mid = x + (slot - 22) / 2
        c.group("fade", d + 0.4)
        c.text(mid, label_y, f"{n:,}", "mono", 11, SOFT, "middle")
        c.end()
        label = f"{name} ’{y % 100:02d}" if i == 0 or m == 1 else name
        c.text(mid, 342, label + ("*" if current else ""), "mono", 11, MUTED, "middle")
    c.text(808, 356, "* month to date", "sans", 10, MUTED, "end")
    if not AREA_CHART and (n_peak := max(s["months"].values())):
        j = list(s["months"].values()).index(n_peak)
        c.motion(f'<rect x="{32+j*slot+11:.1f}" y="{base-tall}" width="{slot-22:.1f}" height="{tall}" rx="4" '
                 f'fill="{TEXT}" opacity="0"><animate attributeName="opacity" values="0;.18;0" '
                 'begin="6s" dur="3s" repeatCount="indefinite"/></rect>')
    if sample:
        sample_badge(c)
    return c


def project(i, repo, desc, tags):
    c = Card(840, 180, f"{repo}: {desc} Built with {', '.join(tags)}.")
    d = 5.0 + i * 0.4
    c.group("rise", d)
    c.text(32, 46, "FEATURED PROJECT", "mono", 11, BRAND)
    c.text(32, 78, repo, HEAD, 32 if HEAD == "serif" else 24)
    c.text(808, 46, "view repo →", "mono", 12, MUTED, "end")
    for j, line in enumerate(wrap(desc, "sans", 15, 776)[:2]):
        c.text(32, 104 + j * 21, line, "sans", 15, SOFT)
    c.end()
    c.chips(32, 142, tags, d + 0.2)
    c.add(f'<rect{anim("wipe", d + 0.15)} x="32" y="1" width="150" height="3" fill="url(#g)"/>')
    c.motion(f'<circle cx="696" cy="42" r="3.5" fill="{ALT}" opacity="0">'
             f'<animate attributeName="opacity" values="0;1;0" begin="{d + 1.5:.1f}s" dur="2.4s" '
             'repeatCount="indefinite"/></circle>')
    return c


def graph(days, sample):
    if days is None:
        return pending(Card(840, 190, "Contribution graph: waiting for data"), "Contribution graph")
    total = sum(n for _, n in days)
    c = Card(840, 190, f"Contribution graph: {total} contributions from "
                       f"{days[0][0]:%d %b %Y} to {days[-1][0]:%d %b %Y}.")
    c.group("fade", 6.0)
    c.heading("Contribution graph", 36)
    c.text(808, 36, f"{total:,} in the past year", "mono", 12, MUTED, "end")
    c.end()
    sunday = lambda d: d - dt.timedelta(days=(d.weekday() + 1) % 7)
    start = sunday(days[0][0])
    weeks = (days[-1][0] - start).days // 7 + 1
    pitch = min(14.4, 776 / weeks)
    left = 32 + (776 - (weeks * pitch - 3)) / 2
    peak = max(n for _, n in days) or 1
    prev_month, prev_x, filled = None, -99, []
    for d, n in days:
        col, row = (d - start).days // 7, (d.weekday() + 1) % 7
        x, y = left + col * pitch, 68 + row * 14
        if d.month != prev_month:
            if x - prev_x > 30 and x < 780:
                c.text(x, 59, f"{d:%b}", "mono", 10, MUTED)
                prev_x = x
            prev_month = d.month
        level = 0 if n == 0 else min(4, 1 + int((n - 1) * 4 / peak))
        c.add(f'<rect{anim("pop", 6.1 + col * 0.018 + row * 0.012)} x="{x:.1f}" y="{y}" '
              f'width="{pitch-3:.1f}" height="11" rx="2.5" fill="{HEAT[level]}"/>')
        if level:
            filled.append((col, row, x, y))
    snake(c, left, pitch, weeks, filled)
    c.text(702, 182, "Less", "mono", 10, MUTED, "end")
    for i, colour in enumerate(HEAT):
        c.add(f'<rect x="{708+i*14}" y="173" width="11" height="11" rx="2.5" fill="{colour}"/>')
    c.text(808, 182, "More", "mono", 10, MUTED, "end")
    if sample:
        sample_badge(c)
    return c


def snake(c, left, pitch, weeks, filled):
    """A snake sweeps the graph column by column, eating filled days (SMIL)."""
    if STATIC:
        return
    begin, dur, step = 8.0, 28.0, 6 * 14
    pts = []
    for i in range(weeks):
        x = left + i * pitch + (pitch - 3) / 2
        a, b = (73.5, 73.5 + step) if i % 2 == 0 else (73.5 + step, 73.5)
        pts += [(x, a), (x, b)]
    path = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    total = weeks * step + (weeks - 1) * pitch
    out = []
    for col, row, x, y in filled:
        along = col * (step + pitch) + (row if col % 2 == 0 else 6 - row) * 14
        at = min(max(along / total, 0.001), 0.999)
        out.append(f'<rect x="{x:.1f}" y="{y}" width="{pitch-3:.1f}" height="11" rx="2.5" fill="{HEAT[0]}" opacity="0">'
                   f'<animate attributeName="opacity" values="0;1" keyTimes="0;{at:.4f}" calcMode="discrete" '
                   f'begin="{begin}s" dur="{dur}s" repeatCount="indefinite"/></rect>')
    for k in range(6, -1, -1):  # tail first so the head is drawn on top
        size, lag = 12 - k, k * 11 / total * dur
        out.append(f'<rect x="{-size/2}" y="{-size/2}" width="{size}" height="{size}" rx="3" fill="{T["SNAKE"]}" opacity="0">'
                   f'<set attributeName="opacity" to="1" begin="{begin+lag:.2f}s"/>'
                   f'<animateMotion path="{path}" begin="{begin+lag:.2f}s" dur="{dur}s" repeatCount="indefinite"/></rect>')
    c.motion("".join(out))


def footer():
    c = Card(840, 130, "Thanks for visiting. Let's connect and build something.")
    if LAYOUT == "paper":
        c.add(f'<rect{anim("wipe", 7.2)} x="42" y="32" width="756" height="2" fill="{TEXT}"/>')
        c.group("rise", 7.3)
        c.text(420, 78, "Thanks for visiting.", "serif", 34, TEXT, "middle")
        c.text(420, 106, "Let's connect and build something.", "sans", 15, MUTED, "middle")
        c.end()
    else:
        waves(c, 92, [(DEEP, .45, 0, 34), (BRAND, .22, 9, 28), (MID, .14, 20, 22)])
        c.group("rise", 7.3)
        c.text(420, 44, "Thanks for visiting", "monob", 22, TEXT, "middle")
        c.text(420, 68, "Let's connect and build something.", "sans", 14, SOFT, "middle")
        c.end()
    return c


def main():
    days, sample = load_days()
    if sample and not STATIC and OUT.resolve() == (ROOT / "cards").resolve():
        sys.exit("Refusing to write sample data into cards/. Use STATIC=1 to preview it.")
    cards = {"hero": hero()}
    cards.update({f: tile(i, a, b) for i, (f, a, b) in enumerate(TILES)})
    cards["about"] = about()
    cards["stack"] = stack()
    cards["chart"] = chart(days, sample)
    cards.update({p[0]: project(i, *p[1:]) for i, p in enumerate(PROJECTS)})
    cards["graph"] = graph(days, sample)
    cards["footer"] = footer()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, card in cards.items():
        (OUT / f"{name}.svg").write_text(card.render(), encoding="utf-8")
    if OUT.resolve() != (ROOT / "cards").resolve():
        img = lambda n, w="100%": f'<img src="{n}.svg" width="{w}" alt="">'
        rows = [img("hero"), "".join(img(t[0], "32.5%") for t in TILES), img("about"), img("stack"),
                img("chart"), *[img(p[0]) for p in PROJECTS], img("graph"), img("footer")]
        page = "#ffffff" if LAYOUT == "paper" else "#0d1117"
        (OUT / "index.html").write_text(
            f'<!doctype html><meta charset="utf-8"><title>{DESIGN} preview</title>'
            f'<body style="margin:24px auto;max-width:840px;background:{page}">'
            + "".join(f'<p align="center">{r}</p>' for r in rows), encoding="utf-8")
    print(f"{DESIGN}: wrote {len(cards)} cards to {OUT}/")


if __name__ == "__main__":
    main()
