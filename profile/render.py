#!/usr/bin/env python3
"""
Abdul Sami Uthwal — Verified Animated GitHub Profile Cards
Synced live with GitHub GraphQL API + Credly Live Badges API.

Every card is a standalone animated SVG (CSS keyframes + SMIL, fonts embedded
as subset WOFF data URIs) so it plays cleanly inside GitHub's <img> sandbox.

  python profile/render.py          # render all cards & sync README Credly table
  STATIC=1 python profile/render.py # final frame only
"""
import base64
import datetime as dt
import io
import json
import math
import os
import random
import re
import urllib.error
import urllib.request
from pathlib import Path

from fontTools import subset as ftsubset
from fontTools.ttLib import TTFont
from PIL import Image, ImageOps

USER = "abdulsamiuthwal-eng"
NAME = "Abdul Sami Uthwal"
CREDLY_USER = "abdul-sami-uthwal"

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent
OUT = ROOT / "cards"
FONTS = ROOT / "fonts"
STATIC = os.environ.get("STATIC") == "1"
OUT.mkdir(exist_ok=True)
ICONS = json.loads((ROOT / "icons.json").read_text(encoding="utf-8"))

# Palette: charcoal + tangerine / butter / sage / blush
BG, BG2, LINE = "#0F1012", "#17191C", "#26292E"
TEXT, MUTE, DIM, INK = "#F3EEE6", "#A29C94", "#5E5A55", "#16130F"
TANG, BUTTER, SAGE, BLUSH = "#FF8A3D", "#FFD45C", "#8FD694", "#FF9EB1"
HEAT = ["#1C1E22", "#2E4429", "#4C7A38", "#8FD694", "#FFD45C", "#FF8A3D"]

FONT_FILES = {
    "b5": ("Brico", "bricolage-grotesque-latin-500-normal.woff", 500, "normal"),
    "b7": ("Brico", "bricolage-grotesque-latin-700-normal.woff", 700, "normal"),
    "b8": ("Brico", "bricolage-grotesque-latin-800-normal.woff", 800, "normal"),
    "mo": ("Frag", "fragment-mono-latin-400-normal.woff", 400, "normal"),
}
_tt, _faces = {}, {}


def tw(key, s, size, ls=0.0):
    if key not in _tt:
        _tt[key] = TTFont(FONTS / FONT_FILES[key][1])
    f = _tt[key]
    cmap, hmtx, upm = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    return sum(hmtx[cmap.get(ord(c), cmap.get(32))][0] for c in s) / upm * size + ls * max(0, len(s) - 1)


def wrap_lines(key, txt, size, max_w, max_lines=2):
    words = txt.split()
    lines, cur = [], ""
    for wd in words:
        cand = (cur + " " + wd).strip()
        if tw(key, cand, size) > max_w and cur:
            lines.append(cur.strip())
            cur = wd
        else:
            cur = cand
    if cur:
        lines.append(cur.strip())
    if max_lines and len(lines) > max_lines:
        kept = lines[:max_lines]
        last = kept[-1]
        while len(last) > 3 and tw(key, last + "...", size) > max_w:
            last = last[:-1].rstrip()
        kept[-1] = last + "..."
        return kept
    return lines


def face(key, chars):
    fam, fn, wt, st = FONT_FILES[key]
    chars = "".join(sorted(set(chars + " ")))
    if (key, chars) not in _faces:
        f = TTFont(FONTS / fn)
        o = ftsubset.Options()
        o.flavor, o.layout_features, o.name_IDs, o.notdef_outline = "woff", ["kern", "liga"], [], True
        s = ftsubset.Subsetter(o)
        s.populate(text=chars)
        s.subset(f)
        b = io.BytesIO()
        f.flavor = "woff"
        f.save(b)
        _faces[(key, chars)] = (
            f"@font-face{{font-family:'{fam}';font-weight:{wt};font-style:{st};"
            f"src:url(data:font/woff;base64,{base64.b64encode(b.getvalue()).decode()}) format('woff')}}"
        )
    return _faces[(key, chars)]


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


BASE_CSS = """
.b{font-family:'Brico',system-ui,sans-serif}.m{font-family:'Frag',ui-monospace,monospace}
.rise{animation:rise .9s cubic-bezier(.16,1,.3,1) both}@keyframes rise{from{opacity:0;transform:translateY(16px)}}
.fade{animation:fade 1s ease both}@keyframes fade{from{opacity:0}}
.pop{transform-box:fill-box;transform-origin:center;animation:pop .7s cubic-bezier(.34,1.56,.64,1) both}@keyframes pop{from{opacity:0;transform:scale(.3)}}
.blink{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%{opacity:0}}
.breathe{animation:breathe 2.4s ease-in-out infinite}@keyframes breathe{50%{opacity:.35}}
.grow{transform-box:fill-box;transform-origin:left;animation:grow 1.3s cubic-bezier(.16,1,.3,1) both}@keyframes grow{from{transform:scaleX(0)}}
.shine{animation:shine 6s ease-in-out infinite}@keyframes shine{0%,55%{transform:translateX(-120%)}85%,100%{transform:translateX(220%)}}
"""
REDUCED = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"


def doc(name, w, h, body, css="", fonts=("b7", "mo")):
    text = "".join(re.findall(r">([^<>]+)<", body)).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    style = "".join(face(k, text) for k in fonts) + BASE_CSS + css + REDUCED + ("*{animation:none!important}" if STATIC else "")
    if STATIC:
        body = re.sub(r"<(animate|animateTransform|animateMotion|set)\b[^>]*/>", "", body)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" fill="none"><style>{style}</style>{body}</svg>'
    )
    (OUT / name).write_text(svg, encoding="utf-8")
    print(f"  {name:<28} {len(svg) / 1024:7.1f} KB")


def card(w, h, title=None, sub=None, rx=18, fill=BG):
    s = (
        f'<defs><linearGradient id="topglow" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".045"/>'
        f'<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>'
        f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="{rx}" fill="{fill}" stroke="{LINE}"/>'
        f'<rect x="1" y="1" width="{w - 2}" height="80" rx="{rx}" fill="url(#topglow)" opacity=".5"/>'
    )
    if title:
        s += f'<text x="32" y="48" class="b fade" font-weight="700" font-size="21" fill="{TEXT}">{esc(title)}</text>'
    if sub:
        s += f'<text x="{w - 32}" y="47" text-anchor="end" class="m fade" font-size="11.5" letter-spacing="1" fill="{DIM}">{esc(sub)}</text>'
    return s


def _lum(hx):
    hx = hx.lstrip("#")
    r, g, b = (int(hx[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return .2126 * r + .7152 * g + .0722 * b


def shade(hx, f):
    hx = hx.lstrip("#")
    c = [int(hx[i:i + 2], 16) for i in (0, 2, 4)]
    c = [min(255, int(v * f)) if f <= 1 else int(v + (255 - v) * (f - 1)) for v in c]
    return "#" + "".join(f"{v:02X}" for v in c)


def icon(slug, x, y, size, color=None):
    ic = ICONS[slug]
    col = color or "#" + ic["hex"]
    if color is None and _lum(col) < 0.18:
        col = TEXT
    return f'<g transform="translate({x} {y}) scale({size / 24:.4f})"><path d="{ic["d"]}" fill="{col}"/></g>'


def star(cx, cy, r, fill, n=5, inner=.45):
    pts = []
    for k in range(2 * n):
        a = math.pi * k / n - math.pi / 2
        rr = r if k % 2 == 0 else r * inner
        pts.append(f"{cx + rr * math.cos(a):.1f} {cy + rr * math.sin(a):.1f}")
    return f'<path d="M{"L".join(pts)}Z" fill="{fill}"/>'


def poly(pts):
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + "Z"


# ─────────── live data loaders ───────────
def gql(q, v):
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not tok:
        raise RuntimeError("GITHUB_TOKEN not set")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": q, "variables": v}).encode(),
        headers={"Authorization": f"bearer {tok}", "Content-Type": "application/json", "User-Agent": "profile-render"},
    )
    out = json.load(urllib.request.urlopen(req, timeout=30))
    if "errors" in out:
        raise RuntimeError(out["errors"])
    return out["data"]


def load_stats():
    q = """query($u:String!){user(login:$u){createdAt followers{totalCount}
      repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,ISSUE]){totalCount}
      pullRequests{totalCount} issues{totalCount}
      repositories(ownerAffiliations:OWNER,first:100,isFork:false,privacy:PUBLIC,orderBy:{field:PUSHED_AT,direction:DESC}){totalCount
        nodes{stargazerCount languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}
      contributionsCollection{totalCommitContributions restrictedContributionsCount
        contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""
    u = gql(q, {"u": USER})["user"]
    cc = u["contributionsCollection"]
    days = [(d["date"], d["contributionCount"]) for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    langs = {}
    for n in u["repositories"]["nodes"]:
        for e in n["languages"]["edges"]:
            raw_k = e["node"]["name"]
            if raw_k == "Jupyter Notebook":
                # Combine notebooks with Python scripts so Python reflects full ML/AI usage
                k, col = "Python", "#3572A5"
            else:
                k, col = raw_k, (e["node"]["color"] or "#888888")
            langs.setdefault(k, [0, col])
            if raw_k == "Python" and e["node"]["color"]:
                langs[k][1] = e["node"]["color"]
            langs[k][0] += e["size"]
    created = dt.date.fromisoformat(u["createdAt"][:10])
    months = max(1, (dt.date.today() - created).days // 30)
    print("  stats: live GraphQL verified")
    return dict(
        days=days,
        total=cc["contributionCalendar"]["totalContributions"],
        commits=cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        prs=u["pullRequests"]["totalCount"],
        issues=u["issues"]["totalCount"],
        repos=u["repositories"]["totalCount"],
        stars=sum(n["stargazerCount"] for n in u["repositories"]["nodes"]),
        followers=u["followers"]["totalCount"],
        contributed=u["repositoriesContributedTo"]["totalCount"],
        months=months,
        years=max(1, months // 12),
        langs=sorted(((k, v[0], v[1]) for k, v in langs.items()), key=lambda x: -x[1]),
        sample=False,
    )


def load_credly():
    raw = None
    live = False
    try:
        req = urllib.request.Request(
            f"https://www.credly.com/users/{CREDLY_USER}/badges.json",
            headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"},
        )
        raw = json.load(urllib.request.urlopen(req, timeout=20))
        if raw.get("data"):
            (ROOT / "credly_fallback.json").write_text(json.dumps(raw, indent=2), encoding="utf-8")
            live = True
            print(f"  credly: live ({len(raw['data'])} badges)")
    except Exception as e:
        print(f"  credly: fallback snapshot ({type(e).__name__})")
    if not raw or not raw.get("data"):
        raw = json.loads((ROOT / "credly_fallback.json").read_text(encoding="utf-8"))
        print(f"  credly: snapshot ({len(raw.get('data', []))} badges)")

    badges = []
    for b in raw.get("data", []):
        bt = b.get("badge_template", {})
        issuer_name = "Credly"
        ents = b.get("issuer", {}).get("entities", [])
        if ents:
            issuer_name = ents[0].get("entity", {}).get("name", "Credly")
        if "Amazon Web Services" in issuer_name:
            issuer_short = "AWS"
        elif "IBM" in issuer_name:
            issuer_short = "IBM SkillsBuild"
        elif "Coursera" in issuer_name:
            issuer_short = "Google · Coursera" if "Google" in bt.get("name", "") else "Coursera"
        else:
            issuer_short = issuer_name
        issued_raw = b.get("issued_at_date", "")
        try:
            issued_fmt = dt.date.fromisoformat(issued_raw).strftime("%b %d, %Y")
        except Exception:
            issued_fmt = issued_raw
        badges.append(
            {
                "id": b.get("id"),
                "name": bt.get("name", "Verified Badge"),
                "issuer": issuer_name,
                "issuer_short": issuer_short,
                "issued_date": issued_raw,
                "issued_fmt": issued_fmt,
                "image_url": bt.get("image_url", ""),
                "verify_url": f"https://www.credly.com/badges/{b.get('id')}",
            }
        )
    return badges, live


ACH_META = {
    "pull-shark": ("Pull Shark", TANG, "MERGED PULL REQUESTS", "PR SHIPPER"),
    "yolo": ("YOLO", BUTTER, "MERGED WITHOUT REVIEW", "FEARLESS MERGE"),
    "quickdraw": ("Quickdraw", SAGE, "CLOSED ISSUE < 5 MIN", "FAST RESPONDER"),
    "pair-extraordinaire": ("Pair Extraordinaire", BLUSH, "CO-AUTHORED PR MERGED", "TEAM COLLAB"),
    "starstruck": ("Starstruck", BUTTER, "STARRED REPO MILESTONE", "CROWD FAVORITE"),
    "galaxy-brain": ("Galaxy Brain", "#A78BFA", "ACCEPTED DISCUSSIONS", "DEEP SOLVER"),
    "arctic-code-vault-contributor": ("Arctic Code Vault", "#7DD3FC", "2020 ARCHIVE SNAPSHOT", "LEGACY CODE"),
    "public-sponsor": ("Public Sponsor", BLUSH, "OPEN SOURCE BACKER", "OSS PATRON"),
    "heart-on-your-sleeve": ("Heart On Your Sleeve", BLUSH, "COMMUNITY REACTIONS", "ENGAGED"),
    "open-sourcerer": ("Open Sourcerer", SAGE, "PUBLIC REPO PR MERGED", "OPEN SOURCE"),
}
ACH_NAMES = {k: v[0] for k, v in ACH_META.items()}


def load_achievements():
    try:
        req = urllib.request.Request(
            f"https://github.com/{USER}?tab=achievements",
            headers={"User-Agent": "Mozilla/5.0 profile-render"},
        )
        html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
        found = []
        for m in re.finditer(r"achievement=([a-z0-9-]+)&amp;tab=achievements", html):
            slug = m.group(1)
            if slug in [f[0] for f in found]:
                continue
            chunk = html[m.end(): m.end() + 1500]
            tier = re.search(r">\s*x(\d)\s*<", chunk)
            img_m = re.search(r'<img[^>]+src="([^"]+)"', chunk)
            img_url = img_m.group(1) if img_m else ""
            found.append((slug, int(tier.group(1)) if tier else 1, img_url))
        print(f"  achievements: live ({len(found)})")
        return found
    except urllib.error.HTTPError as e:
        if e.code == 404:
            # GitHub returns HTTP 404 for ?tab=achievements when 0 achievements exist
            print("  achievements: none unlocked yet (0)")
        else:
            print(f"  achievements: HTTP {e.code}")
        return []
    except Exception as e:
        print(f"  achievements: check skipped ({type(e).__name__})")
        return []


def load_avatar():
    try:
        req = urllib.request.Request(f"https://avatars.githubusercontent.com/{USER}?size=520", headers={"User-Agent": "profile-render"})
        im = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=15).read())).convert("RGB")
        print("  avatar: live")
        live = True
    except Exception as e:
        im = Image.open(ROOT / "portrait_fallback.png").convert("RGB")
        print(f"  avatar: fallback ({type(e).__name__})")
        live = False
    s = min(im.size)
    im = ImageOps.fit(im, (s, s)).resize((440, 440), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=86, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode(), im, live


def streaks(days):
    longest = run = 0
    ls = le = start = None
    for d, c in days:
        if c:
            run += 1
            start = start or d
            if run > longest:
                longest, ls, le = run, start, d
        else:
            run, start = 0, None
    cur, cs, ce = 0, None, None
    for i, (d, c) in enumerate(reversed(days)):
        if c == 0 and i == 0:
            continue
        if c == 0:
            break
        cur += 1
        cs = d
        ce = ce or d
    return cur, cs, ce, longest, ls, le


def fmt(d):
    return dt.date.fromisoformat(d).strftime("%b %d") if d else "—"


# ─────────── 01 · HEADER: pixel-assembled avatar + live stats ───────────
def header(st):
    W, H = 1280, 560
    src, im, _ = load_avatar()
    cx, cy, R = 300, 288, 150
    D = 14
    N = 24
    cell = 2 * R / N
    small = im.resize((N, N), Image.BOX)
    rnd = random.Random(9)
    tiles = ""
    for j in range(N):
        for i in range(N):
            x, y = cx - R + i * cell, cy - R + j * cell
            if math.hypot(x + cell / 2 - cx, y + cell / 2 - cy) > R - 1:
                continue
            r, g, b = small.getpixel((i, j))
            d = math.hypot(x + cell / 2 - cx, y + cell / 2 - cy) / R
            ang = math.atan2(y - cy, x - cx) + rnd.uniform(-.6, .6)
            dist = rnd.uniform(160, 420)
            tiles += (
                f'<rect class="px" x="{x + .7:.1f}" y="{y + .7:.1f}" width="{cell - 1.4:.1f}" height="{cell - 1.4:.1f}" rx="2" '
                f'fill="#{r:02X}{g:02X}{b:02X}" style="--dx:{dist * math.cos(ang):.0f}px;--dy:{dist * math.sin(ang):.0f}px;'
                f'--r:{rnd.uniform(-220, 220):.0f}deg;animation-delay:{d * .7 + rnd.uniform(0, .25):.2f}s"/>'
            )
    days = st["days"][-364:]
    weeks = [sum(c for _, c in days[k * 7:(k + 1) * 7]) for k in range(52)]
    mx = max(weeks) or 1
    halo = ""
    for k, v in enumerate(weeks):
        a = -90 + k * 360 / 52
        lvl = 0 if v == 0 else min(5, 1 + int(v / mx * 4.999))
        halo += (
            f'<g transform="rotate({a:.2f} {cx} {cy})"><rect class="bar" x="{cx + R + 20}" y="{cy - 4}" width="{8 + 30 * v / mx:.1f}" height="8" rx="3" '
            f'fill="{HEAT[lvl] if lvl else "#2A2D32"}" style="animation-delay:{.6 + k * .02:.2f}s"/></g>'
        )
    orbit_icons = ["python", "pytorch", "fastapi", "langchain", "opencv", "scikitlearn", "googlegemini", "huggingface"]
    RO = R + 82
    orb = ""
    for k, slug in enumerate(orbit_icons):
        a = math.radians(-90 + k * 360 / len(orbit_icons) + 22)
        x, y = cx + RO * math.cos(a), cy + RO * math.sin(a)
        orb += (
            f'<g transform="translate({x:.1f} {y:.1f})"><g><animateTransform attributeName="transform" type="rotate" from="0" to="-360" dur="60s" repeatCount="indefinite"/>'
            f'<circle r="23" fill="{BG2}" stroke="{LINE}"/>{icon(slug, -11, -11, 22)}</g></g>'
        )
    sx, sy = cx + R * .72, cy + R * .72
    portrait = (
        f'<defs><clipPath id="pc"><circle cx="{cx}" cy="{cy}" r="{R}"/></clipPath>'
        f'<linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{TANG}"/><stop offset=".5" stop-color="{BUTTER}"/><stop offset="1" stop-color="{SAGE}"/></linearGradient>'
        f'<radialGradient id="glow"><stop offset="0" stop-color="{TANG}" stop-opacity=".28"/><stop offset="1" stop-color="{TANG}" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="scan" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".9" stop-color="{BUTTER}" stop-opacity=".25"/>'
        f'<stop offset="1" stop-color="#fff" stop-opacity=".8"/></linearGradient></defs>'
        f'<circle cx="{cx}" cy="{cy}" r="{R + 120}" fill="url(#glow)"/>'
        f'<g><animateTransform attributeName="transform" type="rotate" from="0 {cx} {cy}" to="360 {cx} {cy}" dur="60s" repeatCount="indefinite"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{RO}" stroke="{LINE}" stroke-dasharray="2 7"/>{orb}</g>'
        f'{halo}'
        f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="{BG2}"/>'
        f'<g class="photo"><image href="{src}" xlink:href="{src}" x="{cx - R}" y="{cy - R}" width="{2 * R}" height="{2 * R}" clip-path="url(#pc)" preserveAspectRatio="xMidYMid slice"/>'
        f'<g clip-path="url(#pc)"><rect class="scan" x="{cx - R}" y="{cy - R - 60}" width="{2 * R}" height="60" fill="url(#scan)"/></g></g>'
        f'{tiles}'
        f'<circle cx="{cx}" cy="{cy}" r="{R + 7}" stroke="url(#ring)" stroke-width="4" class="ringspin" stroke-dasharray="{2 * math.pi * (R + 7) * .78:.0f} {2 * math.pi * (R + 7) * .22:.0f}" stroke-linecap="round"/>'
        f'<g class="pop" style="animation-delay:1.4s"><circle cx="{sx:.0f}" cy="{sy:.0f}" r="26" fill="{BG2}" stroke="{BG}" stroke-width="4"/>'
        f'<circle cx="{sx:.0f}" cy="{sy:.0f}" r="12" stroke="{TANG}" stroke-width="3"/><circle cx="{sx:.0f}" cy="{sy:.0f}" r="4" fill="{TANG}" class="breathe"/></g>'
    )
    x0 = 606
    hdr_name = NAME.upper()
    name_size = 62
    while tw("b8", hdr_name, name_size, -2.0) > (W - x0 - 40) and name_size > 38:
        name_size -= 2
    roles = [
        "SOFTWARE ENGINEER",
        "🤖 AI/ML DEVELOPER",
        "✨ GENERATIVE AI ENGINEER",
        "🧠 LLM & RAG DEVELOPER",
        "💬 AI CHATBOT DEVELOPER",
        "⚡ PYTHON & FASTAPI DEVELOPER",
        "👁️ COMPUTER VISION & NLP",
        "🏗️ BUILDING PRODUCTION-READY AI SYSTEMS",
    ]

    def _units(s):
        out = []
        for ch in s:
            if ch == "\ufe0f" and out:
                out[-1] += ch
            else:
                out.append(ch)
        return out

    def _uwidth(u):
        # Emojis fall back outside Fragment Mono and render ~29px wide at 21px
        return tw("mo", u, 21) if ord(u[0]) < 128 else 30.0

    TD, n = 28, len(roles)
    per = 100 / n
    typing, css_type = "", ""
    for k, r in enumerate(roles):
        us = _units(r)
        cum = [0.0]
        for u in us:
            cum.append(cum[-1] + _uwidth(u))
        wpx = cum[-1] + 24
        a0, a1 = k * per, (k + 1) * per
        t_in, t_out = a0 + per * .38, a0 + per * .97
        typing += (
            f'<g class="ty{k}"><clipPath id="tc{k}"><rect class="tw{k}" x="{x0}" y="195" width="{wpx:.0f}" height="40"/></clipPath>'
            f'<text x="{x0}" y="224" class="m" font-size="21" fill="{BUTTER}" clip-path="url(#tc{k})">{esc(r)}</text>'
            f'<rect class="cu{k}" x="{x0}" y="202" width="11" height="27" fill="{TANG}"/></g>'
        )
        steps_w = "".join(
            f"{a0 + (t_in - a0) * j / len(us):.2f}%{{width:{cum[j] + (16 if j == len(us) else 0):.0f}px}}"
            for j in range(len(us) + 1)
        )
        steps_x = "".join(
            f"{a0 + (t_in - a0) * j / len(us):.2f}%{{transform:translateX({cum[j] + 2:.0f}px)}}"
            for j in range(len(us) + 1)
        )
        css_type += (
            f".ty{k}{{opacity:0;animation:ty{k} {TD}s linear infinite}}@keyframes ty{k}{{0%{{opacity:0}}{max(0, a0 - .01):.2f}%{{opacity:0}}{a0:.2f}%,{a1 - .01:.2f}%{{opacity:1}}{a1:.2f}%,100%{{opacity:0}}}}"
            f".tw{k}{{animation:tw{k} {TD}s steps(1) infinite}}@keyframes tw{k}{{0%{{width:0}}{steps_w}{t_out:.2f}%{{width:0}}}}"
            f".cu{k}{{animation:cu{k} {TD}s steps(1) infinite}}@keyframes cu{k}{{0%{{transform:translateX(0)}}{steps_x}{t_out:.2f}%{{transform:translateX(0)}}}}"
        )
    right = (
        f'<text x="{x0 - 3}" y="166" class="b rise" font-weight="800" font-size="{name_size}" letter-spacing="-2" fill="{TEXT}">{esc(hdr_name)}</text>'
        + typing
    )
    chips = [
        ("pin", "Lahore, Punjab, Pakistan"),
        ("cap", "The University of Faisalabad · BSSE"),
        ("bolt", "Focus: Autonomous Agents · GenAI · MCP · RAG · FastAPI"),
    ]
    y = 288
    for k, (ic, t) in enumerate(chips):
        if ic == "pin":
            g = f'<path d="M{x0 + 9} {y - 15}a6 6 0 0 1 6 6c0 5-6 11-6 11s-6-6-6-11a6 6 0 0 1 6-6z" stroke="{TANG}" stroke-width="1.8"/><circle cx="{x0 + 9}" cy="{y - 9}" r="2" fill="{TANG}"/>'
        elif ic == "cap":
            g = f'<path d="M{x0} {y - 9}l9 -5l9 5l-9 5z" stroke="{BUTTER}" stroke-width="1.8" stroke-linejoin="round"/><path d="M{x0 + 4} {y - 6}v5c3 2 7 2 10 0v-5" stroke="{BUTTER}" stroke-width="1.8"/>'
        else:
            g = f'<path d="M{x0 + 11} {y - 16}l-7 9h5l-2 8l7 -10h-5z" fill="{SAGE}"/>'
        right += f'<g class="rise" style="animation-delay:{.25 + k * .08:.2f}s">{g}<text x="{x0 + 30}" y="{y}" class="b" font-weight="500" font-size="17" fill="{MUTE}">{esc(t)}</text></g>'
        y += 36
    right += f'<rect x="{x0}" y="402" width="{W - 56 - x0}" height="1" fill="{LINE}"/>'
    x = x0
    for k, (v, lab) in enumerate([(st["followers"], "followers"), (st["stars"], "stars"), (st["repos"], "repositories"), (st["total"], "contributions / yr")]):
        right += (
            f'<g class="rise" style="animation-delay:{.55 + k * .08:.2f}s"><text x="{x}" y="458" class="b" font-weight="800" font-size="34" letter-spacing="-1" fill="{TEXT}">{v:,}</text>'
            f'<text x="{x}" y="484" class="m" font-size="12" fill="{DIM}">{lab}</text></g>'
        )
        x += max(tw("b8", f"{v:,}", 34, -1), tw("mo", lab, 12)) + 44
    css = (
        css_type
        + ".bar{transform-box:fill-box;transform-origin:left center;animation:bar 1s cubic-bezier(.34,1.56,.64,1) both}@keyframes bar{from{transform:scaleX(0)}}"
        + f".px{{opacity:0;transform-box:fill-box;transform-origin:center;animation:px {D}s cubic-bezier(.2,.8,.2,1) infinite}}"
        + "@keyframes px{0%{opacity:0;transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.2)}"
        + "3%{opacity:1}17%{opacity:1;transform:none}27%{opacity:1;transform:none}33%,84%{opacity:0;transform:none}"
        + "88%{opacity:1;transform:none}92%{opacity:1;transform:scale(1.15)}100%{opacity:0;transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.2)}}"
        + f".photo{{animation:photo {D}s ease infinite}}@keyframes photo{{0%,22%{{opacity:0}}31%,85%{{opacity:1}}89%,100%{{opacity:0}}}}"
        + f".scan{{animation:scan {D}s linear infinite}}@keyframes scan{{0%,33%{{transform:translateY(0);opacity:0}}34%{{opacity:1}}50%{{transform:translateY({2 * R + 60}px);opacity:1}}51%,100%{{opacity:0}}}}"
        + f".ringspin{{transform-box:view-box;transform-origin:{cx}px {cy}px;animation:rs 9s linear infinite}}@keyframes rs{{to{{transform:rotate(360deg)}}}}"
    )
    body = card(W, H) + portrait + right
    doc("01-header.svg", W, H, body, css, fonts=("b5", "b8", "mo"))
    return src


# ─────────── 02 · ABOUT as a live chat ───────────
def about(avatar_src, credly_count, repos_count=23):
    W = 1280
    msgs = [
        ("in", "Hey! Quick intro?"),
        ("out", "Hi, I’m Abdul Sami — an AI/ML & Software Engineer."),
        ("in", "What do you build?"),
        ("out", "Production AI agents, RAG APIs and computer vision apps."),
        ("in", "Tech you reach for?"),
        ("out", "Python · PyTorch · LangGraph · FastAPI · YOLOv8 · React"),
        ("in", "And right now?"),
        ("out", f"4 AI internships, {repos_count} public repos & {credly_count} Credly badges — building scalable LLM systems."),
    ]
    D = 22
    header_bar = (
        f'<path d="M1 77V19A18 18 0 0 1 19 1H{W - 19}A18 18 0 0 1 {W - 1} 19V77Z" fill="{BG2}"/><rect x="0" y="77" width="{W}" height="1" fill="{LINE}"/>'
        f'<clipPath id="av"><circle cx="58" cy="39" r="22"/></clipPath><image href="{avatar_src}" xlink:href="{avatar_src}" x="36" y="17" width="44" height="44" clip-path="url(#av)"/>'
        f'<circle cx="76" cy="56" r="6" fill="{SAGE}" stroke="{BG2}" stroke-width="3"/>'
        f'<text x="96" y="36" class="b" font-weight="700" font-size="18" fill="{TEXT}">{esc(NAME)}</text>'
        f'<text x="96" y="57" class="m" font-size="12" fill="{SAGE}">online · usually replies in a commit</text>'
        f'<text x="{W - 32}" y="45" text-anchor="end" class="m" font-size="12" fill="{DIM}">ABOUT ME</text>'
    )
    chat_body = ""
    css = ""
    y = 104
    t = .6
    for k, (side, txt) in enumerate(msgs):
        lines = wrap_lines("b5", txt, 17, 760, max_lines=2)
        bw = max(tw("b5", l, 17) for l in lines) + 36
        bh = 22 * len(lines) + 22
        out = side == "out"
        bx = W - 40 - bw if out else 40
        fill, col = (TANG, INK) if out else (BG2, TEXT)
        tail = f'<path d="M{bx + bw - 14:.0f} {y + bh - 2}l16 6l-6 -14z" fill="{fill}"/>' if out else f'<path d="M{bx + 14} {y + bh - 2}l-16 6l6 -14z" fill="{fill}"/>'
        txts = "".join(f'<text x="{bx + 18:.0f}" y="{y + 27 + i * 22}" class="b" font-weight="500" font-size="17" fill="{col}">{esc(l)}</text>' for i, l in enumerate(lines))
        p_dots, p_show = (t - .9) / D * 100, t / D * 100
        dots = "".join(f'<circle cx="{(W - 96 if out else 72) + i * 14}" cy="{y + 20}" r="4" fill="{INK if out else MUTE}" class="dj" style="animation-delay:{i * .15:.2f}s"/>' for i in range(3))
        chat_body += (
            f'<g class="d{k}"><rect x="{(W - 120) if out else 48}" y="{y}" width="72" height="40" rx="20" fill="{fill}"/>{dots}</g>'
            f'<g class="m{k}"><rect x="{bx:.0f}" y="{y}" width="{bw:.0f}" height="{bh}" rx="20" fill="{fill}"/>{tail}{txts}</g>'
        )
        css += (
            f".d{k}{{opacity:0;animation:d{k} {D}s infinite}}@keyframes d{k}{{0%,{p_dots:.2f}%{{opacity:0}}{p_dots + .5:.2f}%,{p_show - .3:.2f}%{{opacity:1}}{p_show:.2f}%,100%{{opacity:0}}}}"
            f".m{k}{{opacity:0;transform-box:fill-box;transform-origin:{'right' if out else 'left'} bottom;animation:m{k} {D}s cubic-bezier(.34,1.56,.64,1) infinite}}"
            f"@keyframes m{k}{{0%,{p_show:.2f}%{{opacity:0;transform:scale(.6) translateY(10px)}}{p_show + 2.5:.2f}%,93%{{opacity:1;transform:none}}97%,100%{{opacity:0;transform:none}}}}"
        )
        y += bh + 14
        t += 1.05 + len(txt) * .022
    H = max(560, y + 20)
    css += ".dj{animation:dj .9s ease-in-out infinite}@keyframes dj{50%{transform:translateY(-5px);opacity:.4}}"
    if STATIC:
        css += "".join(f".m{k}{{opacity:1}}" for k in range(len(msgs)))
    body = card(W, H) + header_bar + chat_body
    doc("02-about.svg", W, H, body, css, fonts=("b5", "b7", "mo"))


# ─────────── 03 · TECH STACK on spinning 3D rings ───────────
RINGS = [
    ("LANGUAGES & FRONTEND", ["python", "openjdk", "cplusplus", "javascript", "typescript", "html5", "css", "react", "tailwindcss", "vite", "flask", "streamlit"], 1),
    ("AI · ML · VISION & LLMS", ["pytorch", "tensorflow", "keras", "scikitlearn", "opencv", "yolo", "pandas", "numpy", "huggingface", "langchain", "googlegemini", "anthropic"], -1),
    ("BACKEND · DATABASES & CLOUD", ["fastapi", "postgresql", "mysql", "sqlite", "firebase", "redis", "docker", "vercel", "render", "amazonwebservices", "googlecloud", "git"], 1),
]


def stack():
    W, H = 1280, 720
    total = sum(len(r[1]) for r in RINGS)
    body = card(W, H, "Tech Stack", f"{total} VERIFIED TOOLS · ALWAYS SPINNING")
    defs = "<defs>"
    for slug in {s for _, items, _ in RINGS for s in items}:
        ic = ICONS[slug]
        col = "#" + ic["hex"]
        if _lum(col) > .62:
            col = shade(col, .62)
        defs += (
            f'<g id="i-{slug}"><ellipse cy="36" rx="24" ry="5" fill="#000" opacity=".45"/>'
            f'<circle r="32" fill="url(#ball)"/>'
            f'<g transform="translate(-16 -16) scale({32 / 24:.4f})"><path d="{ic["d"]}" fill="{col}"/></g>'
            f'<circle r="32" fill="url(#rim)"/>'
            f'<ellipse cx="-11" cy="-16" rx="13" ry="7" fill="#fff" opacity=".75" transform="rotate(-30 -11 -16)"/>'
            f'<circle cx="12" cy="-20" r="2.2" fill="#fff" opacity=".8"/></g>'
        )
    defs += (
        f'<radialGradient id="ball" cx=".38" cy=".32" r=".75"><stop offset="0" stop-color="#FFFFFF"/>'
        f'<stop offset=".55" stop-color="#F4EFE6"/><stop offset=".85" stop-color="#D9D1C4"/><stop offset="1" stop-color="#B7AD9E"/></radialGradient>'
        f'<radialGradient id="rim" cx=".5" cy=".5" r=".5"><stop offset=".78" stop-color="#000" stop-opacity="0"/>'
        f'<stop offset="1" stop-color="#5A5145" stop-opacity=".35"/></radialGradient></defs>'
    )
    cx, RX, RY = 640, 520, 38
    S = 36
    back, front, mid = "", "", ""
    for ri, (label, items, dirn) in enumerate(RINGS):
        cy = 200 + ri * 185
        dur = 30 + ri * 6
        mid += (
            f'<ellipse cx="{cx}" cy="{cy}" rx="{RX}" ry="{RY}" stroke="{[TANG, BUTTER, SAGE][ri]}" stroke-opacity=".35" stroke-dasharray="3 6"/>'
            f'<ellipse cx="{cx}" cy="{cy + 2}" rx="90" ry="10" fill="{[TANG, BUTTER, SAGE][ri]}" opacity=".18"/>'
            f'<text x="{cx}" y="{cy - 74}" text-anchor="middle" class="m" font-size="12" letter-spacing="1.6" fill="{[TANG, BUTTER, SAGE][ri]}">{esc(label)}</text>'
        )
        n = len(items)
        for k, slug in enumerate(items):
            tv, sv, ov = [], [], []
            for j in range(S + 1):
                a = 2 * math.pi * (dirn * j / S + k / n)
                x, y = cx + RX * math.sin(a), cy + RY * math.cos(a)
                dpt = (math.cos(a) + 1) / 2
                tv.append(f"{x:.1f} {y:.1f}")
                sv.append(f"{.62 + .5 * dpt:.3f}")
                ov.append(f"{.6 + .4 * dpt:.2f}")
            node = (
                f'<g><animateTransform attributeName="transform" type="translate" values="{";".join(tv)}" dur="{dur}s" repeatCount="indefinite"/>'
                f'<g><animateTransform attributeName="transform" type="scale" values="{";".join(sv)}" dur="{dur}s" repeatCount="indefinite"/>'
                f'<animate attributeName="opacity" values="{";".join(ov)}" dur="{dur}s" repeatCount="indefinite"/>'
                f'<use href="#i-{slug}" xlink:href="#i-{slug}"/></g></g>'
            )
            back += f'<g clip-path="url(#cb{ri})">{node}</g>'
            front += f'<g clip-path="url(#cf{ri})">{node}</g>'
        defs = defs.replace(
            "</defs>",
            f'<clipPath id="cb{ri}"><rect x="0" y="{cy - 110}" width="{W}" height="110"/></clipPath>'
            f'<clipPath id="cf{ri}"><rect x="0" y="{cy}" width="{W}" height="110"/></clipPath></defs>',
        )
    body += defs + f'<g class="fade" style="animation-delay:.2s">{back}{mid}{front}</g>'
    doc("03-stack.svg", W, H, body, "", fonts=("b7", "mo"))


# ─────────── 04 · STATS in 3D + 3D language donut ───────────
def iso_bar(x, y, w, d, h, col):
    a = [(x, y), (x + w, y + w * .5), (x + w, y + w * .5 - h), (x, y - h)]
    b = [(x + w, y + w * .5), (x + w + d, y + w * .5 - d * .5), (x + w + d, y + w * .5 - d * .5 - h), (x + w, y + w * .5 - h)]
    t = [(x, y - h), (x + w, y + w * .5 - h), (x + w + d, y + w * .5 - d * .5 - h), (x + d, y - d * .5 - h)]
    return f'<path d="{poly(a)}" fill="{shade(col, .62)}"/><path d="{poly(b)}" fill="{shade(col, .42)}"/><path d="{poly(t)}" fill="{shade(col, 1.15)}"/>'


def stats_card(st):
    W, H = 630, 380
    score = min(100, st["commits"] / 10 + st["stars"] * 1.5 + st["prs"] * 2 + st["followers"] * .4 + st["repos"] * .8)
    grade = "S" if score >= 95 else "A+" if score >= 80 else "A" if score >= 65 else "A-" if score >= 50 else "B+" if score >= 35 else "B"
    rows = [
        ("Stars", st["stars"], BUTTER),
        ("Commits", st["commits"], TANG),
        ("Repos", st["repos"], SAGE),
        ("PRs", st["prs"], BLUSH),
        ("Followers", st["followers"], "#C9B8FF"),
    ]
    body = card(W, H, "Abdul Sami’s GitHub Stats")
    mxl = max(math.log10(v + 1) for _, v, _ in rows) or 1
    base = 312
    floor = poly([(34, base + 4), (34 + 5 * 66, base + 4), (34 + 5 * 66 + 40, base - 16), (74, base - 16)])
    body += f'<path d="{floor}" fill="{BG2}"/>'
    for k, (lab, v, col) in enumerate(rows):
        x = 44 + k * 66
        h = 26 + 150 * math.log10(v + 1) / mxl
        body += (
            f'<g class="bar3" style="animation-delay:{.25 + k * .1:.2f}s">{iso_bar(x, base, 30, 22, h, col)}</g>'
            f'<text x="{x + 26}" y="{base - h - 20:.0f}" text-anchor="middle" class="b pop" font-weight="800" font-size="17" fill="{TEXT}" style="animation-delay:{.9 + k * .1:.2f}s">{v:,}</text>'
            f'<text x="{x + 26}" y="{base + 40}" text-anchor="middle" class="m" font-size="11" fill="{MUTE}">{lab}</text>'
        )
    gx, gy, r = 500, 196, 66
    coin = (
        f'<ellipse cx="{gx}" cy="{gy + 92}" rx="58" ry="10" fill="#000" opacity=".45" class="shadow"/>'
        f'<g class="coin"><circle cx="{gx}" cy="{gy}" r="{r}" fill="url(#cg)"/><circle cx="{gx}" cy="{gy}" r="{r - 9}" stroke="{shade(BUTTER, .6)}" stroke-width="2"/>'
        f'<circle cx="{gx}" cy="{gy}" r="{r - 9}" fill="url(#cg2)"/>'
        f'<text x="{gx}" y="{gy + 17}" text-anchor="middle" class="b" font-weight="800" font-size="48" fill="{INK}">{grade}</text></g>'
        f'<text x="{gx}" y="{gy + 124}" text-anchor="middle" class="m" font-size="11" letter-spacing="1.5" fill="{DIM}">GITHUB RANK</text>'
    )
    body += (
        f'<defs><linearGradient id="cg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{shade(BUTTER, 1.3)}"/><stop offset=".5" stop-color="{BUTTER}"/><stop offset="1" stop-color="{shade(TANG, .8)}"/></linearGradient>'
        f'<radialGradient id="cg2" cx=".35" cy=".3" r=".8"><stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset=".6" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>'
        + coin
    )
    css = (
        ".bar3{transform-box:fill-box;transform-origin:bottom;animation:b3 1.2s cubic-bezier(.34,1.4,.64,1) both}@keyframes b3{from{transform:scaleY(0)}}"
        f".coin{{transform-box:view-box;transform-origin:{gx}px {gy}px;animation:coinin 1s .3s cubic-bezier(.34,1.56,.64,1) both,flip 6s 1.5s ease-in-out infinite}}"
        "@keyframes coinin{from{transform:scale(0)}}@keyframes flip{0%,70%,100%{transform:scaleX(1)}80%{transform:scaleX(.06)}90%{transform:scaleX(1)}}"
        ".shadow{transform-box:fill-box;transform-origin:center;animation:sh 6s 1.5s ease-in-out infinite}@keyframes sh{0%,70%,100%{transform:scaleX(1)}80%{transform:scaleX(.3)}90%{transform:scaleX(1)}}"
    )
    doc("04-stats.svg", W, H, body, css, fonts=("b7", "b8", "mo"))


def langs_card(st):
    W, H = 630, 380
    langs = [l for l in st["langs"] if l[1] > 0][:10]
    tot = sum(l[1] for l in langs) or 1
    body = card(W, H, "Most Used Languages")
    cx, cy, rx, ry, th = 175, 220, 134, 67, 26
    k_in = .52
    segs_side, segs_top = "", ""
    a = -math.pi / 2
    for k, (n, v, col) in enumerate(langs):
        a1 = a + 2 * math.pi * v / tot
        steps = max(3, int((a1 - a) / .08))
        outer = [(cx + rx * math.cos(a + (a1 - a) * i / steps), cy + ry * math.sin(a + (a1 - a) * i / steps)) for i in range(steps + 1)]
        inner = [(cx + rx * k_in * math.cos(a + (a1 - a) * i / steps), cy + ry * k_in * math.sin(a + (a1 - a) * i / steps)) for i in range(steps + 1)]
        top = poly(outer + inner[::-1])
        wall = ""
        lo, hi = max(a, 0), min(a1, math.pi)
        for (l0, l1) in [(lo, hi), (max(a, 2 * math.pi), min(a1, 3 * math.pi))]:
            if l1 > l0:
                s2 = max(2, int((l1 - l0) / .08))
                edge = [(cx + rx * math.cos(l0 + (l1 - l0) * i / s2), cy + ry * math.sin(l0 + (l1 - l0) * i / s2)) for i in range(s2 + 1)]
                wall += f'<path d="{poly(edge + [(x, y + th) for x, y in edge[::-1]])}" fill="{shade(col, .55)}"/>'
        lift = "lift" if k == 0 else ""
        sw = 1.5 if (a1 - a) >= 0.04 else 0.4
        segs_side += f'<g class="seg {lift}" style="animation-delay:{.2 + k * .09:.2f}s">{wall}</g>'
        segs_top += f'<g class="seg {lift}" style="animation-delay:{.2 + k * .09:.2f}s"><path d="{top}" fill="{col}" stroke="{BG}" stroke-width="{sw}"/></g>'
        a = a1
    body += (
        f'<ellipse cx="{cx}" cy="{cy + th + 16}" rx="{rx + 6}" ry="{ry * .5}" fill="#000" opacity=".4"/>'
        f'<g>{segs_side}{segs_top}</g>'
        f'<ellipse cx="{cx}" cy="{cy}" rx="{rx * k_in - 1:.0f}" ry="{ry * k_in - 1:.0f}" fill="{BG}"/>'
        f'<text x="{cx}" y="{cy + 7}" text-anchor="middle" class="b pop" font-weight="800" font-size="20" fill="{TEXT}" style="animation-delay:1s">{len(st["langs"])} langs</text>'
    )
    n_rows = len(langs)
    y0 = 108 if n_rows <= 7 else 102
    step = 36 if n_rows <= 7 else max(25, (H - 36 - y0) // max(1, n_rows - 1))
    sw_box, f_name, f_pct = (14, 16, 13) if n_rows <= 7 else (12, 14, 12)
    for k, (n, v, col) in enumerate(langs):
        ly = y0 + k * step
        body += (
            f'<g class="rise" style="animation-delay:{.5 + k * .06:.2f}s"><rect x="358" y="{ly - sw_box + 2}" width="{sw_box}" height="{sw_box}" rx="4" fill="{col}"/>'
            f'<text x="380" y="{ly}" class="b" font-weight="500" font-size="{f_name}" fill="{TEXT}">{esc(n)}</text>'
            f'<text x="{W - 32}" y="{ly}" text-anchor="end" class="m" font-size="{f_pct}" fill="{MUTE}">{100 * v / tot:.2f}%</text></g>'
        )
    css = (
        ".seg{animation:seg 1s cubic-bezier(.34,1.56,.64,1) both}@keyframes seg{from{opacity:0;transform:translateY(-40px)}}"
        ".lift{animation:seg 1s .2s cubic-bezier(.34,1.56,.64,1) both,lift 4s 1.5s ease-in-out infinite}@keyframes lift{0%,100%{transform:none}50%{transform:translateY(-12px)}}"
    )
    doc("04-languages.svg", W, H, body, css, fonts=("b5", "b8", "mo"))


# ─────────── 05 · STREAK ───────────
def streak_card(st):
    W, H = 1280, 250
    days = st["days"][-365:]
    cur, cs, ce, longest, ls, le = streaks(days)
    body = card(W, H)
    cols = [
        (f"{st['total']:,}", "Total Contributions", f"{fmt(days[0][0])} – Present"),
        (f"{cur}", "Current Streak", f"{fmt(cs)} – {fmt(ce)}" if cur else "start one today"),
        (f"{longest}", "Longest Streak", f"{fmt(ls)} – {fmt(le)}"),
    ]
    for k, (v, lab, sub) in enumerate(cols):
        cx = 213 + k * 427
        if k == 1:
            C = 2 * math.pi * 60
            body += (
                f'<circle cx="{cx}" cy="114" r="60" stroke="{BG2}" stroke-width="7"/>'
                f'<circle cx="{cx}" cy="114" r="60" stroke="{TANG}" stroke-width="7" stroke-linecap="round" stroke-dasharray="{C * max(.03, min(1, cur / max(longest, 1))):.1f} {C:.1f}" '
                f'transform="rotate(-90 {cx} 114)" class="arc" style="--c:{C:.1f}px"/>'
                f'<g class="flame"><path d="M{cx} 30c10 12 18 20 18 32a18 18 0 0 1 -36 0c0 -8 5 -12 8 -18c2 6 5 8 8 8c0 -8 0 -14 2 -22z" fill="{TANG}" stroke="{BG}" stroke-width="5"/>'
                f'<path d="M{cx} 50c4 6 8 9 8 14a8 8 0 0 1 -16 0c0 -5 4 -8 8 -14z" fill="{BUTTER}"/></g>'
                f'<text x="{cx}" y="132" text-anchor="middle" class="b pop" font-weight="800" font-size="46" fill="{TEXT}" style="animation-delay:.8s">{v}</text>'
                f'<text x="{cx}" y="208" text-anchor="middle" class="b" font-weight="700" font-size="18" fill="{TANG}">{lab}</text>'
                f'<text x="{cx}" y="230" text-anchor="middle" class="m" font-size="12" fill="{DIM}">{sub}</text>'
            )
        else:
            body += (
                f'<g class="rise" style="animation-delay:{.2 + k * .1:.2f}s"><text x="{cx}" y="118" text-anchor="middle" class="b" font-weight="800" font-size="50" letter-spacing="-1.5" fill="{TEXT}">{v}</text>'
                f'<text x="{cx}" y="156" text-anchor="middle" class="b" font-weight="700" font-size="18" fill="{TEXT}">{lab}</text>'
                f'<text x="{cx}" y="180" text-anchor="middle" class="m" font-size="12" fill="{DIM}">{sub}</text></g>'
            )
        if k < 2:
            body += f'<rect x="{cx + 213}" y="50" width="1" height="150" fill="{LINE}"/>'
    css = (
        ".arc{animation:arc 1.6s .3s cubic-bezier(.16,1,.3,1) both}@keyframes arc{from{stroke-dashoffset:var(--c)}}"
        ".flame{transform-box:fill-box;transform-origin:bottom;animation:flame 1.2s ease-in-out infinite}@keyframes flame{50%{transform:scale(1.08,.94)}}"
    )
    doc("05-streak.svg", W, H, body, css, fonts=("b7", "b8", "mo"))


# ─────────── 06 · CONTRIBUTION TETRIS ───────────
def contrib(st):
    W, H = 1280, 470
    days = st["days"][-371:]
    first = dt.date.fromisoformat(days[0][0])
    pad = (first.weekday() + 1) % 7
    nz = sorted(c for _, c in days if c)
    q = [nz[min(len(nz) - 1, int(len(nz) * p))] for p in (.25, .5, .75, .93)] if nz else [1, 2, 3, 4]
    lvl = lambda c: 0 if c == 0 else 1 + sum(c > t for t in q)
    cs, gap = 17, 4
    ncols = (pad + len(days) + 6) // 7
    gx = round((W - ncols * (cs + gap) + gap) / 2)
    gy, D, step = 184, 16, .045
    MN = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    cells, mask, labels, last_m = "", "", "", None
    busiest = max(range(len(days)), key=lambda i: days[i][1])
    bxy = None
    for i, (ds, c) in enumerate(days):
        idx = i + pad
        col, row = idx // 7, idx % 7
        x, y = gx + col * (cs + gap), gy + row * (cs + gap)
        d = dt.date.fromisoformat(ds)
        if d.day <= 7 and d.month != last_m:
            labels += f'<text x="{x}" y="{gy - 12}" class="m" font-size="12" fill="{MUTE}">{MN[d.month - 1]}</text>'
            last_m = d.month
        cells += f'<rect class="c" x="{x}" y="{y}" width="{cs}" height="{cs}" rx="4" fill="{HEAT[lvl(c)]}" style="animation-delay:{col * step + (6 - row) * .05:.2f}s"/>'
        mask += f'<rect x="{x}" y="{y}" width="{cs}" height="{cs}" rx="4"/>'
        if i == busiest:
            bxy = (x + cs / 2, y + cs)
        if i == len(days) - 1:
            cells += f'<rect x="{x - 2}" y="{y - 2}" width="{cs + 4}" height="{cs + 4}" rx="5" stroke="{TEXT}" stroke-width="1.5" class="breathe"/>'
    for k, lab in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        labels += f'<text x="{gx - 12}" y="{gy + k * (cs + gap) + 13}" text-anchor="end" class="m" font-size="11" fill="{DIM}">{lab}</text>'
    gh, gw = 7 * (cs + gap), ncols * (cs + gap)
    ry = 92
    crane = (
        f'<rect x="{gx - 30}" y="{ry - 3}" width="{gw + 60}" height="6" rx="3" fill="{BG2}" stroke="{LINE}"/>'
        + "".join(f'<rect x="{gx - 30 + k * 40}" y="{ry - 1}" width="18" height="2" fill="{LINE}"/>' for k in range(int((gw + 60) / 40)))
        + f'<rect x="{gx - 38}" y="{ry - 10}" width="12" height="{gy + gh - ry + 10}" rx="3" fill="{BG2}" stroke="{LINE}"/>'
        f'<rect x="{gx + gw + 26}" y="{ry - 10}" width="12" height="{gy + gh - ry + 10}" rx="3" fill="{BG2}" stroke="{LINE}"/>'
        f'<g class="trolley"><rect x="{gx - 14}" y="{ry - 12}" width="46" height="18" rx="5" fill="{BUTTER}"/>'
        f'<circle cx="{gx - 4}" cy="{ry + 6}" r="4" fill="{INK}"/><circle cx="{gx + 22}" cy="{ry + 6}" r="4" fill="{INK}"/>'
        f'<rect x="{gx - 6}" y="{ry - 8}" width="30" height="5" rx="2" fill="{INK}" opacity=".25"/>'
        f'<g class="cable"><path d="M{gx + 9} {ry + 6}V{ry + 34}" stroke="{MUTE}" stroke-width="2"/>'
        f'<path d="M{gx + 9} {ry + 34}l-10 8v8M{gx + 9} {ry + 34}l10 8v8" stroke="{TANG}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none" class="claw"/>'
        f'<rect x="{gx + 1}" y="{ry + 40}" width="16" height="16" rx="4" fill="{SAGE}" class="held"/></g>'
        f'<circle cx="{gx + 9}" cy="{ry - 3}" r="3" fill="{TANG}" class="blink"/></g>'
    )
    sweep = (
        f'<defs><mask id="cm"><g fill="#fff">{mask}</g></mask><linearGradient id="sw" x1="0" x2="1"><stop offset="0" stop-color="#FFF6D6" stop-opacity="0"/>'
        f'<stop offset=".5" stop-color="#FFF6D6" stop-opacity=".8"/><stop offset="1" stop-color="#FFF6D6" stop-opacity="0"/></linearGradient></defs>'
        f'<g mask="url(#cm)"><rect class="sweep" x="{gx - 160}" y="{gy}" width="160" height="{gh}" fill="url(#sw)"/></g>'
    )
    call = ""
    if bxy and days[busiest][1]:
        bx, by = bxy
        lab = f"{days[busiest][1]} contributions on {fmt(days[busiest][0])}"
        lw = tw("mo", lab, 12) + 24
        lx = min(max(bx - lw / 2, 30), W - 30 - lw)
        ty = gy + gh + 16
        call = (
            f'<g class="tip"><path d="M{bx:.0f} {by + 2:.0f}V{ty}" stroke="{TEXT}" stroke-width="1.2" stroke-dasharray="2 3"/>'
            f'<rect x="{lx:.0f}" y="{ty}" width="{lw:.0f}" height="28" rx="8" fill="{TEXT}"/>'
            f'<text x="{lx + 12:.0f}" y="{ty + 18}" class="m" font-size="12" fill="{BG}">{esc(lab)}</text></g>'
        )
    body = card(W, H, f"{st['total']:,} contributions in the last year", "CONTRIBUTION TETRIS")
    body += crane + labels + cells + sweep + call
    lx = W - 32 - 6 * 21 - 82
    body += f'<text x="{lx}" y="{H - 26}" class="m" font-size="12" fill="{DIM}">Less</text>'
    for k in range(6):
        body += f'<rect x="{lx + 40 + k * 21}" y="{H - 39}" width="16" height="16" rx="4" fill="{HEAT[k]}"/>'
    body += f'<text x="{lx + 46 + 6 * 21}" y="{H - 26}" class="m" font-size="12" fill="{DIM}">More</text>'
    body += f'<text x="32" y="{H - 26}" class="m" font-size="12" fill="{DIM}">the crane drops every day into place, then the year clears like a finished line</text>'
    t_end = ncols * step / D * 100
    css = (
        f".c{{transform-box:fill-box;transform-origin:center;animation:drop {D}s cubic-bezier(.3,.6,.4,1) infinite}}"
        "@keyframes drop{0%{transform:translateY(-110px);opacity:0}2%{opacity:1}6%{transform:translateY(0)}7.5%{transform:translateY(-5px)}9%{transform:translateY(0)}"
        "85%{transform:none;opacity:1}87%{transform:scale(1.3);opacity:1}91%,100%{transform:scale(0);opacity:0}}"
        f".trolley{{animation:trolley {D}s linear infinite}}@keyframes trolley{{0%{{transform:translateX(0)}}{t_end:.2f}%,84%{{transform:translateX({gw - cs}px)}}96%,100%{{transform:translateX(0)}}}}"
        ".held{animation:held .72s steps(1) infinite}@keyframes held{50%{opacity:0}}"
        ".claw{transform-box:fill-box;transform-origin:top;animation:claw .72s ease-in-out infinite}@keyframes claw{50%{transform:scaleX(1.35)}}"
        f".sweep{{animation:sweep 5s 3s linear infinite}}@keyframes sweep{{from{{transform:translateX(0)}}to{{transform:translateX({gw + 320}px)}}}}"
        f".tip{{animation:tip {D}s infinite}}@keyframes tip{{0%,22%{{opacity:0}}27%,82%{{opacity:1}}86%,100%{{opacity:0}}}}"
    )
    doc("06-contributions.svg", W, H, body, css, fonts=("b7", "mo"))


# ─────────── 07 · ACTIVITY as a smooth 3D extruded wave (Last 30 Days) ───────────
def activity(st):
    W, H = 1280, 410
    raw = st["days"][-30:]
    if len(raw) < 2:
        raw = st["days"]
    vals = [c for _, c in raw]
    mx = max(vals) or 1
    x0, x1, y1, ht = 90, W - 110, H - 64, 185
    dx, dy = 42, -30
    pts = [(x0 + (x1 - x0) * i / max(1, len(vals) - 1), y1 - ht * v / mx) for i, v in enumerate(vals)]

    # Catmull-Rom spline sampling for a silky, non-overlapping 3D wave
    spts = []
    steps_per_seg = 6
    n = len(pts)
    for i in range(n - 1):
        p0 = pts[max(0, i - 1)]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[min(n - 1, i + 2)]
        sub_count = steps_per_seg if i < n - 2 else steps_per_seg + 1
        for s in range(sub_count):
            t = s / steps_per_seg
            t2, t3 = t * t, t * t * t
            sx = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            sy = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            sy = max(y1 - ht, min(y1, sy))
            spts.append((sx, sy))

    body = card(W, H, "Contribution Activity", "LAST 30 DAYS · 3D")
    for k in range(10):
        x = x0 + (x1 - x0) * k / 9
        body += f'<path d="M{x:.0f} {y1}l{dx} {dy}" stroke="{LINE}"/>'
    for k in range(4):
        body += f'<path d="M{x0 + dx * k / 3:.0f} {y1 + dy * k / 3:.0f}H{x1 + dx * k / 3:.0f}" stroke="{LINE}"/>'
    for k in range(1, 5):
        y = y1 - ht * k / 4
        body += (
            f'<path d="M{x0 + dx} {y + dy:.0f}H{x1 + dx}" stroke="{LINE}" stroke-dasharray="3 6"/>'
            f'<text x="{x1 + dx + 10}" y="{y + dy + 4:.0f}" class="m" font-size="11" fill="{DIM}">{round(mx * k / 4)}</text>'
        )
    roofs = ""
    for i in range(len(spts) - 1):
        (xa, ya), (xb, yb) = spts[i], spts[i + 1]
        hgt = ((y1 - ya) + (y1 - yb)) / (2 * ht)
        col = (shade(BUTTER, .35 + .65 * hgt) if hgt < .5 else shade(TANG, .6 + .4 * hgt)) if hgt > 0.01 else "#24272B"
        roofs += f'<path d="{poly([(xa, ya), (xb, yb), (xb + dx, yb + dy), (xa + dx, ya + dy)])}" fill="{col}" stroke="{col}" stroke-width=".4"/>'
    front = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in spts) + f"L{x1} {y1}L{x0} {y1}Z"
    side = poly([spts[-1], (spts[-1][0] + dx, spts[-1][1] + dy), (x1 + dx, y1 + dy), (x1, y1)])
    ridge = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in spts)
    body += (
        f'<defs><linearGradient id="fr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{TANG}" stop-opacity=".55"/>'
        f'<stop offset="1" stop-color="{TANG}" stop-opacity=".05"/></linearGradient></defs>'
        f'<g class="up3">{roofs}<path d="{side}" fill="{shade(TANG, .35)}"/><path d="{front}" fill="url(#fr)"/>'
        f'<path d="{ridge}" stroke="{BUTTER}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></g>'
        f'<circle r="7" fill="{TEXT}" stroke="{TANG}" stroke-width="3"><animateMotion path="{ridge}" dur="8s" begin="1.6s" repeatCount="indefinite"/></circle>'
    )
    for i in range(0, len(raw), 5):
        d_obj = dt.date.fromisoformat(raw[i][0])
        body += f'<text x="{pts[i][0]:.0f}" y="{y1 + 26}" text-anchor="middle" class="m" font-size="11" fill="{DIM}">{d_obj:%d %b}</text>'
    pk = max(range(len(vals)), key=lambda i: vals[i])
    px_, py_ = pts[pk]
    pk_lbl = f"peak · {vals[pk]}"
    pw = max(96, round(tw("mo", pk_lbl, 12) + 28))
    bx = min(max(px_, x0 + pw / 2), x1 - pw / 2)
    body += (
        f'<g class="pop" style="animation-delay:1.6s"><path d="M{px_:.0f} {py_ - 8:.0f}V{py_ - 34:.0f}" stroke="{TEXT}" stroke-width="1.2"/>'
        f'<rect x="{bx - pw / 2:.0f}" y="{py_ - 62:.0f}" width="{pw}" height="28" rx="8" fill="{TEXT}"/>'
        f'<text x="{bx:.0f}" y="{py_ - 43:.0f}" text-anchor="middle" class="m" font-size="12" fill="{BG}">{pk_lbl}</text></g>'
    )
    css = ".up3{transform-box:fill-box;transform-origin:bottom;animation:up3 1.6s .2s cubic-bezier(.34,1.3,.64,1) both}@keyframes up3{from{transform:scaleY(0)}}"
    doc("07-activity-apr.svg", W, H, body, css, fonts=("b7", "mo"))


# ─────────── 08 · 3D TROPHIES on pedestals ───────────
def trophies(st, credly_badges):
    W, H = 1280, 360
    nb = len(credly_badges)
    T = [
        ("Commits", st["commits"], [1000, 500, 200, 100, 50, 10], None),
        ("Contrib/Yr", st["total"], [1000, 500, 250, 150, 75, 25], None),
        ("Stars", st["stars"], [200, 100, 50, 20, 10, 1], None),
        ("Repos", st["repos"], [80, 50, 20, 15, 10, 1], None),
        ("Pull Reqs", st["prs"], [100, 50, 25, 10, 5, 1], None),
        ("MS Learn", 28, [40, 25, 18, 12, 6, 1], "28 badges"),
        ("Credly", nb, [25, 18, 12, 8, 4, 1], f"{nb} badges"),
    ]
    ranks = ["SSS", "SS", "S", "AAA", "AA", "A"]
    metal = {"S": ("#FFE58A", "#D9A520", "#8A5A00"), "A": ("#FFFFFF", "#C9C4BC", "#6E6962"), "B": ("#FFC9A3", "#C9774A", "#6E3A1C")}
    body = card(W, H, "Trophy Cabinet", "AUTO-RANKED DAILY · GITHUB, MS LEARN & CREDLY · 3D")
    w = (W - 64) / len(T)
    defs = "<defs>"
    for k, (name, v, th, custom_sub) in enumerate(T):
        r = next((ranks[i] for i, t in enumerate(th) if v >= t), "B")
        hi, mid, lo = metal[r[0]]
        cx = 32 + w * k + w / 2
        defs += (
            f'<linearGradient id="m{k}" x1="0" x2="1"><stop offset="0" stop-color="{lo}"/><stop offset=".25" stop-color="{mid}"/>'
            f'<stop offset=".42" stop-color="{hi}"/><stop offset=".6" stop-color="{mid}"/><stop offset="1" stop-color="{lo}"/>'
            f'<animateTransform attributeName="gradientTransform" type="translate" values="-.25 0;.25 0;-.25 0" dur="5s" begin="{k * .3:.1f}s" repeatCount="indefinite"/></linearGradient>'
            f'<radialGradient id="sp{k}" cx=".5" cy="0" r="1"><stop offset="0" stop-color="{hi}" stop-opacity=".22"/><stop offset="1" stop-color="{hi}" stop-opacity="0"/></radialGradient>'
        )
        sub_lbl = custom_sub or f"{v:,}"
        cup = (
            f'<path d="M{cx - 44:.0f} 70L{cx - 18:.0f} 70L{cx - 70:.0f} 300H{cx + 70:.0f}L{cx + 18:.0f} 70H{cx + 44:.0f}" fill="url(#sp{k})" opacity=".8"/>'
            f'<g class="float" style="animation-delay:{-k * .5:.1f}s">'
            f'<path d="M{cx - 40:.0f} 120c-22 0 -24 34 6 40M{cx + 40:.0f} 120c22 0 24 34 -6 40" stroke="url(#m{k})" stroke-width="6" fill="none" stroke-linecap="round"/>'
            f'<path d="M{cx - 40:.0f} 112h80c0 46 -16 70 -40 76c-24 -6 -40 -30 -40 -76z" fill="url(#m{k})"/>'
            f'<ellipse cx="{cx:.0f}" cy="112" rx="40" ry="9" fill="{hi}"/><ellipse cx="{cx:.0f}" cy="113" rx="33" ry="6" fill="{lo}"/>'
            f'<path d="M{cx - 6:.0f} 186h12l4 26h-20z" fill="url(#m{k})"/>'
            f'<ellipse cx="{cx:.0f}" cy="214" rx="24" ry="6" fill="url(#m{k})"/>'
            f'<text x="{cx:.0f}" y="152" text-anchor="middle" class="b" font-weight="800" font-size="{15 if len(r) > 2 else 19}" fill="{lo}" opacity=".9">{r}</text></g>'
            f'<path d="M{cx - 52:.0f} 232h104v50h-104z" fill="{BG2}"/><path d="M{cx - 52:.0f} 232l14 -12h104l-14 12z" fill="#22252A"/>'
            f'<path d="M{cx + 52:.0f} 232l14 -12v50l-14 12z" fill="#121315"/>'
            f'<text x="{cx:.0f}" y="252" text-anchor="middle" class="b" font-weight="700" font-size="14" fill="{TEXT}">{esc(name)}</text>'
            f'<text x="{cx:.0f}" y="272" text-anchor="middle" class="m" font-size="12" fill="{mid}">{esc(sub_lbl)}</text>'
            f'<rect x="{cx - 40:.0f}" y="306" width="80" height="4" rx="2" fill="{LINE}"/>'
            f'<rect x="{cx - 40:.0f}" y="306" width="{max(4, 80 * min(1, v / th[0])):.0f}" height="4" rx="2" fill="{mid}" class="grow" style="animation-delay:{.6 + k * .08:.2f}s"/>'
        )
        body += f'<g class="rise" style="animation-delay:{.15 + k * .08:.2f}s">{cup}</g>'
    hdr = card(W, H, "Trophy Cabinet", "AUTO-RANKED DAILY · GITHUB, MS LEARN & CREDLY · 3D")
    body = body.replace(hdr, hdr + defs + "</defs>", 1)
    css = ".float{animation:float 4s ease-in-out infinite}@keyframes float{50%{transform:translateY(-6px)}}"
    doc("08-trophies.svg", W, H, body, css, fonts=("b7", "b8", "mo"))


# ─────────── 09 · LIVE CREDLY VERIFIED BADGES (auto-synced) ───────────
def fetch_badge_thumb_b64(url, size=64):
    """Download, resize, and base64-encode a badge image cleanly for standalone SVGs."""
    if not url:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        data = urllib.request.urlopen(req, timeout=12).read()
        im = Image.open(io.BytesIO(data)).convert("RGBA")
        im = ImageOps.contain(im, (size, size), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return None


def credly_badges_card(badges, live):
    cols = 5
    rows = math.ceil(max(1, len(badges)) / cols)
    pad_x, gap_x, gap_y = 32, 14, 14
    card_w = (1280 - 2 * pad_x - (cols - 1) * gap_x) / cols
    card_h = 152
    top_y = 80
    W = 1280
    H = top_y + rows * card_h + (rows - 1) * gap_y + 28
    sub_lbl = f"{len(badges)} VERIFIED DIGITAL BADGES · {'LIVE CREDLY SYNC' if live else 'SNAPSHOT'}"
    body = card(W, H, "Verified Credly Digital Badges", sub_lbl)
    accents = [TANG, BUTTER, SAGE, BLUSH]

    for idx, b in enumerate(badges):
        r, c = divmod(idx, cols)
        x = pad_x + c * (card_w + gap_x)
        y = top_y + r * (card_h + gap_y)
        acc = accents[idx % len(accents)]
        img_b64 = fetch_badge_thumb_b64(b["image_url"])

        # Shorten common Coursera verbose suffix cleanly for crisp 2-line display
        short_title = b["name"].replace(" Professional Certificate(v.1)", " Cert (v1)").replace(" Professional Certificate(v.2)", " Cert (v2)").replace(" - Training Badge", "")
        tlines = wrap_lines("b7", short_title, 12.5, card_w - 26, max_lines=2)

        tile = (
            f'<g class="rise" style="animation-delay:{0.06 * idx:.2f}s">'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{card_w:.1f}" height="{card_h}" rx="14" fill="{BG2}" stroke="{LINE}"/>'
            f'<rect x="{x + 14:.1f}" y="{y + 1:.1f}" width="36" height="3" rx="1.5" fill="{acc}"/>'
            f'<circle cx="{x + card_w - 16:.1f}" cy="{y + 16:.1f}" r="3.5" fill="{SAGE}" class="breathe"/>'
        )
        # Centered emblem badge frame with clean rounded clip
        emb_x = x + card_w / 2 - 26
        emb_y = y + 12
        clip_id = f"cb-emb-{idx}"
        tile += f'<defs><clipPath id="{clip_id}"><rect x="{emb_x + 4:.1f}" y="{emb_y + 4:.1f}" width="44" height="44" rx="9"/></clipPath></defs>'
        tile += f'<rect x="{emb_x:.1f}" y="{emb_y:.1f}" width="52" height="52" rx="12" fill="{BG}" stroke="{LINE}"/>'
        if img_b64:
            tile += f'<image href="{img_b64}" xlink:href="{img_b64}" x="{emb_x + 4:.1f}" y="{emb_y + 4:.1f}" width="44" height="44" clip-path="url(#{clip_id})" preserveAspectRatio="xMidYMid meet"/>'
        else:
            tile += icon("credly", round(emb_x + 14), round(emb_y + 14), 24, acc)

        ty = y + (82 if len(tlines) == 2 else 90)
        for li, ln in enumerate(tlines):
            tile += f'<text x="{x + card_w / 2:.1f}" y="{ty + li * 16:.1f}" text-anchor="middle" class="b" font-weight="700" font-size="12.5" fill="{TEXT}">{esc(ln)}</text>'

        # Bottom issuer + date row
        tile += (
            f'<text x="{x + 14:.1f}" y="{y + card_h - 14:.1f}" class="m" font-size="9.5" fill="{acc}">{esc(b["issuer_short"])}</text>'
            f'<text x="{x + card_w - 14:.1f}" y="{y + card_h - 14:.1f}" text-anchor="end" class="m" font-size="9.5" fill="{DIM}">{esc(b["issued_fmt"])}</text>'
            f'</g>'
        )
        body += tile

    doc("09-credly-badges.svg", W, H, body, "", fonts=("b7", "mo"))


def _ach_fallback_glyph(slug, cx, cy, acc):
    """Crisp distinct vector glyphs used when official badge artwork cannot be fetched."""
    if slug == "pull-shark":
        return (
            f'<circle cx="{cx - 9}" cy="{cy - 10}" r="4.5" stroke="{acc}" stroke-width="2.4"/>'
            f'<circle cx="{cx - 9}" cy="{cy + 11}" r="4.5" stroke="{acc}" stroke-width="2.4"/>'
            f'<circle cx="{cx + 10}" cy="{cy + 11}" r="4.5" stroke="{acc}" stroke-width="2.4"/>'
            f'<path d="M{cx - 9} {cy - 5}V{cy + 6}M{cx + 10} {cy + 6}V{cy - 2}C{cx + 10} {cy - 8} {cx + 4} {cy - 10} {cx - 2} {cy - 10}" '
            f'stroke="{acc}" stroke-width="2.4" stroke-linecap="round"/>'
        )
    if slug == "yolo":
        return (
            f'<path d="M{cx + 3} {cy - 20}L{cx - 13} {cy + 2}H{cx + 1}L{cx - 4} {cy + 20}L{cx + 14} {cy - 3}H{cx}Z" '
            f'fill="{acc}" fill-opacity=".22" stroke="{acc}" stroke-width="2.2" stroke-linejoin="round"/>'
        )
    if slug == "quickdraw":
        return (
            f'<circle cx="{cx}" cy="{cy}" r="14" stroke="{acc}" stroke-width="2.2"/>'
            f'<path d="M{cx} {cy - 19}V{cy - 10}M{cx} {cy + 10}V{cy + 19}M{cx - 19} {cy}H{cx - 10}M{cx + 10} {cy}H{cx + 19}" '
            f'stroke="{acc}" stroke-width="2.2" stroke-linecap="round"/>'
            f'<circle cx="{cx}" cy="{cy}" r="4" fill="{acc}"/>'
        )
    if slug == "starstruck":
        return star(cx, cy, 18, acc)
    if slug == "pair-extraordinaire":
        return (
            f'<circle cx="{cx - 7}" cy="{cy - 4}" r="7" stroke="{acc}" stroke-width="2.2"/>'
            f'<circle cx="{cx + 8}" cy="{cy - 4}" r="7" stroke="{acc}" stroke-width="2.2"/>'
            f'<path d="M{cx - 16} {cy + 14}C{cx - 16} {cy + 7} {cx + 1} {cy + 7} {cx + 1} {cy + 14}'
            f'M{cx} {cy + 14}C{cx} {cy + 7} {cx + 16} {cy + 7} {cx + 16} {cy + 14}" stroke="{acc}" stroke-width="2.2" stroke-linecap="round"/>'
        )
    return icon("github", round(cx - 14), round(cy - 14), 28, acc)


def achievements(achs):
    """Render distinct Bento showcase cards embedding official GitHub Achievement medallions."""
    if not achs:
        return False

    W = 1280
    n = min(len(achs), 8)
    horizontal = n <= 4
    pad_x, gap_x, gap_y, top_y = 32, 16, 14, 78

    if horizontal:
        cols, rows, card_h = n, 1, 258
    else:
        cols, rows, card_h = 4, math.ceil(n / 4), 240

    card_w = (W - 2 * pad_x - (cols - 1) * gap_x) / cols
    H = top_y + rows * card_h + (rows - 1) * gap_y + 30
    body = card(W, H, "GitHub Achievements", f"{len(achs)} UNLOCKED · OFFICIAL BADGE ART")
    defs = (
        '<defs><linearGradient id="ach-sh" x1="0" x2="1">'
        '<stop offset="0" stop-color="#fff" stop-opacity="0"/>'
        '<stop offset=".5" stop-color="#fff" stop-opacity=".09"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
    )
    cards_svg = ""
    fallback_accs = [TANG, BUTTER, SAGE, BLUSH]

    for k, item in enumerate(achs[:8]):
        slug, tier = item[0], item[1]
        img_url = item[2] if len(item) > 2 else ""
        default_name = slug.replace("-", " ").title()
        title, acc, criteria, badge_tag = ACH_META.get(
            slug, (default_name, fallback_accs[k % 4], "GITHUB ACHIEVEMENT", "VERIFIED")
        )
        rc = {2: "#C98A5B", 3: "#D6D2CB", 4: BUTTER}.get(min(tier, 4), acc)
        tier_short = {1: "TIER I", 2: f"BRONZE · x{tier}", 3: f"SILVER · x{tier}", 4: f"GOLD · x{tier}"}.get(
            min(tier, 4), f"TIER {tier}"
        )

        r, c = divmod(k, cols)
        x = pad_x + c * (card_w + gap_x)
        y = top_y + r * (card_h + gap_y)

        defs += (
            f'<clipPath id="ac-ck-{k}"><rect x="{x:.1f}" y="{y:.1f}" width="{card_w:.1f}" height="{card_h}" rx="18"/></clipPath>'
            f'<radialGradient id="ac-gl-{k}" cx="50%" cy="38%" r="52%">'
            f'<stop offset="0" stop-color="{acc}" stop-opacity=".30"/>'
            f'<stop offset=".52" stop-color="{acc}" stop-opacity=".09"/>'
            f'<stop offset="1" stop-color="{acc}" stop-opacity="0"/></radialGradient>'
            f'<linearGradient id="ac-bg-{k}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="#20232A"/><stop offset=".55" stop-color="#17191E"/><stop offset="1" stop-color="#111317"/></linearGradient>'
            f'<linearGradient id="ac-bd-{k}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{acc}" stop-opacity=".55"/><stop offset=".45" stop-color="{LINE}" stop-opacity=".95"/><stop offset="1" stop-color="{LINE}" stop-opacity=".85"/></linearGradient>'
        )

        img_b64 = fetch_badge_thumb_b64(img_url, size=144)

        if horizontal:
            bx = x + card_w / 2
            by = y + 96
            orb_r = 56
            disc_r = 47
            img_sz = 92
            title_fs = 20 if n <= 3 else 18.5

            if img_b64:
                emblem = f'<image href="{img_b64}" xlink:href="{img_b64}" x="{bx - img_sz / 2:.1f}" y="{by - img_sz / 2:.1f}" width="{img_sz}" height="{img_sz}" preserveAspectRatio="xMidYMid meet"/>'
            else:
                emblem = _ach_fallback_glyph(slug, bx, by, acc)

            tier_chip_w = tw("mo", tier_short, 9.2, 0.9) + 20
            tag_w = tw("mo", badge_tag, 9.5, 1.0) + 26

            tile = (
                f'<g class="rise" style="animation-delay:{0.10 + k * 0.09:.2f}s">'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{card_w:.1f}" height="{card_h}" rx="18" fill="url(#ac-bg-{k})" stroke="url(#ac-bd-{k})" stroke-width="1.2"/>'
                f'<g clip-path="url(#ac-ck-{k})">'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{card_w:.1f}" height="{card_h}" fill="url(#ac-gl-{k})"/>'
                f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="88" stroke="{acc}" stroke-opacity=".07" stroke-width="1"/>'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{card_w * 0.48:.1f}" height="{card_h}" fill="url(#ach-sh)" class="shine" style="animation-delay:{k * 0.85:.1f}s"/>'
                f'</g>'
                # Top centered neon accent bar
                f'<rect x="{bx - 28:.1f}" y="{y + 1:.1f}" width="56" height="3" rx="1.5" fill="{acc}"/>'
                # Top-left tier badge & top-right unlocked indicator
                f'<rect x="{x + 14:.1f}" y="{y + 14:.1f}" width="{tier_chip_w:.1f}" height="20" rx="10" fill="{acc}" fill-opacity=".12" stroke="{acc}" stroke-opacity=".35" stroke-width="0.9"/>'
                f'<text x="{x + 14 + tier_chip_w / 2:.1f}" y="{y + 27.3:.1f}" text-anchor="middle" class="m" font-size="9" letter-spacing="0.9" fill="{acc}">{esc(tier_short)}</text>'
                f'<circle cx="{x + card_w - 22:.1f}" cy="{y + 24:.1f}" r="3.5" fill="{acc}" class="breathe"/>'
                # Centered floating medallion
                f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{orb_r}" stroke="{rc}" stroke-opacity=".44" stroke-width="1.3" stroke-dasharray="6 5" class="orbit-spin"/>'
                f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{disc_r}" fill="{BG}" stroke="{acc}" stroke-opacity=".42" stroke-width="1.5"/>'
                f'<g class="ach-float" style="animation-delay:{-k * 1.15:.2f}s">{emblem}</g>'
                # Verified check nestled on bottom-right rim of medallion
                f'<circle cx="{bx + 36:.1f}" cy="{by + 36:.1f}" r="10.5" fill="{BG}" stroke="{acc}" stroke-width="1.5"/>'
                f'<path d="M{bx + 31.8:.1f} {by + 36.2:.1f}l2.9 2.9 5.6-5.8" stroke="{acc}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
                # Full-width centered title, criteria & tag pill
                f'<text x="{bx:.1f}" y="{y + 178:.1f}" text-anchor="middle" class="b" font-weight="800" font-size="{title_fs}" fill="{TEXT}">{esc(title)}</text>'
                f'<text x="{bx:.1f}" y="{y + 198:.1f}" text-anchor="middle" class="m" font-size="10" letter-spacing="0.6" fill="{MUTE}">{esc(criteria)}</text>'
                f'<line x1="{x + 28:.1f}" y1="{y + 212:.1f}" x2="{x + card_w - 28:.1f}" y2="{y + 212:.1f}" stroke="{LINE}" stroke-opacity=".85"/>'
                f'<rect x="{bx - tag_w / 2:.1f}" y="{y + 222:.1f}" width="{tag_w:.1f}" height="23" rx="11.5" fill="{acc}" fill-opacity=".12" stroke="{acc}" stroke-opacity=".40" stroke-width="1"/>'
                f'<text x="{bx:.1f}" y="{y + 236.8:.1f}" text-anchor="middle" class="m" font-size="9.5" letter-spacing="1.0" fill="{acc}">{esc(badge_tag)}</text>'
                f'</g>'
            )
        else:
            bx = x + card_w / 2
            by = y + 66
            img_sz = 78
            tlines = wrap_lines("b8", title, 15.5, card_w - 28, max_lines=1)
            if img_b64:
                emblem = f'<image href="{img_b64}" xlink:href="{img_b64}" x="{bx - img_sz / 2:.1f}" y="{by - img_sz / 2:.1f}" width="{img_sz}" height="{img_sz}" preserveAspectRatio="xMidYMid meet"/>'
            else:
                emblem = _ach_fallback_glyph(slug, bx, by, acc)

            tier_chip = ""
            if tier > 1:
                tier_chip = (
                    f'<rect x="{x + card_w - 48:.1f}" y="{y + 12:.1f}" width="34" height="19" rx="9.5" fill="{rc}"/>'
                    f'<text x="{x + card_w - 31:.1f}" y="{y + 25:.1f}" text-anchor="middle" class="m" font-weight="700" font-size="10" fill="{INK}">x{tier}</text>'
                )

            tile = (
                f'<g class="rise" style="animation-delay:{0.08 + k * 0.08:.2f}s">'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{card_w:.1f}" height="{card_h}" rx="15" fill="url(#ac-bg-{k})" stroke="{LINE}"/>'
                f'<g clip-path="url(#ac-ck-{k})">'
                f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="74" fill="url(#ac-gl-{k})"/>'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{card_w * 0.45:.1f}" height="{card_h}" fill="url(#ach-sh)" class="shine" style="animation-delay:{k * 0.7:.1f}s"/>'
                f'</g>'
                f'<rect x="{x + 16:.1f}" y="{y + 1:.1f}" width="40" height="3" rx="1.5" fill="{acc}"/>'
                f'{tier_chip}'
                f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="45" stroke="{rc}" stroke-opacity=".42" stroke-width="1.2" stroke-dasharray="5 5" class="orbit-spin"/>'
                f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="38" fill="{BG}" stroke="{acc}" stroke-opacity=".35" stroke-width="1.3"/>'
                f'<g class="ach-float" style="animation-delay:{-k * 0.9:.2f}s">{emblem}</g>'
                f'<text x="{bx:.1f}" y="{y + 136:.1f}" text-anchor="middle" class="b" font-weight="800" font-size="15.5" fill="{TEXT}">{esc(tlines[0])}</text>'
                f'<text x="{bx:.1f}" y="{y + 156:.1f}" text-anchor="middle" class="m" font-size="9.5" fill="{MUTE}">{esc(criteria)}</text>'
                f'<rect x="{bx - 58:.1f}" y="{y + 170:.1f}" width="116" height="22" rx="7" fill="{acc}" fill-opacity=".12" stroke="{acc}" stroke-opacity=".38"/>'
                f'<text x="{bx:.1f}" y="{y + 184.5:.1f}" text-anchor="middle" class="m" font-size="9" letter-spacing="0.7" fill="{acc}">{esc(badge_tag)}</text>'
                f'</g>'
            )
        cards_svg += tile

    defs += "</defs>"
    css = (
        ".ach-float{animation:achfloat 4.2s ease-in-out infinite}"
        "@keyframes achfloat{0%,100%{transform:translateY(0)}50%{transform:translateY(-4px)}}"
        ".orbit-spin{transform-box:fill-box;transform-origin:center;animation:orbspin 26s linear infinite}"
        "@keyframes orbspin{to{transform:rotate(360deg)}}"
    )
    doc("09-achievements.svg", W, H, defs + body + cards_svg, css, fonts=("b7", "b8", "mo"))
    return True


# ─────────── 10 · VERIFIED INTERNSHIPS (4 solid-colored animated cards) ───────────
def internships():
    W, H = 1280, 300
    P = [
        ("flyrank.png", "python", "FlyRank Corp.", "37", "ML tasks · Search ML · FR-D11", .95, TANG),
        ("devforge.png", "fastapi", "DEVFORGE", "9 wks", "AI Eng · Larvi, RAG · DFL-1360", .90, BLUSH),
        ("decodelabs.png", "opencv", "DecodeLabs", "4", "AI apps · NeuroVision · AI086527", .88, SAGE),
        ("developershub.png", "langchain", "DevelopersHub", "6 wks", "AI/ML · RAG & LLM · DHC-3562", .86, BUTTER),
    ]
    body = card(W, H, "Engineering Internships", "4 VERIFIED TRACKS · MAY – SEP 2026")
    w = (W - 64 - 3 * 16) / 4
    for k, (logo_fn, wm_slug, name, num, lab, fr, col) in enumerate(P):
        x = 32 + k * (w + 16)
        logo_path = ROOT / "logos" / logo_fn
        logo_b64 = ""
        if logo_path.exists():
            logo_b64 = "data:image/png;base64," + base64.b64encode(logo_path.read_bytes()).decode()
        if logo_b64:
            badge_svg = (
                f'<image href="{logo_b64}" xlink:href="{logo_b64}" x="{x + 20:.0f}" y="98" width="46" height="46" clip-path="url(#cl{k})" preserveAspectRatio="xMidYMid slice"/>'
                f'<rect x="{x + 20:.0f}" y="98" width="46" height="46" rx="12" stroke="{INK}" stroke-opacity=".22" stroke-width="1.2"/>'
            )
        else:
            badge_svg = f'<rect x="{x + 20:.0f}" y="98" width="46" height="46" rx="12" fill="{INK}"/>{icon(wm_slug, round(x + 31), 109, 24)}'
        body += (
            f'<defs><linearGradient id="cc{k}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{shade(col, 1.15)}"/><stop offset="1" stop-color="{col}"/></linearGradient>'
            f'<clipPath id="ck{k}"><rect x="{x:.0f}" y="78" width="{w:.0f}" height="196" rx="18"/></clipPath>'
            f'<clipPath id="cl{k}"><rect x="{x + 20:.0f}" y="98" width="46" height="46" rx="12"/></clipPath>'
            f'<linearGradient id="sh" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".45"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>'
            f'<g class="rise" style="animation-delay:{.15 + k * .1:.2f}s"><g class="hover" style="animation-delay:{-k * .7:.1f}s">'
            f'<rect x="{x:.0f}" y="78" width="{w:.0f}" height="196" rx="18" fill="url(#cc{k})"/>'
            f'<g clip-path="url(#ck{k})"><g opacity=".14" transform="rotate(-14 {x + w - 50:.0f} 200)">{icon(wm_slug, round(x + w - 120), 130, 130, INK)}</g>'
            f'<rect x="{x:.0f}" y="78" width="{w * .5:.0f}" height="196" fill="url(#sh)" class="shine" style="animation-delay:{k * .8:.1f}s"/></g>'
            f'{badge_svg}'
            f'<text x="{x + 78:.0f}" y="127" class="b" font-weight="800" font-size="18" fill="{INK}">{esc(name)}</text>'
            f'<text x="{x + 20:.0f}" y="206" class="b" font-weight="800" font-size="50" letter-spacing="-2" fill="{INK}">{esc(num)}</text>'
            f'<text x="{x + 22:.0f}" y="232" class="m" font-size="11.5" fill="{INK}" opacity=".78">{esc(lab)}</text>'
            f'<rect x="{x + 20:.0f}" y="250" width="{w - 40:.0f}" height="7" rx="3.5" fill="{INK}" opacity=".18"/>'
            f'<rect x="{x + 20:.0f}" y="250" width="{(w - 40) * fr:.0f}" height="7" rx="3.5" fill="{INK}" class="grow" style="animation-delay:{.6 + k * .1:.2f}s"/></g></g>'
        )
    css = ".hover{animation:hover 5s ease-in-out infinite}@keyframes hover{50%{transform:translateY(-5px)}}"
    doc("10-internships.svg", W, H, body, css, fonts=("b7", "b8", "mo"))


# ─────────── 11 · PINNED-STYLE REPO CARDS (4 flagship deployed repos) ───────────
REPOS = [
    ("VIGILANT-EYE", "Real-time YOLOv8 & OpenCV AI surveillance platform with Flask-SocketIO and automated email alerts.", "Python", "#3572A5", ["python", "yolo", "opencv", "pytorch"], TANG),
    ("larvi-autonomous-agent.", "Autonomous Gmail & Calendar AI orchestrator built with LangGraph, Gemini 2.5 Flash & FastAPI.", "Python", "#3572A5", ["python", "fastapi", "langchain", "googlegemini"], BUTTER),
    ("Sentiment-Analysis-Web-App", "AuraSentiment — End-to-end NLP classification API & UI powered by TF-IDF, Scikit-learn, FastAPI & React.", "Python", "#3572A5", ["python", "scikitlearn", "fastapi", "react"], SAGE),
    ("SMART-QUEUE-MANAGEMENT-SYSTEM", "Healthcare Flow — Real-time smart queue platform built with React, Three.js, Vite & Firebase.", "JavaScript", "#f1e05a", ["react", "vite", "tailwindcss", "firebase"], BLUSH),
]


def repos():
    for i, (name, desc, lang, lc, ics, col) in enumerate(REPOS):
        W, H = 630, 230
        lines = wrap_lines("b5", desc, 16, W - 80, max_lines=2)
        title_size = 20
        while tw("b8", name, title_size) > (W - 185) and title_size > 15:
            title_size -= 1
        title_w = tw("b8", name, title_size)
        body = (
            f'<defs><linearGradient id="rg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{shade(col, 1.18)}"/><stop offset="1" stop-color="{col}"/></linearGradient>'
            f'<clipPath id="rc"><rect width="{W}" height="{H}" rx="20"/></clipPath>'
            f'<linearGradient id="sh" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".4"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>'
            f'<rect width="{W}" height="{H}" rx="20" fill="url(#rg)"/>'
            f'<g clip-path="url(#rc)"><circle cx="{W - 40}" cy="-10" r="120" fill="#fff" opacity=".12"/><circle cx="{W - 120}" cy="{H + 40}" r="90" fill="{INK}" opacity=".06"/>'
            f'<rect width="{W * .4:.0f}" height="{H}" fill="url(#sh)" class="shine" style="animation-delay:{i * .9:.1f}s"/></g>'
            f'<path d="M34 34h14a3 3 0 0 1 3 3v19h-15a2 2 0 0 0 0 4h15M36 34v22" stroke="{INK}" stroke-width="2"/>'
            f'<text x="64" y="53" class="b" font-weight="800" font-size="{title_size}" fill="{INK}">{esc(name)}</text>'
            f'<rect x="{74 + title_w:.0f}" y="35" width="58" height="24" rx="12" stroke="{INK}" stroke-opacity=".4"/>'
            f'<text x="{103 + title_w:.0f}" y="52" text-anchor="middle" class="m" font-size="11" fill="{INK}">Public</text>'
            f'<circle cx="{W - 44}" cy="46" r="18" fill="{INK}"/><path d="M{W - 50} 52l12 -12M{W - 47} 40h9v9" stroke="{col}" stroke-width="2.2" class="nudge"/>'
        )
        for k, ln in enumerate(lines[:2]):
            body += f'<text x="34" y="{100 + k * 24}" class="b" font-weight="500" font-size="16" fill="{INK}" opacity=".82">{esc(ln)}</text>'
        body += (
            f'<rect x="28" y="{H - 58}" width="{tw("mo", lang, 13) + 44:.0f}" height="30" rx="15" fill="{INK}"/>'
            f'<circle cx="46" cy="{H - 43}" r="6" fill="{lc}"/><text x="60" y="{H - 38.5}" class="m" font-size="13" fill="{TEXT}">{esc(lang)}</text>'
        )
        x = W - 34 - len(ics) * 38 + 8
        for k, s in enumerate(ics):
            body += f'<g class="pop" style="animation-delay:{.3 + k * .08:.2f}s"><rect x="{x}" y="{H - 62}" width="32" height="32" rx="9" fill="{INK}"/>{icon(s, x + 7, H - 55, 18)}</g>'
            x += 38
        css = ".nudge{animation:ng 2.4s ease-in-out infinite}@keyframes ng{0%,60%,100%{transform:none}30%{transform:translate(3px,-3px)}}"
        doc(f"11-repo-{i + 1}.svg", W, H, body, css, fonts=("b5", "b8", "mo"))


# ─────────── 12 · CONNECT buttons + footer ───────────
LINKS = [
    ("gmail", "Email", "email"),
    ("linkedin", "LinkedIn", "linkedin"),
    ("coursera", "Coursera", "coursera"),
    ("vercel", "Portfolio", "portfolio"),
    ("credentials", "Credentials", "credentials"),
    ("credly", "Credly", "credly"),
    ("huggingface", "HF Spaces", "huggingface"),
]


def connect():
    for i, (slug, lab, fn_slug) in enumerate(LINKS):
        w, h = 180, 56
        fs = 15
        while tw("b7", lab, fs) > (w - 66) and fs > 12:
            fs -= 0.5
        ic = icon(slug, 16, 16, 24)
        body = (
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="14" fill="{BG}" stroke="{LINE}"/>{ic}'
            f'<text x="50" y="34" class="b" font-weight="700" font-size="{fs:.1f}" fill="{TEXT}">{esc(lab)}</text>'
            f'<rect x="14" y="{h - 4}" width="{w - 28}" height="3" rx="1.5" fill="{[TANG, BUTTER, SAGE, BLUSH][i % 4]}" class="glow" style="animation-delay:{i * .3:.1f}s"/>'
        )
        css = ".glow{animation:glow 2.1s ease-in-out infinite}@keyframes glow{0%,100%{opacity:.25}50%{opacity:1}}"
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none"><style>'
            + face("b7", lab) + BASE_CSS + css + REDUCED + f"</style>{body}</svg>"
        )
        (OUT / f"12-link-{i + 1}-{fn_slug}.svg").write_text(svg, encoding="utf-8")

    W, H = 1280, 110
    msg = "Thanks for stopping by — let’s build something that scales."
    wpx = tw("mo", msg, 18)
    x = (W - wpx) / 2
    body = (
        f'<clipPath id="ft"><rect x="{x - 2:.0f}" y="36" width="{wpx + 4:.0f}" height="40" class="type"/></clipPath>'
        f'<text x="{x:.0f}" y="62" class="m" font-size="18" fill="{MUTE}" clip-path="url(#ft)">{esc(msg)}</text>'
    )
    css = f".type{{transform-box:fill-box;transform-origin:left;animation:type 4s steps({len(msg)}) infinite alternate}}@keyframes type{{from{{transform:scaleX(0)}}55%,to{{transform:scaleX(1)}}}}"
    doc("12-footer.svg", W, H, body, css, fonts=("mo",))
    print(f"  12-link-*.svg                {len(LINKS)} buttons")


def sync_readme_credly(badges, has_ach):
    readme_path = REPO_ROOT / "README.md"
    if not readme_path.exists():
        return
    txt = readme_path.read_text(encoding="utf-8")

    # Sync optional GitHub Achievements image marker cleanly
    ach_block = '<!--GH_ACH_START-->\n<p align="center">\n  <img src="./profile/cards/09-achievements.svg" width="100%" alt="GitHub Achievements" />\n</p>\n<!--GH_ACH_END-->' if has_ach else '<!--GH_ACH_START-->\n<!--GH_ACH_END-->'
    txt = re.sub(r'<!--GH_ACH_START-->.*?<!--GH_ACH_END-->', ach_block, txt, flags=re.S)

    # Sync live Credly badge count markers
    txt = re.sub(r'<!--CREDLY_COUNT-->.*?<!--/CREDLY_COUNT-->', f'<!--CREDLY_COUNT-->{len(badges)}<!--/CREDLY_COUNT-->', txt)

    # Sync full live Credly verification table inside collapsible archive
    rows = [
        "| # | Verified Digital Badge | Issuer | Issued | Verify |",
        "|:-:|:---|:---|:---|:---|",
    ]
    for idx, b in enumerate(badges, 1):
        nm = b["name"].replace("|", "-")
        iss = b["issuer_short"].replace("|", "-")
        rows.append(f"| {idx} | **{nm}** | {iss} | {b['issued_fmt']} | [Verify Badge ↗]({b['verify_url']}) |")
    table_md = "\n".join(rows)
    txt = re.sub(
        r'<!--CREDLY_TABLE_START-->.*?<!--CREDLY_TABLE_END-->',
        f'<!--CREDLY_TABLE_START-->\n\n{table_md}\n\n<!--CREDLY_TABLE_END-->',
        txt,
        flags=re.S,
    )
    readme_path.write_text(txt, encoding="utf-8")
    print(f"  README.md synced ({len(badges)} live Credly rows, github achievements={has_ach})")


if __name__ == "__main__":
    print("rendering →", OUT)
    st = load_stats()
    badges, clive = load_credly()
    achs = load_achievements()
    av = header(st)
    about(av, len(badges), st["repos"])
    stack()
    stats_card(st)
    langs_card(st)
    streak_card(st)
    contrib(st)
    activity(st)
    trophies(st, badges)
    credly_badges_card(badges, clive)
    has_ach = achievements(achs)
    internships()
    repos()
    connect()
    sync_readme_credly(badges, has_ach)
