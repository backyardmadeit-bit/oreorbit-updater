"""
OreOrbit readable pages: one page per material, one per site, an index, About and Legal, and a sitemap.

They exist so that search engines, AI assistants and people can read, quote and cite OreOrbit's figures
without running the interactive atlas. The robot rebuilds them every day from the same data the atlas uses.
Pages carry no running scripts of their own: only structured data and one shipped file, library.js.
"""
import datetime as dt
import html
import hashlib
import json
import math
import re
import urllib.parse as _up

import minerals_cs as C

BASE = "https://bohemiadefense.com/atlas/"
PERSON = {"@id": "https://madali.cz/#person", "@type": "Person", "name": "David Madali", "url": "https://madali.cz/"}
ORG = {"@id": "https://bohemiadefense.com/#organization", "@type": "Organization", "name": "Bohemia Defense", "url": "https://bohemiadefense.com/"}
ATLAS = {"@id": "https://bohemiadefense.com/atlas/#oreorbit", "@type": "WebApplication", "name": "OreOrbit", "url": BASE}
SLUG = {"ree": "rare-earths", "ti": "titanium", "w": "tungsten", "sb": "antimony", "ga": "gallium", "ge": "germanium",
        "li": "lithium", "co": "cobalt", "ni": "nickel", "gr": "graphite", "mg": "magnesium", "mn": "manganese"}
COL = {"ree": "#a78bfa", "ti": "#fb923c", "w": "#facc15", "sb": "#a9b8cc", "ga": "#22d3ee", "ge": "#4ade80",
       "li": "#f472b6", "co": "#60a5fa", "ni": "#a3e635", "gr": "#e4e4e7", "mg": "#2dd4bf", "mn": "#e879f9"}
STAGE_NAME = {"mine": "Mining", "refine": "Refining", "part": "Component"}
SITE_STAGE = {"Mine": "mine", "Processing": "processing plant", "Magnets": "magnet factory", "Planned": "planned project"}
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
BBC = "https://www.bbc.com/zhongwen/articles/cy8gjpe7xp8o/trad"

# Counts in words, computed from reference.json, never typed in (tools/consistency_scan.py checks the rest).
_EN_W = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
_CS_W = {5: ("pět", "pěti"), 6: ("šest", "šesti"), 7: ("sedm", "sedmi"), 8: ("osm", "osmi"), 9: ("devět", "devíti"), 10: ("deset", "deseti"),
         11: ("jedenáct", "jedenácti"), 12: ("dvanáct", "dvanácti"), 13: ("třináct", "třinácti"), 14: ("čtrnáct", "čtrnácti"),
         15: ("patnáct", "patnácti"), 16: ("šestnáct", "šestnácti"), 17: ("sedmnáct", "sedmnácti"), 18: ("osmnáct", "osmnácti"),
         19: ("devatenáct", "devatenácti"), 20: ("dvacet", "dvaceti")}


def w_en(n):
    """12 -> 'twelve' (digits above twenty)."""
    return _EN_W[n] if 0 <= n < len(_EN_W) else str(n)


def w_cs(n, gen=False):
    """12 -> 'dvanáct'; gen=True -> 'dvanácti' (genitive, dative and locative share it from five up)."""
    return _CS_W[n][1 if gen else 0] if n in _CS_W else str(n)


def _about_counts(ref, cs):
    """The numbers in the About pages' lede and "What it is" list, in the page's language."""
    c = counts(ref)
    if cs:
        rt = ("%s obchodních tras" % w_cs(c["routes"], gen=True)) if c["routes"] else "hlavních obchodních tras"
        return {"n_min": w_cs(c["minerals"], gen=True), "n_cn": w_cs(c["china65"], gen=True), "n_sites": c["sites"], "n_routes": rt, "n_rt": c["routes"]}
    rt = ("%s trade routes" % w_en(c["routes"])) if c["routes"] else "the main trade routes"
    return {"n_min": w_en(c["minerals"]), "n_cn": w_en(c["china65"]), "n_sites": c["sites"], "n_routes": rt, "n_rt": c["routes"]}


def counts(ref):
    """minerals, sites, routes, and how many minerals have a stage where China holds more than 65 %."""
    mats = ref.get("materials") or {}

    def china65(m):
        st = (mats.get(m) or {}).get("stages") or {}
        return any(isinstance(v, dict) and v.get("who") == "China" and isinstance(v.get("pct"), (int, float)) and v["pct"] > 65 for v in st.values())
    return {"minerals": len(ref["order"]), "sites": len(ref["sites"]), "routes": len(ref.get("routes") or []),
            "china65": sum(1 for m in ref["order"] if china65(m))}


def meta_desc(text, limit=160):
    """The search-result description: whole sentences that fit in `limit` characters (search engines cut longer ones
    mid-word) when they make at least 55 characters; otherwise the text ends at the last clause that fits, and only
    then at a word, with an ellipsis.
    og:description keeps the full text."""
    t = " ".join(str(text or "").split())
    if len(t) <= limit:
        return t
    out = ""
    for sent in re.split(r"(?<=[.!?])\s+", t):
        if len(out) + len(sent) + (1 if out else 0) > limit:
            break
        out = (out + " " + sent) if out else sent
    if len(out) >= 55:   # whole sentences, if they say enough
        return out
    clause = re.match(r".{54,%d}(?=[,;:]\s)" % (limit - 2), t)   # greedy: the last clause that fits
    if clause and clause.group(0).count("(") == clause.group(0).count(")"):
        return clause.group(0) + "."
    cut = t[:limit - 1].rsplit(" ", 1)[0].rstrip(",;:·–-")
    return cut + "…"


def e(x):
    return html.escape(str(x if x is not None else ""), quote=True)


TITLE_FIT = 49          # the layout adds " · OreOrbit" (11 characters); Google shows about 60


def fit_title(*options):
    """The first title that fits the length Google shows, longest wording first; the shortest if none does."""
    for t in options:
        if len(t) <= TITLE_FIT:
            return t
    return options[-1]


def day(d):
    d = str(d or "")[:10]
    try:
        y, m, dd = int(d[:4]), int(d[5:7]), int(d[8:10])
        return "%d %s %d" % (dd, MON[m - 1], y)
    except (ValueError, IndexError):
        return d


def eur(v):
    v = float(v or 0)
    if v >= 1e9:
        return "€%.1f bn" % (v / 1e9)
    if v >= 1e6:
        return "€%.1f m" % (v / 1e6)
    if v >= 1e3:
        return "€%.0f k" % (v / 1e3)
    return "€%.0f" % v


def spec_txt(sp):
    """'Gallium metal (Ga)' from the atlas's spec record; plain text passes through."""
    if isinstance(sp, dict):
        name, f = sp.get("mineral") or sp.get("name") or "", sp.get("formula") or ""
        return ("%s (%s)" % (name, f) if name and f else name or f).strip()
    return str(sp or "")


def pct_txt(x):
    if not x:
        return ""
    return (">" if x.get("approx") == ">" else "") + "%s%%" % x.get("pct")


def _short(t, n):
    """Cut at a word, with an ellipsis."""
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;:.") + "\u2026"


CURLY = re.compile(r"(?<=[A-Za-z])(?:'|&#x27;|&#39;)(?=[A-Za-z])")


def curly(doc):
    """Typographic apostrophes in the visible text only: tags, attributes, scripts and styles stay as they are."""
    parts = re.split(r"(?is)(<(?:script|style)\b.*?</(?:script|style)>|<[^>]+>)", doc)
    return "".join(x if i % 2 else CURLY.sub("\u2019", x) for i, x in enumerate(parts))


def page(path, title, desc, body, ld_extra, today, crumbs=None, lang="en", alt=None):
    url = BASE + path
    ld = {"@context": "https://schema.org", "@graph": [
        dict({"@type": "WebPage", "@id": url + "#page", "url": url, "name": title, "description": desc, "inLanguage": lang,
              "dateModified": today, "isPartOf": {"@id": ATLAS["@id"]}, "author": {"@id": PERSON["@id"]}, "publisher": {"@id": ORG["@id"]}},
             **({"breadcrumb": {"@type": "BreadcrumbList", "itemListElement": [
                 {"@type": "ListItem", "position": i + 1, "name": n, "item": BASE + u} for i, (n, u) in enumerate(crumbs)]}} if crumbs else {})),
        ] + [n for n in (PERSON, ORG, ATLAS) if n["@id"] not in {x.get("@id") for x in ld_extra}] + ld_extra}
    crumb_html = ""
    if crumbs:
        crumb_html = '<nav class="crumbs" aria-label="Breadcrumb">' + " / ".join(
            ('<a href="%s">%s</a>' % (e("../" + u if not u.startswith("p/") else u[2:]), e(n)) if i < len(crumbs) - 1 else e(n))
            for i, (n, u) in enumerate(crumbs)) + "</nav>"
    cs = lang == "cs"
    alt_head = ""
    if alt:
        en_url, cs_url = (BASE + alt, url) if cs else (url, BASE + alt)
        alt_head = '<link rel="alternate" hreflang="en" href="%s">\n<link rel="alternate" hreflang="cs" href="%s">\n<link rel="alternate" hreflang="x-default" href="%s">\n' % (e(en_url), e(cs_url), e(en_url))
    sw = ('<a class="lang" href="%s" hreflang="%s" lang="%s">%s</a>' % (e(alt[2:]), "en" if cs else "cs", "en" if cs else "cs", "English" if cs else "Česky")) if alt else ""
    nav = ('<a href="index-cs.html">Knihovna</a><a href="dependency-index-cs.html">Index</a><a href="services-cs.html">Služby</a><a href="about-cs.html">O projektu</a>%s<a class="cta" href="../?lang=cs">Otevřít atlas</a>' % sw) if cs else \
          ('<a href="index.html">Library</a><a href="dependency-index.html">Index</a><a href="services.html">Services</a><a href="about.html">About</a>%s<a class="cta" href="../">Open the atlas</a>' % sw)
    foot = ('<p>OreOrbit vytvořil <a href="https://madali.cz/">David Madali</a>, AI humanista z Prahy, v projektu <a href="https://bohemiadefense.com/cs/">Bohemia Defense</a>. Veřejná data, automaticky obnovovaná každý den. Data k %s.</p>\n  <p><a href="faq-cs.html">Otázky a odpovědi</a> <a href="services-cs.html">Služby</a> <a href="about-cs.html">O projektu</a> <a href="legal.html">Právní informace a licence (anglicky)</a> <a href="https://madali.cz/">madali.cz</a> <a href="https://www.linkedin.com/in/davidmadali/">LinkedIn</a></p>\n  <p>David Madali · Bohemia Defense · IČO 22229957</p>' % e(day_cs(today))) if cs else None
    share = "og-oreorbit-cs-v1.png" if cs else "og-oreorbit-v3.png"
    return curly("""<!doctype html>
<html lang="%(lang)s">
<head>
<meta charset="utf-8">
<link rel="icon" href="data:image/svg+xml,%%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%%3E%%3Crect width='16' height='16' rx='3' fill='%%23050607'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M0.5 2.5h3v3h-3z'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M4.5 2.5h3v3h-3z'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M8.5 2.5h3v3h-3z'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M12.5 2.5h3v3h-3z'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M0.5 6.5h3v3h-3z'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M4.5 6.5h3v3h-3z'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M8.5 6.5h3v3h-3z'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M12.5 6.5h3v3h-3z'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M0.5 10.5h3v3h-3z'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M4.5 10.5h3v3h-3z'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M8.5 10.5h3v3h-3zM9.5 11.5v1h1v-1z'/%%3E%%3Cpath fill='%%23eceee9' fill-rule='evenodd' d='M12.5 10.5h3v3h-3zM13.5 11.5v1h1v-1z'/%%3E%%3C/svg%%3E">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>%(title)s · OreOrbit</title>
<meta name="description" content="%(desc_meta)s">
<meta name="author" content="David Madali">
<meta name="theme-color" content="#050607">
<link rel="canonical" href="%(url)s">
%(alt)s
<link rel="stylesheet" href="../fonts/fonts.css?v=2">
<link rel="stylesheet" href="../library.css?v=141">
<meta property="og:type" content="article">
<meta property="og:title" content="%(title)s">
<meta property="og:description" content="%(desc)s">
<meta property="og:url" content="%(url)s">
<meta property="og:image" content="https://bohemiadefense.com/atlas/%(share)s">
<meta property="og:site_name" content="OreOrbit">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="https://bohemiadefense.com/atlas/%(share)s">
<script type="application/ld+json">%(ld)s</script>
</head>
<body>
<header class="bar">
  <a class="brand" href="../"><svg viewBox="0 0 230 169" aria-hidden="true"><path fill="#eceee9" fill-rule="evenodd" d="M0 0h47v47h-47z"/><path fill="#eceee9" fill-rule="evenodd" d="M61 0h47v47h-47z"/><path fill="#eceee9" fill-rule="evenodd" d="M122 0h47v47h-47z"/><path fill="#eceee9" fill-rule="evenodd" d="M183 0h47v47h-47z"/><path fill="#eceee9" fill-rule="evenodd" d="M0 61h47v47h-47z"/><path fill="#eceee9" fill-rule="evenodd" d="M61 61h47v47h-47z"/><path fill="#eceee9" fill-rule="evenodd" d="M122 61h47v47h-47z"/><path fill="#eceee9" fill-rule="evenodd" d="M183 61h47v47h-47z"/><path fill="#eceee9" fill-rule="evenodd" d="M0 122h47v47h-47z"/><path fill="#eceee9" fill-rule="evenodd" d="M61 122h47v47h-47z"/><path fill="#eceee9" fill-rule="evenodd" d="M122 122h47v47h-47zM130 130v31h31v-31z"/><path fill="#eceee9" fill-rule="evenodd" d="M183 122h47v47h-47zM191 130v31h31v-31z"/></svg>OreOrbit</a>
  <span class="by">%(by)s <a href="https://bohemiadefense.com/%(bdpath)s">Bohemia Defense</a></span>
  <nav>%(nav)s</nav>
</header>
<main class="doc">
%(crumbs)s
%(body)s
</main>
<footer class="foot">
  %(foot)s
</footer>
<script src="../library.js?v=133" defer></script>
</body>
</html>
""" % {"title": e(title), "desc": e(desc), "desc_meta": e(meta_desc(desc)), "url": e(url), "ld": json.dumps(ld, ensure_ascii=False).replace("</", "<\\/"),
       "crumbs": crumb_html, "body": body, "today_txt": e(day(today)), "lang": lang, "share": share, "alt": alt_head, "nav": nav, "by": "od" if cs else "by", "bdpath": "cs/" if cs else "",
       "foot": foot or ('<p>OreOrbit was built by <a href="https://madali.cz/en">David Madali</a>, an AI humanist from Prague, as a <a href="https://bohemiadefense.com/">Bohemia Defense</a> project. Public data, updated automatically every day. Data as of %s.</p>\n  <p><a href="faq.html">Questions and answers</a> <a href="services.html">Services</a> <a href="about.html">About</a> <a href="legal.html">Imprint, privacy and data licences</a> <a href="https://madali.cz/en">madali.cz</a> <a href="https://www.linkedin.com/in/davidmadali/">LinkedIn</a></p>\n  <p>David Madali · Bohemia Defense · IČO 22229957</p>' % e(day(today)))})


def share_bar(url, text, cs=False):
    """Plain share links, no script and no tracker: the page is opened on the network's own share form. A `rel` keeps the
    referrer out. Underlined links, like the rest of the library."""
    u, x = _up.quote(url, safe=""), _up.quote(text, safe="")
    a = 'target="_blank" rel="noopener noreferrer"'
    return ('<p class="share small">%s <a href="https://www.linkedin.com/sharing/share-offsite/?url=%s" %s>LinkedIn</a> · '
            '<a href="https://x.com/intent/post?url=%s&amp;text=%s" %s>X</a> · <a href="mailto:?subject=%s&amp;body=%s">%s</a></p>') % (
        "Sdílet:" if cs else "Share:", u, a, u, x, a, x, _up.quote(text + "\n" + url, safe=""), "e-mail" if cs else "email")


def cite_box(title, path, today):
    year = today[:4]
    text = "Madali, D. (%s). %s. OreOrbit, Bohemia Defense. %s%s (data as of %s)." % (year, title, BASE, path, day(today))
    return ('<aside class="cite" aria-labelledby="cite-h"><h2 id="cite-h">Cite this page</h2><p class="cite-text">%s</p>'
            '<button type="button" class="copy" data-copy="%s" hidden>Copy citation</button>%s'
            '<p class="small">Figures and charts may be quoted and reused with credit to “OreOrbit (Bohemia Defense)” and a link to this page.</p></aside>') % (e(text), e(text), share_bar(BASE + path, title))


def stage_chart(m, stages, cs=False):
    rows = [(k, stages.get(k), stages.get(k + "Note")) for k in ("mine", "refine", "part") if stages.get(k) or stages.get(k + "Note")]
    h = 46 * len(rows) + 10
    names = C.STAGE if cs else STAGE_NAME
    out = ['<svg class="chart" viewBox="0 0 680 %d" role="img" aria-label="Top producing country by stage" data-name="oreorbit-%s-stages">' % (h, SLUG[m])]
    for i, (k, x, note) in enumerate(rows):
        y = 10 + i * 46
        out.append('<text x="0" y="%d" class="c-l">%s</text>' % (y + 18, e(names[k])))
        out.append('<rect x="120" y="%d" width="400" height="22" rx="4" class="c-track"/>' % (y + 2))
        if x:
            w = max(4, 400 * min(100, float(x.get("pct") or 0)) / 100)
            out.append('<rect x="120" y="%d" width="%.1f" height="22" rx="4" fill="%s"/>' % (y + 2, w, COL[m]))
            out.append('<text x="530" y="%d" class="c-v">%s %s</text>' % (y + 18, e(pct_txt(x).replace("%", "\u00a0%") if cs else pct_txt(x)), e(C.COUNTRY.get(x.get("who"), x.get("who", "")) if cs else x.get("who", ""))))
        else:
            out.append('<text x="130" y="%d" class="c-n">%s</text>' % (y + 18, e(note or "No public figure")))
    out.append("</svg>")
    return "".join(out)


def trade_chart(m, row, cs=False):
    mo = row.get("monthly") or {}
    cn, ext, frm = mo.get("cn") or [], mo.get("ext") or [], mo.get("from") or ""
    n = min(len(cn), len(ext), 12)
    if not n or not frm:
        return "", None
    cn, ext = cn[-n:], ext[-n:]
    y0, m0 = int(frm[:4]), int(frm[5:7]) + len(mo.get("cn") or []) - n
    labels = []
    for i in range(n):
        mm = m0 + i - 1
        labels.append((MON_CS_SHORT if cs else MON)[mm % 12] + (" " + str(y0 + mm // 12)[2:] if (mm % 12 == 0 or i == 0) else ""))
    top = max(ext) or 1
    W, H, bw = 640, 200, 640 / n
    out = ['<svg class="chart" viewBox="0 0 %d %d" role="img" aria-label="%s" data-name="oreorbit-%s-imports">' % (W, H + 28, "Měsíční dovoz do EU ze zemí mimo EU, Čína zvýrazněná" if cs else "Monthly EU imports from outside the EU, China highlighted", SLUG[m])]
    for i in range(n):
        x = i * bw + 6
        th = H * ext[i] / top
        ch = H * cn[i] / top
        out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="3" class="c-track"/>' % (x, H - th, bw - 12, th))
        out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="3" fill="%s"/>' % (x, H - ch, bw - 12, ch, COL[m]))
        out.append('<text x="%.1f" y="%d" class="c-x%s">%s</text>' % (x, H + 20, " c-alt" if i % 2 else "", e(labels[i])))
    out.append("</svg>")
    share = (cn[-1] / ext[-1]) if ext[-1] else None
    mm = m0 + n - 2
    # build 63: one month swings a lot (gallium 7 % in a month against 77 % for the year), so the headline is the 12-month share
    share12 = (sum(cn) / sum(ext)) if n == 12 and sum(ext) else None
    return "".join(out), (share, "%s %d" % (MONTH[mm % 12], y0 + mm // 12), ext[-1], share12)


# Mineral pages (build 109): one dated picture, one sentence. Keyed by (mineral, tightest stage); {p} share, {w} country.
H1 = {("ree", "part"): ("{p} of the world’s rare-earth magnets are made in {w}.", "{p} světových magnetů ze vzácných zemin se vyrábí {w}."),
      ("ti", "refine"): ("{p} of the world’s titanium sponge is made in {w}.", "{p} světové titanové houby se vyrábí {w}."),
      ("w", "mine"): ("{p} of the world’s tungsten is mined in {w}.", "{p} světového wolframu se vytěží {w}."),
      ("sb", "mine"): ("{p} of the world’s antimony is mined in {w}.", "{p} světového antimonu se vytěží {w}."),
      ("mg", "refine"): ("{p} of the world’s magnesium metal is made in {w}.", "{p} světového kovového hořčíku se vyrábí {w}."),
      ("mn", "refine"): ("{p} of the world’s manganese metal is made in {w}.", "{p} světového kovového manganu se vyrábí {w}."),
      ("ga", "refine"): ("{p} of the world’s primary gallium is made in {w}.", "{p} světového primárního gallia se vyrábí {w}."),
      ("li", "refine"): ("{p} of the world’s lithium is refined in {w}.", "{p} světového lithia se zpracuje {w}."),
      ("co", "refine"): ("{p} of the world’s cobalt is refined in {w}.", "{p} světového kobaltu se rafinuje {w}."),
      ("ni", "mine"): ("{p} of the world’s nickel is mined in {w}.", "{p} světového niklu se vytěží {w}."),
      ("gr", "refine"): ("{p} of the world’s battery graphite is made in {w}.", "{p} světového bateriového grafitu se vyrábí {w}.")}
CS_IN = {"China": "v\u00a0Číně", "Indonesia": "v\u00a0Indonésii"}


def mat_h1(m, R, cs=False):
    w = R.get("worst") or {}
    x, t = w.get("x") or {}, H1.get((m, w.get("k")))
    if t and x and (not cs or x.get("who") in CS_IN):
        pc = pct_txt(x)
        pc = pc.replace(">", "Přes " if cs else "Over ")
        return t[1 if cs else 0].format(p=pc.replace("%", "\u00a0%") if cs else pc, w=CS_IN[x["who"]] if cs else x["who"])
    if m == "ge":
        return "Světovou výrobu germania vede Čína." if cs else "China leads the world’s germanium production."
    return MAT_CS[m] if cs else ((R.get("info") or {}).get("name") or m)


def mat_pic(m, ref, live, cs=False):
    """Our newest picture of one of this mineral's sites: the leading country first, then China, built before planned."""
    imgs = ((live.get("imagery") or {}).get("sites")) or {}
    who = (((ref["materials"][m].get("worst") or {}).get("x")) or {}).get("who")
    cand = [s for s in ref["sites"] if s.get("m") == m and (imgs.get(s["id"]) or {}).get("now")]
    if not cand:
        return ""
    # the picture shows the country the headline names, unless more than a fifth of it is cloud
    cand.sort(key=lambda s: (s.get("stage") == "Planned", (imgs[s["id"]].get("nowClearPct") or 100) < 80, s.get("country") != who,
                             (imgs[s["id"]].get("nowClearPct") or 100) < 95, s.get("country") != "China"))
    s = cand[0]
    im = imgs[s["id"]]
    if cs:
        where, stage, d = C.COUNTRY.get(s.get("country"), s.get("country", "")), C.SITE_STAGE.get(s.get("stage"), ""), day_cs(im.get("nowDate"))
        alt = "Satelitní snímek lokality %s" % s["name"]
    else:
        where, stage, d = s.get("country", ""), SITE_STAGE.get(s.get("stage"), ""), day(im.get("nowDate"))
        alt = "Satellite picture of %s" % s["name"]
    return ('<figure class="mv-pic"><a href="%s.html"%s><img src="../%s" alt="%s" width="700" height="700" fetchpriority="high"></a>'
            '<figcaption><b>%s</b>, %s%s. Sentinel-2, %s. Contains modified Copernicus Sentinel-2 data.</figcaption></figure>') % (
        e(s["id"]), ' hreflang="en"' if cs else "", e(im["now"]), e(alt), e(s["name"]), e(where), (" · " + e(stage)) if stage else "", e(d))


def mat_hero(m, ref, live, kicker, lede, nxt, cs=False):
    pic = mat_pic(m, ref, live, cs)
    return '<div class="mv-hero%s">%s<div><p class="kicker"><i></i>%s</p><h1>%s</h1><p class="lede">%s</p>%s</div></div>' % (
        "" if pic else " mv-nopic", pic, e(kicker), e(mat_h1(m, ref["materials"][m], cs)), e(lede),
        ('<p class="mv-next"><b>%s</b>%s</p>' % (e(nxt[0]), e(nxt[1]))) if nxt else "")


def mat_bars(rows):
    """rows of (stage, share or None, label). One bar per stage, readable on a phone."""
    return '<ul class="mv-bars">%s</ul>' % "".join(
        '<li><span>%s</span><b>%s</b>%s</li>' % (e(a), e(c), ('<i style="--a:%s%%"></i>' % min(100, p)) if p is not None else "") for a, p, c in rows)


def stage_dl(m, stages, cs=False):
    return '%s<button type="button" class="dl" hidden>%s</button>' % (
        stage_chart(m, stages, cs).replace('class="chart"', 'class="chart mv-dlsvg"'), "Stáhnout graf (SVG)" if cs else "Download chart (SVG)")


def mat_fold(heading, inner):
    return '<details><summary><h2>%s</h2></summary>%s</details>' % (e(heading), inner)


def material_page(m, ref, live, today):
    R = ref["materials"][m]
    info, stages, worst = R.get("info") or {}, R.get("stages") or {}, R.get("worst") or {}
    name = info.get("name", m)
    slug = SLUG[m]
    path = "p/%s.html" % slug
    wx = worst.get("x") or {}
    lede_fact = ""
    if wx:
        verb, what = "produces", (wx.get("what") or STAGE_NAME.get(worst.get("k"), "")).lower()
        if worst.get("k") == "mine" and not wx.get("what"):
            verb, what = "mines", name.lower()
        lede_fact = "%s %s %s of the world's %s." % (wx.get("who", ""), verb, pct_txt(wx), what)
    sites = [s for s in ref["sites"] if s.get("m") == m]
    trade_rows = (live.get("trade") or {}).get("materials", {}).get(m) or []
    t_svg, t_meta = trade_chart(m, trade_rows[0]) if trade_rows else ("", None)
    dls = [d for d in (R.get("deadlines") or []) if str(d.get("date", "")) >= today]
    news = [x for x in (live.get("news") or []) if isinstance(x, dict) and m in (x.get("materials") or [])][:6]
    q = "Who supplies %s to Europe?" % name.lower()
    title = fit_title(q + " Shares and dependence", q + " Country shares", q)
    desc = ("%s %s" % (lede_fact, info.get("uses") or "")).strip()[:300]
    lab = (trade_rows[0].get("label") or "").lower() if trade_rows else ""
    nxt = (day(dls[0]["date"]), dls[0].get("title", "")) if dls else None
    body = ['<article class="mv" style="--c:%s">' % COL[m],
            mat_hero(m, ref, live, name, info.get("uses") or lede_fact, nxt)]
    body.insert(1, '<p class="mv-back"><a href="index.html">&larr; Back to Library</a></p>')
    st = [(STAGE_NAME[k], stages.get(k), stages.get(k + "Note")) for k in ("mine", "refine", "part") if stages.get(k) or stages.get(k + "Note")]
    if len(st) > 1:
        body.append('<section><h2>Where it is made</h2>%s<p class="small">Share of world output held by the leading country at each stage. Sources: %s.</p>%s</section>' % (
            mat_bars([(a, float(x.get("pct") or 0) if x else None, "%s %s" % (pct_txt(x), x.get("who", "")) if x else (n or "No public figure")) for a, x, n in st]),
            e(", ".join(sorted({(x or {}).get("note", "") for _, x, _n in st} - {""})) or "USGS, IEA"), stage_dl(m, stages)))
    if t_svg:
        if t_meta[3] is not None:
            say = "In the 12 months to %s, China supplied %d%% of EU imports of %s from outside the EU." % (t_meta[1], round(t_meta[3] * 100), lab)
        else:
            say = "In %s, China supplied %d%% of EU imports of %s from outside the EU." % (t_meta[1], round((t_meta[0] or 0) * 100), lab)
        body.append('<section><h2>What Europe imports</h2><p>%s</p>%s<p class="small"><span class="key" style="--k:%s"></span>China <span class="key k-rest"></span>everywhere else outside the EU. Monthly value of EU imports, %s. Source: Eurostat Comext.</p><button type="button" class="dl" hidden>Download chart (SVG)</button></section>' % (
            e(say), t_svg, COL[m], e(trade_rows[0].get("label") or "")))
    if sites:
        body.append('<section><h2>Sites on the atlas</h2><ul class="sites">%s</ul></section>' % "".join(
            '<li><a href="%s.html">%s</a><span>%s, %s</span></li>' % (e(s["id"]), e(s["name"]), e(SITE_STAGE.get(s.get("stage"), s.get("stage", "")).capitalize()), e(s.get("country", ""))) for s in sites))
    if m == "sb":
        body.append('<section><h2>Antimony for ammunition makers</h2><p>Primers use antimony trisulfide and lead bullet alloys use antimony metal. These are different products from the antimony trioxide used in flame retardants, so ask for the exact form.%s</p><ul class="plain"><li>Which form do we buy: metal, alloy or trisulfide?</li><li>Who smelted it, and from ore or scrap of which country?</li><li>Does it, or its feed, need a Chinese export licence?</li></ul><p><a href="ammunition.html">All minerals in ammunition and missiles</a></p></section>' % _src("https://pubs.usgs.gov/pp/1802/c/pp1802c.pdf", "USGS (PDF)"))
    if m in ("ti", "li", "gr", "ree"):
        body.append('<section><h2>Ukraine</h2><p><a href="ukraine-minerals-map.html">Ukraine’s deposits on one map, and who holds them</a></p></section>')
    if m == "ga":
        body.append('<section><h2>Gallium in Europe</h2><p><a href="gallium-europe.html">Who produces gallium in Europe, and when</a></p></section>')
    if m == "ree":
        body.append('<section><h2>Samarium</h2><p><a href="samarium.html">Samarium outside China: who supplies it, step by step</a></p></section>')
    if m == "ni":
        body.append('<section><h2>Cuba</h2><p><a href="https://bohemiadefense.com/cuba-moa-nickel-us-strikes/">Sherritt’s Moa nickel venture had stopped six months before the US strikes</a></p></section>')
    more = len(body)
    if info.get("europe"):
        body.append('<section><h2>Why it matters for Europe</h2><p>%s</p></section>' % e(info["europe"]))
    if info.get("stats"):
        body.append('<section><h2>Key figures</h2><ul class="stats">%s</ul></section>' % "".join(
            '<li><b>%s</b> %s <span class="src">%s</span></li>' % (e(s.get("num")), e(s.get("what")), e(s.get("src"))) for s in info["stats"]))
    if dls:
        body.append('<section><h2>Coming up</h2><ul class="dates">%s</ul></section>' % "".join(
            '<li><time>%s</time><span>%s%s</span></li>' % (e(day(d["date"])), e(d.get("title", "")),
                                                        (' <a href="%s" rel="noopener">%s</a>' % (e(d["url"]), e(d.get("source") or "Source"))) if str(d.get("url", "")).startswith("https://") else "") for d in dls[:5]))
    opts = []
    sp = R.get("euSp") or {}
    if sp:
        opts.append(("%d strategic projects in the EU" % sp["n"] if sp.get("n") else "Strategic projects in the EU") + (": " + ", ".join(sp["named"]) if sp.get("named") else ""))
    rir = R.get("rir") or {}
    if rir:
        opts.append("Recycling meets %s of EU demand today, against the EU's 25%% goal for 2030." % (rir.get("txt") or "%s%%" % rir.get("v")))
    online = [s for s in sites if (ref.get("online") or {}).get(s["id"])]
    if online:
        opts.append("New supply on the atlas: " + ", ".join("%s (%s)" % (s["name"], ref["online"][s["id"]]) for s in online))
    if opts:
        body.append('<section><h2>Options for Europe</h2><ul class="plain">%s</ul></section>' % "".join("<li>%s</li>" % e(o) for o in opts))
    if news:
        body.append('<section><h2>Recent news</h2><ul class="news">%s</ul><p class="small">Stories marked “found automatically” were collected automatically and are not yet verified; open the source before quoting them.</p></section>' % "".join(
            '<li><a href="%s" rel="noopener">%s</a><span>%s, %s · %s</span></li>' % (e(x.get("url")), e(x.get("title")), e(x.get("source")), e(day(x.get("date"))),
                                                                              "found automatically" if x.get("auto") else "checked against the source") for x in news))
    qas = []
    src0 = ((info.get("stats") or [{}])[0] or {}).get("src")
    ser0 = dependency_series(live.get("trade"))
    if lede_fact and ser0 and m in ser0[-1]["per"]:      # the question people type into a search engine
        qas.append(("Who supplies %s to Europe?" % name.lower(),
                    "%s In the %s, China supplied %d%% of the value of the EU's imports of %s from outside the EU (Eurostat Comext)." % (
                        lede_fact, window_txt(ser0[-1], m=m), round(ser0[-1]["per"][m] * 100), name.lower())))
    if lede_fact:
        qas.append(("Which country controls %s?" % name.lower(), lede_fact + (" Source: %s." % src0 if src0 else "")))
    if info.get("uses"):
        qas.append(("What is %s used for in defence and space?" % name.lower(), info["uses"]))
    ser = dependency_series(live.get("trade"))
    if ser and m in ser[-1]["per"]:
        qas.append(("How much of the EU's %s imports come from China?" % name.lower(),
                    "In the %s, China supplied %d%% of the value of the EU's imports of %s from outside the EU, across the products in the OreOrbit Dependency Index (Eurostat Comext)." % (window_txt(ser[-1], m=m), round(ser[-1]["per"][m] * 100), name.lower())))
    if info.get("europe"):
        qas.append(("Can Europe produce %s itself?" % name.lower(), info["europe"]))
    qas.append(("How can a manufacturer check its exposure to %s?" % name.lower(),
                "OreOrbit's free quick check shows which critical minerals a product type depends on (bohemiadefense.com/atlas/#check). A readiness review by Bohemia Defense maps one product line's actual parts in two to three weeks."))
    body.append(qa_section(qas))
    folded = [re.sub(r'^<section[^>]*><h2>(.*?)</h2>(.*)</section>$', r'<details><summary><h2>\1</h2></summary>\2</details>', x, flags=re.S) for x in body[more:]]
    body[more:] = ['<section class="mv-more"><h2>More.</h2>%s</section>' % "".join(folded), cite_box(title, path, today)]
    body.append('<p class="open"><a class="cta" href="../">See %s on the live atlas</a></p></article>' % e(name.lower()))
    ld = [{"@type": "Article", "@id": BASE + path + "#article", "headline": title, "description": desc, "dateModified": today, "inLanguage": "en",
           "author": {"@id": PERSON["@id"]}, "publisher": {"@id": ORG["@id"]}, "mainEntityOfPage": BASE + path,
           "about": {"@type": "Thing", "name": name}, "isAccessibleForFree": True}, faq_ld(path, qas)]
    return path, page(path, title, desc, "\n".join(body), ld, today, [("Atlas", ""), ("Library", "p/index.html"), (name, path)], alt="p/%s-cs.html" % slug)


def material_page_cs(m, ref, live, today):
    """The Czech page of one mineral. Texts come from minerals_cs; anything untranslated is left out."""
    R = ref["materials"][m]
    info, stages, worst = R.get("info") or {}, R.get("stages") or {}, R.get("worst") or {}
    name, gen, plural = MAT_CS[m], C.GEN[m], m == "ree"
    path, en_path = "p/%s-cs.html" % SLUG[m], "p/%s.html" % SLUG[m]
    q = "Kdo dodává %s do Evropy?" % name.lower()
    title = fit_title(q + " Podíly a závislost", q + " Podíly zemí", q)
    tight = _tight(R, m, True) if (worst.get("x") or {}) else ""
    fact = "Nejužší místo řetězce: %s." % tight if tight else ""
    uses, europe = C.TEXTS.get(info.get("uses"), ""), C.TEXTS.get(info.get("europe"), "")
    lede = " ".join(x for x in (fact, uses) if x)
    desc = lede[:300] or title
    dls = [d for d in (R.get("deadlines") or []) if str(d.get("date", "")) >= today and d.get("title_cs")]
    nxt = (day_cs(dls[0]["date"]), dls[0]["title_cs"]) if dls else None
    body = ['<article class="mv" style="--c:%s">' % COL[m], '<p class="mv-back"><a href="index-cs.html">&larr; Zpět do knihovny</a></p>', mat_hero(m, ref, live, name, uses or fact, nxt, cs=True)]
    st = [(C.STAGE[k], stages.get(k)) for k in ("mine", "refine", "part") if stages.get(k)]
    if len(st) > 1:
        body.append('<section><h2>Kde vzniká</h2>%s<p class="small">Podíl vedoucí země na světové produkci v dané fázi.</p>%s</section>' % (mat_bars(
            [(a, float(x.get("pct") or 0), "%s %s" % ((x.get("txt") or pct_txt(x)).replace("%", "\u00a0%"), C.COUNTRY.get(x.get("who"), x.get("who", "")))) for a, x in st]), stage_dl(m, stages, cs=True)))
    ser = dependency_series(live.get("trade"))
    share = ""
    if ser and m in ser[-1]["per"]:
        share = "Za %s dodala Čína %d\u00a0%% hodnoty dovozu %s do EU ze zemí mimo EU, u položek zahrnutých do Indexu závislosti OreOrbit (Eurostat Comext)." % (
            window_txt(ser[-1], cs=True, m=m), round(ser[-1]["per"][m] * 100), gen)
    trade_rows = (live.get("trade") or {}).get("materials", {}).get(m) or []
    t_svg = trade_chart(m, trade_rows[0], cs=True)[0] if trade_rows else ""
    if share or t_svg:
        chart = ('%s<p class="small"><span class="key" style="--k:%s"></span>Čína <span class="key k-rest"></span>ostatní země mimo EU. Graf: měsíční hodnota dovozu hlavní sledované položky do\u00a0EU. Zdroj: Eurostat Comext.</p><button type="button" class="dl" hidden>Stáhnout graf (SVG)</button>' % (t_svg, COL[m])) if t_svg else ""
        body.append('<section><h2>Co Evropa dováží</h2><p>%s</p>%s<p><a href="dependency-index-cs.html">Index závislosti OreOrbit</a></p></section>' % (e(share), chart))
    sites = [s for s in ref["sites"] if s.get("m") == m]
    if sites:
        body.append('<section><h2>Lokality v atlasu</h2><ul class="sites">%s</ul></section>' % "".join(
            '<li><a href="%s.html" hreflang="en">%s</a><span>%s, %s</span></li>' % (
                e(s["id"]), e(s["name"]), e(C.SITE_STAGE.get(s.get("stage"), "")), e(C.COUNTRY.get(s.get("country"), s.get("country", "")))) for s in sites))
    if m == "sb":
        body.append('<section><h2>Antimon pro výrobce munice</h2><p>Do zápalek se dává sulfid antimonitý, do slitin olova na střely kovový antimon. Jsou to jiné výrobky než oxid antimonitý pro zpomalovače hoření, proto se ptejte na přesnou formu.%s</p><ul class="plain"><li>Jakou formu kupujeme: kov, slitinu, nebo sulfid?</li><li>Kdo ji vyrobil a ze které země pochází ruda nebo šrot?</li><li>Potřebuje tato forma nebo surovina na její výrobu čínskou vývozní licenci?</li></ul><p><a href="ammunition-cs.html">Všechny suroviny v munici a raketách</a></p></section>' % _src("https://pubs.usgs.gov/pp/1802/c/pp1802c.pdf", "USGS (PDF, anglicky)"))
    if m in ("ti", "li", "gr", "ree"):
        body.append('<section><h2>Ukrajina</h2><p><a href="ukraine-minerals-map-cs.html">Ložiska na Ukrajině na jedné mapě a kdo je drží</a></p></section>')
    if m == "ga":
        body.append('<section><h2>Gallium v Evropě</h2><p><a href="gallium-europe-cs.html">Kdo v Evropě vyrábí gallium a od kdy</a></p></section>')
    if m == "ree":
        body.append('<section><h2>Samarium</h2><p><a href="samarium-cs.html">Samarium mimo Čínu: kdo ho dodává, krok po kroku</a></p></section>')
    if m == "ni":
        body.append('<section><h2>Kuba</h2><p><a href="https://bohemiadefense.com/kuba-moa-nikl-americke-udery/">Sherrittův niklový podnik v&nbsp;Moa se zastavil půl roku před americkými údery</a></p></section>')
    more = len(body)
    if europe:
        body.append('<section><h2>Proč na %s Evropě záleží</h2><p>%s</p></section>' % ("nich" if plural else "něm", e(europe)))
    stats = [(s, C.TEXTS.get(s.get("what"))) for s in info.get("stats") or []]
    if any(t for _, t in stats):
        body.append('<section><h2>Hlavní čísla</h2><ul class="stats">%s</ul></section>' % "".join(
            '<li><b>%s</b> %s <span class="src">%s</span></li>' % (e(_num_cs(s.get("num"))), e(t), e(_src_cs(s.get("src")))) for s, t in stats if t))
    if dls:
        body.append('<section><h2>Co se blíží</h2><ul class="dates">%s</ul></section>' % "".join(
            '<li><time>%s</time><span>%s%s</span></li>' % (e(day_cs(d["date"])), e(d["title_cs"]),
                (' <a href="%s" rel="noopener">zdroj</a>' % e(d["url"])) if str(d.get("url", "")).startswith("https://") else "") for d in dls[:5]))
    opts = []
    if (R.get("euSp") or {}).get("n"):
        opts.append("Strategické projekty v EU pro tuto surovinu: %d." % R["euSp"]["n"])
    rir = R.get("rir") or {}
    if rir:
        txt = (rir.get("txt") or "%s%%" % rir.get("v")).replace("%", "\u00a0%")
        opts.append("Recyklace dnes pokrývá %s poptávky EU; cíl EU pro rok 2030 je 25\u00a0%%." % txt)
    if opts:
        body.append('<section><h2>Možnosti pro Evropu</h2><ul class="plain">%s</ul></section>' % "".join("<li>%s</li>" % e(o) for o in opts))
    qas = []
    if fact and share:
        qas.append(("Kdo dodává %s do Evropy?" % name.lower(), "%s %s" % (fact, share)))
    if fact:
        qas.append(("Kde je u %s nejužší místo?" % gen, fact))
    if uses:
        qas.append(("K čemu se v obraně a kosmu %s %s?" % ("používají" if plural else "používá", name.lower()), uses))
    if share:
        qas.append(("Kolik z dovozu %s do EU pochází z Číny?" % gen, share))
    if europe:
        qas.append(("Jak je na tom Evropa u %s?" % gen, europe))
    if qas:
        body.append(qa_section(qas, "Časté otázky"))
    folded = [re.sub(r'^<section[^>]*><h2>(.*?)</h2>(.*)</section>$', r'<details><summary><h2>\1</h2></summary>\2</details>', x, flags=re.S) for x in body[more:]]
    body[more:] = ['<section class="mv-more"><h2>Více.</h2>%s</section>' % "".join(folded), cite_box_cs(title, path, today)]
    body.append('<p class="open"><a class="cta" href="../?lang=cs">Otevřít atlas</a></p></article>')
    ld = [{"@type": "Article", "@id": BASE + path + "#article", "headline": title, "description": desc, "dateModified": today, "inLanguage": "cs",
           "author": {"@id": PERSON["@id"]}, "publisher": {"@id": ORG["@id"]}, "mainEntityOfPage": BASE + path,
           "about": {"@type": "Thing", "name": name}, "isAccessibleForFree": True}]
    if qas:
        ld.append(faq_ld(path, qas))
    return path, page(path, title, desc, "\n".join(body), ld, today, [("Atlas", ""), ("Knihovna", "p/index-cs.html"), (name, path)], lang="cs", alt=en_path)


def _src_cs(v):
    """Source names stay as they are; English month names in them become Czech."""
    v = str(v or "")
    for en, cs in zip(MONTH, ("leden", "únor", "březen", "duben", "květen", "červen", "červenec", "srpen", "září", "říjen", "listopad", "prosinec")):
        v = v.replace(en + " 2", cs + " 2")
    return v.replace(", from Eurostat data", ", z dat Eurostatu").replace(" via ", " přes ")


def _num_cs(v):
    """The big figure of a key number, written the Czech way."""
    v = str(v or "")
    m = re.match(r"^(\d{1,2}) (Jan) (\d{4})$", v)
    if m:
        return "%s. ledna %s" % (m.group(1), m.group(3))
    v = re.sub(r"(\d),(\d{3})", "\\1\u00a0\\2", v)
    return v.replace("%", "\u00a0%")


def site_page(s, ref, live, today):
    path = "p/%s.html" % s["id"]
    m = s.get("m")
    mname = ((ref["materials"].get(m) or {}).get("info") or {}).get("name", m)
    stage = SITE_STAGE.get(s.get("stage"), (s.get("stage") or "").lower())
    where = ", ".join(x for x in (s.get("place"), s.get("country")) if x)
    if s.get("stage") == "Mine":      # people search "greenbushes mine": say so in the title (Search Console, Dec 2026)
        nm = s["name"]          # add the mineral and "mine" only where the name does not already say so
        if mname.lower() not in nm.lower():
            nm += " " + mname.lower()
        if not nm.lower().endswith("mine"):
            nm += " mine"
        nm += ", " + s.get("country", "")
        title = fit_title(nm + ": key facts and satellite view", nm + ": key facts, satellite view", nm + ": key facts", nm)
    else:
        nm = "%s, %s" % (s["name"], s.get("country", ""))
        title = fit_title("%s: %s %s seen from orbit" % (nm, mname.lower(), stage), "%s: %s %s" % (nm, mname.lower(), stage), nm)
    desc = ("%s: %s %s in %s%s. %s" % (s["name"], mname.lower(), stage, where, (", operated by %s" % s["operator"]) if s.get("operator") else "", s.get("why", ""))).strip()
    im = ((live.get("imagery") or {}).get("sites") or {}).get(s["id"]) or {}
    ox = ((live.get("extras") or {}).get("sites") or {}).get(s["id"]) or {}
    hs = ((live.get("hotspots") or {}).get("sites") or {}).get(s["id"]) or {}
    so = ((live.get("so2") or {}).get("sites") or {}).get(s["id"]) or {}
    cf = ((live.get("conflict") or {}).get("areas") or {}).get(s["id"]) or {}
    online = (ref.get("online") or {}).get(s["id"])
    lat, lng = s.get("lat"), s.get("lng")
    coords = "%.2f° %s, %.2f° %s" % (abs(lat), "N" if lat >= 0 else "S", abs(lng), "E" if lng >= 0 else "W")
    facts = [("Material", mname), ("Stage", stage.capitalize()), ("Place", "%s, %s" % (s.get("place", ""), s.get("country", "")))]
    if s.get("operator"):
        facts.append(("Operator", s["operator"]))
    facts.append(("Coordinates", coords + (" (approximate)" if s.get("approx") else "")))
    if online:
        facts.append(("Expected online", online))
    body = ['<article style="--c:%s">' % COL.get(m, "#eceee9"),
            '<p class="kicker"><i></i><a href="%s.html">%s</a></p>' % (SLUG.get(m, m), e(mname)),
            '<h1>%s</h1>' % e(s["name"]),
            '<p class="lede">%s</p>' % e(s.get("why", "")),
            '<dl class="facts">%s</dl>' % "".join('<div><dt>%s</dt><dd>%s</dd></div>' % (e(a), e(b)) for a, b in facts)]
    if im.get("now"):
        ch = im.get("change") or {}
        cap = "Sentinel-2 true colour, %s, about %s km across." % (day(im.get("nowDate")), im.get("spanKm") or 7)
        if ch.get("lostHa") is not None and ch.get("from"):
            cap += " Vegetation lost since %s: about %d ha." % (day(ch["from"]), ch["lostHa"])
        body.append('<figure class="sat"><img src="../%s" alt="Satellite picture of %s" width="700" height="700" loading="lazy">%s<figcaption>%s Contains modified Copernicus Sentinel-2 data.</figcaption></figure>' % (
            e(im["now"]), e(s["name"]), ('<img class="ov" src="../%s" alt="" width="700" height="700" loading="lazy">' % e(ch["file"])) if ch.get("file") else "", e(cap)))
    sig = []
    if hs:
        sig.append(("Heat", "%s of the last 7 days and %s of the last 30 had heat detected within 6 km (NASA FIRMS)." % (hs.get("daysHot7", 0), hs.get("daysHot30", 0))))
    h = ox.get("heat") or {}
    if h.get("date"):
        sig.append(("Surface temperature", "Landsat, %s: typical ground %s °C; %s ha more than 8 °C warmer than the land around it; hottest spot %s °C above it." % (
            day(h["date"]), h.get("medianC"), h.get("hotHa"), h.get("maxAnomC"))))
    if so:
        sig.append(("Sulphur dioxide", "%s of %s days seen in the last 60 read above 2 DU within 50 km; highest %s DU." % (so.get("daysAbove2", 0), so.get("daysSeen", 0), so.get("maxDU"))))
    if cf:
        sig.append(("Armed conflict", "%s events within 100 km so far this year, the latest on %s (UCDP)." % (cf.get("n"), day(cf.get("last")))))
    r = ox.get("radar") or {}
    if r.get("date"):
        sig.append(("Radar", "Latest Sentinel-1 radar picture: %s." % day(r["date"])))
    if sig:
        body.append('<section><h2>Seen from orbit</h2><dl class="signals">%s</dl><p class="small">Signals show activity, not output. They are measured automatically and can be affected by weather, terrain and fires.</p></section>' % "".join(
            '<div><dt>%s</dt><dd>%s</dd></div>' % (e(a), e(b)) for a, b in sig))
    if s.get("facts"):
        body.append('<section><h2>Facts</h2><ul class="plain">%s</ul></section>' % "".join("<li>%s</li>" % e(f) for f in s["facts"]))
    qas = [("Where is %s?" % s["name"], "%s is in %s (%s). On the atlas it is a %s: %s." % (s["name"], where, coords, stage, mname.lower()))]
    if s.get("operator"):
        qas.append(("Who owns or operates %s?" % s["name"], "%s." % s["operator"].rstrip(".")))
    if s.get("why"):
        qas.append(("Why does %s matter for Europe?" % s["name"], " ".join([s["why"]] + ["%s." % f.rstrip(".") for f in (s.get("facts") or [])[:2]])))
    body.append(qa_section(qas))
    body.append(cite_box(title, path, today))
    body.append('<p class="open"><a class="cta" href="../#%s">Open %s on the globe</a></p></article>' % (e(s["id"]), e(s["name"])))
    ld = [{"@type": "Article", "@id": BASE + path + "#article", "headline": title, "description": desc[:300], "dateModified": today, "inLanguage": "en",
           "author": {"@id": PERSON["@id"]}, "publisher": {"@id": ORG["@id"]}, "mainEntityOfPage": BASE + path, "isAccessibleForFree": True,
           "about": {"@type": "Place", "name": s["name"], "address": {"@type": "PostalAddress", "addressRegion": s.get("place", ""), "addressCountry": s.get("country", "")},
                     "geo": {"@type": "GeoCoordinates", "latitude": lat, "longitude": lng}}}]
    if im.get("now"):
        ld[0]["image"] = BASE + im["now"]
    ld.append(faq_ld(path, qas))
    return path, page(path, title, desc[:300], "\n".join(body), ld, today, [("Atlas", ""), ("Library", "p/index.html"), (mname, "p/%s.html" % SLUG.get(m, m)), (s["name"], path)])


# Library (build 110): one number per mineral. (mineral, tightest stage) -> words around the share; {w} country.
LIB = {("ree", "part"): ("magnets, made in {w}", "magnety, vyrábí se {w}"), ("ti", "refine"): ("sponge, made in {w}", "titanová houba, vyrábí se {w}"),
       ("w", "mine"): ("mined in {w}", "vytěženo {w}"), ("sb", "mine"): ("mined in {w}", "vytěženo {w}"),
       ("mg", "refine"): ("made in {w}", "vyrábí se {w}"), ("mn", "refine"): ("metal, made in {w}", "kovový mangan, vyrábí se {w}"),
       ("ga", "refine"): ("made in {w}", "vyrábí se {w}"), ("li", "refine"): ("refined in {w}", "zpracováno {w}"),
       ("co", "refine"): ("refined in {w}", "rafinováno {w}"), ("ni", "mine"): ("mined in {w}", "vytěženo {w}"),
       ("gr", "refine"): ("battery grade, made in {w}", "bateriový grafit, vyrábí se {w}")}
CS_NUM_GEN = {7: "sedmi", 8: "osmi", 9: "devíti", 10: "deseti", 11: "jedenácti", 12: "dvanácti", 13: "třinácti"}


def index_page(ref, today, cs=False):
    path = "p/index-cs.html" if cs else "p/index.html"
    c = counts(ref)
    n, ns = c["minerals"], c["sites"]
    cn = sum(1 for m in ref["order"] if any((x or {}).get("who") == "China" and float((x or {}).get("pct") or 0) > 65
             for x in (ref["materials"][m].get("stages") or {}).values() if isinstance(x, dict)))
    if cs:
        title = "Knihovna OreOrbit: %d kritických surovin a %d lokalit" % (n, ns)
        desc = "Stránky o %d kritických surovinách, na kterých stojí evropská obrana, a o %d dolech a závodech, které OreOrbit sleduje z oběžné dráhy." % (n, ns)
        h1 = "Suroviny, na kterých stojí evropská obrana."
        lede = "Sledujeme %d surovin. U %s z nich má jediná země, Čína, přes 65 %% alespoň v jednom kroku výroby." % (n, CS_NUM_GEN.get(cn, str(cn)))
    else:
        title = "The OreOrbit library: %s critical minerals and %d sites" % (w_en(n), ns)
        desc = "Readable, citable pages on the %s critical raw materials behind Europe's defence and the %d mines and plants OreOrbit watches from orbit." % (w_en(n), ns)
        h1 = "%s minerals Europe’s defence runs on." % str(w_en(n)).capitalize()
        lede = "For %s of them, one country, China, holds more than 65%% of at least one stage of the supply chain." % w_en(cn)
    rows, groups = [], []
    for m in ref["order"]:
        R = ref["materials"][m]
        w = R.get("worst") or {}
        x, t = w.get("x") or {}, LIB.get((m, w.get("k")))
        name = MAT_CS[m] if cs else (R.get("info") or {}).get("name", m)
        share, num, say = 0.0, "—", ""
        if x:
            share = float(x.get("pct") or 0)
            num = (x.get("txt") or pct_txt(x))
            who = x.get("who", "")
            if cs:
                num = num.replace("%", "\u00a0%")
                say = t[1].format(w=CS_IN[who]) if t and who in CS_IN else C.COUNTRY.get(who, who)
            else:
                say = t[0].format(w=who) if t else who
        elif m == "ge":
            say = "vede Čína, veřejný světový součet není" if cs else "China leads, no public total"
        rows.append((share, '<li><a href="%s%s.html" style="--c:%s;--a:%s%%"><b>%s</b><em>%s</em><span>%s</span><i></i></a></li>' % (
            SLUG[m], "-cs" if cs else "", COL[m], min(100, share), e(name), e(num), e(say))))
        groups.append('<h3>%s</h3><ul>%s</ul>' % (e(name), "".join('<li><a href="%s.html"%s>%s</a></li>' % (
            e(s["id"]), ' hreflang="en"' if cs else "", e(s["name"])) for s in ref["sites"] if s.get("m") == m)))
    if cs:
        guides = [("dependency-index-cs.html", "Index závislosti", "Měsíční číslo: kolik z toho, co Evropa dováží, pochází z Číny."),
                  ("faq-cs.html", "Otázky a odpovědi", "Závislosti, úzká místa a pravidla jednoduše."),
                  ("china-export-controls.html", "Čínské kontroly vývozu (anglicky)", "Co platí, co je pozastavené a do kdy."),
                  ("crma-article-24.html", "Článek 24 aktu o kritických surovinách (anglicky)", "Co musí velcí výrobci ověřit."),
                  ("ammunition-cs.html", "Suroviny v munici a raketách", "Kovy uvnitř a kdo je drží."),
                  ("supply-risk-monitoring-cs.html", "Sledování rizika dodávek", "Co má dodavatel pro obranu hlídat."),
                  ("samarium-cs.html", "Samarium mimo Čínu", "Od oxidu k magnetu, krok po kroku."),
                  ("ukraine-minerals-map-cs.html", "Mapa surovin Ukrajiny", "Co kde leží a kdo to drží."),
                  ("gallium-europe-cs.html", "Gallium v Evropě", "Kdo ho vyrábí a od kdy."),
                  ("critical-raw-materials-act-cs.html", "Akt o kritických surovinách srozumitelně", "Seznamy, cíle a povinnosti."),
                  ("space.html", "Suroviny pro kosmický průmysl (anglicky)", "Družice, nosiče a co potřebují."),
                  ("briefs.html", "Týdenní přehledy (anglicky)", "Každé pondělí týden v datech.")]
    else:
        guides = [("dependency-index.html", "Dependency Index", "The monthly number: how much of what Europe imports comes from China."),
                  ("faq.html", "Questions and answers", "Dependencies, chokepoints and the rules, in plain words."),
                  ("china-export-controls.html", "China's export controls", "What is in force, what is paused and until when."),
                  ("crma-article-24.html", "Article 24 of the Critical Raw Materials Act", "What large manufacturers have to check."),
                  ("ammunition.html", "Minerals in ammunition and missiles", "The metals inside, and who holds them."),
                  ("supply-risk-monitoring.html", "Supply risk monitoring", "What a defence supplier has to watch."),
                  ("samarium.html", "Samarium outside China", "From oxide to magnet, step by step."),
                  ("ukraine-minerals-map.html", "Ukraine minerals map", "What lies where, and who holds it."),
                  ("gallium-europe.html", "Gallium in Europe", "Who produces it, and from when."),
                  ("critical-raw-materials-act.html", "The Critical Raw Materials Act in plain words", "The lists, the goals and the duties."),
                  ("space.html", "Minerals for the space industry", "Satellites, launchers and what they need."),
                  ("briefs.html", "Weekly briefs", "Every Monday, the week in data.")]
    body = ('<article class="lb"><h1>%s</h1><p class="lede">%s</p><ul class="lb-m">%s</ul><h2>%s</h2><ul class="lb-g">%s</ul>'
            '<details><summary>%s</summary><div class="lb-s">%s</div></details></article>') % (
        e(h1), e(lede), "".join(r for _, r in sorted(rows, key=lambda r: -r[0])), "K přečtení." if cs else "Read.",
        "".join('<li><a href="%s">%s<span>%s</span></a></li>' % (u, e(a), e(b)) for u, a, b in guides),
        e(("Všechny doly a závody (%d)" if cs else "All %d mines and plants") % ns), "".join(groups))
    ld = [{"@type": "CollectionPage", "@id": BASE + path + "#collection", "name": title, "dateModified": today, "author": {"@id": PERSON["@id"]}, "publisher": {"@id": ORG["@id"]}}]
    return path, page(path, title, desc, body, ld, today, [("Atlas", ""), ("Knihovna" if cs else "Library", path)],
                      lang="cs" if cs else "en", alt="p/index.html" if cs else "p/index-cs.html")


# About (build 112): one sentence, one picture, three things we do, who does it. The rest is folded.
AB = {
    "en": dict(h1="We watch from orbit where Europe’s defence gets its minerals.",
        lede="Europe’s defence runs on %(n_min)s minerals, and for %(n_cn)s of them China controls at least one stage of the supply chain.",
        cap="Sentinel-2, %s. Contains modified Copernicus Sentinel-2 data.",
        does="What we do.",
        rows=(("We look.", "%(n_sites)d mines, refineries and magnet factories, photographed by satellite every week.", "../", "Open the atlas"),
              ("We count.", "What Europe imports and how much of it comes from China, every month.", "dependency-index.html", "Dependency Index"),
              ("We warn.", "Export controls, deadlines and trouble at the sites, with a brief every Monday.", "services.html", "Services and prices")),
        who="Who does it.",
        bio=("<a href=\"https://madali.cz/en\"><b>David Madali</b></a> is an AI humanist from Prague. He brings artificial intelligence into companies, gives talks and courses, and writes the <a href=\"https://madali.cz/rights\">Basic Rights of AI</a>.",
             "He founded <a href=\"https://bohemiadefense.com/\">Bohemia Defense</a> in 2024 and built OreOrbit in 2026. BBC News Chinese has quoted him as an analyst (<a href=\"%(bbc)s\" rel=\"noopener\">July 2025</a>).",
             "<a href=\"https://madali.cz/en\">madali.cz</a> · <a href=\"https://madali.cz/about\">About him</a> · <a href=\"https://www.linkedin.com/in/davidmadali/\">LinkedIn</a>"),
        work="Find out where your product stops.", cta="See services and prices", cta_href="services.html",
        second="<a href=\"../oreorbit-sample-assessment.pdf?v=2\">Read a sample review (PDF)</a>",
        more="More.",
        fold=(("How it works", "<p>Everything comes from public sources, named and dated on the page where it is used. An automatic updater collects and processes the data every three hours and rebuilds these pages every day. Stories found automatically are labelled as not checked. OreOrbit shows measurements and the public record; it does not forecast and is not investment or legal advice.</p><p>The full list of sources and their licences is on the <a href=\"legal.html\">legal page</a>.</p>"),
              ("Everything in the atlas", "<ul class=\"plain\"><li>%(n_sites)d sites, %(n_routes)s and the chokepoints between them.</li><li>Sentinel-2 photos, ground cleared since 2018, Sentinel-1 radar and Landsat heat maps.</li><li>Heat at the plants, ships at the chokepoints, earthquakes, disaster alerts and conflict near the supply chain.</li><li>A <a href=\"index.html\">library</a> of pages on every material and site, and plain <a href=\"faq.html\">questions and answers</a>.</li></ul>"),
              ("How to cite OreOrbit", "<p class=\"cite-text\">Madali, D. (%(year)s). OreOrbit: critical minerals from orbit. Bohemia Defense. https://bohemiadefense.com/atlas/</p><p class=\"small\">Each page in the library has its own citation. Figures and charts may be quoted and reused with credit to “OreOrbit (Bohemia Defense)” and a link.</p>"))),
    "cs": dict(h1="Z oběžné dráhy sledujeme, odkud má evropská obrana suroviny.",
        lede="Obrana Evropy stojí na %(n_min)s surovinách a u %(n_cn)s z nich ovládá Čína alespoň jednu fázi dodavatelského řetězce.",
        cap="Sentinel-2, %s. Contains modified Copernicus Sentinel-2 data.",
        does="Co děláme.",
        rows=(("Sledujeme.", "Doly, rafinerie a továrny na magnety (celkem %(n_sites)d), ze satelitu každý týden.", "../?lang=cs", "Otevřít atlas"),
              ("Počítáme.", "Co Evropa dováží a kolik z toho pochází z Číny, každý měsíc.", "dependency-index-cs.html", "Index závislosti"),
              ("Upozorňujeme.", "Vývozní kontroly, termíny a potíže v lokalitách, a každé pondělí přehled.", "services-cs.html", "Služby a ceny")),
        who="Kdo za tím stojí.",
        bio=("<a href=\"https://madali.cz/\"><b>David Madali</b></a> je AI humanista z Prahy. Zavádí umělou inteligenci do firem, přednáší, vede kurzy a píše <a href=\"https://madali.cz/prava\">Základní práva AI</a>.",
             "V roce 2024 založil <a href=\"https://bohemiadefense.com/cs/\">Bohemia Defense</a> a v roce 2026 vytvořil OreOrbit. Jako analytika ho citovala čínská služba BBC News (<a href=\"%(bbc)s\" rel=\"noopener\">červenec 2025</a>).",
             "<a href=\"https://madali.cz/\">madali.cz</a> · <a href=\"https://www.linkedin.com/in/davidmadali/\">LinkedIn</a> · <a href=\"https://madali.cz/o-mne\">O něm</a>"),
        work="Zjistěte, na čem se může zastavit vaše výroba.", cta="Služby a ceny", cta_href="services-cs.html",
        second="<a href=\"mailto:%(mail)s?subject=OreOrbit\">Napsat na %(mail)s</a>",
        more="Více.",
        fold=(("Jak to funguje", "<p>Všechno pochází z veřejných zdrojů, uvedených a datovaných tam, kde jsou použity. Automatická aktualizace sbírá a zpracovává data každé tři hodiny a stránky obnovuje každý den. Automaticky nalezené zprávy jsou označené jako neověřené. OreOrbit ukazuje měření a veřejné záznamy; nic nepředpovídá a nejde o investiční ani právní radu.</p><p>Úplný seznam zdrojů a jejich licencí je na <a href=\"legal.html\">právní stránce</a> (anglicky).</p>"),
              ("Co všechno atlas ukazuje", "<ul class=\"plain\"><li>Lokality (%(n_sites)d), obchodní trasy mezi nimi (%(n_rt)d) a úzká místa na cestě.</li><li>Fotografie Sentinel-2, odlesněná plocha od roku 2018, radar Sentinel-1 a tepelné mapy Landsat.</li><li>Teplo v závodech, lodě v úžinách, zemětřesení, výstrahy a konflikty u dodavatelského řetězce.</li><li><a href=\"index-cs.html\">Knihovna</a> stránek o každé surovině a lokalitě a <a href=\"faq-cs.html\">otázky a odpovědi</a>.</li></ul>"),
              ("Jak OreOrbit citovat", "<p class=\"cite-text\">Madali, D. (%(year)s). OreOrbit: kritické suroviny z oběžné dráhy. Bohemia Defense. https://bohemiadefense.com/atlas/</p>"))),
}


def about_body(lang, ref, live, cfg, today):
    cs, t = lang == "cs", AB[lang]
    v = dict({"bbc": BBC, "mail": e(cfg.get("contactEmail") or "david@madali.cz"), "year": today[:4]}, **_about_counts(ref, cs))
    site = next((s for s in ref["sites"] if s["id"] == "bayan-obo"), None)
    im = (((live or {}).get("imagery") or {}).get("sites") or {}).get("bayan-obo") or {}
    pic = ""
    if site and im.get("now"):
        cap = t["cap"] % (day_cs(im.get("nowDate")) if cs else day(im.get("nowDate")))
        where = C.COUNTRY.get(site.get("country"), "") if cs else site.get("country", "")
        pic = ('<figure class="ab-pic"><a href="bayan-obo.html"%s><img src="../%s" alt="%s %s" width="700" height="700" fetchpriority="high"></a>'
               '<figcaption><b>%s</b>, %s. %s</figcaption></figure>') % (
            ' hreflang="en"' if cs else "", e(im["now"]), "Satelitní snímek lokality" if cs else "Satellite picture of", e(site["name"]), e(site["name"]), e(where), e(cap))
    rows = "".join('<li><h3>%s</h3><p>%s</p><a href="%s">%s</a></li>' % (a, b % v, u, l) for a, b, u, l in t["rows"])
    return ('<article class="ab"><div class="ab-hero"><div><h1>%s</h1><p class="lede">%s</p></div>%s</div>'
            '<section><h2>%s</h2><ul class="ab-do">%s</ul></section>'
            '<section><h2>%s</h2><div class="ab-who"><img src="../img/david-madali-founder.jpg" alt="David Madali" width="600" height="750" loading="lazy"><div>%s</div></div></section>'
            '<section class="ab-go"><h2>%s</h2><p class="open"><a class="cta" href="%s">%s</a> &nbsp; %s</p></section>'
            '<section class="ab-more"><h2>%s</h2>%s</section></article>') % (
        t["h1"], t["lede"] % v, pic, t["does"], rows, t["who"], "".join("<p>%s</p>" % (x % v) for x in t["bio"]),
        t["work"], t["cta_href"], t["cta"], t["second"] % v, t["more"],
        "".join("<details><summary>%s</summary>%s</details>" % (a, b % v) for a, b in t["fold"]))


def about_page(ref, cfg, today, live=None):
    path = "p/about.html"
    title = "About the critical minerals atlas"
    desc = "OreOrbit is a free, live atlas of the critical raw materials behind Europe's defence and space industries, built by David Madali, an AI humanist from Prague."
    body = about_body("en", ref, live, cfg, today)
    ld = [{"@type": "AboutPage", "@id": BASE + path + "#about", "name": title, "description": desc, "dateModified": today, "about": {"@id": ATLAS["@id"]}, "author": {"@id": PERSON["@id"]},
           "mainEntity": {"@id": PERSON["@id"]}}, person_full(), org_full()]
    return path, page(path, title, desc, body, ld, today, [("Atlas", ""), ("About", path)], alt="p/about-cs.html")


def legal_page(cfg, today):
    path = "p/legal.html"
    title = "Imprint, privacy and data licences"
    desc = "Who operates OreOrbit, what it does with your data (nothing leaves your browser), terms of use, and the licences of every data source."
    who = ", ".join(x for x in [cfg.get("company") or "David Madali (Bohemia Defense), natural person registered in the Czech Trade Register", "IČO " + (cfg.get("companyId") or "22229957"), cfg.get("address") or ""] if x)
    mail = cfg.get("contactEmail") or "david@madali.cz"
    src = [("Copernicus Sentinel-1, -2 and -5P data", "European Union, Copernicus programme; free, full and open access with attribution."),
           ("Landsat 8 and 9", "U.S. Geological Survey; public domain."),
           ("NASA FIRMS, VIIRS, Blue Marble and Black Marble imagery", "NASA Earth Science Data and Information System; open data with attribution."),
           ("NASA EMIT", "NASA Jet Propulsion Laboratory; public domain."),
           ("Copernicus DEM GLO-30", "European Space Agency and Airbus; free use with attribution."),
           ("USGS Mineral Commodity Summaries and earthquake feed", "U.S. Geological Survey; public domain."),
           ("IEA Global Critical Minerals Outlook", "International Energy Agency; figures quoted with attribution."),
           ("Eurostat Comext", "European Commission; reuse allowed with attribution."),
           ("TED, Tenders Electronic Daily", "EU Publications Office; reuse allowed with attribution."),
           ("UCDP Candidate Events Dataset", "Uppsala Conflict Data Program; CC BY 4.0."),
           ("GDACS", "Global Disaster Alert and Coordination System (European Commission and United Nations)."),
           ("IMF PortWatch", "International Monetary Fund and University of Oxford."),
           ("FRED", "Federal Reserve Bank of St. Louis, with the IMF as the source of commodity prices."),
           ("WRI Aqueduct 4.0", "World Resources Institute; CC BY 4.0."),
           ("Global Forest Change", "Hansen/UMD/Google/USGS/NASA; CC BY 4.0."),
           ("CelesTrak orbit data", "CelesTrak; public orbital elements."),
           ("AIS ship positions", "Open Waters AIS (openwaters.io), which combines AISHub (aishub.net) and public receiver feeds. Each source keeps its own terms; positions are shown with attribution."),
           ("Research counts", "Semantic Scholar; ODC-BY."),
           ]
    body = """<h1>Imprint, privacy and data licences</h1>
<section><h2>Operator</h2><p>%(who)s. Contact: <a href="mailto:%(mail)s">%(mail)s</a>.</p></section>
<section><h2>Privacy</h2><p>OreOrbit uses no cookies and no trackers. It counts page views, button clicks and visits arriving from LinkedIn or Instagram as anonymous daily totals, without storing IP addresses or anything else about visitors, and skips browsers that ask not to be tracked. Your settings (language, sound, chosen materials) stay in your own browser's storage on your device. The only thing ever sent is your email address, and only when you sign up for the Monday brief or monitoring (see below). Like every website, the hosting server keeps standard access logs for security and operation.</p></section>
<section><h2>Email sign-ups</h2><p>If you sign up for the free Monday brief or for monitoring, we process your email address, the minerals you chose, the product you checked (if any) and your language, to send you what you asked for. The legal basis is your consent (Art. 6(1)(a) GDPR), which you can withdraw at any time with the unsubscribe link in every email or by writing to david@madali.cz. We keep this data until you unsubscribe. It is stored on our web hosting (WEDOS Internet, a.s., Czech Republic) and the emails are sent through its mail server; it is never sold or shared. You have the right to access, correct and delete your data and to complain to the Czech Office for Personal Data Protection (ÚOOÚ).</p></section>
<section><h2>Monitoring subscription</h2><p>Monitoring is a monthly subscription, paid by card in advance through Stripe. You can cancel anytime from the billing portal (link in every monitoring email, or <a href="../manage.php">manage your subscription</a>); it then runs to the end of the paid month. Money-back guarantee: if you do not see the value, ask within the first month and we refund your payment in full. Alerts are sent when the atlas next updates, usually within a few hours of a change. One question a month, sent by replying to any monitoring email, is answered by a person within two working days.</p></section>
<section><h2>Terms of use</h2><p>OreOrbit is provided free of charge for information. Data are collected automatically from public sources and can contain errors or delays; stories found automatically are not checked. Nothing here is investment, legal or professional advice. Check the original sources before relying on a figure.</p>
<p>OreOrbit's own text, figures and charts may be quoted and reused with credit to “OreOrbit (Bohemia Defense)” and a link. Third-party data remain under their own licences, listed below.</p></section>
<section><h2>Data sources and licences</h2><dl class="signals">%(src)s</dl></section>""" % {
        "who": e(who), "mail": e(mail), "src": "".join('<div><dt>%s</dt><dd>%s</dd></div>' % (e(a), e(b)) for a, b in src)}
    return path, page(path, title, desc, body, [], today, [("Atlas", ""), ("Legal", path)])


SV = {
    "en": dict(
        h1="Know which of your products stop when a border closes.",
        lede="In two to three weeks we show which parts of one product line depend on critical raw materials, when production would stop and what to do about it.",
        call="Book a free 30-minute intro call", sample="Read a sample review (PDF, 7 pages)",
        cap="Sample review of a fictional drone maker: China halts exports for 26 weeks.",
        h_a="With today&rsquo;s stock the line stops in week 6.", h_b="After our recommendations it runs all 26 weeks.",
        bars=(("Motors", 23, "week 6", "26 weeks of stock"), ("Battery pack", 31, "week 8", "second supplier"),
              ("Thermal lens", 38, "week 10", "glass lens instead"), ("Radio amplifier", 100, "second source", "second source")),
        sw=("Today&rsquo;s stock", "After our recommendations"),
        ways="Three ways to use it.",
        free=("&euro;0", "", "Atlas", "The map, the quick check and, with your email, the Monday brief and all live data. No login.", "Open the atlas", "../"),
        mon=("€390 / month", "", "Monitoring", "We watch the minerals you choose, around the clock. An alert the same day something changes, and every Monday a personal edition with the data. One question a month, answered within two working days.", "Start on the atlas", "../#teams"),
        rev=("One call", "", "Readiness review", "Your product line part by part, with slides for your board. Scope and price are agreed in a free 30-minute call.", "Book the call"),
        small="Monitoring starts with your email on the atlas; David replies within one working day with a sample alert for your minerals.",
        run="How a review runs.",
        days=(("Day 1", "A free 30-minute call to agree the product line and the people involved."),
              ("Week 1", "Two working sessions with your engineers and buyers to fill the register, part by part."),
              ("Week 2", "Stress tests against export controls, chokepoints and sites."),
              ("Week 3", "Report and presentation for management. You keep the register.")),
        q="Questions.",
        who=("Who is it for", '<ul class="plain"><li>Manufacturers and suppliers of ammunition, armoured vehicles, drones, optics, radar and electronics, whose parts depend on minerals refined mostly in China.</li><li>Space companies with gallium and germanium in their solar cells and electronics.</li><li>Large companies asked to assess their raw-material supply chains under Article 24 of the EU Critical Raw Materials Act, and the suppliers their prime contractors are now questioning.</li></ul>'),
        data=("What happens to our data", "<p>Your register stays yours. We sign a non-disclosure agreement on request, the register can be built in your browser so that it never leaves your premises, and nothing about your company is ever published. Anonymised, aggregated figures are only used with your written consent.</p>"),
        legal=("Is it legal advice or certification", "<p>No. A review is an independent analysis of supply-chain risk, from public data and the information you provide. It supports the documentation the Critical Raw Materials Act asks for, but it is not legal advice or a certification; confirm your legal obligations with counsel.</p>"),
        person=("Who does the work", '<div class="person"><img src="../img/david-madali-founder.jpg" alt="David Madali" width="600" height="750" loading="lazy"><div><p><a href="https://madali.cz/en"><b>David Madali</b></a>, an AI humanist from Prague, founder of <a href="https://bohemiadefense.com/">Bohemia Defense</a> and creator of OreOrbit. BBC News Chinese has quoted him as an analyst.</p></div></div>'),
    ),
    "cs": dict(
        h1="Zjistěte, které vaše výrobky se zastaví, když se zavře hranice.",
        lede="Za dva až tři týdny ukážeme, které díly jedné výrobní řady závisejí na kritických surovinách, kdy by se výroba zastavila a co s tím.",
        call="Domluvit úvodní 30minutový hovor zdarma", sample="Ukázkové posouzení (PDF, 7 stran, anglicky)",
        cap="Ukázkové posouzení smyšleného výrobce dronů: Čína na 26 týdnů zastaví vývoz.",
        h_a="Se současnými zásobami se výroba zastaví v 6. týdnu.", h_b="Po našich doporučeních vydrží všech 26 týdnů.",
        bars=(("Motory", 23, "6. týden", "zásoba na 26 týdnů"), ("Baterie", 31, "8. týden", "druhý dodavatel"),
              ("Objektiv termokamery", 38, "10. týden", "skleněná náhrada"), ("Rádiový zesilovač", 100, "druhý zdroj", "druhý zdroj")),
        sw=("Současné zásoby", "Po našich doporučeních"),
        ways="Tři způsoby, jak ho využít.",
        free=("0 €", "", "Atlas", "Mapa a rychlá kontrola; s e-mailem navíc pondělní přehled a všechna živá data. Bez přihlášení.", "Otevřít atlas", "../?lang=cs"),
        mon=("390 € měsíčně", "", "Monitoring", "Nepřetržitě sledujeme suroviny, které si zvolíte. Upozornění pošleme ještě v den změny a každé pondělí osobní vydání s daty. Na jednu otázku měsíčně odpovíme do dvou pracovních dnů.", "Začít v atlasu", "../?lang=cs#teams"),
        rev=("Jeden hovor", "", "Posouzení připravenosti", "Vaše výrobní řada díl po dílu, s podklady pro vedení. Rozsah a cenu domluvíme na 30minutovém hovoru zdarma.", "Domluvit hovor"),
        small="Monitoring začíná e-mailem v atlasu; David se do jednoho pracovního dne ozve s ukázkovým upozorněním pro vaše suroviny.",
        run="Jak posouzení probíhá.",
        days=(("Den 1", "Úvodní 30minutový hovor zdarma: výrobní řada a lidé, kteří se zapojí."),
              ("Týden 1", "Dvě pracovní setkání s vaší konstrukcí a nákupem, při kterých díl po dílu vyplníme registr."),
              ("Týden 2", "Zátěžové testy proti vývozním kontrolám, úzkým místům a lokalitám."),
              ("Týden 3", "Zpráva a prezentace pro vedení. Registr zůstává vám.")),
        q="Otázky.",
        who=("Pro koho to je", '<ul class="plain"><li>Výrobci a dodavatelé munice, obrněných vozidel, dronů, optiky, radarů a elektroniky, jejichž díly závisejí na surovinách zpracovávaných převážně v Číně.</li><li>Kosmické firmy s galliem a germaniem v solárních článcích a elektronice.</li><li>Velké firmy, které mají podle článku 24 nařízení EU o kritických surovinách posuzovat svůj dodavatelský řetězec, a dodavatelé, na které se teď obracejí jejich hlavní zákazníci.</li></ul>'),
        data=("Co bude s našimi daty", "<p>Váš registr patří vám. Na požádání podepíšeme dohodu o mlčenlivosti, registr lze vyplnit přímo ve vašem prohlížeči, takže neopustí vaši firmu, a nic o vaší firmě nikdy nezveřejníme. Anonymizované souhrnné údaje použijeme jen s vaším písemným souhlasem.</p>"),
        legal=("Je to právní rada nebo certifikace?", "<p>Ne. Posouzení je nezávislá analýza rizik dodavatelského řetězce z veřejných dat a informací, které nám poskytnete. Slouží jako podklad pro dokumentaci podle nařízení o kritických surovinách, není ale právní radou ani certifikací; své právní povinnosti si ověřte s právníkem.</p>"),
        person=("Kdo za tím stojí", '<div class="person"><img src="../img/david-madali-founder.jpg" alt="David Madali" width="600" height="750" loading="lazy"><div><p><a href="https://madali.cz/"><b>David Madali</b></a>, AI humanista z Prahy, zakladatel <a href="https://bohemiadefense.com/cs/">Bohemia Defense</a> a autor OreOrbit. Jako analytika ho citovala čínská služba BBC News.</p></div></div>'),
    ),
}


def services_body(lang, subj):
    """Services (13 Dec 2026): the sample stress test is the picture, the rest is short."""
    t = SV[lang]
    s = e(subj)
    bars = "".join(
        '<li%s style="--a:%d%%"><span>%s</span><div class="sv-t"><i></i><em class="sv-a">%s</em><em class="sv-b">%s</em></div></li>'
        % (' class="sv-first"' if i == 0 else (' class="sv-full"' if w == 100 else ""), w, name, a, b)
        for i, (name, w, a, b) in enumerate(t["bars"]))
    way = lambda x, href: ('<div><p class="sv-big">%s</p><h3>%s</h3><p>%s</p><a href="%s">%s</a></div>' % (x[0], x[2], x[3], href, x[4]))
    return ('<div class="sv"><div class="sv-hero"><div><h1>%s</h1><p class="lede">%s</p>'
            '<p class="open"><a class="cta" href="%s">%s</a> &nbsp; <a href="../oreorbit-sample-assessment.pdf?v=2">%s</a></p></div>'
            '<figure class="sv-fig"><input type="radio" name="sv" id="sv-1" checked><input type="radio" name="sv" id="sv-2"><figcaption>%s</figcaption><p class="sv-head"><span class="sv-a">%s</span><span class="sv-b">%s</span></p>'
            '<ul>%s</ul><div class="sv-sw"><label for="sv-1">%s</label><label for="sv-2">%s</label></div></figure></div>'
            % (t["h1"], t["lede"], s, t["call"], t["sample"], t["cap"], t["h_a"], t["h_b"], bars, t["sw"][0], t["sw"][1])
            + '<section><h2>%s</h2><div class="sv-ways">%s%s%s</div><p class="small">%s</p></section>'
            % (t["ways"], way(t["free"], t["free"][5]), way(t["mon"], t["mon"][5]), way(t["rev"], s), t["small"])
            + '<section><h2>%s</h2><ul class="dates">%s</ul></section>'
            % (t["run"], "".join('<li><time>%s</time><span>%s</span></li>' % d for d in t["days"]))
            + '<section class="sv-q"><h2>%s</h2>%s</section></div>'
            % (t["q"], "".join('<details><summary>%s</summary>%s</details>' % t[k] for k in ("who", "data", "legal", "person"))))


def services_page(cfg, today):
    path = "p/services.html"
    title = "Raw materials risk review for defence and space"
    desc = "Know which of your products stop when a border closes. Free atlas, monitoring of your minerals, and a two-to-three-week readiness review of one product line, by Bohemia Defense with OreOrbit data."
    mail = cfg.get("contactEmail") or "david@madali.cz"
    subj = cfg.get("bookingUrl") or ("mailto:%s?subject=%s" % (mail, "Intro%20call%20about%20a%20raw%20materials%20review"))
    body = services_body("en", subj)
    ld = [{"@type": "Service", "@id": BASE + path + "#service", "name": "Critical raw materials supply-chain risk review", "serviceType": "Supply-chain risk assessment",
           "description": desc, "provider": {"@id": ORG["@id"]}, "areaServed": "Europe", "url": BASE + path,
           "offers": [{"@type": "Offer", "name": "OreOrbit atlas and Monday brief", "price": "0", "priceCurrency": "EUR"},
                      {"@type": "Offer", "name": "Monitoring of your minerals", "price": "390", "priceCurrency": "EUR", "priceSpecification": {"@type": "UnitPriceSpecification", "price": 390, "priceCurrency": "EUR", "unitText": "month"}},
                      {"@type": "Offer", "name": "Readiness review, one product line", "description": "Scope and price agreed in a free 30-minute intro call"}]}]
    return path, page(path, title, desc, body, ld, today, [("Atlas", ""), ("Services", path)], alt="p/services-cs.html")


INDEX_MINERALS = ("ree", "ti", "w", "sb", "mg", "mn", "ga", "ge", "li", "co", "ni", "gr")   # v4 (22 Nov 2026): all twelve
INDEX_TEN = ("ree", "ti", "w", "sb", "ga", "ge", "li", "co", "ni", "gr")   # the original ten, kept as a check series
INDEX_MIN_N = 10            # a month needs shares for at least this many index minerals
INDEX_VERSION = 4


INDEX_WINDOW = 3            # every mineral adds up at least the latest three months (v2, Nov 2026)
INDEX_MIN_EUR = 10_000_000  # v3: a mineral's window grows month by month until its extra-EU imports reach this value...
INDEX_MAX_WINDOW = 12       # ...or twelve months, so one delivery cannot swing a thin market
INDEX_V2_FROM = "November 2026"
INDEX_V3_FROM = "21 November 2026"
INDEX_V4_FROM = "22 November 2026"
# v3 (21 Nov 2026): the products counted for each index mineral, from the atlas trade table ("materials") and the extra
# index products the robot stores under "basket". Titanium ores (261400) feed the atlas card but not the index:
# most titanium ore goes into white pigment, not metal.
INDEX_BASKET = {"ree": ("850511", "284690", "280530"), "ti": ("810820", "810890"),
                "w": ("810194", "261100", "284180", "28499030", "810110", "810199", "28259040"),
                "sb": ("811010", "282580"), "ga": ("81129289",), "ge": ("81129295",), "li": ("283691", "282520"),
                "co": ("810520", "282200"), "ni": ("750210", "750110", "750220"), "gr": ("380110", "250410"),
                "mg": ("810411", "810419"), "mn": ("811100", "260200")}   # v4: unwrought magnesium; manganese metal and ore
INDEX_CHANGELOG = [("22 November 2026", "Version 4: magnesium and manganese join the index, so it covers all twelve minerals OreOrbit tracks. The whole series back to January 2022 was recomputed; the average of the original ten stays as a check."),
                   ("22 November 2026", "No change to the numbers. The page now states what the index leaves out, and flags any month where the equal-weighted, tonnes and value-weighted versions move in opposite directions against a year earlier."),
                   ("21 November 2026", "Version 3: wider product basket (tungsten APT, carbide, powder, oxides and articles; wrought titanium; nickel alloys), a window that grows from three to up to twelve months until a mineral reaches EUR 10 million of imports, monthly history from January 2022, first-published values kept next to revisions, a tonnes and a value-weighted check, supplier concentration and a CSV download."),
                   ("November 2026", "Version 2: three months added up per mineral instead of a single month; top three suppliers per mineral."),
                   ("2026", "Version 1: a single month per mineral, equal weight across the ten index minerals.")]
INDEX_CHANGELOG_CS = [("22. listopadu 2026", "Verze 4: do indexu přibyl hořčík a mangan, takže pokrývá všech dvanáct surovin, které OreOrbit sleduje. Celá řada od ledna 2022 je přepočítaná; průměr původních deseti zůstává jako kontrola."),
                      ("22. listopadu 2026", "Čísla beze změny. Stránka nově říká, co index nezahrnuje, a upozorní na každý měsíc, kdy se verze se stejnými vahami, podle tun a vážená hodnotou pohnou meziročně opačným směrem."),
                      ("21. listopadu 2026", "Verze 3: širší koš produktů (u wolframu parawolframan amonný, karbid, prášek, oxidy a výrobky, tvářený titan, slitiny niklu), okno, které se prodlužuje ze tří až na dvanáct měsíců, dokud dovoz suroviny nedosáhne 10 mil. €, měsíční řada od ledna 2022, první zveřejněné hodnoty vedle revizí, kontrola podle tun a podle hodnoty, koncentrace dodavatelů a soubor CSV."),
                      ("listopad 2026", "Verze 2: tři měsíce sečtené pro každou surovinu místo jediného měsíce; tři největší dodavatelé každé suroviny."),
                      ("2026", "Verze 1: jediný měsíc pro každou surovinu, stejná váha pro deset surovin indexu.")]
CC_EN = {"AR": "Argentina", "AU": "Australia", "BA": "Bosnia and Herzegovina", "BI": "Burundi", "BO": "Bolivia", "BR": "Brazil", "CA": "Canada", "CD": "DR Congo",
         "CH": "Switzerland", "CL": "Chile", "CN": "China", "GA": "Gabon", "GB": "United Kingdom", "GH": "Ghana", "HK": "Hong Kong", "ID": "Indonesia", "IL": "Israel",
         "IN": "India", "JP": "Japan", "KR": "South Korea", "KZ": "Kazakhstan", "MA": "Morocco", "MG": "Madagascar", "MM": "Myanmar", "MN": "Mongolia", "MX": "Mexico",
         "MY": "Malaysia", "MZ": "Mozambique", "NO": "Norway", "PH": "Philippines", "RU": "Russia", "RW": "Rwanda", "SA": "Saudi Arabia", "SL": "Sierra Leone",
         "TH": "Thailand", "TJ": "Tajikistan", "TR": "Turkey", "TW": "Taiwan", "UA": "Ukraine", "US": "United States", "VN": "Vietnam", "ZA": "South Africa",
         "AE": "United Arab Emirates", "SG": "Singapore", "RS": "Serbia", "XS": "Serbia", "PE": "Peru", "UZ": "Uzbekistan", "ZM": "Zambia", "EG": "Egypt", "NG": "Nigeria"}
CC_CS = {"AR": "Argentina", "AU": "Austrálie", "BA": "Bosna a Hercegovina", "BI": "Burundi", "BO": "Bolívie", "BR": "Brazílie", "CA": "Kanada", "CD": "DR Kongo",
         "CH": "Švýcarsko", "CL": "Chile", "CN": "Čína", "GA": "Gabon", "GB": "Spojené království", "GH": "Ghana", "HK": "Hongkong", "ID": "Indonésie", "IL": "Izrael",
         "IN": "Indie", "JP": "Japonsko", "KR": "Jižní Korea", "KZ": "Kazachstán", "MA": "Maroko", "MG": "Madagaskar", "MM": "Myanmar", "MN": "Mongolsko", "MX": "Mexiko",
         "MY": "Malajsie", "MZ": "Mosambik", "NO": "Norsko", "PH": "Filipíny", "RU": "Rusko", "RW": "Rwanda", "SA": "Saúdská Arábie", "SL": "Sierra Leone",
         "TH": "Thajsko", "TJ": "Tádžikistán", "TR": "Turecko", "TW": "Tchaj-wan", "UA": "Ukrajina", "US": "USA", "VN": "Vietnam", "ZA": "Jihoafrická republika",
         "AE": "SAE", "SG": "Singapur", "RS": "Srbsko", "XS": "Srbsko", "PE": "Peru", "UZ": "Uzbekistán", "ZM": "Zambie", "EG": "Egypt", "NG": "Nigérie"}


def _trade_months(trade):
    """{month: {material: [china, extra-EU, {partner: value} or None, china tonnes, extra-EU tonnes]}}, the products of a
    material added up: INDEX_BASKET for the index minerals (from both "materials" and "basket"), every tracked product
    for the others. The partner breakdown is None for a material until every one of its products carries monthly["by"]."""
    t = trade or {}
    rows_by = {}
    for tab in ("materials", "basket"):
        for m, rows in (t.get(tab) or {}).items():
            for r in rows or []:
                code = str(r.get("code") or "")
                if m in INDEX_BASKET and code not in INDEX_BASKET[m]:
                    continue
                if m not in INDEX_BASKET and tab != "materials":
                    continue
                have = rows_by.setdefault(m, {})
                if code and code in have:
                    continue
                have[code or str(len(have))] = r
    per = {}
    for m, by_code in rows_by.items():
        rows = list(by_code.values())
        has_by = all((r.get("monthly") or {}).get("by") is not None for r in rows)
        for r in rows:
            mo = r.get("monthly") or {}
            frm, cn, ext, by = mo.get("from"), mo.get("cn") or [], mo.get("ext") or [], mo.get("by") or {}
            cn_t, ext_t = mo.get("cn_t"), mo.get("ext_t")
            if not frm:
                continue
            y0, m0 = int(frm[:4]), int(frm[5:7])
            for i in range(min(len(cn), len(ext))):
                k = "%04d-%02d" % (y0 + (m0 - 1 + i) // 12, (m0 - 1 + i) % 12 + 1)
                a = per.setdefault(k, {}).setdefault(m, [0.0, 0.0, {} if has_by else None, 0.0, 0.0])
                a[0] += float(cn[i] or 0)
                a[1] += float(ext[i] or 0)
                if a[3] is not None and cn_t is not None and ext_t is not None and i < min(len(cn_t), len(ext_t)):
                    a[3] += float(cn_t[i] or 0)
                    a[4] += float(ext_t[i] or 0)
                else:
                    a[3] = a[4] = None      # tonnes only where every product carries them
                if a[2] is not None:
                    for pt, vals in by.items():
                        if i < len(vals):
                            a[2][pt] = a[2].get(pt, 0.0) + float(vals[i] or 0)
    return per


def dependency_series(trade):
    """The OreOrbit Dependency Index (version 4, from 22 November 2026), month by month.

    For each of the twelve index minerals (INDEX_MINERALS), China's share of the value of EU imports from outside the EU of the products in
    INDEX_BASKET, over a window that ends with the month: at least three months, extended one month at a time (up to
    twelve) until the mineral's extra-EU imports reach INDEX_MIN_EUR, so a thin market is measured over enough deliveries.
    The index is the plain average of the twelve shares. A record is keyed by the last month of its window.

    Per record: "value", "n", "over50", "per" (shares), "win" (window length per mineral), "eur" (extra-EU value in the window), "thin" (index minerals whose window had to grow), "from" (start of
    the three-month window), "t_value" (the same index by tonnes) and "w_value" (shares weighted by import value) as
    checks, "tper" (China's share by tonnes per mineral, where every month has
    quantities), "m1"/"per1" (the single month of version 1), "top" (three biggest suppliers in the window), "ten_value"
    (the average of the original ten, a check) and "extra" (any tracked mineral outside INDEX_MINERALS)."""
    per = _trade_months(trade)
    ks = sorted(per)
    mats = sorted({m for k in ks for m in per[k]})
    out = []
    for j, k in enumerate(ks):
        one = {m: v[0] / v[1] for m, v in per[k].items() if v[1] > 0 and m in INDEX_MINERALS}
        m1 = sum(one.values()) / len(one) if len(one) >= INDEX_MIN_N else None
        if j < INDEX_WINDOW - 1 or ks[j - INDEX_WINDOW + 1] != _month_add(k, 1 - INDEX_WINDOW):
            continue
        tot, wins = {}, {}
        for m in mats:
            t, n = [0.0, 0.0, {}, 0.0, 0.0], 0
            for w in range(j, max(-1, j - INDEX_MAX_WINDOW), -1):
                if ks[w] != _month_add(k, w - j):
                    break                                   # a gap in the data ends the window
                a = per[ks[w]].get(m)
                if a:
                    t[0] += a[0]
                    t[1] += a[1]
                    if t[2] is not None and a[2] is not None:
                        for pt, v in a[2].items():
                            t[2][pt] = t[2].get(pt, 0.0) + v
                    else:
                        t[2] = None
                    if t[3] is not None and a[3] is not None:
                        t[3] += a[3]
                        t[4] += a[4]
                    else:
                        t[3] = None
                n += 1
                if n >= INDEX_WINDOW and t[1] >= INDEX_MIN_EUR:
                    break
            if n >= INDEX_WINDOW and t[1] > 0:
                tot[m], wins[m] = t, n
        every = {m: t[0] / t[1] for m, t in tot.items()}
        shares = {m: x for m, x in every.items() if m in INDEX_MINERALS}
        extra = {m: x for m, x in every.items() if m not in INDEX_MINERALS}  # a mineral added later, until it joins the index
        if len(shares) < INDEX_MIN_N:
            continue
        ten = [x for m, x in shares.items() if m in INDEX_TEN]
        tall = {m: t[3] / t[4] for m, t in tot.items() if t[3] is not None and t[4]}
        tsh = {m: x for m, x in tall.items() if m in shares}
        top = {m: [[pt, v / t[1]] for pt, v in sorted(t[2].items(), key=lambda kv: -kv[1])[:3] if v > 0]
               for m, t in tot.items() if t[2]}
        out.append({"month": k, "from": _month_add(k, 1 - INDEX_WINDOW), "value": sum(shares.values()) / len(shares), "n": len(shares),
                    "over50": sum(1 for x in shares.values() if x > 0.5), "per": shares, "win": wins,
                    "eur": {m: round(t[1]) for m, t in tot.items()},
                    "thin": sorted(m for m in shares if wins[m] > INDEX_WINDOW),
                    "t_value": (sum(tsh.values()) / len(tsh)) if len(tsh) == len(shares) else None,
                    "w_value": sum(shares[m] * tot[m][1] for m in shares) / sum(tot[m][1] for m in shares),
                    "tper": tall, "m1": m1, "per1": one, "ten_value": (sum(ten) / len(ten)) if len(ten) >= 8 else None, **({"top": top} if top else {}), **({"extra": extra} if extra else {})})
    return out


def concentration(trade, month, months=12):
    """Supplier concentration per mineral over the twelve months to `month`: the biggest supplier and its share, the top
    three together, the Herfindahl-Hirschman index (0-10 000, from the eight biggest suppliers of each product, so a
    slight underestimate) and China plus Russia together. {m: {...}}, only minerals with a partner breakdown."""
    per = _trade_months(trade)
    want = [_month_add(month, -i) for i in range(months)]
    out = {}
    for m in sorted({m for k in want for m in per.get(k, {})}):
        by, tot, cn, ok = {}, 0.0, 0.0, True
        for k in want:
            a = per.get(k, {}).get(m)
            if not a:
                continue
            if a[2] is None:
                ok = False
                break
            tot += a[1]
            cn += a[0]
            for pt, v in a[2].items():
                by[pt] = by.get(pt, 0.0) + v
        if not ok or tot <= 0 or not by:
            continue
        by["CN"] = max(by.get("CN", 0.0), cn)
        rank = sorted(by.items(), key=lambda kv: -kv[1])
        out[m] = {"top": [rank[0][0], rank[0][1] / tot], "top3": sum(v for _, v in rank[:3]) / tot,
                  "hhi": round(sum((v / tot) ** 2 for v in by.values()) * 10000),
                  "cnru": (by.get("CN", 0.0) + by.get("RU", 0.0)) / tot, "eur": round(tot)}
    return out


def drivers(rec, before):
    """What moved the index against an earlier record: each index mineral's change in share divided by the number of
    minerals, so the contributions add up to the change of the index. [(m, points)], biggest first."""
    if not rec or not before:
        return []
    both = [m for m in rec["per"] if m in (before.get("per") or {})]
    if not both:
        return []
    return sorted(((m, 100 * (rec["per"][m] - before["per"][m]) / len(rec["per"])) for m in both), key=lambda t: -abs(t[1]))


def vintages(series, prev, today):
    """The record kept in live-data/live/depindex.json: every month with its current value and the value first
    published for it, so later revisions (new Eurostat data, a longer window) stay visible."""
    same = isinstance(prev, dict) and prev.get("version") == INDEX_VERSION    # a new version starts its own first-published values
    old = {r.get("month"): r for r in ((prev if same else {}).get("series") or []) if isinstance(r, dict) and r.get("month")}
    rows = []
    for x in series:
        o = old.get(x["month"]) or {}
        first = o.get("first") if isinstance(o.get("first"), (int, float)) else round(x["value"], 4)
        rows.append({"month": x["month"], "value": round(x["value"], 4), "first": first, "first_at": o.get("first_at") or today,
                     "t": None if x.get("t_value") is None else round(x["t_value"], 4), "w": round(x["w_value"], 4),
                     "ten": None if x.get("ten_value") is None else round(x["ten_value"], 4),
                     "per": {m: round(v, 4) for m, v in x["per"].items()}, "win": x["win"]})
    return {"version": INDEX_VERSION, "updated": today, "series": rows}


def revision(live, month):
    """(first published value, date) for a month when it differs from today's by more than half a point, else None."""
    dep = (live or {}).get("depindex") or {}
    if dep.get("version") != INDEX_VERSION:
        return None
    for r in dep.get("series") or []:
        if isinstance(r, dict) and r.get("month") == month and isinstance(r.get("first"), (int, float)) and isinstance(r.get("value"), (int, float)):
            if abs(r["first"] - r["value"]) > 0.005:
                return r["first"], r.get("first_at")
    return None


def index_csv(series, live):
    """p/dependency-index.csv: one row per month, plain numbers, no formulas."""
    dep = (live or {}).get("depindex") or {}
    first = {r.get("month"): r for r in (dep.get("series") or []) if isinstance(r, dict)} if dep.get("version") == INDEX_VERSION else {}
    head = ["month", "window_from", "index_pct", "first_published_pct", "by_tonnes_pct", "value_weighted_pct", "original_ten_pct", "minerals_over_50pct"]
    head += ["%s_china_pct" % m for m in INDEX_MINERALS] + ["%s_window_months" % m for m in INDEX_MINERALS] + ["%s_extra_eu_eur" % m for m in INDEX_MINERALS]
    lines = [",".join(head)]
    f = lambda v: "" if v is None else ("%.1f" % (v * 100))
    for x in series:
        fp = (first.get(x["month"]) or {}).get("first")
        row = [x["month"], x["from"], f(x["value"]), f(fp if isinstance(fp, (int, float)) else x["value"]), f(x.get("t_value")), f(x.get("w_value")), f(x.get("ten_value")), str(x["over50"])]
        row += [f(x["per"].get(m)) for m in INDEX_MINERALS] + [str(x["win"].get(m, "")) for m in INDEX_MINERALS] + [str(x["eur"].get(m, "")) for m in INDEX_MINERALS]
        lines.append(",".join(row))
    return "\n".join(lines) + "\n"


def _month_add(k, n):
    i = int(k[:4]) * 12 + int(k[5:7]) - 1 + n
    return "%04d-%02d" % (i // 12, i % 12 + 1)


def year_ago(series, rec):
    k = _month_add(rec["month"], -12)
    return next((x for x in series if x["month"] == k), None)


def suppliers(trade, rec, m):
    """The three biggest extra-EU suppliers of material m with their share of import value, and the period they cover:
    the index window once the robot stores partners per month, else the latest full year (annual Comext data)."""
    if (rec.get("top") or {}).get(m):
        return rec["top"][m], None
    rows = ((trade or {}).get("materials") or {}).get(m) or []
    yrs = [set((r.get("years") or {}).keys()) for r in rows]
    common = sorted(set.intersection(*yrs)) if yrs else []
    if not common:
        return [], None
    y = common[-1]
    by, tot = {}, 0.0
    for r in rows:
        yr = r["years"][y]
        tot += float(yr.get("eur") or 0)
        for pt, v in yr.get("top") or []:
            by[pt] = by.get(pt, 0.0) + float(v or 0)
    if not tot:
        return [], None
    return [[pt, v / tot] for pt, v in sorted(by.items(), key=lambda kv: -kv[1])[:3]], y


def months_txt(n, cs=False, short=False):
    """'three months' / '12 months'; Czech 'tři měsíce' / '12 měsíců'."""
    if cs:
        return ({2: "dva měsíce", 3: "tři měsíce", 4: "čtyři měsíce"}.get(n) or ("%d měsíců" % n)) if not short else ("%d %s" % (n, "měsíce" if 2 <= n <= 4 else "měsíců"))
    return ("%d months" % n) if short or n > 9 else ["", "one month", "two months", "three months", "four months", "five months", "six months", "seven months", "eight months", "nine months"][n] if n >= 1 else ""


def window_txt(rec, cs=False, m=None, short=False):
    """'three months to September 2026' / 'tři měsíce do září 2026' (Czech genitive); with m, that mineral's own window."""
    mi, y = int(rec["month"][5:7]) - 1, rec["month"][:4]
    n = int((rec.get("win") or {}).get(m) or INDEX_WINDOW) if m else INDEX_WINDOW
    return ("%s do %s %s" % (months_txt(n, True, short), MON_CS[mi], y)) if cs else ("%s to %s %s" % (months_txt(n, False, short), MONTH[mi], y))


def window_plain(rec, cs=False):
    """'July to September 2026' / 'červenec až září 2026': the index window as plain months, for headings."""
    y, m = int(rec["month"][:4]), int(rec["month"][5:7])
    sy, sm = (y, m - INDEX_WINDOW + 1) if m - INDEX_WINDOW + 1 >= 1 else (y - 1, m - INDEX_WINDOW + 13)
    if cs:
        a = MONTH_CS_NOM[sm - 1] + ("" if sy == y else " %d" % sy)
        return "%s až %s %d" % (a, MONTH_CS_NOM[m - 1], y)
    a = MONTH[sm - 1] + ("" if sy == y else " %d" % sy)
    return "%s to %s %d" % (a, MONTH[m - 1], y)


YTD_MIN_MONTHS = 3          # fewer months than this and the mover card is skipped (January alone is one month)
YTD_MIN_EUR = 2_000_000     # each period needs at least this much extra-EU import value, or the share is too thin to compare


def ytd_shares(trade, last):
    """China's share of extra-EU import value per material, January..last month of this year against the same months
    a year earlier, all tracked products of a material added up. Returns ((year, months), {m: (share_before, share_now)})."""
    y, n = int(last[:4]), int(last[5:7])
    if n < YTD_MIN_MONTHS:
        return None
    want = {"%04d-%02d" % (yy, i): yy for yy in (y - 1, y) for i in range(1, n + 1)}
    tot = {}
    for m, rows in ((trade or {}).get("materials") or {}).items():
        for r in rows:
            mo = r.get("monthly") or {}
            frm, cn, ext = mo.get("from"), mo.get("cn") or [], mo.get("ext") or []
            if not frm:
                continue
            y0, m0 = int(frm[:4]), int(frm[5:7])
            for i in range(min(len(cn), len(ext))):
                k = "%04d-%02d" % (y0 + (m0 - 1 + i) // 12, (m0 - 1 + i) % 12 + 1)
                if k in want:
                    t = tot.setdefault(m, {}).setdefault(want[k], [0.0, 0.0, set()])
                    t[0] += float(cn[i] or 0)
                    t[1] += float(ext[i] or 0)
                    t[2].add(k)
    out = {}
    for m, by in tot.items():
        a, b = by.get(y - 1), by.get(y)
        if a and b and len(a[2]) == n and len(b[2]) == n and min(a[1], b[1]) >= YTD_MIN_EUR:
            out[m] = (a[0] / a[1], b[0] / b[1])
    return ((y, n), out) if out else None


def month_txt(k):
    return "%s %s" % (MONTH[int(k[5:7]) - 1], k[:4])


def index_chart(series, single=False):
    """The index month by month; with single=True also a faint dotted line of the single months (version 1), for the method pages."""
    n = len(series)
    if n < 2:
        return ""
    W, H, top, left = 640, 220, 14, 34
    vals = [x["value"] * 100 for x in series]
    ones = [(i, x["m1"] * 100) for i, x in enumerate(series) if single and x.get("m1") is not None]
    every = vals + [v for _, v in ones]
    lo, hi = max(0, min(every) - 10), min(100, max(every) + 10)
    X = lambda i: left + (W - left - 10) * i / (n - 1)
    Y = lambda v: top + (H - top - 26) * (1 - (v - lo) / (hi - lo or 1))
    out = ['<svg class="chart" viewBox="0 0 %d %d" role="img" aria-label="OreOrbit Dependency Index by month" data-name="oreorbit-dependency-index">' % (W, H)]
    for g in range(int(lo // 10 * 10 + 10), int(hi) + 1, 10):
        out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="rgba(236,238,233,.08)"/><text x="0" y="%.1f" class="c-x">%d%%</text>' % (left, W - 10, Y(g), Y(g), Y(g) + 4, g))
    if len(ones) > 1:
        out.append('<polyline points="%s" fill="none" stroke="rgba(236,238,233,.38)" stroke-width="1.5" stroke-dasharray="2 4" stroke-linecap="round" stroke-linejoin="round"/>'
                   % " ".join("%.1f,%.1f" % (X(i), Y(v)) for i, v in ones))
    pts = " ".join("%.1f,%.1f" % (X(i), Y(v)) for i, v in enumerate(vals))
    out.append('<polyline points="%s" fill="none" stroke="#3ddc97" stroke-width="2.5" stroke-linejoin="round"/>' % pts)
    out.append('<circle cx="%.1f" cy="%.1f" r="5" fill="#3ddc97"/>' % (X(n - 1), Y(vals[-1])))
    for i, x in enumerate(series):
        if x["month"].endswith("-01") or i == n - 1:
            out.append('<text x="%.1f" y="%d" class="c-x"%s>%s</text>' % (X(i) if i == n - 1 else X(i) - 14, H - 6, ' text-anchor="end"' if i == n - 1 else "", e(MON[int(x["month"][5:7]) - 1] + " " + x["month"][2:4])))
    out.append("</svg>")
    return "".join(out)


def _eur_txt(v, cs=False):
    m = v / 1e6
    s = ("%.1f" % m) if m < 10 else ("%d" % round(m))
    return ("%s mil. €" % s.replace(".", ",")) if cs else ("€%sm" % s)


def _max_swing(series):
    """The biggest jump of the single-month figure from one month to the next, in points (why version 2 exists)."""
    m1 = [round(x["m1"] * 100) for x in series if x.get("m1") is not None]
    return max((abs(b - a) for a, b in zip(m1, m1[1:])), default=0)


def _supplier_rows(trade, last, names, cs=False):
    """Rows of the 'who supplies the EU' table (index minerals by China's share, then the ones outside the index) and the annual year if any row fell back to it."""
    order = [m for m, _ in sorted(last["per"].items(), key=lambda kv: -kv[1])] + [m for m, _ in sorted((last.get("extra") or {}).items(), key=lambda kv: -kv[1])]
    cc = CC_CS if cs else CC_EN
    rows, years = [], set()
    for m in order:
        top, yr = suppliers(trade, last, m)
        if not top:
            continue
        if yr:
            years.add(yr)
        who = ", ".join("%s %d%s%%" % (e(cc.get(pt, pt)), round(sh * 100), " " if cs else "") for pt, sh in top)
        out_tag = (' <span class="small">(mimo index)</span>' if cs else ' <span class="small">(outside the index)</span>') if m not in last["per"] else ""
        wn = int((last.get("win") or {}).get(m) or INDEX_WINDOW)
        thin = (' <span class="small">· %s</span>' % months_txt(wn, cs, short=True)) if wn > INDEX_WINDOW else ""
        rows.append('<tr><td><i style="background:%s"></i>%s%s</td><td>%s</td><td>%s%s</td></tr>' % (
            COL.get(m, "#eee"), e(MAT_CS.get(m, m) if cs else names.get(m, m)), out_tag, who, e(_eur_txt(last["eur"].get(m, 0), cs)), thin))
    return "".join(rows), (max(years) if years else None)


def _swing_stats(series):
    """(largest move of the index from one month to the next, the move nine months in ten stay under), in points."""
    d = sorted(abs(b["value"] - a["value"]) * 100 for a, b in zip(series, series[1:]) if b["month"] == _month_add(a["month"], 1))
    if not d:
        return 0.0, 0.0
    return d[-1], d[min(len(d) - 1, int(0.9 * len(d)))]


def _pts(x, cs=False):
    s = ("%+.1f" % x).replace("-", "\u2212")
    return s.replace(".", ",") if cs else s


def _drivers_txt(rec, before, names, cs=False):
    """'gallium −5.1 points, lithium +1.5, germanium +1.1' against a year earlier, or ''."""
    dr = [(m, c) for m, c in drivers(rec, before) if abs(c) >= 0.1][:3]
    if not dr:
        return ""
    nm = (lambda m: MAT_CS.get(m, m).lower()) if cs else (lambda m: names.get(m, m).lower() if m != "ree" else "rare earths")
    first = "%s %s %s" % (nm(dr[0][0]), _pts(dr[0][1], cs), "bodu" if cs else ("point" if abs(dr[0][1]) == 1 else "points"))
    rest = ["%s %s" % (nm(m), _pts(c, cs)) for m, c in dr[1:]]
    return ", ".join([first] + rest)


def _disagree_txt(last, before, names, cs=False):
    """When the equal-weighted, tonnes and value-weighted versions move in opposite directions against a year earlier:
    a warning sentence naming the mineral behind the equal-weighted move, else ''."""
    if not before:
        return ""
    pts = lambda a, b: None if a is None or b is None else round(a * 100) - round(b * 100)
    ver = [("eq", pts(last.get("value"), before.get("value"))), ("t", pts(last.get("t_value"), before.get("t_value"))),
           ("w", pts(last.get("w_value"), before.get("w_value")))]
    ver = [(k, d) for k, d in ver if d is not None]
    if not (any(d > 0 for _, d in ver) and any(d < 0 for _, d in ver)):
        return ""
    lab = {"eq": "stejné váhy", "t": "podle tun", "w": "váženo hodnotou"} if cs else {"eq": "equal weight", "t": "by tonnes", "w": "value-weighted"}
    unit = (lambda d: "%+d b." % d) if cs else (lambda d: "%+d pts" % d)
    parts = ", ".join("%s %s" % (lab[k], unit(d).replace("-", "\u2212")) for k, d in ver)
    dr = [m for m, c in drivers(last, before) if abs(c) >= 0.1][:1]
    who = ""
    if dr:
        nm = MAT_CS.get(dr[0], dr[0]).lower() if cs else (names.get(dr[0], dr[0]).lower() if dr[0] != "ree" else "rare earths")
        who = (" Pohyb indexu táhne hlavně %s, takže změnu nečtěte jako celkový trend." % nm) if cs else (" The move in the index comes mostly from %s, so do not read it as a general trend." % nm)
    return (("Jednotlivé verze výpočtu se meziročně liší i směrem (%s).%s" % (parts, who)) if cs
            else ("The versions disagree on the direction against a year earlier: %s.%s" % (parts, who)))


def _conc_rows(conc, last, names, cs=False):
    cc = CC_CS if cs else CC_EN
    order = [m for m in sorted(conc, key=lambda m: -conc[m]["top"][1]) if m in last["per"] or m in (last.get("extra") or {})]
    rows = []
    for m in order:
        c = conc[m]
        big = c["top"][1] > 0.65
        pc = lambda x: ("%d %%" if cs else "%d%%") % round(x * 100)
        who = "%s %s" % (e(cc.get(c["top"][0], c["top"][0])), pc(c["top"][1]))
        hhi = ("{:,}".format(c["hhi"])).replace(",", "\u00a0" if cs else ",")
        out_tag = (' <span class="small">(mimo index)</span>' if cs else ' <span class="small">(outside the index)</span>') if m not in last["per"] else ""
        rows.append('<tr><td><i style="background:%s"></i>%s%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            COL.get(m, "#eee"), e(MAT_CS.get(m, m) if cs else names.get(m, m)), out_tag, ("<b>%s</b>" % who) if big else who, pc(c["top3"]), hhi, pc(c["cnru"])))
    return "".join(rows)


def _changelog(cs=False):
    return "".join("<li><b>%s</b> · %s</li>" % (e(d), e(t)) for d, t in (INDEX_CHANGELOG_CS if cs else INDEX_CHANGELOG))


MON_CS_SHORT = ["led", "úno", "bře", "dub", "kvě", "čvn", "čvc", "srp", "zář", "říj", "lis", "pro"]


def _ix_names(ref, cs=False):
    if cs:
        return {m: MAT_CS.get(m, m) for m in INDEX_MINERALS}
    return {m: ((ref["materials"].get(m) or {}).get("info") or {}).get("name", m) for m in INDEX_MINERALS}


def _ix_list(ref, cs=False):
    """'rare earths, titanium, …, cobalt, nickel and graphite' in index order."""
    nm = [x.lower() for x in _ix_names(ref, cs).values()]
    return "%s %s %s" % (", ".join(nm[:-1]), "a" if cs else "and", nm[-1])


def _ix_data(series, names, cs=False):
    """JSON for the interactive chart in library.js: months, the index, single months and each mineral's own China share, in %."""
    pc = lambda x: None if x is None else round(x * 100, 1)
    d = {"m": [x["month"] for x in series], "v": [pc(x["value"]) for x in series], "m1": [pc(x.get("m1")) for x in series],
         "per": {m: [pc((x.get("per") or {}).get(m)) for x in series] for m in INDEX_MINERALS},
         "nm": {m: names.get(m, m) for m in INDEX_MINERALS}, "col": {m: COL.get(m, "#eceee9") for m in INDEX_MINERALS},
         "mon": MONTH_CS_NOM if cs else MONTH, "ms": MON_CS_SHORT if cs else MON, "lang": "cs" if cs else "en"}
    return e(json.dumps(d, separators=(",", ":"), ensure_ascii=False))


def _ix_hero(v, yago, cs=False):
    """Second top figure: the change against a year earlier, with an arrow."""
    if not yago:
        return ""
    yv = round(yago["value"] * 100)
    d = v - yv
    arrow = "▲" if d > 0 else "▼" if d < 0 else "="
    if cs:
        return '<div><dt>%s %d %s</dt><dd>proti stejnému období před rokem (%d %%)</dd></div>' % (arrow, abs(d), _body_cs(abs(d)), yv)
    return '<div><dt>%s %d %s</dt><dd>against a year earlier (%d%%)</dd></div>' % (arrow, abs(d), "point" if abs(d) == 1 else "points", yv)


def _ix_qas(ref, last, yago, win, cs=False):
    """Visible questions and answers on the index page, also sent as FAQPage structured data."""
    v = round(last["value"] * 100)
    yv = round(yago["value"] * 100) if yago else None
    nm = _ix_names(ref, cs)
    top = sorted(last["per"].items(), key=lambda kv: -kv[1])[:3]
    c = counts(ref)
    if cs:
        tops = ", ".join("%s %d %%" % (nm.get(m, m).lower(), round(x * 100)) for m, x in top)
        return [
            ("Co je Index závislosti OreOrbit?",
             "Měsíční číslo, které říká, kolik z toho, co EU dováží ze zemí mimo EU u dvanácti kritických surovin pro obranu, pochází z Číny. "
             "Za %s to bylo %d %%. Vydává ho Bohemia Defense z celních dat Eurostatu." % (win, v)),
            ("Jak moc je EU závislá na Číně u kritických surovin?",
             "Za %s dodala Čína v průměru %d %% hodnoty dovozu do EU ze zemí mimo EU u dvanácti sledovaných surovin%s. "
             "Víc než polovinu dodala u %d z %d surovin; nejvíc: %s." % (win, v, (", před rokem %d %%" % yv) if yv is not None else "", last["over50"], last["n"], tops)),
            ("Proč je číslo nižší než podíl Číny na světové těžbě?",
             "Index sleduje celní původ toho, co do EU skutečně dorazí. Surovina rafinovaná ve Vietnamu, Turecku, Norsku nebo Indonésii se počítá těmto zemím, i když ruda nebo majitel závodu jsou čínští. "
             "Podíl Číny na světové těžbě a rafinaci je proto u většiny těchto surovin vyšší."),
            ("Které suroviny index zahrnuje?",
             "%s. Každá má stejnou váhu, takže malý, ale kritický trh jako gallium váží stejně jako lithium. Hotové výrobky jako motory, baterie a elektronika v indexu nejsou." % _ix_list(ref, True).capitalize()),
            ("Jak často se index obnovuje a odkud jsou data?",
             "Každý měsíc, jakmile Eurostat zveřejní nová celní data (Comext), obvykle zhruba šest týdnů po konci měsíce. Celá měsíční řada od ledna 2022 je zdarma ke stažení jako CSV."),
            ("Mohu index citovat nebo převzít graf?",
             "Ano. Uveďte „Index závislosti OreOrbit (Bohemia Defense)“ a odkaz na tuto stránku."),
            ("Kde uvidím celý dodavatelský řetězec?",
             "Živý atlas OreOrbit ukazuje u stejných %s surovin %d lokalit a %d obchodních tras a to, kdo ovládá těžbu, rafinaci a díly." % (w_cs(c["minerals"], True), c["sites"], c["routes"]))]
    tops = ", ".join("%s %d%%" % (nm.get(m, m).lower(), round(x * 100)) for m, x in top)
    return [
        ("What is the OreOrbit Dependency Index?",
         "A monthly number that shows how much of what the EU imports from outside the EU in twelve critical minerals for defence comes from China. "
         "In the %s it was %d%%. It is published by Bohemia Defense from Eurostat customs data." % (win, v)),
        ("How dependent is the EU on China for critical minerals?",
         "In the %s, China supplied on average %d%% of the value of the EU's imports from outside the EU across the twelve minerals%s. "
         "It supplied more than half for %d of the %d; the highest were %s." % (win, v, (", against %d%% a year earlier" % yv) if yv is not None else "", last["over50"], last["n"], tops)),
        ("Why is it lower than China's share of world production?",
         "The index follows the customs origin of what actually reaches the EU. A mineral refined in Vietnam, Turkey, Norway or Indonesia counts for that country even when the ore or the plant's owner is Chinese. "
         "China's share of world mining and refining is therefore higher for most of these minerals."),
        ("Which minerals does it cover?",
         "%s. Each counts equally, so a small but critical market such as gallium weighs as much as lithium. Finished products such as motors, batteries and electronics are not included." % _ix_list(ref).capitalize()),
        ("How often is it updated, and where does the data come from?",
         "Every month, when Eurostat publishes new customs data (Comext), usually about six weeks after the month ends. The full monthly series from January 2022 is a free CSV download."),
        ("Can I quote the index or reuse the chart?",
         "Yes. Credit “OreOrbit Dependency Index (Bohemia Defense)” and link to this page. The chart can be embedded with a code that updates itself every month."),
        ("Where can I see the whole supply chain?",
         "The live OreOrbit atlas maps the same %s minerals: %d sites and %d trade routes, and who controls mining, refining and parts." % (w_en(c["minerals"]), c["sites"], c["routes"]))]


def _ix_dataset(ref, path, series, last, today, cs=False):
    """Dataset structured data for the index page, so search engines and assistants can find, describe and cite it."""
    v = round(last["value"] * 100)
    nm = _ix_names(ref, cs)
    per = [{"@type": "PropertyValue", "name": ("Podíl Číny na dovozu do EU ze zemí mimo EU: %s" if cs else "China's share of extra-EU imports: %s") % nm.get(m, m),
            "value": round(x * 100), "unitText": "percent"} for m, x in sorted(last["per"].items(), key=lambda kv: -kv[1])]
    main = {"@type": "PropertyValue", "name": "Index závislosti OreOrbit" if cs else "OreOrbit Dependency Index", "value": v, "unitText": "percent",
            "description": ("Průměr podílů Číny na hodnotě dovozu do EU ze zemí mimo EU, stejná váha pro každou z dvanácti surovin" if cs
                            else "Equal-weighted average of China's share of the value of extra-EU imports across the twelve minerals")}
    kw = (["kritické suroviny", "závislost EU na Číně", "dovoz do EU", "obranný průmysl", "dodavatelský řetězec", "Akt o kritických surovinách", "strategické suroviny"] if cs
          else ["critical raw materials", "critical minerals", "EU dependence on China", "EU imports", "defence industry", "supply chain", "Critical Raw Materials Act", "strategic autonomy"])
    return {"@type": "Dataset", "@id": BASE + path + "#dataset",
            "name": "Index závislosti OreOrbit" if cs else "OreOrbit Dependency Index",
            "alternateName": (["Index závislosti EU na Číně u kritických surovin", "OreOrbit Dependency Index"] if cs
                              else ["EU dependence on China for critical minerals", "Index závislosti OreOrbit"]),
            "inLanguage": "cs" if cs else "en",
            "description": (("Měsíční index: kolik z toho, co EU dováží ze zemí mimo EU u dvanácti kritických surovin pro obranu (%s), pochází z Číny. "
                             "Průměr podílů Číny na hodnotě dovozu, stejná váha pro každou surovinu, nejméně tři měsíce na surovinu. Verze %d, řada od ledna 2022. Zdroj: Eurostat Comext.") if cs else
                            ("Monthly index of how much of what the EU imports from outside the EU in twelve critical minerals for defence (%s) comes from China. "
                             "Equal-weighted average of China's share of import value, at least three months per mineral. Version %d, series from January 2022. Source: Eurostat Comext.")) % (_ix_list(ref, cs), INDEX_VERSION),
            "url": BASE + path, "sameAs": BASE + ("p/dependency-index.html" if cs else "p/dependency-index-cs.html"),
            "creator": {"@id": PERSON["@id"]}, "publisher": {"@id": ORG["@id"]},
            "creditText": "Index závislosti OreOrbit (Bohemia Defense)" if cs else "OreOrbit Dependency Index (Bohemia Defense)",
            "isAccessibleForFree": True, "dateModified": today, "version": str(INDEX_VERSION),
            "temporalCoverage": "%s/%s" % (series[0]["from"], last["month"]),
            "spatialCoverage": {"@type": "Place", "name": "Evropská unie" if cs else "European Union"},
            "measurementTechnique": ("Celní původ dovozu do EU ze zemí mimo EU (Eurostat Comext), pevný koš produktů na surovinu, prostý průměr podílů" if cs
                                     else "Customs origin of extra-EU imports (Eurostat Comext), fixed product basket per mineral, plain average of shares"),
            "variableMeasured": [main] + per,
            "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": BASE + "p/dependency-index.csv"}],
            "isBasedOn": "https://ec.europa.eu/eurostat/comext/newxtweb/",
            "keywords": kw + [x.lower() for x in nm.values()]}


def _method_block(body):
    """Analyst sections between the method markers go one heading level down, under 'Method and checks'."""
    a, b = body.find("<!--method-->"), body.find("<!--/method-->")
    if a < 0 or b < 0:
        return body
    mid = body[a:b].replace("<h2>", "<h3>").replace("</h2>", "</h3>").replace("<h2 ", "<h3 ")
    return body[:a] + mid + body[b + len("<!--/method-->"):]


def _ix_pic(ref, live, last, cs=False):
    """One dated satellite picture of the mine behind the most China-dependent index mineral that has one (our own picture, from the robot)."""
    imgs = ((live.get("imagery") or {}).get("sites")) or {}
    sites = ref.get("sites") or []
    for m, x in sorted(last["per"].items(), key=lambda kv: -kv[1]):
        cand = [s for s in sites if s.get("m") == m and (imgs.get(s.get("id")) or {}).get("now")]
        if not cand:
            continue
        cand.sort(key=lambda s: s.get("country") != "China")
        s = cand[0]; im = imgs[s["id"]]
        nm = e(s.get("name") or s["id"]); pl = e(s.get("place") or "")
        mat = (MAT_CS.get(m, m) if cs else ((ref["materials"].get(m) or {}).get("info") or {}).get("name", m))
        dt = e(day_cs(im.get("nowDate")) if cs else day(im.get("nowDate")))
        who = (" · %s" % pl) if (pl and not cs) else ""
        if cs:
            cap = '<b>%s</b> · Copernicus Sentinel-2, %s<br>%s: Čína dodává %d&nbsp;%% dovozu do EU.' % (nm, dt, e(mat[:1].upper() + mat[1:]), round(x * 100))
            alt = "Satelitní snímek lokality %s z %s" % (s.get("name") or s["id"], im.get("nowDate"))
        else:
            cap = '<b>%s</b>%s · Copernicus Sentinel-2, %s<br>%s: China supplies %d%% of EU imports.' % (nm, who, dt, e(mat[:1].upper() + mat[1:]), round(x * 100))
            alt = "Satellite picture of %s%s, taken %s" % (s.get("name") or s["id"], (", " + s["place"]) if s.get("place") else "", im.get("nowDate"))
        return '<figure class="pic"><img src="../%s" alt="%s" width="700" height="700" fetchpriority="high"><figcaption>%s</figcaption></figure>' % (e(im["now"]), e(alt), cap)
    return ""


def _ix_delta_txt(v, yago, cs=False):
    if not yago:
        return ""
    yv = round(yago["value"] * 100); d = v - yv
    if cs:
        return ("O %d %s méně než před rokem (%d&nbsp;%%)." % (-d, _body_cs(d), yv)) if d < 0 else ("O %d %s více než před rokem (%d&nbsp;%%)." % (d, _body_cs(d), yv)) if d > 0 else ("Stejně jako před rokem (%d&nbsp;%%)." % yv)
    return ("Down %d %s on a year earlier (%d%%)." % (-d, "point" if d == -1 else "points", yv)) if d < 0 else ("Up %d %s on a year earlier (%d%%)." % (d, "point" if d == 1 else "points", yv)) if d > 0 else ("The same as a year earlier (%d%%)." % yv)


def _ix_peak_txt(series, cs=False):
    pk = max(series, key=lambda x: x["value"]); last = series[-1]; v = round(last["value"] * 100); pv = round(pk["value"] * 100)
    start = series[0]["month"]
    if cs:
        s0 = "%s %s" % (MON_CS[int(start[5:7]) - 1], start[:4])
        if pk is last or pv == v:
            return "Nejvyšší hodnota od %s." % s0
        return "Maximum od %s: %d&nbsp;%% (%s %s), dnes %d&nbsp;%%." % (s0, pv, MONTH_CS_NOM[int(pk["month"][5:7]) - 1], pk["month"][:4], v)
    if pk is last or pv == v:
        return "The highest since %s." % month_txt(start)
    return "Peak since %s: %d%% in %s. Now %d%%." % (month_txt(start), pv, month_txt(pk["month"]), v)


# What each metal is used for in defence, in plain words (index page list).
IX_USE_EN = {'ree': 'Magnets in drones, motors and radar', 'ti': 'Aircraft frames and engines, missiles', 'w': 'Armour-piercing rounds, cutting tools', 'sb': 'Ammunition primers, flame retardants', 'mg': 'Light alloys for aircraft and vehicles', 'mn': 'Steel for armour and vehicles', 'ga': 'Chips for radar and communications', 'ge': 'Night-vision and infrared optics', 'li': "Batteries for drones and soldiers' kit", 'co': 'Jet-engine alloys, batteries', 'ni': 'Jet-engine alloys, stainless steel', 'gr': 'Battery anodes'}
IX_USE_CS = {'ree': 'Magnety v&nbsp;dronech, motorech a&nbsp;radarech', 'ti': 'Draky a&nbsp;motory letadel, rakety', 'w': 'Průbojná munice, nástroje', 'sb': 'Zápalky munice, zpomalovače hoření', 'mg': 'Lehké slitiny pro letadla a&nbsp;vozidla', 'mn': 'Ocel pro pancíře a&nbsp;vozidla', 'ga': 'Čipy pro radary a&nbsp;komunikaci', 'ge': 'Noční vidění a&nbsp;infračervená optika', 'li': 'Baterie pro drony a&nbsp;vybavení vojáků', 'co': 'Slitiny do tryskových motorů, baterie', 'ni': 'Slitiny do tryskových motorů, nerezová ocel', 'gr': 'Anody baterií'}


def _g100(v, cs=False):
    """The index as 100 euros: v squares are green (the part that goes to China)."""
    lab = ("%d ze 100 eur jde do Číny" if cs else "%d of every 100 euros go to China") % v
    return '<div class="g100" role="img" aria-label="%s">%s</div>' % (lab, "".join('<i class="on"></i>' if i < v else "<i></i>" for i in range(100)))


def dependency_page(ref, live, today):
    path = "p/dependency-index.html"
    trade = live.get("trade")
    series = dependency_series(trade)
    title = "EU dependence on China for critical minerals: OreOrbit Dependency Index"
    if not series:
        return path, page(path, title, "Monthly index of China's share of EU imports of the twelve critical minerals behind Europe's defence.", "<h1>OreOrbit Dependency Index</h1><p class=\"lede\">The index appears once the monthly trade data is available.</p>", [], today, [("Atlas", ""), ("Library", "p/index.html"), ("Dependency Index", path)])
    last = series[-1]
    v = round(last["value"] * 100)
    prev_m = series[-2] if len(series) > 1 else None
    yago = year_ago(series, last)
    d_m = (v - round(prev_m["value"] * 100)) if prev_m else None
    d_y = (v - round(yago["value"] * 100)) if yago else None
    chg = lambda d: (("+%d" % d if d > 0 else "%d" % d) + (" point" if abs(d) == 1 else " points")) if d is not None else "n/a"
    extra = last.get("extra") or {}
    names = {m: ((ref["materials"].get(m) or {}).get("info") or {}).get("name", m) for m in list(last["per"]) + list(extra)}
    win = window_txt(last)
    quote = "China supplied %d%% of the EU's imports of the twelve critical minerals behind Europe's defence industry in the %s, according to the OreOrbit Dependency Index by Bohemia Defense%s." % (
        v, win, (", %s from %d%% a year earlier" % ("up" if d_y > 0 else "down" if d_y < 0 else "unchanged", round(yago["value"] * 100))) if yago else "")
    desc = ("China supplies %d%% of what the EU imports from outside the EU in twelve critical minerals for defence (%s%s). "
            "Monthly OreOrbit Dependency Index from Eurostat data, free CSV.") % (
        v, win, (", %d%% a year earlier" % round(yago["value"] * 100)) if yago else "")
    rows = sorted(last["per"].items(), key=lambda kv: -kv[1])
    wins = last.get("win") or {}
    def who_txt(m):
        top, _y = suppliers(trade, last, m)
        return " · ".join("%s %d%s" % (e(CC_EN.get(pt, pt)), round(sh * 100), "&nbsp;%" if False else "%") for pt, sh in (top or [])[:3])
    def li(m, x, before):
        wn = int(wins.get(m) or INDEX_WINDOW)
        wt = who_txt(m)
        us = IX_USE_EN.get(m)
        oth = [(pt, sh) for pt, sh in (suppliers(trade, last, m)[0] or []) if CC_EN.get(pt, pt) != "China"][:2]
        dw = ", ".join("%s %d%%" % (CC_EN.get(pt, pt), round(sh * 100)) for pt, sh in oth)
        return '<li style="--c:%s" data-m="%s" data-p="%d" data-u="%s" data-w="%s"><span class="nm">%s%s%s</span><span class="pc"><span class="qbar"><span style="width:%.0f%%"></span></span>%d%%</span></li>' % (
            COL.get(m, "#eceee9"), m, round(x * 100), e(us or ""), e(dw), e(names[m]), (' <span class="small">· %s</span>' % months_txt(wn, short=True)) if wn > INDEX_WINDOW else "", ('<span class="who">%s</span>' % e(us)) if us else "", x * 100, round(x * 100))
    trs = "".join(li(m, x, (yago or {}).get("per") or {}) for m, x in rows)
    thin_note = (" Where a mineral's imports from outside the EU stay under %s in three months, its window grows a month at a time, up to twelve months (marked), so one delivery cannot swing it." % _eur_txt(INDEX_MIN_EUR)) if last.get("thin") else ""
    dr = _drivers_txt(last, yago, names)
    drivers_p = ('<p class="small">What moved it against a year earlier: %s. Each mineral\'s change in share divided by %d, so the moves add up to the change of the index.</p>' % (e(dr), last["n"])) if dr else ""
    dg = _disagree_txt(last, yago, names)
    if dg:
        drivers_p += '<p class="small"><b>%s</b> See <a href="#checks">how robust it is</a>.</p>' % e(dg)
    rv = revision(live, last["month"])
    rev_p = ('<p class="small">First published as %d%% on %s; revised since with later Eurostat data.</p>' % (round(rv[0] * 100), e(day(rv[1])))) if rv else ""
    sw, p90 = _swing_stats(series)
    checks = ['<li>Weighted by import value instead of equally: %d%%. Big markets such as nickel and lithium then dominate; equal weight keeps a small but critical mineral such as gallium in view.</li>' % round(last["w_value"] * 100)]
    if last.get("t_value") is not None:
        checks.insert(0, '<li>By tonnes instead of value: %d%%.</li>' % round(last["t_value"] * 100))
    if last.get("ten_value") is not None:
        checks.append('<li>The original ten minerals, without magnesium and manganese: %d%%.</li>' % round(last["ten_value"] * 100))
    checks.append('<li>Stability: since %s the index has moved by at most %.1f points from one month to the next; nine months in ten by less than %.1f.</li>' % (e(month_txt(series[0]["month"])), sw, p90))
    robust = '<section id="checks"><h2>How robust it is</h2><ul class="plain">%s</ul></section>' % "".join(checks)
    conc = concentration(trade, last["month"])
    crows = _conc_rows(conc, last, names) if conc else ""
    conc_s = ('<section id="concentration"><h2>How concentrated supply is</h2><table class="tbl"><tr><th>Mineral</th><th>Biggest supplier</th><th>Top three</th><th>HHI</th><th>China and Russia</th></tr>%s</table>'
              '<p class="small">Twelve months to %s, share of the value of imports from outside the EU. HHI: Herfindahl-Hirschman index, 0 to 10,000; above 2,500 is commonly read as highly concentrated. '
              'It is built from the eight biggest suppliers of each product, so it is slightly understated. Bold: one country above 65%%. Source: Eurostat Comext, via OreOrbit.</p></section>') % (crows, e(month_txt(last["month"]))) if crows else ""
    outside = ""
    if extra:      # a newly tracked mineral, shown next to the index until it joins it
        outside = ('<section><h2>Outside the index, %s</h2><ul class="idx">%s</ul><p class="small">Tracked, but not yet counted in the index.</p></section>') % (
            e(win), "".join(li(m, x, (yago or {}).get("extra") or {}) for m, x in sorted(extra.items(), key=lambda kv: -kv[1])))
    sup_rows, sup_year = _supplier_rows(trade, last, names)
    supply = ""
    if sup_rows:
        supply = ('<section><h2>Who supplies the EU</h2><table class="tbl"><tr><th>Mineral</th><th>Biggest suppliers outside the EU, share of value</th><th>Imports, %s</th></tr>%s</table>'
                  '<p class="small">%s Imports: value of all index products from outside the EU in the %s, over a longer window where marked. Source: Eurostat Comext, via OreOrbit.</p></section>') % (
            e(win.replace("three months to ", "3 months to ")), sup_rows,
            ("Suppliers: full year %s, the latest annual data, until the monthly breakdown is available." % sup_year) if sup_year else ("Suppliers: the %s, all tracked products added up." % e(win)),
            e(win))
    m1 = last.get("m1")
    qas = _ix_qas(ref, last, yago, win)
    body = _method_block("""<article class="ixp" style="--c:#3ddc97">
<header class="ixh"><div class="ixh-t">
<h1>For a typical defence metal Europe buys abroad, <em>%(v)d</em> of every 100 euros go to China.</h1>
<p class="read">The OreOrbit Dependency Index follows twelve metals inside drones, missiles, radar and ammunition. Every month it asks one question: how much of what Europe buys from outside Europe comes from China? %(dtx)s</p>
<p class="small">It measures what the EU buys, not what China produces. Eurostat customs data. <a href="#method">Method and checks</a></p>
</div>%(pic)s</header>
<section id="minerals"><h2>The twelve metals, %(winp)s</h2><div class="mx" data-all="%(v)d" data-ta="All twelve metals on average: {p} of every 100 euros go to China." data-to="{n}: {p} of every 100 euros go to China." data-uf="Used for" data-wf="Other suppliers"><p class="small mx-d">Latest data from Eurostat, the EU statistics office. It is published about six weeks late.</p><div class="mx-p">%(g100)s<div class="mx-x"><p class="mx-t" aria-live="polite">All twelve metals on average: %(v)d of every 100 euros go to China.</p><p class="mx-s small">Pick a metal to see its share and where the rest comes from.</p></div></div><ul class="idx">%(trs)s</ul></div><p class="small">China supplies more than half for %(over)d of the %(n)d.%(thin)s</p></section>
<section id="chart"><h2>Month by month</h2><p class="read2">%(peak)s</p><figure class="ix" data-ix="%(ixd)s">%(chart)s<div class="ix-chips" hidden></div><p class="ix-read small" aria-live="polite"></p></figure><p class="small">Source: Eurostat Comext, via OreOrbit. <a href="dependency-index.csv" download>Download the data (CSV)</a></p><button type="button" class="dl" hidden>Download chart (SVG)</button></section>
%(outside)s
<details id="questions" class="method"><summary><h2>Questions and answers</h2></summary>%(faq)s</details>
<details id="method" class="method"><summary><h2>Method and checks</h2></summary><p class="small">For analysts who want to check the number: how robust it is, how concentrated supply is, what it leaves out, how it is made and how it has changed.</p>
%(rev)s%(drivers)s<p class="small">Change of the index from a month earlier: %(dm)s.</p>
<section><h2>Quote it</h2><p class="cite-text">%(quote)s</p><button type="button" class="copy" data-copy="%(quote)s" hidden>Copy the sentence</button>%(sharebar)s<p class="small">Journalists and analysts may quote the index and reuse the chart with credit to “OreOrbit Dependency Index (Bohemia Defense)” and a link to this page.</p></section>
<!--method-->%(robust)s
%(supply)s
%(conc)s
<section id="limits"><h2>What the index measures, and what it leaves out</h2><ul class="plain">
<li>Where the EU's direct imports from outside the EU come from: the customs origin of each shipment, the country where the product was made or last processed. It shows how concentrated that import supply is, not the EU's whole dependency.</li>
<li>It leaves out what the EU mines, refines and recycles itself, trade between EU countries, and stocks.</li>
<li>Not who mined the ore or owns the plant. A magnet made in Japan from rare earths refined in China counts as Japanese, nickel refined in Norway from imported ore counts as Norwegian, and nickel from Indonesian plants, many of them Chinese-owned, counts as Indonesian. China's grip on mining and refining is often larger than its share of EU imports.</li>
<li>Shares are by value, so they move with prices: a price jump from one supplier changes the share even when no more tonnes arrive. The tonnes version is the check.</li>
<li>Equal weight is a choice. It keeps small, critical markets such as gallium and germanium in view, but lets a market of a few million euros a month move the index as much as nickel. When the equal-weighted, tonnes and value-weighted versions move in opposite directions, this page says so and names the mineral behind the move.</li>
<li>The basket covers raw materials, intermediates and some parts (magnets, carbide, alloys), not finished products such as motors, batteries or electronics that contain the minerals.</li>
<li>For who controls each stage, from mine to refinery to finished part, see <a href="../">the live atlas</a> and the <a href="index.html">mineral pages</a>.</li></ul></section>
<section><h2>How it is made</h2><ul class="plain">
<li>What it tracks: China's share of the value of the EU's imports from outside the EU of %(list)s.</li>
<li>For each of the twelve minerals, OreOrbit adds up the value of the EU's imports from outside the EU of a fixed basket of products (for rare earths: permanent magnets, compounds and metals; for tungsten: ores, APT, oxides, carbide, powder, metal and articles) and takes China's share.</li>
<li>The window ends with the latest month Eurostat has published. It covers at least three months and grows one month at a time, up to twelve, until the mineral's imports reach %(minv)s, so a market with few shipments is measured over enough deliveries. A month weighs only what it is worth.</li>
<li>The index is the plain average of the twelve shares, so a small but critical mineral such as gallium counts as much as lithium.</li>
<li>Magnesium and manganese, added to the atlas in November 2026, joined the index on %(v4)s; the whole series was recomputed with all twelve, and the average of the original ten is shown as a check.</li>
<li>Values, imports from outside the EU only; a tonnes version and a value-weighted version are shown as checks. Updated automatically when Eurostat publishes a new month, usually about six weeks after the month ends. Eurostat revises recent months; the value first published for each month is kept next to the current one.</li></ul></section>
<section id="versions"><h2>Version 4, from %(v4)s</h2><p>Version 4 adds magnesium (unwrought metal) and manganese (metal and ore), so the index covers all twelve minerals in the atlas. Every month back to January 2022 was recomputed, so the series stays comparable; values first published under version 3 are no longer shown as revisions.</p><ul class="plain">%(log)s</ul></section>
<section><h2>Version 3, from %(v3)s</h2><p>Version 3 follows the forms industry actually buys: tungsten as APT, carbide and powder as well as ore, titanium as wrought metal, nickel as alloys. It drops titanium ores, most of which go into white pigment rather than metal. A mineral whose imports from outside the EU stay under %(minv)s in three months is measured over a longer window, so one delivery cannot swing it. The whole series back to January 2022 uses version 3; every <a href="#months">monthly page</a> keeps the value first published for that month.</p></section>
<section><h2>Version 2, %(v2)s</h2><p>Until %(v2)s the headline was a single month. Single months swung by up to %(swing)d points from one month to the next when few shipments arrived, so version 2 added up three months.%(m1)s</p></section>
<section><h2>Embed this chart</h2><p>Paste this code into an article or a blog post. The chart updates itself every month and credits OreOrbit.</p>
<p class="cite-text" style="font-family:monospace;font-size:13px;word-break:break-all">%(embed)s</p><button type="button" class="copy" data-copy="%(embed)s" data-label="Copy the embed code" data-done="Embed code copied" hidden>Copy the embed code</button></section>
<!--/method--></details>
%(cite)s
<p class="open"><a class="cta" href="../">See the minerals on the live atlas</a></p></article>""" % {
        "embed": e('<iframe src="' + BASE + 'p/embed-index.html" width="100%" height="420" style="border:0;max-width:760px" title="OreOrbit Dependency Index" loading="lazy"></iframe>'),
        "month": e(month_txt(last["month"])), "win": e(win), "v": v, "dm": e(chg(d_m)), "dy": e(chg(d_y)), "over": last["over50"], "n": last["n"],
        "sharebar": share_bar(BASE + "p/dependency-index.html", quote), "chart": index_chart(series, single=True), "quote": e(quote), "trs": trs, "thin": e(thin_note), "supply": supply, "outside": outside,
        "v2": INDEX_V2_FROM, "v3": INDEX_V3_FROM, "v4": INDEX_V4_FROM, "swing": _max_swing(series), "minv": e(_eur_txt(INDEX_MIN_EUR)), "log": _changelog(),
        "rev": rev_p, "drivers": drivers_p, "robust": robust, "conc": conc_s,
        "topp": round(rows[0][1] * 100), "topn": e(names[rows[0][0]].lower()), "g100": _g100(v), "winp": e(window_plain(last)),
        "m1": (" Under the single-month method, %s reads %d%%." % (e(month_txt(last["month"])), round(m1 * 100))) if m1 is not None else "",
        "cite": cite_box(title, path, today),
        "fig2": _ix_hero(v, yago), "pic": _ix_pic(ref, live, last), "dtx": e(_ix_delta_txt(v, yago)), "peak": e(_ix_peak_txt(series)), "list": e(_ix_list(ref)), "ixd": _ix_data(series, _ix_names(ref)), "faq": qa_section(qas, sid="faq")})
    ld = [_ix_dataset(ref, path, series, last, today), faq_ld(path, qas)]
    return path, page(path, title, desc[:300], body, ld, today, [("Atlas", ""), ("Library", "p/index.html"), ("Dependency Index", path)], alt="p/dependency-index-cs.html")


MON_CS = ["ledna", "února", "března", "dubna", "května", "června", "července", "srpna", "září", "října", "listopadu", "prosince"]
MONTH_CS_NOM = ["leden", "únor", "březen", "duben", "květen", "červen", "červenec", "srpen", "září", "říjen", "listopad", "prosinec"]
MONTH_CS_LOC = ["lednu", "únoru", "březnu", "dubnu", "květnu", "červnu", "červenci", "srpnu", "září", "říjnu", "listopadu", "prosinci"]
MAT_CS = {"ree": "Vzácné zeminy", "ti": "Titan", "w": "Wolfram", "sb": "Antimon", "ga": "Gallium", "ge": "Germanium", "li": "Lithium", "co": "Kobalt", "ni": "Nikl", "gr": "Grafit", "mg": "Hořčík", "mn": "Mangan"}


def day_cs(d):
    d = str(d or "")[:10]
    try:
        return "%d. %s %d" % (int(d[8:10]), MON_CS[int(d[5:7]) - 1], int(d[:4]))
    except (ValueError, IndexError):
        return d


def cite_box_cs(title, path, today):
    text = "Madali, D. (%s). %s. OreOrbit, Bohemia Defense. %s%s (data k %s)." % (today[:4], title, BASE, path, day_cs(today))
    return ('<aside class="cite" aria-labelledby="cite-h"><h2 id="cite-h">Citujte tuto stránku</h2><p class="cite-text">%s</p>'
            '<button type="button" class="copy" data-copy="%s" data-label="Zkopírovat citaci" data-done="Citace zkopírována" hidden>Zkopírovat citaci</button>%s'
            '<p class="small">Údaje a grafy lze citovat a dále použít s uvedením „OreOrbit (Bohemia Defense)“ a odkazem na tuto stránku.</p></aside>') % (e(text), e(text), share_bar(BASE + path, title, True))


def services_page_cs(cfg, today):
    path = "p/services-cs.html"
    title = "Posouzení rizik surovin pro obranu a kosmonautiku"
    desc = "Zjistěte, které vaše výrobky se zastaví, když se zavře hranice. Atlas zdarma, monitoring vašich surovin a posouzení připravenosti jedné výrobní řady za dva až tři týdny, od Bohemia Defense s daty OreOrbit."
    mail = cfg.get("contactEmail") or "david@madali.cz"
    subj = cfg.get("bookingUrl") or ("mailto:%s?subject=%s" % (mail, "%C3%9Avodn%C3%AD%20hovor%20k%20posouzen%C3%AD%20surovin"))
    body = services_body("cs", subj)
    ld = [{"@type": "Service", "@id": BASE + path + "#service", "name": "Posouzení rizik kritických surovin v dodavatelském řetězci", "inLanguage": "cs", "description": desc,
           "provider": {"@id": ORG["@id"]}, "areaServed": "Europe", "url": BASE + path,
           "offers": [{"@type": "Offer", "name": "Atlas OreOrbit a pondělní přehled", "price": "0", "priceCurrency": "EUR"},
                      {"@type": "Offer", "name": "Monitoring vašich surovin", "price": "390", "priceCurrency": "EUR", "priceSpecification": {"@type": "UnitPriceSpecification", "price": 390, "priceCurrency": "EUR", "unitText": "měsíc"}},
                      {"@type": "Offer", "name": "Posouzení připravenosti jedné výrobní řady", "description": "Rozsah a cenu domluvíme na úvodním 30minutovém hovoru zdarma"}]}]
    return path, page(path, title, desc, body, ld, today, [("Atlas", ""), ("Služby", path)], lang="cs", alt="p/services.html")


def about_page_cs(ref, cfg, today, live=None):
    path = "p/about-cs.html"
    title = "O atlasu kritických surovin"
    desc = "OreOrbit je bezplatný živý atlas kritických surovin, na kterých stojí evropský obranný a kosmický průmysl. Vytvořil ho David Madali, AI humanista z Prahy."
    body = about_body("cs", ref, live, cfg, today)
    ld = [{"@type": "AboutPage", "@id": BASE + path + "#about", "name": title, "description": desc, "inLanguage": "cs", "dateModified": today, "about": {"@id": ATLAS["@id"]}, "author": {"@id": PERSON["@id"]},
           "mainEntity": {"@id": PERSON["@id"]}}, person_full(cs=True), org_full(cs=True)]
    return path, page(path, title, desc, body, ld, today, [("Atlas", ""), ("O projektu", path)], lang="cs", alt="p/about.html")


def _body_cs(d):
    """1 bod, 2–4 body, 5+ bodů."""
    d = abs(d)
    return "bod" if d == 1 else "body" if 2 <= d <= 4 else "bodů"


def dependency_page_cs(ref, live, today):
    path = "p/dependency-index-cs.html"
    trade = live.get("trade")
    series = dependency_series(trade)
    title = "Závislost EU na Číně u kritických surovin: Index závislosti OreOrbit"
    if not series:
        return path, page(path, title, "Měsíční index podílu Číny na dovozu dvanácti kritických surovin do EU.", "<h1>Index závislosti OreOrbit</h1><p class=\"lede\">Index se zobrazí, jakmile budou k dispozici měsíční obchodní data.</p>", [], today, [("Atlas", ""), ("Index závislosti", path)], lang="cs", alt="p/dependency-index.html")
    last = series[-1]
    v = round(last["value"] * 100)
    mi = int(last["month"][5:7]) - 1
    mon_nom, mon_gen = "%s %s" % (MONTH_CS_NOM[mi], last["month"][:4]), "%s %s" % (MON_CS[mi], last["month"][:4])
    win = window_txt(last, cs=True)                       # tři měsíce do září 2026
    prev_m = series[-2] if len(series) > 1 else None
    yago = year_ago(series, last)
    def chg(d):
        if d is None:
            return "–"
        return ("+%d" % d if d > 0 else "%d" % d) + " " + _body_cs(d)
    d_m = (v - round(prev_m["value"] * 100)) if prev_m else None
    d_y = (v - round(yago["value"] * 100)) if yago else None
    quote = "Podle Indexu závislosti OreOrbit od Bohemia Defense dodala Čína za %s do EU %d %% dovozu dvanácti kritických surovin, na kterých stojí evropský obranný průmysl%s." % (
        win, v, ("; před rokem to bylo %d %%" % round(yago["value"] * 100)) if yago else "")
    rows = sorted(last["per"].items(), key=lambda kv: -kv[1])
    wins = last.get("win") or {}
    def who_txt(m):
        top, _y = suppliers(trade, last, m)
        return " · ".join("%s %d%s" % (e(CC_CS.get(pt, pt)), round(sh * 100), "&nbsp;%" if True else "%") for pt, sh in (top or [])[:3])
    def li(m, x, before):
        wn = int(wins.get(m) or INDEX_WINDOW)
        wt = who_txt(m)
        us = IX_USE_CS.get(m)
        oth = [(pt, sh) for pt, sh in (suppliers(trade, last, m)[0] or []) if CC_CS.get(pt, pt) != "Čína"][:2]
        dw = ", ".join("%s %d\u00a0%%" % (CC_CS.get(pt, pt), round(sh * 100)) for pt, sh in oth)
        return '<li style="--c:%s" data-m="%s" data-p="%d" data-u="%s" data-w="%s"><span class="nm">%s%s%s</span><span class="pc"><span class="qbar"><span style="width:%.0f%%"></span></span>%d&nbsp;%%</span></li>' % (
            COL.get(m, "#eceee9"), m, round(x * 100), e(html.unescape(us or "")), e(dw), e(MAT_CS.get(m, m)), (' <span class="small">· %s</span>' % months_txt(wn, True, short=True)) if wn > INDEX_WINDOW else "", ('<span class="who">%s</span>' % us) if us else "", x * 100, round(x * 100))
    trs = "".join(li(m, x, (yago or {}).get("per") or {}) for m, x in rows)
    thin_note = (" Když dovoz suroviny ze zemí mimo EU za tři měsíce nedosáhne %s, okno se prodlužuje po měsíci až na dvanáct měsíců (označeno), aby podílem nepohnula jediná dodávka." % _eur_txt(INDEX_MIN_EUR, cs=True)) if last.get("thin") else ""
    dr = _drivers_txt(last, yago, {}, cs=True)
    drivers_p = ('<p class="small">Co meziročně pohnulo indexem: %s. Změna podílu každé suroviny dělená %s, takže se pohyby sčítají na změnu indexu.</p>' % (e(dr), _CS_W.get(last["n"], ("", str(last["n"])))[1])) if dr else ""
    dg = _disagree_txt(last, yago, {}, cs=True)
    if dg:
        drivers_p += '<p class="small"><b>%s</b> Viz <a href="#checks">jak spolehlivý je index</a>.</p>' % e(dg)
    rv = revision(live, last["month"])
    rev_p = ('<p class="small">Poprvé zveřejněno %s jako %d %%; od té doby upraveno podle novějších dat Eurostatu.</p>' % (e(day_cs(rv[1])), round(rv[0] * 100))) if rv else ""
    swx, p90 = _swing_stats(series)
    f1 = lambda x: ("%.1f" % x).replace(".", ",")
    checks = ['<li>Váženo hodnotou dovozu místo stejné váhy: %d %%. Převáží pak velké trhy jako nikl a lithium; stejná váha drží na očích i malou, ale kritickou surovinu jako gallium.</li>' % round(last["w_value"] * 100)]
    if last.get("t_value") is not None:
        checks.insert(0, '<li>Podle tun místo hodnoty: %d %%.</li>' % round(last["t_value"] * 100))
    if last.get("ten_value") is not None:
        checks.append('<li>Původních deset surovin, bez hořčíku a manganu: %d %%.</li>' % round(last["ten_value"] * 100))
    m0 = int(series[0]["month"][5:7]) - 1
    checks.append('<li>Stabilita: od %s %s se index z měsíce na měsíc pohnul nejvýš o %s bodu, v devíti měsících z deseti o méně než %s bodu.</li>' % (MON_CS[m0], series[0]["month"][:4], f1(swx), f1(p90)))
    robust = '<section id="checks"><h2>Jak spolehlivý je index</h2><ul class="plain">%s</ul></section>' % "".join(checks)
    conc = concentration(trade, last["month"])
    crows = _conc_rows(conc, last, {}, cs=True) if conc else ""
    conc_s = ('<section id="concentration"><h2>Jak koncentrované jsou dodávky</h2><table class="tbl"><tr><th>Surovina</th><th>Největší dodavatel</th><th>Tři největší</th><th>HHI</th><th>Čína a Rusko</th></tr>%s</table>'
              '<p class="small">Dvanáct měsíců do %s, podíl na hodnotě dovozu ze zemí mimo EU. HHI: Herfindahlův-Hirschmanův index, 0 až 10&nbsp;000; nad 2&nbsp;500 se trh obvykle považuje za vysoce koncentrovaný. '
              'Počítá se z osmi největších dodavatelů každého produktu, takže je mírně podhodnocený. Tučně: jedna země nad 65 %%. Zdroj: Eurostat Comext, přes OreOrbit.</p></section>') % (crows, e(mon_gen)) if crows else ""
    extra, outside = last.get("extra") or {}, ""
    if extra:      # nově sledovaná surovina, vedle indexu, dokud do něj nepřibude
        outside = ('<section><h2>Mimo index, %s</h2><ul class="idx">%s</ul><p class="small">Sledujeme, ale zatím do indexu nepočítáme.</p></section>') % (
            e(win), "".join(li(m, x, (yago or {}).get("extra") or {}) for m, x in sorted(extra.items(), key=lambda kv: -kv[1])))
    sup_rows, sup_year = _supplier_rows(trade, last, {}, cs=True)
    supply = ""
    if sup_rows:
        supply = ('<section><h2>Kdo EU dodává</h2><table class="tbl"><tr><th>Surovina</th><th>Největší dodavatelé mimo EU, podíl na hodnotě</th><th>Dovoz za 3 měsíce do %s</th></tr>%s</table>'
                  '<p class="small">%s Dovoz: hodnota všech produktů indexu ze zemí mimo EU za %s, u označených surovin za delší okno. Zdroj: Eurostat Comext, přes OreOrbit.</p></section>') % (
            e(mon_gen), sup_rows,
            ("Dodavatelé: celý rok %s, poslední roční data, než bude k dispozici měsíční rozpad." % sup_year) if sup_year else ("Dodavatelé: %s, všechny sledované produkty dohromady." % e(win)),
            e(win))
    m1 = last.get("m1")
    sw = _max_swing(series)
    qas = _ix_qas(ref, last, yago, win, cs=True)
    desc = ("Čína dodává %d %% toho, co EU dováží ze zemí mimo EU u dvanácti kritických surovin pro obranu (%s%s). "
            "Měsíční Index závislosti OreOrbit z dat Eurostatu, CSV zdarma.") % (
        v, win, (", před rokem %d %%" % round(yago["value"] * 100)) if yago else "")
    body = _method_block("""<article class="ixp" style="--c:#3ddc97">
<header class="ixh"><div class="ixh-t">
<h1>U&nbsp;typického obranného kovu, který Evropa nakupuje v&nbsp;zahraničí, jde <em>%(v)d</em> ze&nbsp;100 eur do&nbsp;Číny.</h1>
<p class="read">Index závislosti OreOrbit sleduje dvanáct kovů, které jsou v&nbsp;dronech, raketách, radarech a&nbsp;munici. Každý měsíc se ptá na jedno: kolik z&nbsp;toho, co Evropa nakupuje mimo Evropu, pochází z&nbsp;Číny? %(dtx)s</p>
<p class="small">Měří, co EU nakupuje, ne co Čína vyrábí. Celní data Eurostatu. <a href="#method">Metodika a kontroly</a></p>
</div>%(pic)s</header>
<section id="minerals"><h2>Dvanáct kovů, %(winp)s</h2><div class="mx" data-all="%(v)d" data-ta="Všech dvanáct kovů v&nbsp;průměru: {p} ze&nbsp;100 eur jde do&nbsp;Číny." data-to="{n}: {p} ze&nbsp;100 eur jde do&nbsp;Číny." data-uf="Použití" data-wf="Další dodavatelé"><p class="small mx-d">Nejnovější data Eurostatu, statistického úřadu EU. Data mají zhruba šestitýdenní zpoždění.</p><div class="mx-p">%(g100)s<div class="mx-x"><p class="mx-t" aria-live="polite">Všech dvanáct kovů v&nbsp;průměru: %(v)d ze&nbsp;100 eur jde do&nbsp;Číny.</p><p class="mx-s small">Vyberte kov a&nbsp;uvidíte jeho podíl i&nbsp;odkud je zbytek.</p></div></div><ul class="idx">%(trs)s</ul></div><p class="small">Víc než polovinu dodává Čína u %(over)d z %(n)d.%(thin)s</p></section>
<section id="chart"><h2>Měsíc po měsíci</h2><p class="read2">%(peak)s</p><figure class="ix" data-ix="%(ixd)s">%(chart)s<div class="ix-chips" hidden></div><p class="ix-read small" aria-live="polite"></p></figure><p class="small">Zdroj: Eurostat Comext, přes OreOrbit. <a href="dependency-index.csv" download>Stáhnout data (CSV)</a></p><button type="button" class="dl" data-label="Stáhnout graf (SVG)" hidden>Stáhnout graf (SVG)</button></section>
%(outside)s
<details id="questions" class="method"><summary><h2>Otázky a odpovědi</h2></summary>%(faq)s</details>
<details id="method" class="method"><summary><h2>Metodika a kontroly</h2></summary><p class="small">Pro analytiky, kteří chtějí číslo ověřit: jak je spolehlivé, jak koncentrované jsou dodávky, co nezahrnuje, jak vzniká a jak se měnil.</p>
%(rev)s%(drivers)s<p class="small">Změna indexu proti předchozímu měsíci: %(dm)s.</p>
<section><h2>K citaci</h2><p class="cite-text">%(quote)s</p><button type="button" class="copy" data-copy="%(quote)s" data-label="Zkopírovat větu" data-done="Věta zkopírována" hidden>Zkopírovat větu</button>%(sharebar)s<p class="small">Novináři a analytici mohou index citovat a graf dále použít s uvedením „Index závislosti OreOrbit (Bohemia Defense)“ a odkazem na tuto stránku.</p></section>
<!--method-->%(robust)s
%(supply)s
%(conc)s
<section id="limits"><h2>Co index měří a co nezahrnuje</h2><ul class="plain">
<li>Měří, odkud EU přímo dováží ze zemí mimo EU, podle celního původu každé zásilky, tedy podle země, kde byl výrobek vyroben nebo naposledy zpracován. Ukazuje, jak soustředěné jsou tyto dodávky, ne celkovou závislost EU.</li>
<li>Nezahrnuje to, co EU sama vytěží, zpracuje a recykluje, ani obchod mezi zeměmi EU a zásoby.</li>
<li>Neukazuje, kdo vytěžil rudu nebo vlastní závod. Magnet vyrobený v Japonsku ze vzácných zemin rafinovaných v Číně se počítá jako japonský, nikl rafinovaný v Norsku z dovezené rudy jako norský a nikl z indonéských závodů, z nichž mnohé vlastní čínské firmy, jako indonéský. Vliv Číny na těžbu a rafinaci bývá větší než její podíl na dovozu do EU.</li>
<li>Podíly jsou podle hodnoty, takže se hýbou s cenami: když jednomu dodavateli vyskočí cena, podíl se změní, i když nepřibude ani tuna. Kontrolou je verze podle tun.</li>
<li>Stejná váha je volba. Drží na očích malé, ale kritické trhy jako gallium a germanium, jenže trh za pár milionů eur měsíčně pak pohne indexem stejně jako nikl. Když se verze se stejnými vahami, podle tun a vážená hodnotou pohnou opačným směrem, stránka to řekne a uvede surovinu, která pohyb táhne.</li>
<li>Koš zahrnuje suroviny, meziprodukty a některé díly (magnety, karbid, slitiny), ne hotové výrobky jako motory, baterie nebo elektroniku, v nichž suroviny jsou.</li>
<li>Kdo ovládá jednotlivé fáze od dolu přes rafinerii po hotový díl, ukazuje <a href="../?lang=cs">živý atlas</a> a <a href="index-cs.html">stránky surovin</a>.</li></ul></section>
<section><h2>Jak index vzniká</h2><ul class="plain">
<li>Co sleduje: podíl Číny na hodnotě dovozu do EU ze zemí mimo EU u těchto surovin: %(list)s.</li>
<li>U každé z dvanácti surovin OreOrbit sečte hodnotu dovozu pevného koše produktů do EU ze zemí mimo EU (u vzácných zemin permanentní magnety, sloučeniny a kovy, u wolframu rudy, parawolframan amonný, oxidy, karbid, prášek, kov a výrobky) a spočítá podíl Číny.</li>
<li>Okno končí posledním měsícem, který Eurostat zveřejnil. Má nejméně tři měsíce a prodlužuje se po jednom měsíci, nejvýš na dvanáct, dokud dovoz suroviny nedosáhne %(minv)s, aby se i trh s několika zásilkami měřil z dostatečného objemu dovozu. Měsíc s malým dovozem váží jen tolik, kolik v něm skutečně dorazilo.</li>
<li>Index je prostý průměr dvanácti podílů, takže malá, ale kritická surovina jako gallium váží stejně jako lithium.</li>
<li>Hořčík a mangan, přidané do atlasu v listopadu 2026, jsou v indexu od 22. listopadu 2026; celá řada je přepočítaná se všemi dvanácti a průměr původních deseti ukazujeme jako kontrolu.</li>
<li>Počítá se z hodnoty a jen z dovozu ze zemí mimo EU; verzi podle tun a verzi váženou hodnotou ukazujeme jako kontrolu. Obnovuje se automaticky, jakmile Eurostat zveřejní nový měsíc, obvykle zhruba šest týdnů po jeho konci. Eurostat poslední měsíce zpřesňuje; první zveřejněnou hodnotu každého měsíce uchováváme vedle současné.</li></ul></section>
<section id="versions"><h2>Verze 4, od 22. listopadu 2026</h2><p>Verze 4 přidává hořčík (surový kov) a mangan (kov a rudu), takže index pokrývá všech dvanáct surovin atlasu. Každý měsíc od ledna 2022 je přepočítaný, takže řada zůstává srovnatelná; hodnoty zveřejněné podle verze 3 se už jako revize neukazují.</p><ul class="plain">%(log)s</ul></section>
<section><h2>Verze 3, od 21. listopadu 2026</h2><p>Verze 3 sleduje podoby, které průmysl skutečně nakupuje: wolfram jako parawolframan amonný, karbid a prášek, nejen rudu, titan jako tvářený kov, nikl jako slitiny. Vypouští titanové rudy, které z většiny končí v bílém pigmentu, ne v kovu. Surovina, jejíž dovoz ze zemí mimo EU za tři měsíce nedosáhne %(minv)s, se měří za delší okno, aby s ní nepohnula jediná dodávka. Celá řada od ledna 2022 je přepočítaná podle verze 3; každá měsíční stránka (anglicky) uchovává hodnotu, která byla pro daný měsíc zveřejněna jako první.</p></section>
<section><h2>Verze 2, listopad 2026</h2><p>Do listopadu 2026 byl titulním číslem jediný měsíc. Když dorazilo málo zásilek, skočil podíl z měsíce na měsíc až o %(sw)d %(swb)s, a proto verze 2 sečetla tři měsíce.%(m1)s</p></section>
<!--/method--></details>
%(cite)s
<p class="open"><a class="cta" href="../?lang=cs">Suroviny na živém atlasu</a></p></article>""" % {
        "gen": e(mon_gen), "win": e(win), "v": v, "dm": e(chg(d_m)), "dy": e(chg(d_y)), "over": last["over50"], "n": last["n"],
        "sharebar": share_bar(BASE + "p/dependency-index-cs.html", quote, True), "chart": index_chart(series, single=True), "quote": e(quote), "trs": trs, "thin": e(thin_note), "supply": supply, "outside": outside,
        "sw": sw, "swb": _body_cs(sw), "minv": e(_eur_txt(INDEX_MIN_EUR, cs=True)), "log": _changelog(cs=True),
        "rev": rev_p, "drivers": drivers_p, "robust": robust, "conc": conc_s,
        "topp": round(rows[0][1] * 100), "topn": e(MAT_CS.get(rows[0][0], rows[0][0]).lower()), "g100": _g100(v, True), "winp": e(window_plain(last, True)),
        "m1": (" Podle metody jednoho měsíce vychází %s na %d %%." % (e(mon_nom), round(m1 * 100))) if m1 is not None else "",
        "cite": cite_box_cs(title, path, today),
        "fig2": _ix_hero(v, yago, cs=True), "pic": _ix_pic(ref, live, last, cs=True), "dtx": _ix_delta_txt(v, yago, cs=True), "peak": _ix_peak_txt(series, cs=True), "list": e(_ix_list(ref, True)), "ixd": _ix_data(series, _ix_names(ref, True), cs=True),
        "faq": qa_section(qas, "Časté otázky", sid="faq")})
    ld = [_ix_dataset(ref, path, series, last, today, cs=True), faq_ld(path, qas)]
    return path, page(path, title, desc[:300], body, ld, today, [("Atlas", ""), ("Knihovna", "p/index-cs.html"), ("Index závislosti", path)], lang="cs", alt="p/dependency-index.html")


# ---------------------------------------------------------------- the weekly LinkedIn cards and the embeddable chart

PRODUCTS = [("Drones", "Drony", {"ree": "motor magnets", "ga": "radio links (GaN)", "gr": "battery anodes", "co": "battery cathodes", "li": "battery cells", "ni": "battery cathodes", "ge": "thermal camera lenses", "mn": "battery cathodes"}),
            ("Ammunition and guided munitions", "Munice a řízená munice", {"sb": "primers and hardened lead", "w": "penetrators and fragmentation", "ree": "fin actuators", "ga": "seekers and fuzes", "mg": "decoy flares and tracers", "mn": "steel shells and casings"}),
            ("Optics and thermal imaging", "Optika a termovize", {"ge": "infrared lenses", "ga": "detectors (GaAs, InGaAs)", "ree": "laser rangefinders"}),
            ("Radar and electronics", "Radary a elektronika", {"ga": "GaN power amplifiers", "ge": "high-frequency chips", "ree": "magnets and garnets", "sb": "infrared detectors"}),
            ("Armoured vehicles", "Obrněná vozidla", {"ti": "armour and structures", "w": "penetrators and tooling", "ni": "armour steel", "ree": "electric drives", "mn": "armour steel", "mg": "light alloy parts"}),
            ("Aircraft and space", "Letectví a kosmonautika", {"ti": "airframes and engines", "ni": "engine superalloys", "co": "engine superalloys", "ree": "actuators", "ga": "solar cells (GaAs)", "ge": "solar-cell substrates", "mg": "titanium metal (Kroll process) and light alloys"}),
            ("Batteries and energy storage", "Baterie a úložiště energie", {"li": "cells", "co": "cathodes", "ni": "cathodes", "gr": "anodes", "mn": "NMC and LMFP cathodes"})]
FONTS_URL = "https://bohemiadefense.com/atlas/fonts/"


def card_doc(inner):
    return ("""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{font-family:HG;src:url(%(F)shanken-grotesk-latin-wght-v2.woff2) format("woff2");font-weight:100 900}
@font-face{font-family:DM;src:url(%(F)sdm-mono-latin-400-normal.woff2) format("woff2")}
*{box-sizing:border-box;margin:0;padding:0}body{width:1080px;height:1350px;background:#050607;color:#eceee9;font-family:HG,"Helvetica Neue",Arial,sans-serif;position:relative;overflow:hidden}
.orb{position:absolute;right:-260px;top:-240px;width:760px;height:760px;border-radius:50%%;border:1.5px solid rgba(236,238,233,.08)}
.sat{position:absolute;right:250px;top:96px;width:16px;height:16px;border-radius:50%%;background:#3ddc97;box-shadow:0 0 0 8px rgba(61,220,151,.15)}
.top{position:absolute;left:84px;top:78px;font:500 22px HG}.top span{color:#8d959a;font-weight:400}
.k{position:absolute;left:84px;top:170px;font:400 22px DM,monospace;color:#8d959a}
h1{position:absolute;left:84px;top:215px;width:910px;font-weight:250;font-size:92px;line-height:.98;letter-spacing:-.05em}h1 b{font-weight:500;color:#fff}
.sub{position:absolute;left:84px;width:880px;font-size:32px;line-height:1.3;color:#a3aaae}.sub b{color:#eceee9;font-weight:600}
.foot{position:absolute;left:84px;right:84px;bottom:84px;display:flex;justify-content:space-between;align-items:flex-end;border-top:1.5px solid rgba(236,238,233,.12);padding-top:26px}
.cta{font-size:26px;line-height:1.35}.cta b{display:block;font-weight:600;color:#fff}.cta span{font:400 21px DM,monospace;color:#3ddc97}
.who{text-align:right;font:400 19px DM,monospace;color:#8d959a;line-height:1.6}.who b{font:600 22px HG;color:#eceee9}
.src{position:absolute;left:84px;bottom:36px;font:400 15px DM,monospace;color:#5d6469;white-space:nowrap}
.list{position:absolute;left:84px;right:84px}.r{display:grid;grid-template-columns:400px 1fr;gap:26px;align-items:center;padding:12px 0;border-top:1.5px solid rgba(236,238,233,.10)}
.nm{display:flex;flex-direction:column;gap:2px;padding-left:28px;position:relative}.nm i{position:absolute;left:0;top:10px;width:14px;height:14px;border-radius:50%%}
.nm b{font-size:27px;font-weight:500}.nm span{font:400 17px DM,monospace;color:#8d959a}
.bar{display:flex;align-items:center;gap:20px}.tr{flex:1;height:14px;border-radius:14px;background:rgba(236,238,233,.08);overflow:hidden}.fl{height:100%%;border-radius:14px}
.v{width:190px;font-size:28px;font-weight:600;white-space:nowrap}.v em{display:block;font:400 16px DM,monospace;color:#8d959a;font-style:normal}
.big{position:absolute;left:84px;top:430px;font-weight:200;font-size:300px;line-height:1;letter-spacing:-.06em}
.chart{position:absolute;left:84px;right:84px;top:820px;height:260px}
.main{position:absolute;left:84px;right:84px;top:165px;bottom:230px;display:flex;flex-direction:column;gap:24px}
.main>*{position:static!important;left:auto!important;top:auto!important;width:auto!important}
.main .big{font-size:230px;line-height:.9}.main .chart{height:230px;margin-top:auto}.main .list{margin-top:6px}
</style></head><body><div class="orb"></div><div class="sat"></div>
<div class="top">OreOrbit <span>· by Bohemia Defense</span></div>%(inner)s
<div class="foot"><div class="cta"><b>%(cta)s</b><span>bohemiadefense.com/atlas</span></div><div class="who"><b>David Madali</b><br>Bohemia Defense · Prague</div></div>
</body></html>""" % {"F": FONTS_URL, "inner": inner[0], "cta": inner[1]})


def social_cards(ref, live, today):
    """Three LinkedIn cards for this week, each with an English and a Czech caption."""
    cards = []
    series = dependency_series(live.get("trade"))
    if series:
        last = series[-1]
        v = round(last["value"] * 100)
        yago = year_ago(series, last)
        dy = (v - round(yago["value"] * 100)) if yago else None
        svg = index_chart(series).replace('class="chart"', 'style="width:100%;height:100%"').replace('class="c-x"', 'font-size="13" fill="#697176" font-family="DM, monospace"')
        inner = ('<div class="main"><div class="k">OreOrbit Dependency Index · %s</div><h1 style="font-size:74px">China\'s share of Europe\'s <b>defence-mineral imports</b></h1>'
                 '<div class="big">%d%%</div><div class="sub">%s</div><div class="chart">%s</div></div>'
                 '<div class="src">Extra-EU import value, at least 3 months, twelve minerals, equal weight · Eurostat Comext via OreOrbit</div>') % (
            window_txt(last).replace("three months to ", "3 months to "), v, ("<b>%+d points</b> from a year earlier" % dy) if dy is not None else "", svg)
        cards.append({"slug": "index", "title": "Dependency Index, %s" % month_txt(last["month"]), "html": card_doc((inner, "The monthly number, with the method")),
                      "en": "China supplied %d%% of the EU's imports of the twelve critical minerals behind Europe's defence industry in the %s%s.\n\nThat's the OreOrbit Dependency Index: each mineral counts equally, so gallium matters as much as lithium. Full breakdown and method in the first comment.\n\n#CriticalRawMaterials #DefenceIndustry #SupplyChain #Europe" % (
                          v, window_txt(last), (", %s from %d%% a year earlier" % ("up" if dy > 0 else "down" if dy < 0 else "unchanged", round(yago["value"] * 100))) if yago else ""),
                      "cs": "Čína za %s dodala do EU %d %% dovozu dvanácti kritických surovin, na kterých stojí evropský obranný průmysl%s.\n\nTo je Index závislosti OreOrbit: každá surovina má stejnou váhu, takže gallium se počítá stejně jako lithium. Rozpad a metodiku najdete v prvním komentáři." % (
                          window_txt(last, cs=True), v, ("; před rokem to bylo %d %%" % round(yago["value"] * 100)) if yago else ""),
                      "link": BASE + "p/dependency-index.html"})
    # Biggest move: year to date against the same months a year earlier, never one month against one month.
    # A single month of a small market can be one shipment (gallium went "97% -> 1%" that way in Sep 2025 -> Sep 2026).
    if series:
        ytd = ytd_shares(live.get("trade"), series[-1]["month"])
        if ytd:
            (y1, n), sh = ytd
            moves = sorted(((round(b * 100) - round(a * 100), m, a, b) for m, (a, b) in sh.items()), key=lambda t: -abs(t[0]))
            if moves and moves[0][0]:
                d, m, a, b = moves[0]
                a, b = round(a * 100), round(b * 100)
                nm = ((ref["materials"].get(m) or {}).get("info") or {}).get("name", m)
                p0, p1 = "%s–%s %d" % (MONTH[0][:3], MONTH[n - 1][:3], y1 - 1), "%s–%s %d" % (MONTH[0][:3], MONTH[n - 1][:3], y1)
                inner = ('<div class="main"><div class="k">Biggest move this year · %s</div><h1 style="font-size:80px">%s: China\'s share <b>%s %d points</b> on a year earlier</h1>'
                         '<div class="list">'
                         '<div class="r"><div class="nm"><i style="background:#555"></i><b>%s</b><span>China\'s share of EU imports</span></div><div class="bar"><div class="tr"><div class="fl" style="width:%d%%;background:#6b7277"></div></div><div class="v">%d%%</div></div></div>'
                         '<div class="r"><div class="nm"><i style="background:%s"></i><b>%s</b><span>China\'s share of EU imports</span></div><div class="bar"><div class="tr"><div class="fl" style="width:%d%%;background:%s"></div></div><div class="v">%d%%</div></div></div></div>'
                         '<div class="sub">%d months added up, against the same months a year earlier. A single month can be one shipment. The full monthly series is on OreOrbit.</div></div>'
                         '<div class="src">Share of extra-EU import value, %s · Eurostat Comext via OreOrbit</div>') % (
                    p1, nm, "up" if d > 0 else "down", abs(d), p0, a, a, COL.get(m, "#eee"), p1, b, COL.get(m, "#eee"), b, n, "%s to %s" % (MONTH[0], MONTH[n - 1]))
                cards.append({"slug": "mover", "title": "%s, %+d points" % (nm, d), "html": card_doc((inner, "Every mineral, month by month")),
                              "en": "%s: China's share of the EU's imports went from %d%% to %d%% (%s to %s %d, against the same months of %d).\n\nWhen one supplier's share moves this much, someone in a European purchasing department either found a second source, or lost one. Monthly data per mineral in the first comment.\n\n#CriticalRawMaterials #SupplyChain #DefenceIndustry" % (
                                  nm, a, b, MONTH[0], MONTH[n - 1], y1, y1 - 1),
                              "cs": "%s: podíl Číny na dovozu do EU se změnil z %d %% na %d %% (%s až %s %d proti stejným měsícům roku %d).\n\nKdyž se podíl jednoho dodavatele pohne takhle, někdo v evropském nákupu buď našel druhý zdroj, nebo ho ztratil. Měsíční data najdete v prvním komentáři." % (
                                  MAT_CS.get(m, nm), a, b, MONTH_CS_NOM[0], MONTH_CS_NOM[n - 1], y1, y1 - 1),
                              "link": BASE + "p/dependency-index.html"})
    wk = dt.date.fromisoformat(today).isocalendar()[1]
    pen, pcs, uses = PRODUCTS[wk % len(PRODUCTS)]
    rows, conc, cn = [], 0, 0
    for m in [x for x in ref["order"] if x in uses]:
        x = (ref["materials"][m].get("worst") or {}).get("x") or {}
        pct, who = x.get("pct"), x.get("who", "China")
        if pct and pct > 65:
            conc += 1
            cn += who == "China"
        rows.append('<div class="r"><div class="nm"><i style="background:%s"></i><b>%s</b><span>%s</span></div><div class="bar"><div class="tr"><div class="fl" style="width:%s%%;background:%s"></div></div><div class="v">%s <em>%s</em></div></div></div>' % (
            COL[m], e(ref["materials"][m]["info"]["name"]), e(uses[m]), pct or 0, COL[m], ("%s%%" % pct) if pct else "China", e(who if pct else "leads, no public total")))
    inner = ('<div class="main"><div class="k">Product spotlight</div><h1 style="font-size:%dpx">%s.<br><b>%d critical minerals.</b></h1><div class="sub">For <b>%d of them, one country controls more than 65%%</b> of a key stage%s.</div>'
             '<div class="list">%s</div></div><div class="src">Leading country\'s share at the tightest stage · USGS, IEA via OreOrbit</div>') % (
        84 if len(pen) <= 14 else 70, e(pen), len(rows), conc, (". China in %d" % cn) if cn else "", "".join(rows[:7]))
    cards.append({"slug": "product", "title": pen, "html": card_doc((inner, "Check your own product in 60 seconds")),
                  "en": ("%s depend on %d of the " + w_en(len(ref["order"])) + " critical minerals. For %d of them, one country controls more than 65%% of a key stage%s.\n\nYou can check your own product type in 60 seconds, free, in OreOrbit's quick check (link in the first comment).\n\n#DefenceIndustry #CriticalRawMaterials #SupplyChain") % (
                      pen, len(rows), conc, (", China in %d" % cn) if cn else ""),
                  "cs": ("%s závisí na %d z " + w_cs(len(ref["order"]), gen=True) + " kritických surovin. U %d z nich ovládá jedna země přes 65 %% klíčové fáze%s.\n\nSvůj typ výrobku si zdarma prověříte za 60 sekund v rychlé kontrole OreOrbit (odkaz v prvním komentáři).") % (
                      pcs, len(rows), conc, (", Čína u %d" % cn) if cn else ""),
                  "link": BASE + "#check"})
    return cards


def social_page(cards, files, today):
    """The private page with this week's cards and captions (not in the sitemap, not indexed)."""
    path = "p/social.html"
    items = "".join("""<section><h2>%s</h2><figure class="sat"><img src="../%s" alt="" width="1080" height="1350" loading="lazy" style="max-width:420px"></figure>
<p><a class="cta" href="../%s" download>Download the picture</a></p>
<h3 class="small">English caption</h3><p class="cite-text" style="white-space:pre-line">%s</p><button type="button" class="copy" data-copy="%s" data-label="Copy the English caption" data-done="Copied" hidden>Copy the English caption</button>
<h3 class="small">Czech caption</h3><p class="cite-text" style="white-space:pre-line">%s</p><button type="button" class="copy" data-copy="%s" data-label="Copy the Czech caption" data-done="Copied" hidden>Copy the Czech caption</button>
<p class="small">First comment: %s</p></section>""" % (e(c["title"]), e(f), e(f), e(c["en"]), e(c["en"]), e(c["cs"]), e(c["cs"]), e(c["link"])) for c, f in zip(cards, files))
    body = '<h1>This week on LinkedIn</h1><p class="lede">Three cards drawn from this week\'s data, with captions. Post one, put the link in the first comment, and answer every comment in the first hour.</p>' + items
    html = page(path, "This week's LinkedIn cards", "Private page", body, [], today, [("Atlas", ""), ("LinkedIn cards", path)])
    return path, html.replace('<meta name="author"', '<meta name="robots" content="noindex, nofollow">\n<meta name="author"', 1)


def embed_page(live, today):
    """A minimal page with the index chart, for journalists to embed with an iframe."""
    path = "p/embed-index.html"
    series = dependency_series(live.get("trade"))
    if not series:
        return path, None
    last = series[-1]
    v = round(last["value"] * 100)
    html = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>OreOrbit Dependency Index</title>
<meta name="robots" content="noindex"><link rel="canonical" href="%(base)sp/dependency-index.html"><link rel="stylesheet" href="../fonts/fonts.css?v=2"><link rel="stylesheet" href="../library.css">
<style>body{margin:0;padding:18px 20px 14px;background:#050607}.e-top{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}.e-n{font-weight:300;font-size:44px;letter-spacing:-.04em;line-height:1}.e-t{color:#a3aaae;font-size:14px;max-width:46ch}.e-s{margin-top:6px;font-size:12px;color:#697176}.e-s a{color:#a3aaae}</style></head>
<body><div class="e-top"><div class="e-n">%(v)d%%</div><div class="e-t">China's share of EU imports of the twelve critical minerals behind Europe's defence, %(month)s</div></div>
%(chart)s
<div class="e-s">OreOrbit Dependency Index · Eurostat Comext · <a href="%(base)sp/dependency-index.html" target="_blank" rel="noopener">OreOrbit by Bohemia Defense</a></div><script src="../library.js?v=133" defer></script></body></html>
""" % {"base": BASE, "v": v, "month": e(window_txt(last)), "chart": index_chart(series)}
    return path, html


# ---------------------------------------------------------------- v3.9: questions, guides and archives

def qa_section(qas, heading="Key questions", sid=None):
    return '<section class="faq"%s><h2>%s</h2>%s</section>' % ((' id="%s"' % sid) if sid else "", heading, "".join('<h3>%s</h3><p>%s</p>' % (e(q), e(a)) for q, a in qas))


def faq_ld(path, qas):
    return {"@type": "FAQPage", "@id": BASE + path + "#faq", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qas]}


def article_ld(path, title, desc, today, published=None, about=None):
    d = {"@type": "Article", "@id": BASE + path + "#article", "headline": title[:110], "description": desc[:300], "dateModified": today, "inLanguage": "en",
         "author": {"@id": PERSON["@id"]}, "publisher": {"@id": ORG["@id"]}, "mainEntityOfPage": BASE + path, "isAccessibleForFree": True}
    if published:
        d["datePublished"] = published
    if about:
        d["about"] = {"@type": "Thing", "name": about}
    return d


def brief_pages(live, today):
    """One dated page per weekly brief, and an archive of them."""
    out, rows = {}, []
    briefs = [b for b in (live.get("briefs") or []) if isinstance(b, dict) and b.get("week")]
    briefs.sort(key=lambda b: b["week"], reverse=True)
    for b in briefs:
        wk = str(b["week"])[:10]
        path = "p/brief-%s.html" % wk
        title = b.get("title") or "The week in data, %s" % day(wk)
        pts = [x for x in (b.get("points") or []) if isinstance(x, dict) and x.get("text")]
        items = "".join('<li style="--c:%s"><span>%s</span>%s</li>' % (COL.get((x.get("materials") or [""])[0], "#3ddc97"), e(x["text"]),
                        (' <a href="%s" rel="noopener">%s</a>' % (e(x["url"]), e(x.get("source") or "Source"))) if str(x.get("url", "")).startswith("https://") else (' <span class="src">%s</span>' % e(x.get("source") or ""))) for x in pts)
        watch = "".join("<li>%s</li>" % e(w) for w in (b.get("watchNext") or []))
        body = ('<article style="--c:#3ddc97"><p class="kicker"><i></i>Weekly brief · week of %s</p><h1>%s</h1><p class="lede">%s</p>'
                '<section><h2>This week</h2><ul class="plain brief">%s</ul></section>%s'
                '<p class="small">Assembled automatically every Monday from OreOrbit\'s own data and the week\'s headlines; no person or AI writes it. Each point links to its source. <a href="briefs.html">All weekly briefs</a></p>%s'
                '<p class="open"><a class="cta" href="../">See this week on the live atlas</a></p></article>') % (
            e(day(wk)), e(title), e(b.get("lede") or ""), items, ('<section><h2>What to watch</h2><ul class="plain">%s</ul></section>' % watch) if watch else "", cite_box(title, path, today))
        desc = ("%s: %s" % (title, b.get("lede") or ""))[:300]
        out[path] = page(path, title, desc, body, [article_ld(path, title, desc, today, wk)], today, [("Atlas", ""), ("Library", "p/index.html"), ("Weekly briefs", "p/briefs.html"), (day(wk), path)])
        rows.append('<li><a href="brief-%s.html">%s</a><span>%s</span></li>' % (wk, e(title), e(_short(b.get("lede") or "", 160))))
    if rows:
        path = "p/briefs.html"
        title = "Weekly briefs on critical minerals and defence"
        body = ('<h1>Weekly briefs</h1><p class="lede">Every Monday OreOrbit assembles a short, dated summary of the week from its own data: deadlines, heat at the plants, conflict near the supply chain, tenders, imports and the top stories.</p>'
                '<ul class="lib">%s</ul>') % "".join(rows)
        out[path] = page(path, title, "Dated weekly summaries of critical minerals and Europe's defence supply chain, from OreOrbit's data.", body,
                         [{"@type": "CollectionPage", "@id": BASE + path + "#page", "name": title, "url": BASE + path, "dateModified": today}], today, [("Atlas", ""), ("Library", "p/index.html"), ("Weekly briefs", path)])
    return out


def index_snapshots(ref, live, today):
    """A permanent page for every month of the Dependency Index, so each figure has a stable address to cite.
    Each page shows the index (version 3), the value first published for the month when it has been revised since, and
    the single-month figure of version 1, used until November 2026. Months before the first full window keep a page with
    the single-month figure only."""
    out = {}
    trade = live.get("trade")
    series = dependency_series(trade)
    names = {m: ((ref["materials"].get(m) or {}).get("info") or {}).get("name", m) for m in ref["order"]}
    per = _trade_months(trade)
    have = {x["month"] for x in series}
    early = []      # version 1 only: months before the first three-month window
    for k in sorted(per):
        if series and k >= series[0]["month"]:
            break
        one = {m: a[0] / a[1] for m, a in per[k].items() if a[1] > 0 and m in INDEX_MINERALS}
        if len(one) >= INDEX_MIN_N and k not in have:
            early.append({"month": k, "m1": sum(one.values()) / len(one), "per1": one})
    allm = [x["month"] for x in early] + [x["month"] for x in series]
    def link(k):
        x = next((y for y in series if y["month"] == k), None)
        fig = round(x["value"] * 100) if x else round(next(y for y in early if y["month"] == k)["m1"] * 100)
        return '<a href="dependency-index-%s.html">%s: %d%%</a>' % (k, e(month_txt(k)), fig)
    def bars(rows):
        return "".join('<li style="--c:%s"><span><a href="%s.html">%s</a></span><span class="pc"><span class="qbar"><span style="width:%.0f%%"></span></span>%d%%</span></li>' % (
            COL.get(m, "#eceee9"), SLUG.get(m, m), e(names.get(m, m)), sh * 100, round(sh * 100)) for m, sh in sorted(rows.items(), key=lambda kv: -kv[1]))
    for i, k in enumerate(allm):
        x = next((y for y in series if y["month"] == k), None)
        path = "p/dependency-index-%s.html" % k
        nav = [link(allm[i - 1])] if i else []
        if i + 1 < len(allm):
            nav.append(link(allm[i + 1]))
        if x:
            v = round(x["value"] * 100)
            yago = year_ago(series, x)
            title = "OreOrbit Dependency Index, %s: %d%%" % (month_txt(k), v)
            quote = "China supplied %d%% of the EU's imports of the twelve critical minerals behind Europe's defence industry in the %s, according to the OreOrbit Dependency Index (Bohemia Defense)%s." % (
                v, window_txt(x), (", against %d%% a year earlier" % round(yago["value"] * 100)) if yago else "")
            v1 = ("<p>Under the single-month method used until %s, %s read %d%%.</p>" % (INDEX_V2_FROM, e(month_txt(k)), round(x["m1"] * 100))) if x.get("m1") is not None else ""
            rv = revision(live, k)
            if rv:
                v1 = "<p>First published as %d%% on %s; revised since with later Eurostat data.</p>" % (round(rv[0] * 100), e(day(rv[1]))) + v1
            thin = x.get("thin") or []
            main = ('<section><h2>By mineral, %s</h2><ul class="idx">%s</ul><p class="small">China\'s share of the value of extra-EU imports, all index products and all months of each mineral\'s window added up.%s Source: Eurostat Comext, via OreOrbit.</p></section>'
                    '<section><h2>Method</h2>%s<p class="small">Version 4 of the index adds up at least three months per mineral, longer for thin markets; <a href="dependency-index.html#versions">method and versions</a>.</p></section>') % (
                e(window_txt(x)), bars(x["per"]), (" Longer window: %s." % e(", ".join("%s %s" % (names.get(m, m), months_txt(x["win"][m], short=True)) for m in thin))) if thin else "", v1)
        else:
            rec = next(y for y in early if y["month"] == k)
            v = round(rec["m1"] * 100)
            title = "OreOrbit Dependency Index, %s: %d%% (single month)" % (month_txt(k), v)
            quote = "China supplied %d%% of the EU's imports of the twelve critical minerals behind Europe's defence industry in %s, under the single-month method of the OreOrbit Dependency Index (Bohemia Defense) used until %s." % (
                v, month_txt(k), INDEX_V2_FROM)
            main = ('<section><h2>By mineral, %s</h2><ul class="idx">%s</ul><p class="small">China\'s share of the value of extra-EU imports in this month alone. Source: Eurostat Comext, via OreOrbit.</p></section>'
                    '<section><h2>Method</h2><p>This month comes before the first full three-month window, so it has only the single-month figure. Single months swing when few shipments arrive; <a href="dependency-index.html#versions">the index</a> adds up at least three months.</p></section>') % (
                e(month_txt(k)), bars(rec["per1"]))
        body = ('<article style="--c:#3ddc97"><p class="kicker"><i></i>OreOrbit Dependency Index · monthly snapshot</p><h1>%s: %d%%</h1><p class="lede">%s</p>%s'
                '<section><h2>Other months</h2><p class="monthnav">%s</p><p><a href="dependency-index.html">The latest index, method and embeddable chart</a></p></section>%s</article>') % (
            e(month_txt(k)), v, e(quote), main, " · ".join(nav), cite_box(title, path, today))
        out[path] = page(path, title, quote[:300], body, [article_ld(path, title, quote, today, k + "-15", "OreOrbit Dependency Index")], today,
                         [("Atlas", ""), ("Library", "p/index.html"), ("Dependency Index", "p/dependency-index.html"), (month_txt(k), path)])
    return out, series


SPACE = [("ga", "gallium arsenide solar cells"), ("ge", "substrates for multi-junction solar cells"), ("ree", "magnets in reaction wheels, actuators and motors"),
         ("ti", "structures, fuel tanks and engines"), ("ni", "superalloys for rocket engines"), ("co", "superalloys for rocket engines"), ("li", "satellite batteries")]


AMMO = [("w", "armour-piercing penetrators, hard-metal tooling", "průbojná jádra, nástroje z tvrdokovu"),
        ("sb", "primers, hardened bullet alloys, tracers", "zápalky, tvrzené slitiny střel, svítící střely"),
        ("mn", "shell and armour steel", "ocel na granáty a pancíře"),
        ("mg", "infrared decoy flares, titanium production", "infračervené klamné cíle, výroba titanu"),
        ("ree", "magnets in fin and guidance actuators", "magnety v servopohonech kormidel a navádění"),
        ("ti", "missile and aircraft structures", "konstrukce raket a letadel"),
        ("ga", "gallium nitride chips in radar and seekers", "čipy z nitridu gallia v radarech a hledačích"),
        ("ge", "infrared optics in sights and seekers", "infračervená optika zaměřovačů a hledačů"),
        ("li", "batteries in guided weapons and soldier systems", "baterie řízených zbraní a výstroje vojáka"),
        ("gr", "battery anodes, nozzles", "anody baterií, trysky")]


def ammo_page(ref, live, today, cs=False):
    """Which minerals ammunition and missiles depend on: every share comes from reference.json and the live trade data."""
    path = "p/ammunition-cs.html" if cs else "p/ammunition.html"
    title = "Které suroviny potřebuje munice a rakety" if cs else "Which critical minerals ammunition and missiles depend on"
    mats = ref["materials"]
    name = (lambda m: MAT_CS.get(m, m)) if cs else (lambda m: (mats[m].get("info") or {}).get("name", m))
    ser = dependency_series(live.get("trade")) if live else []
    last = ser[-1] if ser else None
    rows = "".join('<tr><td><i style="background:%s"></i><a href="%s%s.html">%s</a></td><td>%s</td><td><b>%s</b></td><td data-l="%s">%s</td></tr>' % (
        COL.get(m, "#eee"), SLUG[m], "-cs" if cs else "", e(name(m)), e(ucs if cs else uen), e(_tight(mats[m], m, cs)), "Dovoz z Číny" if cs else "Imports from China",
        ("%d %%" % round(last["per"][m] * 100)) if last and m in last["per"] else "–") for m, uen, ucs in AMMO)
    w, sb = _tight(mats["w"], "w", cs), _tight(mats["sb"], "sb", cs)
    if cs:
        lede = "Suroviny v munici, raketách a jejich elektronice: kdo u každé drží nejužší fázi výroby a kolik z dovozu EU pochází z Číny."
        qas = [("Které suroviny potřebuje munice?", "Hlavně wolfram (%s), antimon (%s) a mangan. Rakety k tomu potřebují vzácné zeminy, titan, gallium a germanium." % (w, sb)),
               ("Proč je u munice problém antimon?", "Je v zápalkách a ve slitinách střel. Nejužší fáze: %s. Čína od září 2024 vyžaduje na jeho vývoz licenci." % sb),
               ("Jak si ověřím vlastní výrobek?", "V atlasu OreOrbit je rychlá kontrola zdarma: vyberete typ výrobku a uvidíte suroviny a rizika.")]
        head = ("Surovina", "K čemu je", "Nejužší fáze, vedoucí země", "Podíl Číny na dovozu EU")
        kicker, h2, note, cta, href = "Obrana · kritické suroviny", "Surovina po surovině", "Světové podíly: USGS a IEA přes OreOrbit. Dovoz EU: hodnota dovozu ze zemí mimo EU, Eurostat Comext. Typické použití; konkrétní konstrukce se liší.", "Zkontrolovat svůj výrobek", "../?lang=cs#check"
    else:
        lede = "The minerals inside ammunition, missiles and their electronics: who holds the tightest stage of each, and how much of the EU's imports come from China."
        qas = [("Which minerals does ammunition depend on?", "Mainly tungsten (%s), antimony (%s) and manganese. Missiles add rare earths, titanium, gallium and germanium." % (w, sb)),
               ("Why is antimony a problem for ammunition?", "It is in primers and bullet alloys. Tightest stage: %s. China has required an export licence for it since September 2024." % sb),
               ("How can a manufacturer check its own product?", "The OreOrbit atlas has a free quick check: pick a product type and see its minerals and risks.")]
        head = ("Mineral", "Use", "Leading country, tightest stage", "China's share of EU imports")
        kicker, h2, note, cta, href = "Defence · critical raw materials", "Mineral by mineral", "World shares: USGS and IEA via OreOrbit. EU imports: value of imports from outside the EU, Eurostat Comext. Typical uses; individual designs differ.", "Check your product", "../#check"
    body = ('<article style="--c:#3ddc97"><p class="kicker"><i></i>%s</p><h1>%s</h1><p class="lede">%s</p><section><h2>%s</h2><table class="tbl tbl-stack"><tr>%s</tr>%s</table><p class="small">%s</p></section>%s%s'
            '<p class="open"><a class="cta" href="%s">%s</a></p></article>') % (
        e(kicker), e(title), e(lede), e(h2), "".join("<th>%s</th>" % e(x) for x in head), rows, e(note), qa_section(qas), (cite_box_cs if cs else cite_box)(title, path, today), href, e(cta))
    art = article_ld(path, title, lede, today, about="Critical raw materials in ammunition and missiles")
    faq = faq_ld(path, qas)
    if cs:
        art, faq = dict(art, inLanguage="cs"), dict(faq, inLanguage="cs")
    return path, page(path, title, lede, body, [art, faq], today,
                      [("Atlas", ""), ("Knihovna" if cs else "Library", "p/index-cs.html" if cs else "p/index.html"), ("Munice" if cs else "Ammunition", path)],
                      lang="cs" if cs else "en", alt="p/ammunition.html" if cs else "p/ammunition-cs.html")


CHECKED = "2026-12-27"   # the day the facts on the two guide pages below were last checked by hand: move it only after checking
MOFCOM18 = "https://english.mofcom.gov.cn/Policies/AnnouncementsOrders/art/2025/art_0dd87cbee7b045bf93fabe6ab2faceee.html"


def _src(url, label):
    return ' <a href="%s" rel="noopener">%s</a>' % (e(url), e(label))


def _guide(path, cs, title, h1, lede, colour, kicker, sections, qas, cta, href, today, crumb, about):
    """One guide page in the shape of the ammunition page: answer first, a few sections, questions, citation."""
    body = ('<article style="--c:%s"><p class="kicker"><i></i>%s</p><h1>%s</h1><p class="lede">%s</p>%s%s%s<p class="open"><a class="cta" href="%s">%s</a></p></article>') % (
        colour, e(kicker), e(h1), e(lede), "".join(sections), qa_section(qas, "Časté otázky" if cs else "Key questions"),
        (cite_box_cs if cs else cite_box)(title, path, today), href, e(cta))
    art, faq = article_ld(path, title, lede, CHECKED, about=about), faq_ld(path, qas)
    if cs:
        art, faq = dict(art, inLanguage="cs"), dict(faq, inLanguage="cs")
    other = path[:-8] + ".html" if cs else path[:-5] + "-cs.html"
    return path, page(path, title, lede, body, [art, faq], today,
                      [("Atlas", ""), ("Knihovna" if cs else "Library", "p/index-cs.html" if cs else "p/index.html"), (crumb, path)],
                      lang="cs" if cs else "en", alt=other)


def monitoring_page(ref, today, cs=False):
    """What supply-risk monitoring for a defence supplier consists of, and which part of it OreOrbit does for free."""
    path = "p/supply-risk-monitoring-cs.html" if cs else "p/supply-risk-monitoring.html"
    c = counts(ref)
    x = "-cs" if cs else ""
    if cs:
        title = "Sledování rizika dodávek kritických surovin pro obranný průmysl"
        h1 = "Jak v obraně hlídat riziko dodávek surovin."
        lede = "Dodavatel pro obranný průmysl potřebuje sledovat čtyři věci: kde se surovina vyrábí, která vývozní pravidla a termíny platí, co se děje v dolech a závodech a kolik Evropa opravdu dováží."
        head = ("Co sledovat", "Na co se ptát", "Kde to najdete zdarma")
        rows = [("Koncentrace", "Vyrábí se v některé fázi hlavně v jediné zemi?", '<a href="index-cs.html">Knihovna: %d surovin</a>' % c["minerals"]),
                ("Pravidla a termíny", "Potřebuje vývoz licenci a do kdy platí výjimka?", '<a href="china-export-controls.html">Čínské kontroly vývozu (anglicky)</a>'),
                ("Doly a závody", "Stojí, hoří nebo se rozšiřuje některý z nich?", '<a href="../?lang=cs">%d lokalit v atlasu</a>' % c["sites"]),
                ("Dovoz do EU", "Kolik pochází z Číny a mění se to?", '<a href="dependency-index-cs.html">Index závislosti</a>')]
        h2a, h2b, h2c = "Čtyři věci ke sledování", "Jak na to za deset minut týdně", "Co veřejná data neukážou"
        steps = ["Projděte rychlou kontrolu v atlasu: vyberete typ výrobku a uvidíte, na kterých surovinách stojí.",
                 "U každé z nich si přečtěte stránku v knihovně a poznamenejte si nejbližší termín.",
                 "Nechte si posílat pondělní přehled zdarma a jednou týdně zkontrolujte, co se změnilo."]
        briefs = "Starší pondělní přehledy (anglicky)"
        gap = "Veřejná data neřeknou, od koho kupuje váš dodavatel. To zjistíte jen dotazem: z které země je surovina, kdo ji zpracoval a kdo z ní udělal slitinu nebo součástku. Ptejte se písemně a chtějte doklad."
        more = ('<a href="crma-article-24.html">Co ukládá velkým výrobcům článek 24 aktu o kritických surovinách (anglicky)</a> · <a href="services-cs.html">Služby Bohemia Defense</a>')
        qas = [("Jak má malý dodavatel pro obranu sledovat riziko dodávek surovin?", lede),
               ("Co je v atlasu OreOrbit zdarma?", "Atlas, rychlá kontrola, knihovna a přehled týdne. Po zadání e-mailu chodí v pondělí stručný přehled. Monitoring je samostatná placená služba popsaná na stránce Služby."),
               ("Zmapuje OreOrbit moje subdodavatele?", "Ne. OreOrbit sleduje suroviny, lokality, pravidla a dovoz. Kdo je ve vašem řetězci, musí doložit vaši dodavatelé.")]
        return _guide(path, True, title, h1, lede, "#3ddc97", "Obrana · dodavatelský řetězec", [
            '<section><h2>%s</h2><table class="tbl tbl-stack"><tr>%s</tr>%s</table></section>' % (h2a, "".join("<th>%s</th>" % e(t) for t in head),
                "".join('<tr><td><b>%s</b></td><td data-l="%s">%s</td><td data-l="%s">%s</td></tr>' % (e(a), e(head[1]), e(b), e(head[2]), l) for a, b, l in rows)),
            '<section><h2>%s</h2><ul class="plain">%s</ul><p><a href="briefs.html">%s</a></p></section>' % (h2b, "".join("<li>%s</li>" % e(t) for t in steps), briefs),
            '<section><h2>%s</h2><p>%s</p><p class="small">%s</p></section>' % (h2c, e(gap), more)],
            qas, "Zkontrolovat svůj výrobek", "../?lang=cs#check", today, "Riziko dodávek", "Supply-risk monitoring for critical raw materials in defence")
    title = "Critical raw materials supply risk monitoring for defence suppliers"
    h1 = "Supply risk monitoring for defence suppliers."
    lede = "A defence supplier needs to watch four things: where each material is made, which export rules and dates apply, what happens at the mines and plants, and how much Europe really imports."
    head = ("What to watch", "The question to ask", "Where to see it for free")
    rows = [("Concentration", "Is any stage of it mostly in one country?", '<a href="index.html">Library: %d minerals</a>' % c["minerals"]),
            ("Rules and dates", "Does export need a licence, and until when does an exemption run?", '<a href="china-export-controls.html">China\'s export controls</a>'),
            ("Mines and plants", "Has one stopped, caught fire or started expanding?", '<a href="../">%d sites on the atlas</a>' % c["sites"]),
            ("EU imports", "How much comes from China, and is that changing?", '<a href="dependency-index.html">Dependency Index</a>')]
    steps = ["Run the quick check on the atlas: pick a product type and see which minerals it rests on.",
             "For each of them, read the library page and note the next date.",
             "Have the free Monday brief sent to you and check once a week what has changed."]
    gap = "Public data will not tell you who your supplier buys from. You only find that out by asking: which country the material comes from, who refined it and who made the alloy or part. Ask in writing and ask for evidence."
    more = '<a href="crma-article-24.html">What Article 24 of the Critical Raw Materials Act asks of large manufacturers</a> · <a href="services.html">Services from Bohemia Defense</a>'
    qas = [("How can a small defence supplier monitor raw-material supply risk?", lede),
           ("What is free on the OreOrbit atlas?", "The atlas, the quick check, the library and This week. With an email address you also get a short brief every Monday. Monitoring is a separate paid service, described on the Services page."),
           ("Does OreOrbit map my sub-suppliers?", "No. OreOrbit watches materials, sites, rules and imports. Who is in your own chain has to be shown by your suppliers.")]
    return _guide(path, False, title, h1, lede, "#3ddc97", "Defence · supply chain", [
        '<section><h2>Four things to watch</h2><table class="tbl tbl-stack"><tr>%s</tr>%s</table></section>' % ("".join("<th>%s</th>" % e(t) for t in head),
            "".join('<tr><td><b>%s</b></td><td data-l="%s">%s</td><td data-l="%s">%s</td></tr>' % (e(a), e(head[1]), e(b), e(head[2]), l) for a, b, l in rows)),
        '<section><h2>Ten minutes a week</h2><ul class="plain">%s</ul><p><a href="briefs.html">Earlier Monday briefs</a></p></section>' % "".join("<li>%s</li>" % e(t) for t in steps),
        '<section><h2>What public data cannot show</h2><p>%s</p><p class="small">%s</p></section>' % (e(gap), more)],
        qas, "Check your product", "../#check", today, "Supply risk", "Supply-risk monitoring for critical raw materials in defence")


def samarium_page(ref, live, today, cs=False):
    """Samarium outside China, stage by stage. Every company fact carries its own source; see CHECKED."""
    path = "p/samarium-cs.html" if cs else "p/samarium.html"
    lynas = "https://www.listcorp.com/asx/lyc/lynas-rare-earths-limited/news/lynas-malaysia-produces-first-samarium-oxide-3329905.html"
    solvay = "https://www.solvay.com/en/press-release/solvay-strengthens-rare-earth-supply-chain-us-permag-and-lcm-agreement"
    lcm = "https://lesscommonmetals.com/our-services/co-reduced-products/"
    arnold = "https://www.arnoldmagnetics.com/blog/chinas-rare-earth-export-delays-2025-2026-magnet-supply-chain-outlook/"
    vac = "https://vacuumschmelze.com/products/permanent-magnets/smco-magnets-vacomax"
    dfars = "https://www.acquisition.gov/dfars/225.7018-2-restriction."
    im = (((live or {}).get("imagery") or {}).get("sites") or {}).get("lynas-kuantan") or {}
    pic = ""
    if im.get("now"):
        cap = ("Závod Lynas v Kuantanu, Sentinel-2, %s. Obsahuje upravená data Copernicus Sentinel-2." % day_cs(im.get("nowDate")) if cs else
               "The Lynas plant in Kuantan, Sentinel-2, %s. Contains modified Copernicus Sentinel-2 data." % day(im.get("nowDate")))
        pic = '<figure class="sat"><img src="../%s" alt="%s" width="700" height="700" loading="lazy"><figcaption>%s</figcaption></figure>' % (
            e(im["now"]), e("Satelitní snímek závodu Lynas v Kuantanu" if cs else "Satellite picture of the Lynas plant in Kuantan"), e(cap))
    if cs:
        title = "Samarium mimo Čínu: kdo ho dodává pro magnety SmCo"
        h1 = "Samarium se vyrábí i mimo Čínu. Zatím jen na málo místech."
        lede = "Lynas v Malajsii poprvé vyrobil oddělený oxid samaria v březnu 2026. Francouzský Solvay oznámil spolupráci, v níž ho bude dodávat americkému výrobci magnetů Permag. Kov, slitina a magnet jsou další tři kroky a každý může dělat jiná firma."
        head = ("Krok", "Kdo mimo Čínu", "Stav podle firmy")
        rows = [("Oxid", "Lynas, Malajsie", "první výroba v březnu 2026" + _src(lynas, "oznámení")),
                ("Oxid", "Solvay, La Rochelle, Francie", "spolupráce pro americký Permag oznámená v listopadu 2025; firma mluví o příštích třech až pěti letech" + _src(solvay, "tisková zpráva")),
                ("Kov a slitina", "Less Common Metals, Velká Británie, patří americké USA Rare Earth", "nabízí práškovou slitinu samarium-kobalt" + _src(lcm, "stránka firmy") + "; ve spolupráci se Solvay má na starosti výrobu kovu" + _src(solvay, "tisková zpráva")),
                ("Magnet", "Arnold Magnetic Technologies", "uvádí výrobu SmCo ve Švýcarsku a Thajsku a zajištěné samarium mimo Čínu" + _src(arnold, "text firmy")),
                ("Magnet", "Vacuumschmelze, německá firma", "nabízí magnety SmCo pod značkou VACOMAX; stránka výrobku neuvádí, kde vznikají" + _src(vac, "stránka firmy")),
                ("Magnet", "Permag, USA", "partner dohody se Solvay" + _src(solvay, "tisková zpráva"))]
        china = "Od 4. dubna 2025 potřebuje vývoz samaria z Číny licenci: kov, slitiny se samariem, oxid, sloučeniny i materiál pro magnety samarium-kobalt."
        china2 = "Toto opatření nepatří do balíčku z října 2025, jehož část Čína v listopadu 2025 pozastavila."
        us = "Americké obranné zakázky mají pro magnety samarium-kobalt vlastní pravidlo původu, které se u smluv uzavřených od 1. ledna 2027 rozšiřuje. Má výjimky."
        ask = ["Kdo oddělil samarium v našich magnetech a ve které zemi?", "Kdo z něj vyrobil kov a slitinu?", "Kdo slisoval a slinoval magnet?", "Máte na to doklad? Země odeslání nestačí."]
        qas = [("Kde se dá koupit samarium mimo Čínu?", lede),
               ("Potřebuje samarium z Číny vývozní licenci?", china + " " + china2),
               ("Proč se samarium používá v obraně?", "Magnety samarium-kobalt drží vlastnosti i za vysokých teplot, proto se používají například v navádění střel.")]
        return _guide(path, True, title, h1, lede, "#a78bfa", "Vzácné zeminy · ověřeno " + day_cs(CHECKED), [pic,
            '<section><h2>Od oxidu k magnetu</h2><table class="tbl tbl-stack"><tr>%s</tr>%s</table><p class="small">Uvádíme jen to, co firmy samy zveřejnily. Seznam nemusí být úplný.</p></section>' % (
                "".join("<th>%s</th>" % e(t) for t in head),
                "".join('<tr><td><b>%s</b></td><td data-l="%s">%s</td><td data-l="%s">%s</td></tr>' % (e(a), e(head[1]), e(b), e(head[2]), t) for a, b, t in rows)),
            '<section><h2>Co platí pro vývoz z Číny</h2><p>%s%s</p><p>%s</p><p>%s%s</p></section>' % (e(china), _src(MOFCOM18, "oznámení MOFCOM č. 18/2025"), e(china2), e(us), _src(dfars, "DFARS 225.7018")),
            '<section><h2>Na co se zeptat dodavatele</h2><ul class="plain">%s</ul><p><a href="rare-earths-cs.html">Vzácné zeminy: podíly zemí a dovoz do EU</a></p></section>' % "".join("<li>%s</li>" % e(t) for t in ask)],
            qas, "Zkontrolovat svůj výrobek", "../?lang=cs#check", today, "Samarium", "Samarium supply outside China")
    title = "Samarium outside China: who supplies it for SmCo magnets"
    h1 = "Samarium is made outside China, but in few places."
    lede = "Lynas first produced separated samarium oxide in Malaysia in March 2026. Solvay in France has announced a partnership to supply it to Permag, a magnet maker in the United States. Metal, alloy and magnet are three further steps, and each can be a different company."
    head = ("Step", "Who, outside China", "Status, as the company states it")
    rows = [("Oxide", "Lynas, Malaysia", "first produced in March 2026" + _src(lynas, "announcement")),
            ("Oxide", "Solvay, La Rochelle, France", "partnership to supply Permag in the United States, announced in November 2025, with a horizon of three to five years" + _src(solvay, "release")),
            ("Metal and alloy", "Less Common Metals, United Kingdom, owned by USA Rare Earth", "offers samarium-cobalt alloy powder" + _src(lcm, "company page") + "; does the metal-making step in the Solvay partnership" + _src(solvay, "release")),
            ("Magnet", "Arnold Magnetic Technologies", "states SmCo manufacturing in Switzerland and Thailand, with samarium secured outside China" + _src(arnold, "company post")),
            ("Magnet", "Vacuumschmelze, a German company", "offers SmCo magnets as VACOMAX; the product page does not say where they are made" + _src(vac, "company page")),
            ("Magnet", "Permag, United States", "partner in the Solvay agreement" + _src(solvay, "release"))]
    china = "Since 4 April 2025 samarium has needed a Chinese export licence: the metal, samarium alloys, the oxide, compounds and samarium-cobalt magnet materials."
    china2 = "This measure is separate from the October 2025 package that China partly paused in November 2025."
    us = "US defence contracts have their own sourcing rule for samarium-cobalt magnets, which widens for contracts awarded from 1 January 2027. It has exceptions."
    ask = ["Who separated the samarium in our magnets, and in which country?", "Who turned it into metal and alloy?", "Who pressed and sintered the magnet?", "Do you have evidence of that, not just the country it was shipped from?"]
    qas = [("Where can Europe get samarium outside China?", lede),
           ("Does samarium from China need an export licence?", china + " " + china2),
           ("Why does defence use samarium?", "Samarium-cobalt magnets keep working at high temperatures, so they are used in missile guidance, among other things.")]
    return _guide(path, False, title, h1, lede, "#a78bfa", "Rare earths · checked " + day(CHECKED), [pic,
        '<section><h2>From oxide to magnet</h2><table class="tbl tbl-stack"><tr>%s</tr>%s</table><p class="small">Only what the companies have published themselves. The list may not be complete.</p></section>' % (
            "".join("<th>%s</th>" % e(t) for t in head),
            "".join('<tr><td><b>%s</b></td><td data-l="%s">%s</td><td data-l="%s">%s</td></tr>' % (e(a), e(head[1]), e(b), e(head[2]), t) for a, b, t in rows)),
        '<section><h2>China\'s licence rule</h2><p>%s%s</p><p>%s</p><p>%s%s</p></section>' % (e(china), _src(MOFCOM18, "MOFCOM Announcement No. 18 of 2025"), e(china2), e(us), _src(dfars, "DFARS 225.7018")),
        '<section><h2>What to ask your supplier</h2><ul class="plain">%s</ul><p><a href="rare-earths.html">Rare earths: country shares and EU imports</a></p></section>' % "".join("<li>%s</li>" % e(t) for t in ask)],
        qas, "Check your product", "../#check", today, "Samarium", "Samarium supply outside China")


CRMA_TEXT = "https://eur-lex.europa.eu/eli/reg/2024/1252/oj/eng"
CRMA_AMEND = "https://oeil.europarl.europa.eu/oeil/en/procedure-file?reference=2025/0385(COD)"
# Annex I (strategic) of Regulation 2024/1252 for the atlas's minerals, with the form the law names. Antimony is only in Annex II.
CRMA_STRATEGIC = {"ree": ("magnet rare earths", "vzácné zeminy pro magnety"), "ti": ("titanium metal", "kovový titan"), "w": ("", ""),
                  "mg": ("magnesium metal", "kovový hořčík"), "mn": ("battery grade", "bateriová kvalita"), "ga": ("", ""), "ge": ("", ""),
                  "li": ("battery grade", "bateriová kvalita"), "co": ("", ""), "ni": ("battery grade", "bateriová kvalita"), "gr": ("battery grade", "bateriová kvalita")}


def _cells(head, rows):
    """A three-column table that stacks on a phone. Cells are HTML; escape before calling."""
    return '<table class="tbl tbl-stack"><tr>%s</tr>%s</table>' % ("".join("<th>%s</th>" % e(t) for t in head),
        "".join('<tr><td><b>%s</b></td><td data-l="%s">%s</td><td data-l="%s">%s</td></tr>' % (a, e(head[1]), b, e(head[2]), c) for a, b, c in rows))


def crma_guide_page(ref, today, cs=False):
    """The Critical Raw Materials Act in plain words, checked against the regulation's text on CHECKED."""
    path = "p/critical-raw-materials-act-cs.html" if cs else "p/critical-raw-materials-act.html"
    x = "-cs" if cs else ""
    rows = []
    for m in ref["order"]:
        name = MAT_CS[m] if cs else ((ref["materials"][m].get("info") or {}).get("name", m))
        strat = CRMA_STRATEGIC.get(m)
        form = strat[1 if cs else 0] if strat else ""
        if cs:
            st = "strategická i kritická" if strat else "jen kritická"
        else:
            st = "strategic and critical" if strat else "critical only"
        if not strat:
            form = "není na seznamu strategických" if cs else "not on the strategic list"
        rows.append(('<a href="%s%s.html">%s</a>' % (SLUG[m], x, e(name)), e(st), e(form or ("všechny formy" if cs else "as a whole"))))
    n = counts(ref)["minerals"]
    n_strat = sum(1 for m in ref["order"] if m in CRMA_STRATEGIC)
    if cs:
        title = "Akt o kritických surovinách srozumitelně (CRMA)"
        h1 = "Akt o kritických surovinách srozumitelně."
        lede = "Nařízení Evropské unie 2024/1252 je v platnosti od 23. května 2024. Vyjmenovává 34 kritických surovin, z toho 17 strategických, a stanoví cíle do roku 2030."
        goals = [("Těžba", "aspoň 10 %", "roční spotřeby strategických surovin v EU"), ("Zpracování", "aspoň 40 %", "roční spotřeby"),
                 ("Recyklace", "aspoň 25 %", "roční spotřeby"), ("Jedna třetí země", "nejvýš 65 %", "spotřeby každé strategické suroviny v kterékoli fázi zpracování")]
        proj = "Projekt, který Komise uzná za strategický, má mít povolení do 27 měsíců, pokud zahrnuje těžbu, a do 15 měsíců, pokud jde jen o zpracování nebo recyklaci. Posouzení vlivů na životní prostředí se do lhůty zčásti nepočítá."
        firms = "Povinnost prověřit řetězec (článek 24) mají velké firmy, tedy s více než 500 zaměstnanci a čistým celosvětovým obratem nad 150 milionů eur, které ze strategických surovin vyrábějí vyjmenované technologie, například letadla, drony, raketové nosiče, družice, trakční motory nebo pokročilé čipy. Aspoň jednou za tři roky mají zmapovat, kde se suroviny těží, zpracovávají a recyklují, a posoudit zranitelnost."
        change = "Komise 3. prosince 2025 navrhla novelu. Evropský parlament přijal postoj 20. října 2026 a jedná se s Radou. K 27. prosinci 2026 novela přijatá nebyla."
        qas = [("Co je akt o kritických surovinách?", lede), ("Jsou cíle pro rok 2030 závazné pro firmy?", "Ne. Jsou to cíle pro Komisi a členské státy. Firmám ukládá povinnosti třeba článek 24 (velkým firmám) a pravidla o permanentních magnetech v některých výrobcích."),
               ("Týká se nařízení malých dodavatelů?", "Článek 24 jim povinnost neukládá. Pravidla o magnetech (články 28 a 29) ale platí pro každého, kdo vyjmenované výrobky uvádí na trh, bez ohledu na velikost. Velcí zákazníci se navíc mohou ptát, odkud jejich materiál je.")]
        return _guide(path, True, title, h1, lede, "#3ddc97", "Právo EU · ověřeno " + day_cs(CHECKED), [
            '<section><h2>Které suroviny z atlasu jsou strategické</h2><p>%s z %d surovin v atlasu je na seznamu strategických. Antimon je jen kritický.</p>%s</section>' % (n_strat, n, _cells(("Surovina", "Zařazení", "Forma u strategické"), rows)),
            '<section><h2>Cíle do roku 2030</h2>%s<p class="small">Cíle, ne povinnosti jednotlivých firem.</p></section>' % _cells(("Oblast", "Cíl", "Z čeho"), [(e(a), e(b), e(c)) for a, b, c in goals]),
            '<section><h2>Rychlejší povolení pro strategické projekty</h2><p>%s</p></section>' % e(proj),
            '<section><h2>Co musí velké firmy</h2><p>%s</p><p><a href="crma-article-24.html">Článek 24 podrobně (anglicky)</a></p></section>' % e(firms),
            '<section><h2>Magnety v některých výrobcích</h2><p>%s</p></section>' % e("Kdo uvádí na trh například motorová vozidla, elektromotory, průmyslové roboty nebo větrné generátory, bude muset označit permanentní magnety a u části výrobků zveřejnit podíl recyklovaného materiálu. Začátek závisí na prováděcích předpisech Komise. Výrobky určené především pro obranu nebo kosmonautiku jsou z těchto pravidel vyňaté (články 28 a 29)."),
            '<section><h2>Co se mění</h2><p>%s%s</p><p class="small">Výklad pro orientaci, ne právní rada. Platí znění nařízení:%s</p></section>' % (e(change), _src(CRMA_AMEND, "stav návrhu v Evropském parlamentu"), _src(CRMA_TEXT, "EUR-Lex"))],
            qas, "Zkontrolovat svůj výrobek", "../?lang=cs#check", today, "Akt o kritických surovinách", "EU Critical Raw Materials Act")
    title = "The EU Critical Raw Materials Act in plain words (CRMA)"
    h1 = "The Critical Raw Materials Act in plain words."
    lede = "Regulation (EU) 2024/1252 has been in force since 23 May 2024. It lists 34 critical raw materials, 17 of them strategic, and sets goals for 2030."
    goals = [("Extraction", "at least 10%", "of the EU's annual consumption of strategic raw materials"), ("Processing", "at least 40%", "of annual consumption"),
             ("Recycling", "at least 25%", "of annual consumption"), ("Any one third country", "no more than 65%", "of consumption of each strategic raw material, at any stage of processing")]
    proj = "A project the Commission recognises as strategic should get its permits within 27 months if it involves extraction, and within 15 months if it is only processing or recycling. Part of the environmental impact assessment does not count towards these limits."
    firms = "The duty to check the supply chain (Article 24) falls on large companies, with more than 500 employees and a net worldwide turnover above EUR 150 million, that use strategic raw materials to make listed technologies, such as aircraft, drones, rocket launchers, satellites, traction motors or advanced chips. At least every three years they map where those materials are extracted, processed and recycled, and assess how vulnerable they are."
    change = "The Commission proposed amendments on 3 December 2025. The European Parliament adopted its position on 20 October 2026 and talks with the Council followed. As of 27 December 2026 the amendment had not been adopted."
    qas = [("What is the Critical Raw Materials Act?", lede), ("Are the 2030 goals binding on companies?", "No. They are goals for the Commission and the member states. Company duties include Article 24, for large companies, and the rules on permanent magnets in certain products."),
           ("Does it affect small suppliers?", "Article 24 puts no duty on them. The magnet rules (Articles 28 and 29) apply to anyone who places the listed products on the market, whatever their size. Large customers may also ask where their material comes from.")]
    return _guide(path, False, title, h1, lede, "#3ddc97", "EU law · checked " + day(CHECKED), [
        '<section><h2>Which minerals on the atlas are strategic</h2><p>%s of the %d minerals on the atlas are on the strategic list. Antimony is critical only.</p>%s</section>' % (str(w_en(n_strat)).capitalize(), n, _cells(("Mineral", "Status", "Form named as strategic"), rows)),
        '<section><h2>The 2030 goals</h2>%s<p class="small">Goals, not duties of individual companies.</p></section>' % _cells(("Area", "Goal", "Measured against"), [(e(a), e(b), e(c)) for a, b, c in goals]),
        '<section><h2>Faster permits for strategic projects</h2><p>%s</p></section>' % e(proj),
        '<section><h2>What large companies must do</h2><p>%s</p><p><a href="crma-article-24.html">Article 24 in detail</a></p></section>' % e(firms),
        '<section><h2>Magnets in certain products</h2><p>%s</p></section>' % e("Anyone placing products such as motor vehicles, electric motors, industrial robots or wind turbine generators on the market will have to label permanent magnets and, for some of those products, publish the share of recycled material. The start dates depend on further Commission acts. Products primarily designed for defence or space are exempt from these rules (Articles 28 and 29)."),
        '<section><h2>What is changing</h2><p>%s%s</p><p class="small">An explainer, not legal advice. The text of the regulation prevails:%s</p></section>' % (e(change), _src(CRMA_AMEND, "status of the proposal"), _src(CRMA_TEXT, "EUR-Lex"))],
        qas, "Check your product", "../#check", today, "Critical Raw Materials Act", "EU Critical Raw Materials Act")


def gallium_europe_page(ref, live, today, cs=False):
    """Who makes gallium in Europe. Every company fact carries its own source; see CHECKED."""
    path = "p/gallium-europe-cs.html" if cs else "p/gallium-europe.html"
    m1 = "https://www.metlen.com/news/press-releases/metlen-signs-landmark-gallium-supply-agreement/"
    m2 = "https://www.metlen.com/news/press-releases/metlen-attracts-global-commercial-interest-in-european-gallium/"
    eib = "https://www.eib.org/en/press/all/2026-011-eib-backs-europe-s-first-gallium-production-investment-with-eur90-million-financing-to-metlen-in-greece"
    fs = "https://ec.europa.eu/commission/presscorner/api/files/attachment/883011/Factsheet%20-%20Critical%20Raw%20Materials%20Strategic%20Projects.pdf"
    u26, u25 = "https://pubs.usgs.gov/periodicals/mcs2026/mcs2026-gallium.pdf", "https://pubs.usgs.gov/periodicals/mcs2025/mcs2025-gallium.pdf"
    im = (((live or {}).get("imagery") or {}).get("sites") or {}).get("metlen-gallium") or {}
    pic = ""
    if im.get("now"):
        cap = ("Závod Metlen v Řecku, Sentinel-2, %s. Obsahuje upravená data Copernicus Sentinel-2." % day_cs(im.get("nowDate")) if cs else
               "The Metlen plant in Greece, Sentinel-2, %s. Contains modified Copernicus Sentinel-2 data." % day(im.get("nowDate")))
        pic = '<figure class="sat"><img src="../%s" alt="%s" width="700" height="700" loading="lazy"><figcaption>%s</figcaption></figure>' % (
            e(im["now"]), e("Satelitní snímek závodu Metlen" if cs else "Satellite picture of the Metlen plant"), e(cap))
    if cs:
        title = "Kdo v Evropě vyrábí gallium"
        h1 = "V Unii se gallium rafinuje, z rudy se zatím nezískává."
        lede = "Surové (primární) gallium se v Unii naposledy vyrábělo v roce 2016. Slovensko patří podle americké geologické služby USGS k hlavním výrobcům vysoce čistého gallia. Řecký Metlen staví novou výrobu na 50 tun ročně a komerční provoz plánuje na třetí čtvrtletí 2027."
        rows = [("Slovensko", "rafinace na vysokou čistotu a získávání z výrobního odpadu", "v provozu podle údajů za rok 2024; USGS firmu neuvádí" + _src(u25, "USGS 2025 (PDF)")),
                ("Metlen", "Řecko, nová výroba z oxidu hlinitého", "ve výstavbě, komerční výroba plánovaná na 3. čtvrtletí 2027" + _src(m2, "oznámení firmy")),
                ("GaRefine (CMK)", "Slovensko, recyklace", "vybraný strategický projekt EU" + _src(fs, "přehled Komise (PDF)"))]
        sold = "Metlen oznámil, že zhruba čtvrtinu roční produkce si zajistila americká technologická firma a až 16 % velká japonská chemická firma. Kdo chce řecké gallium, ať se ptá brzy."
        why = "Čína v roce 2025 vyrobila 99 % světového primárního gallia (USGS) a na vývoz od roku 2023 vyžaduje licenci. Gallium se používá v čipech z nitridu gallia pro radary a elektronický boj a v solárních článcích pro družice."
        ask = ["Odkud je gallium v našich čipech nebo polovodičových deskách?", "Kdo ho rafinoval na potřebnou čistotu?", "Máte na to doklad? Země odeslání nestačí."]
        qas = [("Které evropské firmy vyrábějí gallium?", lede), ("Vyrábí už Metlen gallium komerčně?", "Zatím ne. Firma plánuje komerční výrobu na třetí čtvrtletí 2027."),
               ("Je Metlen jediný evropský projekt?", "Ne. Mezi strategickými projekty EU je i recyklační GaRefine na Slovensku.")]
        return _guide(path, True, title, h1, lede, "#22d3ee", "Gallium · ověřeno " + day_cs(CHECKED), [pic,
            '<section><h2>Kdo a v jakém stavu</h2>%s<p class="small">Primární gallium je první, málo čistý kov získaný při zpracování bauxitu nebo zinku. Rafinace ho, případně kov z odpadu, vyčistí na úroveň potřebnou pro čipy. Německo primární výrobu ukončilo v roce 2016, Maďarsko v roce 2015 (USGS).</p></section>' % _cells(("Kdo", "Kde a jak", "Stav"), [(e(a), e(b), c) for a, b, c in rows]),
            '<section><h2>Část produkce je už zamluvená</h2><p>%s%s%s</p></section>' % (e(sold), _src(m1, "dohoda z července 2026"), _src(m2, "oznámení z října 2026")),
            '<section><h2>Proč na tom záleží</h2><p>%s</p><p>EIB na řecký projekt schválila 90 milionů eur, a to na těžbu bauxitu i na novou výrobu gallia.%s</p><p><a href="gallium-cs.html">Gallium: podíly zemí a dovoz do EU</a></p></section>' % (e(why), _src(eib, "tisková zpráva EIB") + _src(u26, "USGS 2026 (PDF)")),
            '<section><h2>Na co se zeptat dodavatele</h2><ul class="plain">%s</ul></section>' % "".join("<li>%s</li>" % e(t) for t in ask)],
            qas, "Zkontrolovat svůj výrobek", "../?lang=cs#check", today, "Gallium v Evropě", "Gallium production in Europe")
    title = "Who produces gallium in Europe"
    h1 = "The EU refines gallium but does not yet make it from ore."
    lede = "Primary gallium was last produced in the EU in 2016. The US Geological Survey lists Slovakia among the main producers of high-purity gallium. Metlen in Greece is building new production of 50 tonnes a year and plans commercial output in the third quarter of 2027."
    rows = [("Slovakia", "refining to high purity and recovery from manufacturing scrap", "producing according to 2024 data; USGS names no company" + _src(u25, "USGS 2025 (PDF)")),
            ("Metlen", "Greece, new production from alumina refining", "under construction, commercial production planned for Q3 2027" + _src(m2, "company release")),
            ("GaRefine (CMK)", "Slovakia, recycling", "selected as an EU Strategic Project" + _src(fs, "Commission factsheet (PDF)"))]
    sold = "Metlen says a US technology company has taken about a quarter of its annual output and a major Japanese chemical company up to 16%. If you want Greek gallium, ask early."
    why = "China made 99% of the world's primary gallium in 2025 (USGS) and has required an export licence for it since 2023. Gallium goes into gallium nitride chips for radar and electronic warfare and into solar cells for satellites."
    ask = ["Where does the gallium in our chips or wafers come from?", "Who refined it to the purity we need?", "Do you have evidence of that, not just the country it was shipped from?"]
    qas = [("Which European companies produce gallium?", lede), ("Does Metlen produce gallium?", "Not commercially yet. The company plans commercial production in the third quarter of 2027."),
           ("Is Metlen the only European gallium project?", "No. GaRefine, a recycling project in Slovakia, is also an EU Strategic Project for gallium.")]
    return _guide(path, False, title, h1, lede, "#22d3ee", "Gallium · checked " + day(CHECKED), [pic,
        '<section><h2>Who, and at what stage</h2>%s<p class="small">Primary gallium is the first, low-purity metal taken from bauxite or zinc processing. Refining brings it, or recovered scrap, to the purity chips need. Germany stopped primary production in 2016 and Hungary in 2015 (USGS).</p></section>' % _cells(("Who", "Where and how", "Status"), [(e(a), e(b), c) for a, b, c in rows]),
        '<section><h2>Part of the output is already taken</h2><p>%s%s%s</p></section>' % (e(sold), _src(m1, "July 2026 agreement"), _src(m2, "October 2026 release")),
        '<section><h2>Why it matters</h2><p>%s</p><p>The European Investment Bank approved EUR 90 million for the Greek project, which covers bauxite mining as well as the new gallium plant.%s</p><p><a href="gallium.html">Gallium: country shares and EU imports</a></p></section>' % (e(why), _src(eib, "EIB release") + _src(u26, "USGS 2026 (PDF)")),
        '<section><h2>What to ask your supplier</h2><ul class="plain">%s</ul></section>' % "".join("<li>%s</li>" % e(t) for t in ask)],
        qas, "Check your product", "../#check", today, "Gallium in Europe", "Gallium production in Europe")


# Ukraine: internationally recognised borders (Natural Earth, public domain, simplified). Positions of the deposits are
# approximate, read from the maps of the State Service of Geology and Subsoil of Ukraine. Kept here, not in
# reference.json, so they do not change the atlas's count of sites. UA_CHECKED dates the war status: recheck before moving it.
UA_CHECKED = "2026-12-27"
UA_OUTLINE = [[31.76,52.1],[31.91,52.03],[32.23,52.08],[32.39,52.33],[32.91,52.24],[33.18,52.37],[33.48,52.36],[33.51,52.29],[33.8,52.35],[34.07,52.16],[34.1,51.95],[34.41,51.78],[34.38,51.71],[34.09,51.67],[34.22,51.51],[34.19,51.39],[34.31,51.33],[34.19,51.25],[34.61,51.23],[34.67,51.17],[35.08,51.21],[35.14,51.06],[35.36,51.03],[35.28,50.94],[35.47,50.67],[35.38,50.62],[35.61,50.35],[36.11,50.42],[36.27,50.28],[36.41,50.3],[36.59,50.2],[36.85,50.32],[37.42,50.43],[37.6,50.29],[37.6,50.2],[38.0,49.9],[38.17,49.94],[38.17,50.06],[38.3,50.06],[38.36,49.98],[38.66,49.97],[38.94,49.8],[39.16,49.87],[39.26,49.74],[39.56,49.72],[39.62,49.61],[39.8,49.54],[40.12,49.59],[40.03,49.49],[40.16,49.33],[40.14,49.25],[39.92,49.05],[39.7,49.03],[39.67,48.97],[39.76,48.9],[40.05,48.85],[39.98,48.79],[39.78,48.81],[39.63,48.59],[39.86,48.56],[39.92,48.38],[39.82,48.31],[39.99,48.25],[39.76,48.01],[39.73,47.82],[38.88,47.86],[38.73,47.68],[38.32,47.59],[38.19,47.3],[38.3,47.26],[38.14,47.04],[38.07,47.1],[37.55,47.08],[37.34,46.88],[37.23,46.94],[36.85,46.8],[36.77,46.64],[36.8,46.72],[36.7,46.78],[36.4,46.72],[36.28,46.61],[36.19,46.67],[35.9,46.65],[35.49,46.45],[35.18,46.15],[35.0,46.07],[35.34,46.34],[35.27,46.35],[35.28,46.44],[35.19,46.51],[35.21,46.4],[35.11,46.3],[34.81,46.17],[34.96,45.79],[35.33,45.37],[35.52,45.3],[35.72,45.34],[35.83,45.47],[35.99,45.36],[36.28,45.48],[36.58,45.43],[36.64,45.35],[36.5,45.35],[36.44,45.27],[36.44,45.07],[35.85,44.99],[35.71,45.09],[35.51,45.11],[35.37,44.94],[35.26,44.96],[35.08,44.79],[34.95,44.84],[34.5,44.74],[34.33,44.55],[33.96,44.38],[33.72,44.4],[33.37,44.58],[33.57,44.62],[33.52,44.63],[33.52,44.79],[33.62,44.93],[33.54,45.12],[33.4,45.19],[33.26,45.16],[32.9,45.35],[32.59,45.32],[32.48,45.41],[33.17,45.78],[33.69,45.86],[33.78,45.93],[33.62,45.95],[33.61,46.15],[33.52,46.05],[33.42,46.05],[33.21,46.13],[33.24,46.22],[33.12,46.14],[32.5,46.08],[32.26,46.13],[32.27,46.2],[31.89,46.32],[31.79,46.29],[32.05,46.41],[31.75,46.5],[31.69,46.43],[31.51,46.59],[32.32,46.46],[32.65,46.65],[32.34,46.56],[32.02,46.63],[31.94,46.76],[31.98,47.01],[31.87,47.03],[31.9,47.09],[31.74,47.26],[31.87,47.09],[31.84,47.01],[31.97,46.94],[31.86,46.81],[31.89,46.64],[31.49,46.63],[31.61,46.83],[31.51,46.75],[31.44,46.8],[31.51,46.72],[31.42,46.63],[30.85,46.55],[30.76,46.52],[30.77,46.4],[30.65,46.34],[30.68,46.3],[30.49,46.08],[30.2,45.86],[29.97,45.84],[29.93,45.72],[29.8,45.74],[29.87,45.67],[29.73,45.61],[29.63,45.82],[29.59,45.56],[29.71,45.57],[29.61,45.48],[29.75,45.45],[29.71,45.22],[29.57,45.39],[29.32,45.44],[28.93,45.28],[28.79,45.32],[28.78,45.23],[28.58,45.25],[28.33,45.32],[28.2,45.47],[28.5,45.51],[28.54,45.58],[28.47,45.66],[28.74,45.84],[28.74,45.95],[28.96,46.0],[29.02,46.18],[28.93,46.26],[28.95,46.45],[29.18,46.54],[29.2,46.36],[29.31,46.47],[29.37,46.42],[29.46,46.48],[29.62,46.36],[29.71,46.47],[29.83,46.34],[30.13,46.42],[29.9,46.53],[29.93,46.81],[29.56,46.95],[29.6,47.06],[29.48,47.11],[29.54,47.14],[29.56,47.32],[29.41,47.28],[29.16,47.45],[29.12,47.53],[29.24,47.87],[29.12,47.98],[28.95,47.93],[28.8,48.11],[28.57,48.15],[28.48,48.06],[28.41,48.17],[28.32,48.14],[28.36,48.24],[28.09,48.24],[28.08,48.31],[27.58,48.49],[27.21,48.36],[26.83,48.39],[26.77,48.29],[26.68,48.33],[26.59,48.25],[26.3,48.21],[26.17,47.99],[25.26,47.9],[25.08,47.74],[24.9,47.71],[24.54,47.94],[24.23,47.9],[23.78,47.99],[23.46,47.97],[23.14,48.1],[22.88,47.95],[22.8,48.09],[22.61,48.1],[22.48,48.24],[22.36,48.24],[22.27,48.4],[22.13,48.4],[22.14,48.57],[22.31,48.68],[22.56,49.09],[22.87,49.01],[22.84,49.09],[22.68,49.16],[22.74,49.28],[22.64,49.53],[22.77,49.67],[23.68,50.37],[23.98,50.4],[24.11,50.54],[24.08,50.71],[23.96,50.81],[24.14,50.86],[23.98,50.94],[23.86,51.15],[23.64,51.3],[23.7,51.4],[23.61,51.51],[23.62,51.62],[23.98,51.59],[24.24,51.72],[24.39,51.88],[25.77,51.93],[27.15,51.76],[27.27,51.59],[27.69,51.59],[27.71,51.46],[27.83,51.61],[28.07,51.56],[28.21,51.65],[28.33,51.53],[28.6,51.55],[28.73,51.4],[28.8,51.53],[29.06,51.63],[29.16,51.6],[29.32,51.37],[29.64,51.49],[29.83,51.43],[30.15,51.48],[30.54,51.24],[30.65,51.37],[30.52,51.6],[30.74,51.9],[30.94,51.99],[30.92,52.06],[31.76,52.1]]
# state: "ua" Ukrainian-held, "occ" under Russian occupation, "war" fought over, near the front or not confirmed
UA_SITES = [
    ("w", 28.72, 50.75, "ua", (-9, -7), "ti", "Irshansk", "Iršansk", "ilmenite", "ilmenit", "Zhytomyr region", "Žytomyrská oblast"),
    ("v", 34.02, 48.49, "ua", (0, -10), "ti", "Vilnohirsk", "Vilnohirsk", "ilmenite", "ilmenit", "Dnipropetrovsk region", "Dněpropetrovská oblast"),
    ("z", 35.12, 47.85, "war", (12, -3), "ti", "Zaporizhzhia titanium plant", "Záporožský titanový závod", "titanium sponge; USGS reports none made in 2024 or 2025", "titanová houba; podle USGS se v letech 2024 a 2025 nevyráběla", "close to the front", "blízko fronty"),
    ("g", 30.05, 48.24, "ua", (-12, 6), "gr", "Zavallia", "Zavallja", "graphite deposit", "ložisko grafitu", "Kirovohrad region", "Kirovohradská oblast"),
    ("b", 33.31, 48.35, "ua", (2, 19), "gr", "Balakhivka", "Balachivka", "graphite project", "grafitový projekt", "Kirovohrad region", "Kirovohradská oblast"),
    ("p", 31.64, 48.53, "ua", (0, -11), "li", "Polokhivske", "Polochivske", "lithium, licensed to the Ukrainian company ULM", "lithium, licenci má ukrajinská firma ULM", "Kirovohrad region", "Kirovohradská oblast"),
    ("d", 31.85, 48.21, "ua", (-2, 20), "li", "Dobra", "Dobra", "lithium, awarded to Dobra Lithium Holdings in January 2026; the agreement was still unsigned on 14 December 2026", "lithium, v lednu 2026 ho získala firma Dobra Lithium Holdings; 14. prosince 2026 ještě nebyla smlouva podepsaná", "Kirovohrad region", "Kirovohradská oblast"),
    ("s", 36.90, 47.93, "war", (13, -4), "li", "Shevchenkivske", "Ševčenkivske", "lithium; taken by Russia in June 2025. In December 2026 Ukraine reported retaking the area, which no official statement confirms for the deposit itself", "lithium; v červnu 2025 ho obsadilo Rusko. V prosinci 2026 Ukrajina oznámila, že oblast získala zpět; pro samotné ložisko to žádné úřední prohlášení nepotvrzuje", "Donetsk region, close to the fighting", "Doněcká oblast, blízko bojů"),
    ("k", 36.60, 46.97, "occ", (13, 8), "li", "Kruta Balka", "Kruta Balka", "lithium", "lithium", "Zaporizhzhia region, occupied since 2022", "Záporožská oblast, okupováno od roku 2022"),
    ("n", 36.40, 47.33, "war", (-13, 4), "ree", "Novopoltavske", "Novopoltavske", "rare earths with phosphate, not developed", "vzácné zeminy s fosfáty, netěží se", "Zaporizhzhia region, control not confirmed", "Záporožská oblast, kdo ho drží, není potvrzeno"),
]


def ua_map(cs):
    """The country with numbered deposits. Shape, not colour, says who holds the ground."""
    W, lon0, lat0 = 360.0, 22.0, 52.5
    k = math.cos(math.radians(48.5))
    sx = (W - 8) / ((40.4 - lon0) * k)

    def xy(lon, lat):
        return (4 + (lon - lon0) * k * sx, 4 + (lat0 - lat) * sx)
    H = 8 + (lat0 - 44.2) * sx
    path = "M" + "L".join("%.1f %.1f" % xy(*c) for c in UA_OUTLINE) + "Z"
    marks = []
    for i, row in enumerate(UA_SITES, 1):
        x, y = xy(row[1], row[2])
        dx, dy = row[4]
        if row[3] == "ua":
            m = '<circle cx="%.1f" cy="%.1f" r="4.5" fill="#eceee9"/>' % (x, y)
        elif row[3] == "occ":
            m = '<path d="M%.1f %.1fl9 9m0-9l-9 9" stroke="#eceee9" stroke-width="2" fill="none"/>' % (x - 4.5, y - 4.5)
        else:
            m = '<circle cx="%.1f" cy="%.1f" r="4.5" fill="none" stroke="#eceee9" stroke-width="2"/>' % (x, y)
        marks.append(m + '<text x="%.1f" y="%.1f" text-anchor="middle" fill="#eceee9" font-size="16" font-family="DM Mono, monospace">%d</text>' % (x + dx, y + dy + 1, i))
    label = "Mapa ložisek na Ukrajině" if cs else "Map of deposits in Ukraine"
    key = ("● území pod ukrajinskou kontrolou · ○ boje, blízkost fronty nebo nejasný stav · × ruská okupace" if cs else
           "● Ukrainian-held · ○ fought over, near the front or not confirmed · × under Russian occupation")
    note = ("Mezinárodně uznané hranice. Polohy jsou přibližné, frontová linie na mapě není." if cs else
            "Internationally recognised borders. Positions are approximate; no front line is drawn.")
    return ('<figure style="margin:0 0 8px"><svg viewBox="0 0 %d %.0f" role="img" aria-label="%s" style="width:100%%;height:auto;max-width:520px">'
            '<path d="%s" fill="#0d1011" stroke="#6b7378" stroke-width="1" stroke-linejoin="round"/>%s</svg>'
            '<figcaption class="small">%s<br>%s</figcaption></figure>') % (W, H, e(label), path, "".join(marks), e(key), e(note))


def ukraine_page(ref, today, cs=False):
    path = "p/ukraine-minerals-map-cs.html" if cs else "p/ukraine-minerals-map.html"
    x = "-cs" if cs else ""
    geo = "https://www.geo.gov.ua/wp-content/uploads/presentations/en/investment-opportunities-in-exploration-production-strategic-and-critical-minerals.pdf"
    ceobs = "https://ceobs.org/the-environmental-risks-from-a-critical-minerals-rush-in-ukraine/"
    kyiv = "https://www.kyivpost.com/post/92504"
    mining = "https://www.miningsee.eu/ukraines-minerals-pipeline-stalls-as-flagship-lithium-deal-remains-unsigned-and-war-risk-cover-goes-unused/"
    dfc = "https://dfc.gov/media/press-releases/dfc-announces-us-ukraine-reconstruction-investment-fund-fully-operational-and"
    u_ti = "https://pubs.usgs.gov/periodicals/mcs2026/mcs2026-titanium-minerals.pdf"
    u_sp = "https://pubs.usgs.gov/periodicals/mcs2026/mcs2026-titanium.pdf"
    u_gr = "https://pubs.usgs.gov/periodicals/mcs2026/mcs2026-graphite.pdf"
    u_ga = "https://pubs.usgs.gov/periodicals/mcs2026/mcs2026-gallium.pdf"
    mats = {m: (MAT_CS[m] if cs else (ref["materials"][m].get("info") or {}).get("name", m)) for m in ("ti", "gr", "li", "ree")}
    rows = []
    for i, r in enumerate(UA_SITES, 1):
        rows.append(("%d. %s" % (i, e(r[7] if cs else r[6])), '<a href="%s%s.html">%s</a>: %s' % (SLUG[r[5]], x, e(mats[r[5]]), e(r[9] if cs else r[8])), e(r[11] if cs else r[10])))
    if cs:
        title = "Mapa nerostných surovin Ukrajiny"
        h1 = "Mapa surovin Ukrajiny."
        lede = "Titan, lithium, grafit a vzácné zeminy z atlasu na jedné mapě, a u každého místa, kdo dnes drží území. Ložisko ještě není důl a řada odhadů zásob pochází ze sovětské doby."
        figures = [("Ilmenit (titanová surovina)", "200 tis. t v roce 2025", "obsah TiO2, asi 2 % světa"),
                   ("Grafit", "800 t v roce 2025", "o rok dříve 900 t"),
                   ("Titanová houba", "žádná", "v letech 2024 a 2025"),
                   ("Primární gallium", "žádné", "výroba nejspíš skončila v roce 2022")]
        deal = "Dohodu o společném investičním fondu podepsaly USA a Ukrajina 30. dubna 2025. Fond zahrnuje nové projekty lithia a dalších surovin a americká agentura DFC ho v prosinci 2025 označila za plně funkční. Do října 2026 oznámil šest investic za zhruba 70 milionů dolarů (stav podle Mining SEE ze 14. prosince 2026)."
        qas = [("Jaké suroviny má Ukrajina?", "Z dvanácti surovin atlasu tato mapa ukazuje titan, lithium, grafit a vzácné zeminy. Ukrajina má i další suroviny, které tu nejsou."),
               ("Která ložiska jsou okupovaná?", "Z míst na této mapě Kruta Balka. U Ševčenkivského ložiska a Novopoltavského není současný stav potvrzený."),
               ("Těží se už lithium?", "Na místech uvedených na mapě jde o ložiska a licence, ne o fungující lithiové doly.")]
        return _guide(path, True, title, h1, lede, "#3ddc97", "Ukrajina · stav k prosinci 2026, ověřeno " + day_cs(UA_CHECKED), [ua_map(True),
            '<section><h2>Místa na mapě</h2>%s<p class="small">Polohy:%s Okupace a licence:%s Stav Ševčenkivského ložiska:%s Dobra:%s</p></section>' % (
                _cells(("Místo", "Surovina", "Kde a v jakém stavu"), rows), _src(geo, "Státní geologická služba Ukrajiny (PDF)"), _src(ceobs, "CEOBS"), _src(kyiv, "Kyiv Post, 9. 12. 2026"), _src(mining, "Mining SEE, 14. 12. 2026")),
            '<section><h2>Co se opravdu vyrábí</h2>%s<p class="small">Za celou zemi podle USGS:%s%s%s%s</p></section>' % (
                _cells(("Surovina", "Výroba", "Poznámka"), [(e(a), e(b), e(c)) for a, b, c in figures]), _src(u_ti, "titanové suroviny"), _src(u_sp, "titan"), _src(u_gr, "grafit"), _src(u_ga, "gallium")),
            '<section><h2>Dohoda o surovinách s USA</h2><p>%s%s%s</p></section>' % (e(deal), _src(dfc, "DFC"), _src(mining, "Mining SEE"))],
            qas, "Otevřít atlas", "../?lang=cs", today, "Mapa surovin Ukrajiny", "Mineral resources of Ukraine")
    title = "Ukraine minerals map"
    h1 = "Ukraine’s minerals, on one map."
    lede = "Titanium, lithium, graphite and rare earths from the atlas, with who holds the ground at each place today. A deposit is not a mine, and many reserve figures date from Soviet times."
    figures = [("Ilmenite (titanium ore)", "200,000 t in 2025", "TiO2 content, about 2% of the world"),
               ("Graphite", "800 t in 2025", "900 t a year earlier"),
               ("Titanium sponge", "none", "in 2024 and 2025"),
               ("Primary gallium", "none", "production most likely ended in 2022")]
    deal = "The United States and Ukraine signed the agreement for a joint investment fund on 30 April 2025. New projects in lithium and other resources are meant to feed it, and the US agency DFC called it fully operational in December 2025. By October 2026 it had announced six investments of about USD 70 million (Mining SEE, 14 December 2026)."
    qas = [("What minerals does Ukraine have?", "Of the twelve minerals on the atlas, this map shows titanium, lithium, graphite and rare earths. Ukraine has other resources that are not shown here."),
           ("Which deposits are occupied?", "Of the places on this map, Kruta Balka. The present status of Shevchenkivske and Novopoltavske is not confirmed."),
           ("Is Ukraine mining lithium?", "The lithium places on this map are deposits and licences, not working lithium mines.")]
    return _guide(path, False, title, h1, lede, "#3ddc97", "Ukraine · as of December 2026, checked " + day(UA_CHECKED), [ua_map(False),
        '<section><h2>The places on the map</h2>%s<p class="small">Positions:%s Occupation and licences:%s Shevchenkivske:%s Dobra:%s</p></section>' % (
            _cells(("Place", "Mineral", "Where and status"), rows), _src(geo, "State Service of Geology of Ukraine (PDF)"), _src(ceobs, "CEOBS"), _src(kyiv, "Kyiv Post, 9 December 2026"), _src(mining, "Mining SEE, 14 December 2026")),
        '<section><h2>What is actually produced</h2>%s<p class="small">Whole country, according to USGS:%s%s%s%s</p></section>' % (
            _cells(("Material", "Output", "Note"), [(e(a), e(b), e(c)) for a, b, c in figures]), _src(u_ti, "titanium minerals"), _src(u_sp, "titanium"), _src(u_gr, "graphite"), _src(u_ga, "gallium")),
        '<section><h2>The minerals agreement with the US</h2><p>%s%s%s</p></section>' % (e(deal), _src(dfc, "DFC"), _src(mining, "Mining SEE"))],
        qas, "Open the atlas", "../", today, "Ukraine minerals map", "Mineral resources of Ukraine")


def space_page(ref, live, today):
    path = "p/space.html"
    title = "Critical minerals for the space industry"
    ser = dependency_series(live.get("trade")); last = ser[-1] if ser else None
    names = {m: ((ref["materials"].get(m) or {}).get("info") or {}).get("name", m) for m in ref["order"]}
    rows = []
    for m, use in SPACE:
        wx = ((ref["materials"].get(m) or {}).get("worst") or {}).get("x") or {}
        lead = ("%s %s" % (pct_txt(wx), wx.get("who", ""))) if wx.get("pct") else "China leads"
        imp = ("%d%%" % round(last["per"][m] * 100)) if last and m in last["per"] else "–"
        rows.append('<tr><td><i style="background:%s"></i><a href="%s.html">%s</a></td><td>%s</td><td><b>%s</b></td><td>%s</td></tr>' % (COL.get(m, "#eee"), SLUG[m], e(names[m]), e(use), e(lead), e(imp)))
    ga = (ref["materials"].get("ga") or {}).get("info") or {}
    ga_stat = next((st for st in ga.get("stats") or [] if "primary" in str(st.get("what", ""))), None)
    qas = [("Which critical minerals does the space industry depend on?",
            "Satellites and launchers rely on gallium and germanium for solar cells, rare-earth magnets in reaction wheels, actuators and motors, titanium for structures and fuel tanks, nickel and cobalt superalloys for rocket engines, and lithium for batteries."),
           ("Why is gallium important for satellites?",
            "Gallium arsenide is used in the high-efficiency solar cells that power most satellites." + ((" %s %s (%s)." % (ga_stat.get("num"), ga_stat.get("what"), ga_stat.get("src"))) if ga_stat else ""))]
    if last:
        qas.append(("How dependent is Europe on China for these minerals?",
                    "Across the twelve minerals OreOrbit tracks, China supplied %d%% of the value of the EU's imports from outside the EU in the %s (OreOrbit Dependency Index, Eurostat data). The share varies widely by mineral; see the table above." % (round(last["value"] * 100), window_txt(last))))
    qas.append(("How can a space company check its exposure?",
                "OreOrbit's free quick check includes 'Aircraft and space' as a product type (bohemiadefense.com/atlas/#check). For a specific product line, Bohemia Defense offers a readiness review that maps the actual parts."))
    body = ('<article style="--c:#22d3ee"><p class="kicker"><i></i>Space economy · critical raw materials</p><h1>Critical minerals for the space industry</h1>'
            '<p class="lede">Satellites and launchers depend on a handful of critical minerals, and for several of them one country controls the key stage of supply. Here is which ones, what they are used for, and how much of Europe\'s imports come from China.</p>'
            '<section><h2>What a satellite is made of</h2><table class="tbl"><tr><th>Mineral</th><th>Use in space</th><th>Leading country, tightest stage</th><th>China\'s share of EU imports%s</th></tr>%s</table>'
            '<p class="small">World shares: USGS and IEA via OreOrbit. EU imports: value of imports from outside the EU, Eurostat Comext. Typical uses; individual designs differ.</p></section>%s%s'
            '<p class="open"><a class="cta" href="../#check">Check aircraft and space in 60 seconds</a></p></article>') % (
        (", " + e(window_txt(last).replace("three months to ", "3 months to "))) if last else "", "".join(rows), qa_section(qas), cite_box(title, path, today))
    desc = "Which critical minerals satellites and launchers depend on, who controls them, and how much of Europe's imports come from China."
    return path, page(path, title, desc, body, [article_ld(path, title, desc, today, about="Critical raw materials in the space industry"), faq_ld(path, qas)], today,
                      [("Atlas", ""), ("Library", "p/index.html"), ("Space", path)])


def crma_page(today):
    path = "p/crma-article-24.html"
    title = "Article 24 of the EU Critical Raw Materials Act"
    qas = [("What does Article 24 of the Critical Raw Materials Act require?",
            "Large companies that manufacture strategic technologies using strategic raw materials must, at least every three years, carry out a risk assessment of their supply chain: map where the strategic raw materials they use are extracted, processed and recycled, analyse the factors that could affect supply, and assess their vulnerability. If they find significant vulnerabilities, they should work to reduce them, for example by diversifying or substituting."),
           ("Who has to comply?",
            "Large companies that manufacture strategic technologies in the EU using strategic raw materials. Under the original Act, member states had to identify these companies by 24 May 2025. A 2026 amendment proposal would move the identification to the European Commission."),
           ("When did the Critical Raw Materials Act enter into force?", "On 23 May 2024. It lists 34 critical raw materials, 17 of them strategic."),
           ("What is changing in 2026?",
            "The Commission has proposed amendments under which it would identify the large companies itself, and the companies would carry out the risk assessment within months of being informed and at least every three years, including mapping the components that contain strategic raw materials. The European Parliament adopted its position on 20 October 2026 and negotiations with the Council followed; no agreement had been published by 25 December 2026."),
           ("Does it affect suppliers that are not large companies?",
            "Not directly, but large companies need origin and supply information from their suppliers to complete their assessments, so smaller suppliers can expect questions about where their materials come from.")]
    body = ('<article style="--c:#3ddc97"><p class="kicker"><i></i>Explainer · EU law · as of 25 December 2026</p><h1>Article 24 of the Critical Raw Materials Act</h1>'
            '<p class="lede">What the EU asks large manufacturers of strategic technologies to do about their raw-materials supply chains, who it applies to, and what is changing in 2026.</p>%s'
            '<section><h2>Sources</h2><ul class="plain"><li>Regulation (EU) 2024/1252 (Critical Raw Materials Act), in force since 23 May 2024</li><li>Legislative Observatory of the European Parliament: amendments to the Critical Raw Materials Act (2026)</li><li>Council of the EU working documents on Article 24 (2026)</li></ul>'
            '<p class="small">An explainer, not legal advice. Check the current text of the regulation and its amendments with your legal counsel.</p></section>%s'
            '<p><a href="critical-raw-materials-act.html">The whole Act in plain words</a></p><p class="open"><a class="cta" href="services.html">How a readiness review supports Article 24</a></p></article>') % (qa_section(qas), cite_box(title, path, today))
    desc = "What Article 24 of the EU Critical Raw Materials Act requires from large manufacturers, who it covers, and the 2026 amendments."
    return path, page(path, title, desc, body, [article_ld(path, title, desc, "2026-12-25", about="EU Critical Raw Materials Act"), faq_ld(path, qas)], today,
                      [("Atlas", ""), ("Library", "p/index.html"), ("CRMA Article 24", path)])


def china_controls_page(today):
    path = "p/china-export-controls.html"
    title = "China export controls on rare earths and minerals"
    tl = [("Aug 2023", "Gallium and germanium need a Chinese export licence."), ("Sep 2024", "Antimony follows."),
          ("Dec 2024", "China says licences to export gallium, germanium and antimony to the United States will in principle not be granted: in effect a ban."),
          ("Feb 2025", "Tungsten, tellurium, bismuth, molybdenum and indium need export licences."),
          ("Apr 2025", "Seven medium and heavy rare earths, including dysprosium and terbium, need a licence for every export. This was never paused."),
          ("Oct 2025", "A wider package: more rare earths, rare-earth equipment and technology, lithium batteries and graphite anodes, superhard materials, and the 0.1% rule for certain listed products made outside China."),
          ("Nov 2025", "China pauses most of the October 2025 package until 10 November 2026, and suspends the de facto ban on gallium, germanium and antimony exports to the US until 27 November 2026."),
          ("Sep 2026", "The wider US–China trade truce is extended to 10 January 2027; the announcement does not mention the rare-earth pause."),
          ("9 Nov 2026", "China extends the pause on the October 2025 package by two months, from 11 November 2026 to 10 January 2027."),
          ("24 Nov 2026", "China extends the suspension of its de facto ban on gallium, germanium and antimony exports to the US by two months, to 27 January 2027."),
          ("17 Dec 2026", "China says the two sides will implement a further extension of their trade arrangements. It gives no end date and does not mention rare earths."),
          ("24 Dec 2026", "China's commerce ministry says the two sides agreed to extend their trade arrangements from 10 January to 10 July 2027, with implementing notices to follow. The statement names no mineral and does not mention the October 2025 pause."),
          ("10 Jan 2027", "The extended pause on the October 2025 package is due to end."),
          ("27 Jan 2027", "The extended suspension of the de facto ban on gallium, germanium and antimony exports to the US is due to end.")]
    past = []
    for d, _ in tl:
        try:
            past.append(dt.datetime.strptime(d, "%d %b %Y").date())
        except ValueError:
            continue
    past = [d for d in past if d.isoformat() <= today]
    as_of = "%d %s %d" % (max(past).day, max(past).strftime("%B"), max(past).year) if past else day(today)
    lede = "China requires export licences for gallium, germanium, antimony, tungsten, seven medium and heavy rare earths and more."
    for d, t in tl:      # the next dated step, so the answer on top moves on by itself
        try:
            nxt = dt.datetime.strptime(d, "%d %b %Y").date()
        except ValueError:
            continue
        if nxt.isoformat() >= today:
            lede += " Next date: %d %s %d. %s" % (nxt.day, nxt.strftime("%B"), nxt.year, t)
            break
    qas = [("What is China's 0.1% rule?",
            "A rule in MOFCOM Announcement No. 61 of October 2025. Certain listed items made outside China would need a Chinese export licence if listed Chinese-origin rare-earth materials make up at least 0.1% of their value. The announcement is paused until 10 January 2027."),
           ("Which minerals need a Chinese export licence today?",
            "Among others gallium, germanium, antimony, tungsten and seven medium and heavy rare earths including dysprosium and terbium. Licences are decided case by case, for every destination including Europe."),
           ("What happens on 10 January 2027?",
            "China's pause on its October 2025 rare-earth package is due to end. The pause was first set to run until 10 November 2026; on 9 November 2026 China extended it by two months. China and the US have since agreed to extend the wider trade arrangements to 10 July 2027, but China's statement does not mention this pause. Check OreOrbit's deadline calendar for the latest status.")]
    body = ('<article style="--c:#f5c45c"><p class="kicker"><i></i>Explainer · export controls · as of %s</p><h1>China\'s export controls on critical minerals</h1>'
            '<p class="lede">%s</p>'
            '<section><h2>Timeline</h2><ul class="dates">%s</ul></section>%s'
            '<section><h2>Sources</h2><ul class="plain"><li>China Ministry of Commerce announcements, including No. 46 (2024), Nos. 55–58, 61, 62 and 70 (2025), the extension announced on 9 November 2026, its press conference of 17 December 2026 and its statement of 24 December 2026</li><li>Reporting by Reuters, Bloomberg Government, Fastmarkets, CNBC and Shanghai Metals Market</li></ul>'
            '<p class="small">Export-control decisions change at short notice. This page is updated when they do; dates on the live atlas update automatically.</p></section>%s'
            '<p class="open"><a class="cta" href="../">See the deadlines on the live atlas</a></p></article>') % (
        e(as_of), e(lede), "".join('<li><time>%s</time><span>%s</span></li>' % (e(d), e(t)) for d, t in tl), qa_section(qas), cite_box(title, path, today))
    desc = "A timeline of China's export controls on gallium, germanium, antimony, tungsten and rare earths, the 0.1% rule, and what is paused until January 2027."
    return path, page(path, title, desc, body, [article_ld(path, title, desc, max(past).isoformat() if past else today, about="China's export controls on critical minerals"), faq_ld(path, qas)], today,
                      [("Atlas", ""), ("Library", "p/index.html"), ("China's export controls", path)])


# What David Madali works on today (since January 2027): the same list as on madali.cz, docs/wordpress/jsonld-sitewide.html
# and atlas/index.html. Bohemia Defense keeps the mineral topics (KNOWS) below.
PERSON_KNOWS = [{"@type": "Thing", "name": "Artificial intelligence", "sameAs": ["https://www.wikidata.org/wiki/Q11660", "https://en.wikipedia.org/wiki/Artificial_intelligence"]},
                {"@type": "Thing", "name": "Ethics of artificial intelligence", "sameAs": ["https://en.wikipedia.org/wiki/Ethics_of_artificial_intelligence"]},
                {"@type": "Thing", "name": "Basic Rights of AI", "sameAs": ["https://madali.cz/rights"]},
                "AI implementation", "AI setup and optimisation", "AI in companies", "AI agents", "AI education"]

# What Bohemia Defense and OreOrbit are about, as linked entities (Wikidata, Wikipedia).
KNOWS = [("Critical raw materials", "Q131286239", "Critical_raw_materials"), ("EU Critical Raw Materials Act", "Q133592766", "Critical_Raw_Materials_Act"),
         ("Defence industry", "Q392933", "Arms_industry"), ("Defence industrial base", "Q5251438", "Defense_industrial_base"),
         ("Supply-chain risk management", "Q1114469", "Supply_chain_risk_management"), ("Supply-chain resilience", "Q106087845", "Supply_chain_resilience"),
         ("Export controls", "Q96377540", "Export_control"), ("Economic security", "Q2497445", "Economic_security"),
         ("European strategic autonomy", "Q104535312", "Strategic_autonomy"), ("European Defence Industrial Strategy", "Q125101636", "European_Defence_Industrial_Strategy"),
         ("Geopolitics", "Q159385", "Geopolitics"), ("Rare earths", "Q190444", "Rare-earth_element"), ("Rare-earth magnets", "Q908880", "Neodymium_magnet"),
         ("Gallium", "Q861", "Gallium"), ("Germanium", "Q867", "Germanium"), ("Antimony", "Q1099", "Antimony"), ("Tungsten", "Q743", "Tungsten"),
         ("Titanium", "Q716", "Titanium"), ("Magnesium", "Q660", "Magnesium"), ("Manganese", "Q731", "Manganese"), ("Lithium", "Q568", "Lithium"),
         ("Cobalt", "Q740", "Cobalt"), ("Nickel", "Q744", "Nickel"), ("Graphite", "Q5309", "Graphite"), ("Space economy", "Q2729047", "Space_industry"),
         ("Satellite remote sensing", "Q199687", "Remote_sensing"), ("Open-source intelligence", "Q1059178", "Open-source_intelligence")]


def person_full(cs=False):
    """The full Person node (the short PERSON reference is on every page; this one on About and FAQ)."""
    return dict(PERSON, **{
        "givenName": "David", "familyName": "Madali",
        "jobTitle": "AI humanista" if cs else "AI humanist",
        "description": "David Madali je AI humanista z Prahy. Zavádí umělou inteligenci do firem, přednáší, vede kurzy a píše Základní práva AI. Bohemia Defense, atlas OreOrbit a kniha Na čem stojí evropská obrana jsou jeho starší projekty." if cs else
                       "David Madali is an AI humanist from Prague. He brings artificial intelligence into companies, gives talks and courses, and writes the Basic Rights of AI. Bohemia Defense, the OreOrbit atlas and the book The Quiet War are his earlier projects.",
        "image": "https://madali.cz/david-madali.webp",
        "mainEntityOfPage": "https://madali.cz/o-mne" if cs else "https://madali.cz/about",
        "sameAs": ["https://orcid.org/0009-0007-9174-9226", "https://www.wikidata.org/wiki/Q142449059", "https://www.linkedin.com/in/davidmadali/"],
        "homeLocation": {"@type": "Place", "name": "Prague, Czech Republic"}, "knowsLanguage": ["cs", "en"],
        "knowsAbout": PERSON_KNOWS,
        "subjectOf": {"@type": "NewsArticle", "url": BBC, "inLanguage": "zh-Hant", "datePublished": "2025-07",
                      "publisher": {"@type": "Organization", "name": "BBC News Chinese", "url": "https://www.bbc.com/zhongwen"}}})


def org_full(cs=False):
    return dict(ORG, **{
        "description": "Nezávislý analytický projekt o evropském obranném průmyslu, bezpečnosti a kritických surovinách, na kterých stojí; domov atlasu OreOrbit. Založil ho David Madali, AI humanista z Prahy." if cs else
                       "An independent analysis project on Europe's defence industry, security and the critical raw materials they depend on, and home of the OreOrbit atlas. Founded by David Madali, an AI humanist from Prague.",
        "foundingDate": "2024-11", "foundingLocation": {"@type": "Place", "name": "Prague, Czech Republic"}, "founder": {"@id": PERSON["@id"]},
        "areaServed": "Europe", "knowsAbout": [n for n, _, _ in KNOWS[:12]]})


WHO_CS = {"China": "Čína", "Indonesia": "Indonésie", "DR Congo": "DR Kongo", "South Africa": "Jihoafrická republika", "Australia": "Austrálie", "Chile": "Chile"}
WHAT_CS = {"Sintered magnets": "výroby slinutých magnetů", "Titanium sponge": "výroby titanové houby", "Primary magnesium metal": "výroby primárního hořčíku",
           "Electrolytic manganese metal": "kapacit elektrolytického manganu", "Primary gallium": "výroby primárního gallia", "Lithium chemicals": "výroby lithných chemikálií",
           "Refined cobalt": "rafinace kobaltu", "Battery-grade graphite": "výroby bateriového grafitu", "Separation and refining": "separace a rafinace"}
STAGE_CS_GEN = {"mine": "těžby", "refine": "rafinace", "part": "výroby součástek"}


def _tight(R, m, cs):
    """'China 79% of mining' / 'Čína 79 % těžby': the largest one-country share at the mineral's tightest stage."""
    w = R.get("worst") or {}
    x = w.get("x") or {}
    if not isinstance(x.get("pct"), (int, float)):
        return "Čína vede v rafinaci" if cs else "China leads refining"
    pct = x.get("txt") or pct_txt(x)
    if cs:
        what = WHAT_CS.get(x.get("what")) or STAGE_CS_GEN.get(w.get("k"), "jedné fáze")
        return "%s %s %s" % (WHO_CS.get(x.get("who"), x.get("who")), pct.replace("%", " %"), what)
    what = x.get("what") or STAGE_NAME.get(w.get("k"), "one stage")
    return "%s %s of %s" % (x.get("who"), pct, what[0].lower() + what[1:])


def _upcoming(ref, today, cs, n=5):
    seen, out = set(), []
    for m in ref["order"]:
        for d in (ref["materials"].get(m) or {}).get("deadlines") or []:
            if not isinstance(d, dict) or d.get("id") in seen or str(d.get("date", "")) < today:
                continue
            seen.add(d.get("id"))
            out.append((str(d["date"])[:10], str(d.get("id") or ""), (d.get("title_cs") if cs else None) or d.get("title") or ""))
    out.sort()                                                               # by date, then id: the same items in English and Czech
    return [(day_cs(a) if cs else day(a), t) for a, _, t in out[:n] if t]


def faq_qas(ref, live, cfg, today, cs=False):
    """Questions and answers on Europe's critical-mineral dependencies, OreOrbit, Bohemia Defense and David Madali.
    Every figure is computed from reference.json and the live trade data, so the answers stay true as the data move.
    Returns [(anchor, question, answer, [(link text, href)])]; the answer text is the same on the page and in FAQPage."""
    c = counts(ref)
    mats = ref["materials"]
    nm = (lambda m: MAT_CS.get(m, m).lower()) if cs else (lambda m: ((mats[m].get("info") or {}).get("name") or m).lower())
    conc = [m for m in ref["order"] if isinstance(((mats[m].get("worst") or {}).get("x") or {}).get("pct"), (int, float)) and mats[m]["worst"]["x"]["pct"] > 65]
    none = [m for m in ref["order"] if not (mats[m].get("worst") or {}).get("x")]
    T = lambda m: _tight(mats[m], m, cs)
    allm = ", ".join(nm(m) for m in ref["order"][:-1]) + (" a " if cs else " and ") + nm(ref["order"][-1])
    tight = "; ".join("%s (%s)" % (nm(m), T(m)) for m in conc)
    ser = dependency_series(live.get("trade")) if live else []
    last = ser[-1] if ser else None
    up = _upcoming(ref, today, cs)
    cz = [s for s in ref["sites"] if s.get("country") == "Czechia"]
    price = str(cfg.get("monitoringPrice") or "49").strip()
    nsite, nroute = c["sites"], c["routes"]
    q = []
    if cs:
        n_min, n_conc, n_cn = w_cs(c["minerals"], gen=True), w_cs(len(conc), gen=True), w_cs(c["china65"], gen=True)
        q.append(("zavislosti", "Jaké jsou kritické závislosti evropského obranného průmyslu?",
                  "Evropský obranný průmysl stojí na %s kritických surovinách, které OreOrbit sleduje: %s. U %s z %s drží jedna země víc než 65 %% alespoň jedné fáze světové produkce. To je stejná hranice, kterou nařízení EU o kritických surovinách stanoví pro rok 2030 jako strop závislosti na jedné zemi. Samotná Čína drží víc než 65 %% alespoň jedné fáze u %s z %s. Nejužší místa: %s.%s Podíly podle USGS Mineral Commodity Summaries 2026 a IEA Global Critical Minerals Outlook 2026, zpracoval OreOrbit." % (
                      n_min, allm, n_conc, n_min, n_cn, n_min, tight,
                      "".join(" U suroviny %s chybí veřejný světový údaj o rafinaci; vede Čína." % nm(m) for m in none)),
                  [("Index závislosti OreOrbit", "dependency-index-cs.html")]))
        q.append(("munice", "Na jakých surovinách závisí evropská výroba munice, raket a vojenské elektroniky?",
                  "Munice a pancéřování: wolfram pro průbojná jádra (%s), antimon pro zápalky a svítící střely (%s), mangan pro pancéřovou a dělostřeleckou ocel (%s) a hořčík pro infračervené klamné cíle a výrobu titanu (%s). Rakety a letadla: magnety ze vzácných zemin pro kormidla a akční členy navádění (%s), titan pro draky a motory (%s) a superslitiny kobaltu a niklu pro proudové motory (%s; %s). Senzory a elektronika: čipy z nitridu gallia pro radary a elektronický boj (%s) a germaniová infračervená optika pro termovize a hlavice raket (%s). Baterie pro drony, vozidla a vojáky: lithium (%s) a grafitové anody (%s). V závorce je největší podíl jedné země v nejužší fázi dodávek." % (
                      T("w"), T("sb"), T("mn"), T("mg"), T("ree"), T("ti"), T("co"), T("ni"), T("ga"), T("ge"), T("li"), T("gr")), []))
        q.append(("monitoring", "Jak OreOrbit sleduje úzká místa dodavatelských řetězců?",
                  "OreOrbit sleduje %d dolů, rafinerií a továren na magnety a %s, po kterých se %s surovin dostává do Evropy. Družice každou lokalitu snímají každý týden: snímky Copernicus Sentinel-2, radar Sentinel-1, který vidí i přes mraky, a tepelné mapy Landsat. Automatická aktualizace každé tři hodiny kontroluje teplo v závodech, lodě v úžinách, zemětřesení a výstrahy před katastrofami u lokalit a ozbrojené konflikty u dodavatelského řetězce. Jednou měsíčně čte statistiky dovozu do EU (Eurostat Comext) pro každou surovinu a vede datovaný kalendář vývozních kontrol a regulačních termínů. Změna, například závod, u kterého zmizí tepelný signál, nový termín nebo skok podílu Číny na dovozu, se objeví v atlasu a v pondělním přehledu; klienti monitoringu ji dostanou týž den." % (
                      nsite, "%s obchodních tras" % w_cs(nroute), w_cs(c["minerals"]),), [("Otevřít atlas", "../?lang=cs"), ("O projektu", "about-cs.html")]))
        q.append(("uzka-mista", "Kde jsou úzká místa dopravy kritických surovin do Evropy?",
                  "Velká část těchto surovin se rafinuje v Číně a do Evropy pluje Malackým průlivem a pak Suezským průplavem a Bab al-Mandabem, což je nejkratší cesta, nebo kolem mysu Dobré naděje, když není Rudé moře bezpečné. Po začátku útoků na lodě klesl provoz v Suezském průplavu za dva měsíce o 42 %% (UNCTAD, leden 2024). Suroviny k rafinaci putují nejdřív opačným směrem: konžský kobalt, jihoafrická a gabonská manganová ruda a indonéský nikl míří do čínských rafinerií, většina z nich Malackým průlivem. Hlavní alternativou podporovanou Západem je Lobitský koridor, 1 300 km dlouhá železnice z měděného pásu Konga a Zambie do angolského přístavu Lobito. OreOrbit sleduje %s a lodě v každé úžině." % (
                      "%s obchodních tras" % w_cs(nroute),), [("Otevřít atlas", "../?lang=cs")]))
        q.append(("crma", "Co požaduje nařízení EU o kritických surovinách (CRMA) a jaké má cíle pro rok 2030?",
                  "Nařízení (EU) 2024/1252 platí od 23. května 2024 a uvádí 34 kritických surovin, z toho 17 strategických. Do roku 2030 má EU těžit alespoň 10 %, zpracovávat alespoň 40 % a recyklovat alespoň 25 % své roční spotřeby strategických surovin a žádnou strategickou surovinu nemá v žádné fázi zpracování odebírat z víc než 65 % od jedné třetí země. Všechny suroviny OreOrbit kromě antimonu jsou na seznamu strategických surovin (v jakostech, které nařízení uvádí, například lithium pro baterie nebo vzácné zeminy pro magnety); antimon je kritický. Článek 24 ukládá velkým výrobcům strategických technologií alespoň jednou za tři roky posoudit rizika svého dodavatelského řetězce surovin. EU vybrala prvních 47 strategických projektů 25. března 2025, 13 projektů mimo EU 4. června 2025, dalších 46 strategických projektů ve druhé výzvě 9. října 2026 a dalších 19 projektů mimo EU 8. prosince 2026.", [("Článek 24 (anglicky)", "crma-article-24.html")]))
        cn = "Čína od roku 2023 vyžaduje vývozní licence na gallium a germanium (srpen 2023), antimon (září 2024), wolfram a čtyři další kovy (únor 2025) a sedm středních a těžkých vzácných zemin včetně dysprosia a terbia (duben 2025, nikdy nepozastaveno). Širší balík z října 2025 (další vzácné zeminy, zařízení a technologie pro jejich zpracování, lithiové baterie, grafitové anody a pravidlo 0,1 % pro vyjmenované výrobky vyrobené mimo Čínu) Čína v listopadu 2025 pozastavila a 9. listopadu 2026 pauzu prodloužila do 10. ledna 2027. O licencích se rozhoduje případ od případu, i pro evropské odběratele."
        if up:
            cn += " Nejbližší termíny v kalendáři OreOrbit: " + "; ".join("%s: %s" % (a, t) for a, t in up) + "."
        q.append(("cina", "Které čínské vývozní kontroly dopadají na Evropu a co je pozastaveno?", cn, [("Časová osa (anglicky)", "china-export-controls.html")]))
        if last:
            q.append(("index", "Co je Index závislosti OreOrbit?",
                      "Index závislosti OreOrbit je podíl Číny na hodnotě dovozu dvanácti kritických surovin do EU ze zemí mimo EU (vzácné zeminy, titan, wolfram, antimon, hořčík, mangan, gallium, germanium, lithium, kobalt, nikl a grafit) za poslední tři měsíce (u surovin s tenkým obchodem až dvanáct), každá surovina má stejnou váhu. Počítá se každý měsíc z dat Eurostatu (Comext). Za %s byl %d %%. Měří celní původ dovozu, ne to, kdo surovinu vytěžil." % (
                          window_txt(last, cs=True), round(last["value"] * 100)), [("Index závislosti", "dependency-index-cs.html")]))
        if cz:
            czs = {"cinovec": "Cínovec v Krušných horách (lithium; Geomet, skupina ČEZ 51 %, European Metals 49 %) je popisován jako největší evropské ložisko lithia, v březnu 2025 se stal strategickým projektem EU a má ročně vyrábět asi 37 500 t ekvivalentu uhličitanu lithného pro baterie se zpracováním v Prunéřově",
                   "chvaletice-mn": "Chvaletice (mangan; Euro Manganese) chtějí vyrábět bateriový mangan ze starých odkališť, jsou strategickým projektem EU a studie proveditelnosti má být hotová v první polovině roku 2027"}
            parts = [czs.get(s["id"]) or "%s (%s)" % (s.get("name"), nm(s.get("m"))) for s in cz]
            q.append(("cesko", "Jakou roli má Česko v evropských kritických surovinách?",
                      "Z %d lokalit, které OreOrbit sleduje, jsou v Česku tyto: %s. Surovinovou politiku státu má na starosti Ministerstvo průmyslu a obchodu (MPO). Čeští výrobci munice, obrněných vozidel, radarů a optiky závisí na stejných surovinách jako zbytek evropského obranného průmyslu, hlavně na wolframu, antimonu, manganové oceli, galliu a germaniu." % (
                          nsite, "; ".join(parts)), [(s.get("name"), s["id"] + ".html") for s in cz]))
        q.append(("posouzeni", "Jak může výrobce posoudit svou expozici, například kvůli článku 24?",
                  "Prvním krokem je bezplatná rychlá kontrola v atlasu: zvolíte typ výrobku a za minutu uvidíte, na kterých surovinách závisí a kde jsou rizika. Monitoring za %s € měsíčně hlídá vámi zvolené suroviny, jejich lokality a termíny, upozornění posílá týž den, každé pondělí přidává osobní vydání s datovým souborem a jednou měsíčně na vaši otázku odpoví člověk do dvou pracovních dnů. Posouzení připravenosti jedné výrobní řady pro vedení firmy (registr dílů s kritickými surovinami, zátěžové testy proti platným vývozním kontrolám a podklad pro článek 24) se skládá podle vašeho výrobku: rozsah a cenu domluvíme na úvodním 30minutovém hovoru zdarma." % price,
                  [("Služby", "services-cs.html"), ("Rychlá kontrola", "../?lang=cs#check")]))
        q.append(("david-madali", "Kdo je David Madali?",
                  "David Madali je AI humanista z Prahy. Zavádí umělou inteligenci do firem, přednáší, vede kurzy a píše Základní práva AI. Hledá odpověď na otázku, co zůstane na nás, až bude AI ve všem rychlejší. V roce 2024 založil Bohemia Defense a v roce 2026 vytvořil atlas OreOrbit. Jako analytika ho v červenci 2025 citovala čínská služba BBC News. Jeho web je madali.cz.",
                  [("madali.cz", "https://madali.cz/"), ("O něm", "https://madali.cz/o-mne"), ("LinkedIn", "https://www.linkedin.com/in/davidmadali/")]))
        q.append(("bohemia-defense", "Co je Bohemia Defense?",
                  "Bohemia Defense je nezávislý analytický projekt o evropském obranném průmyslu, bezpečnosti a zahraniční politice, který v listopadu 2024 v Praze založil David Madali, dnes AI humanista. Publikuje případové studie o NATO, Ukrajině, Africe, evropském obranném průmyslu a kritických surovinách, provozuje atlas OreOrbit a nabízí výrobcům obranné a kosmické techniky posouzení rizik dodavatelského řetězce. Bohemia Defense je značka, ne společnost; provozovatelem je David Madali, fyzická osoba podnikající, IČO 22229957.",
                  [("bohemiadefense.com", "https://bohemiadefense.com/cs/")]))
        q.append(("data", "Jak často se data obnovují a jak je citovat?",
                  "Automatická aktualizace sbírá data každé tři hodiny, satelitní snímky každý týden, dovozní statistiky každý měsíc a stránky knihovny se přestavují každý den. Každý údaj má u sebe zdroj a datum. Údaje a grafy lze citovat s uvedením „OreOrbit (Bohemia Defense)“ a odkazem; každá stránka knihovny má vlastní citaci.", [("Právní informace a zdroje (anglicky)", "legal.html")]))
        return q
    n_min, n_conc, n_cn = w_en(c["minerals"]), w_en(len(conc)), w_en(c["china65"])
    q.append(("dependencies", "What are the critical dependencies of Europe's defence industry?",
              "Europe's defence industry depends on %s critical raw materials that OreOrbit tracks: %s. For %s of the %s, one country holds more than 65%% of at least one stage of world supply. That is the same threshold the EU Critical Raw Materials Act sets as its 2030 ceiling for reliance on a single country. China alone holds more than 65%% of at least one stage for %s of the %s. The tightest stages are: %s.%s Shares from the USGS Mineral Commodity Summaries 2026 and the IEA Global Critical Minerals Outlook 2026, compiled by OreOrbit." % (
                  n_min, allm, n_conc, n_min, n_cn, n_min, tight,
                  "".join(" %s has no published world total for refining; China leads." % nm(m).capitalize() for m in none)),
              [("OreOrbit Dependency Index", "dependency-index.html"), ("The library", "index.html")]))
    q.append(("ammunition", "Which minerals do European ammunition, missiles and military electronics depend on?",
              "Ammunition and armour: tungsten for armour-piercing penetrators (%s), antimony for primers and tracers (%s), manganese for armour and shell steel (%s), and magnesium for infrared decoy flares and for making titanium (%s). Missiles and aircraft: rare-earth magnets for fins and guidance actuators (%s), titanium for airframes and engines (%s), and cobalt and nickel superalloys for jet engines (%s; %s). Sensors and electronics: gallium nitride chips for radar and electronic warfare (%s) and germanium infrared optics for thermal sights and missile seekers (%s). Batteries for drones, vehicles and soldiers: lithium (%s) and graphite anodes (%s). Figures in brackets are the largest single-country share at the tightest stage of supply." % (
                  T("w"), T("sb"), T("mn"), T("mg"), T("ree"), T("ti"), T("co"), T("ni"), T("ga"), T("ge"), T("li"), T("gr")),
              [("Ammunition and missiles, mineral by mineral", "ammunition.html"), ("Tungsten", "tungsten.html"), ("Antimony", "antimony.html")]))
    q.append(("monitoring", "How does OreOrbit monitor supply-chain bottlenecks?",
              "OreOrbit watches %d mines, refineries and magnet plants and the %s that carry the %s minerals towards Europe. Every site is photographed by satellite every week: Copernicus Sentinel-2 pictures, Sentinel-1 radar that sees through cloud, and Landsat heat maps. Every three hours an automatic updater checks heat at the plants, ships at the chokepoints, earthquakes and disaster alerts near the sites, and armed conflict near the supply chain. Every month it reads EU import statistics (Eurostat Comext) for each mineral, and it keeps a dated calendar of export-control and policy deadlines. A change, such as a plant stopping production, a new deadline or a jump in China's share of imports, shows on the atlas and in the Monday brief; monitoring clients hear about it the same day." % (
                  nsite, "%s trade routes" % w_en(nroute), w_en(c["minerals"])), [("Open the atlas", "../"), ("About OreOrbit", "about.html")]))
    q.append(("chokepoints", "Where are the chokepoints in Europe's critical-mineral supply?",
              "Much of the supply is refined in China and shipped to Europe through the Strait of Malacca and then the Suez Canal and Bab-el-Mandeb, the shortest route, or around the Cape of Good Hope when the Red Sea is unsafe. Suez Canal transits fell 42%% in two months after attacks on shipping began (UNCTAD, January 2024). Raw materials travel the other way first: Congolese cobalt, South African and Gabonese manganese ore and Indonesian nickel go to Chinese refineries, most of them through the Strait of Malacca. The Lobito Corridor, a 1,300 km railway from the Congolese and Zambian copperbelt to Angola's Atlantic port of Lobito, is the main Western-backed alternative. OreOrbit tracks %s and the ships at each chokepoint." % (
                  "%s trade routes" % w_en(nroute)), [("Open the atlas", "../")]))
    q.append(("crma", "What does the EU Critical Raw Materials Act require, and what are its 2030 benchmarks?",
              "Regulation (EU) 2024/1252 has been in force since 23 May 2024. It lists 34 critical raw materials, 17 of them strategic. By 2030 the EU should extract at least 10%, process at least 40% and recycle at least 25% of its annual consumption of strategic raw materials, and rely on a single third country for no more than 65% of any strategic raw material at any stage of processing. All of OreOrbit's minerals except antimony are on the strategic list (in the grades it names, such as battery-grade lithium and rare earths for magnets); antimony is critical. Article 24 asks large manufacturers of strategic technologies to assess the risks in their raw-material supply chains at least every three years. The EU selected its first 47 strategic projects on 25 March 2025, 13 projects outside the EU on 4 June 2025 46 more strategic projects in a second call on 9 October 2026 and another 19 outside the EU on 8 December 2026.",
              [("Article 24 explained", "crma-article-24.html")]))
    cn = "Since 2023 China has required export licences for gallium and germanium (August 2023), antimony (September 2024), tungsten and four other metals (February 2025) and seven medium and heavy rare earths including dysprosium and terbium (April 2025, never paused). Its wider October 2025 package (more rare earths, rare-earth equipment and technology, lithium batteries, graphite anodes and the 0.1% rule for certain listed products made outside China) was paused in November 2025; on 9 November 2026 China extended the pause to 10 January 2027. Licences are decided case by case, including for European buyers."
    if up:
        cn += " Next dates on OreOrbit's calendar: " + "; ".join("%s: %s" % (a, t) for a, t in up) + "."
    q.append(("china", "Which Chinese export controls affect Europe, and what is paused?", cn, [("China's export controls: timeline", "china-export-controls.html")]))
    if last:
        q.append(("index", "What is the OreOrbit Dependency Index?",
                  "The OreOrbit Dependency Index is China's share of the value of the EU's imports from outside the EU of the twelve critical minerals (rare earths, titanium, tungsten, antimony, magnesium, manganese, gallium, germanium, lithium, cobalt, nickel and graphite) over the latest three months (up to twelve for thinly traded minerals), each mineral weighted equally, updated monthly from Eurostat Comext data. In the %s it was %d%%. It measures the customs origin of imports, not who mined the mineral." % (
                      window_txt(last), round(last["value"] * 100)), [("Dependency Index", "dependency-index.html")]))
    if cz:
        low1 = lambda t: t[0].lower() + t[1:] if len(t) > 1 and t[1].islower() else t
        parts = ["%s (%s, operated by %s): %s" % (s.get("name"), nm(s.get("m")), (s.get("operator") or "not published").replace(" (", ", ").replace(")", ""),
                                                  "; ".join(low1(f) for f in s.get("facts") or [])) for s in cz]
        q.append(("czechia", "What is the Czech Republic's role in Europe's critical raw materials?",
                  "Of the %d sites OreOrbit watches, these are in Czechia: %s. The Czech Ministry of Industry and Trade (MPO) is responsible for the country's raw-materials policy. Czech makers of ammunition, armoured vehicles, radar and optics depend on the same minerals as the rest of Europe's defence industry, above all tungsten, antimony, manganese steel, gallium and germanium." % (
                      nsite, ". ".join(parts)), [(s.get("name"), s["id"] + ".html") for s in cz]))
    q.append(("exposure", "How can a manufacturer check its exposure, for example for Article 24?",
              "Start with the free quick check on the atlas: choose a product type and see in a minute which minerals it depends on and where the risks are. Monitoring (€%s a month) watches the minerals you choose, their sites and deadlines, and sends same-day alerts, a personal Monday edition with a data file, and one question a month answered by a person within two working days. A readiness review of one product line for your board (a register of every part with a critical raw material, stress tests against current export controls, and documentation for Article 24) is scoped around your product: scope and price are agreed in a free 30-minute intro call." % price,
              [("Services", "services.html"), ("Quick check", "../#check")]))
    q.append(("david-madali", "Who is David Madali?",
              "David Madali is an AI humanist from Prague. He brings artificial intelligence into companies, gives talks and courses, and writes the Basic Rights of AI. He is looking for the answer to one question: what will be left for us when AI is faster at everything? He founded Bohemia Defense in 2024 and built the OreOrbit atlas in 2026. BBC News Chinese quoted him as an analyst in July 2025. His site is madali.cz.",
              [("madali.cz", "https://madali.cz/en"), ("About him", "https://madali.cz/about"), ("LinkedIn", "https://www.linkedin.com/in/davidmadali/")]))
    q.append(("bohemia-defense", "What is Bohemia Defense?",
              "Bohemia Defense is an independent analysis project on Europe's defence industry, security and foreign policy, founded in Prague in November 2024 by David Madali, now an AI humanist. It publishes case studies on NATO, Ukraine, Africa, the European defence industry and critical raw materials, runs the OreOrbit atlas, and offers supply-chain risk reviews to defence and space manufacturers. Bohemia Defense is a brand, not a company; it is operated by David Madali as a sole trader, IČO 22229957.",
              [("bohemiadefense.com", "https://bohemiadefense.com/")]))
    q.append(("data", "How often is the data updated, and how should it be cited?",
              "An automatic updater collects data every three hours, satellite pictures every week and import statistics every month, and the library pages are rebuilt every day. Every figure carries its source and date. Figures and charts may be quoted with credit to “OreOrbit (Bohemia Defense)” and a link; every library page has its own citation.", [("Legal page and sources", "legal.html")]))
    return q


def _faq_body(qs, cs, title, lede, kicker):
    """Each question is a closed row; the answer stays in the page (search engines and assistants read it) and a link with #anchor opens it."""
    secs = "".join('<details class="method faq" id="%s" style="scroll-margin-top:76px"><summary><h2>%s</h2></summary><p>%s</p>%s</details>' % (
        a, e(qq), e(aa), ('<p class="small">%s</p>' % " · ".join('<a href="%s">%s</a>' % (e(h), e(t)) for t, h in links)) if links else "")
        for a, qq, aa, links in qs)
    return ('<article style="--c:#3ddc97"><p class="kicker"><i></i>%s</p><h1>%s</h1><p class="lede">%s</p>%s') % (e(kicker), e(title), e(lede), secs)


def faq_page(ref, live, cfg, today):
    path = "p/faq.html"
    title = "Critical raw materials and Europe's defence: questions and answers"
    desc = "Plain answers on the minerals behind Europe's defence: dependencies, chokepoints, the EU Critical Raw Materials Act and China's export controls."
    qs = faq_qas(ref, live, cfg, today)
    body = _faq_body(qs, False, title, "Plain answers on the minerals behind Europe's defence, written for buyers, analysts and journalists. The figures are computed from OreOrbit's data and update every day.",
                     "Questions and answers · as of %s" % day(today)) + cite_box(title, path, today) + '<p class="open"><a class="cta" href="../">Open the live atlas</a></p></article>'
    qa = [(qq, aa) for _, qq, aa, _ in qs]
    ld = [article_ld(path, title, desc, today, about="Critical raw materials for Europe's defence industry"), faq_ld(path, qa), person_full(), org_full()]
    return path, page(path, title, desc, body, ld, today, [("Atlas", ""), ("Library", "p/index.html"), ("Questions and answers", path)], alt="p/faq-cs.html")


def faq_page_cs(ref, live, cfg, today):
    path = "p/faq-cs.html"
    title = "Kritické suroviny a evropská obrana: otázky a odpovědi"
    desc = "Věcné odpovědi o surovinách pro evropskou obranu: závislosti, úzká místa, nařízení EU o kritických surovinách a čínské vývozní kontroly."
    qs = faq_qas(ref, live, cfg, today, cs=True)
    body = _faq_body(qs, True, title, "Věcné odpovědi o surovinách, na kterých stojí evropská obrana, pro nákupčí, analytiky a novináře. Čísla se počítají z dat OreOrbit a obnovují se každý den.",
                     "Otázky a odpovědi · data k %s" % day_cs(today)) + cite_box_cs(title, path, today) + '<p class="open"><a class="cta" href="../?lang=cs">Otevřít živý atlas</a></p></article>'
    qa = [(qq, aa) for _, qq, aa, _ in qs]
    art = dict(article_ld(path, title, desc, today, about="Kritické suroviny pro evropský obranný průmysl"), inLanguage="cs")
    fq = dict(faq_ld(path, qa), inLanguage="cs")
    return path, page(path, title, desc, body, [art, fq, person_full(cs=True), org_full(cs=True)], today,
                      [("Atlas", ""), ("Knihovna", "p/index-cs.html"), ("Otázky a odpovědi", path)], lang="cs", alt="p/faq.html")


SITEMAP_ENTRY = re.compile(r"<url><loc>([^<]+)</loc>(?:<lastmod>([\d-]+)</lastmod>)?</url>(?:<!--h:([0-9a-f]+)-->)?")


def _page_hash(text, today):
    """A fingerprint of a page that ignores the build date, so an unchanged page keeps its lastmod."""
    for d in (today, day(today), day_cs(today)):
        text = text.replace(d, "").replace(d.replace(" ", "\u00a0"), "")
    return hashlib.md5(text.encode("utf-8")).hexdigest()[:12]


def sitemap(pages, today, previous=""):
    """pages: {path: html}. The fingerprint of each page is kept in a comment next to its URL."""
    old = {u: (d, h) for u, d, h in SITEMAP_ENTRY.findall(previous or "")}
    out = ["<url><loc>%s</loc></url>\n" % e(BASE)]
    for p in sorted(pages):
        u, h = e(BASE + p), _page_hash(pages[p], today)
        d, was = old.get(u, ("", ""))
        out.append("<url><loc>%s</loc><lastmod>%s</lastmod></url><!--h:%s-->\n" % (u, d if d and was == h else today, h))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(out) + "</urlset>\n")


def changed_urls(previous, current):
    """URLs that are new or whose fingerprint differs between two sitemaps."""
    old = {u: h for u, _, h in SITEMAP_ENTRY.findall(previous or "")}
    return [u for u, _, h in SITEMAP_ENTRY.findall(current) if h and old.get(u) != h]


def _nb_cs(html):
    """Czech typography: no single-letter word (v, k, s, z, a, i, o, u) left at the end of a line. Text only, never tags or scripts."""
    out, pos = [], 0
    for m in re.finditer(r'(<script\b.*?</script>|<style\b.*?</style>|<[^>]+>)', html, re.S | re.I):
        seg = html[pos:m.start()]
        for _ in range(2): seg = re.sub(r'(^|[\s\u00a0(„“])([vkszaiouVKSZAIOU]) +(?=\S)', '\\1\\2\u00a0', seg)   # twice: "a v", "a z"
        out.append(seg); out.append(m.group(0)); pos = m.end()
    seg = html[pos:]
    for _ in range(2): seg = re.sub(r'(^|[\s\u00a0(„“])([vkszaiouVKSZAIOU]) +(?=\S)', '\\1\\2\u00a0', seg)
    out.append(seg)
    return "".join(out)


# ---------------------------------------------------------------- free atlas only (2 Jan 2027)
# config.js paidOffers "off": the pages keep their paid wording in the code above and these pairs take it out of the
# finished HTML (visible text and JSON-LD alike). "on" brings Monitoring and the readiness review back.
PAID_OUT = [
    # navigation and footers
    ('<a href="services-cs.html">Služby</a>', ""), ('<a href="services.html">Services</a>', ""),
    # About
    ('<a href="services.html">Services and prices</a>', '<a href="../#monday">Get the Monday brief, free</a>'),
    ('<a href="services-cs.html">Služby a ceny</a>', '<a href="../?lang=cs#monday">Pondělní přehled zdarma</a>'),
    ('<a class="cta" href="services.html">See services and prices</a> &nbsp; <a href="../oreorbit-sample-assessment.pdf?v=2">Read a sample review (PDF)</a>', '<a class="cta" href="../#check">Run the free quick check</a>'),
    ('<a class="cta" href="services-cs.html">Služby a ceny</a>', '<a class="cta" href="../?lang=cs#check">Rychlá kontrola zdarma</a>'),
    # questions on the material, space and guide pages
    (" A readiness review by Bohemia Defense maps one product line's actual parts in two to three weeks.", ""),
    (" For a specific product line, Bohemia Defense offers a readiness review that maps the actual parts.", ""),
    (" Monitoring je samostatná placená služba popsaná na stránce Služby.", ""),
    (" Monitoring is a separate paid service, described on the Services page.", ""),
    (' · <a href="services-cs.html">Služby Bohemia Defense</a>', ""), (' · <a href="services.html">Services from Bohemia Defense</a>', ""),
    ('<p class="open"><a class="cta" href="services.html">How a readiness review supports Article 24</a></p>', '<p class="open"><a class="cta" href="../#check">Run the free quick check</a></p>'),
    # questions and answers
    ("; klienti monitoringu ji dostanou týž den.", "."), ("; monitoring clients hear about it the same day.", "."),
    (", provozuje atlas OreOrbit a nabízí výrobcům obranné a kosmické techniky posouzení rizik dodavatelského řetězce.", " a provozuje bezplatný atlas OreOrbit."),
    (", runs the OreOrbit atlas and offers supply-chain risk reviews to defence and space manufacturers.", " and runs the free OreOrbit atlas."),
    # legal page: running accounts keep their terms
    ("If you sign up for the free Monday brief or for monitoring, we process", "If you sign up for the free Monday brief, we process"),
    ("<p>Monitoring is a monthly subscription, paid by card in advance through Stripe.", "<p>Monitoring is closed to new orders since 2 January 2027. These terms apply to accounts that are still running. Monitoring is a monthly subscription, paid by card in advance through Stripe."),
]
PAID_CUT = [   # from ... up to the end of the answer
    (" Monitoring (€", "agreed in a free 30-minute intro call."), (" Monitoring za ", "na úvodním 30minutovém hovoru zdarma."),
]
PAID_LEFT = re.compile(r"readiness review|Posouzení připravenosti|posouzení připravenosti|klienti monitoringu|monitoring clients|services(?:-cs)?\.html|[€]\s?\d+ a month|\d+ € měsíčně|30-minute|30minutov|sample-assessment", re.I)


def closed_page(today, cs=False):
    """p/services*.html while nothing is for sale: old links still land on a page that says so."""
    path = "p/services-cs.html" if cs else "p/services.html"
    title = "OreOrbit je zdarma" if cs else "OreOrbit is free"
    desc = ("Atlas kritických surovin OreOrbit je zdarma a bez přihlášení. Placené služby teď nenabízí." if cs else
            "The OreOrbit atlas of critical minerals is free and needs no login. It has no paid services at the moment.")
    body = ('<div class="sv"><h1>%s</h1><p class="lede">%s</p><p class="open"><a class="cta" href="%s">%s</a> &nbsp; <a href="%s">%s</a></p></div>' % (
        ("Atlas je zdarma.", "Mapa, rychlá kontrola, knihovna i pondělní přehled jsou pro každého a bez přihlášení. Placené služby teď OreOrbit nenabízí.",
         "../?lang=cs", "Otevřít atlas", "../?lang=cs#monday", "Pondělní přehled zdarma") if cs else
        ("The atlas is free.", "The map, the quick check, the library and the Monday brief are open to everyone, with no login. OreOrbit has no paid services at the moment.",
         "../", "Open the atlas", "../#monday", "Get the Monday brief, free")))
    html = page(path, title, desc, body, [], today, [("Atlas", ""), (title, path)], lang="cs" if cs else "en", alt="p/services.html" if cs else "p/services-cs.html")
    return path, html.replace('<meta name="author"', '<meta name="robots" content="noindex">\n<meta name="author"', 1)


def free_only(out, today):
    """Take every paid offer out of the finished pages and say so when one is left."""
    for cs in (False, True):
        k, h = closed_page(today, cs)
        out[k] = h
    for k in [x for x in out if x.endswith(".html")]:
        h = out[k]
        for a, b in PAID_OUT:
            for x in {a, a.replace("'", "\u2019"), _nb_cs(a) if k.endswith("-cs.html") else a}:
                h = h.replace(x, b)
        for a, z in PAID_CUT:
            h = re.sub(r"%s[^<>]{0,1200}?%s" % (re.escape(a), re.escape(z)), "", h)
        h = h.replace('<a href="services.html">Services</a>', "").replace('<a href="services-cs.html">Služby</a>', "")
        out[k] = h
        left = None if k.startswith("p/services") else PAID_LEFT.search(h)
        if left:
            print("::warning::paidOffers is off but %s still says: %s" % (k, h[max(0, left.start() - 60):left.end() + 40].replace("\n", " ")))
    return out


def build(ref, live, cfg, today):
    """Returns {path: text} for every page and the sitemap."""
    out = {}
    for m in ref["order"]:
        p, h = material_page(m, ref, live, today)
        out[p] = h
        p, h = material_page_cs(m, ref, live, today)
        out[p] = h
    for s in ref["sites"]:
        if not re.match(r"^[a-z0-9-]{1,60}$", s.get("id", "")):
            continue
        p, h = site_page(s, ref, live, today)
        out[p] = h
    for fn in (lambda: index_page(ref, today), lambda: index_page(ref, today, cs=True), lambda: dependency_page(ref, live, today), lambda: dependency_page_cs(ref, live, today), lambda: services_page_cs(cfg, today), lambda: about_page_cs(ref, cfg, today, live), lambda: services_page(cfg, today), lambda: about_page(ref, cfg, today, live), lambda: legal_page(cfg, today)):
        p, h = fn()
        out[p] = h
    out.update(brief_pages(live, today))
    snaps, ser = index_snapshots(ref, live, today)
    out.update(snaps)
    if ser and "p/dependency-index.html" in out:
        months = " · ".join('<a href="dependency-index-%s.html">%s: %d%%</a>' % (x["month"], e(month_txt(x["month"])), round(x["value"] * 100)) for x in reversed(ser))
        out["p/dependency-index.html"] = out["p/dependency-index.html"].replace('<aside class="cite"', '<details id="months" class="method"><summary><h2>Every month</h2></summary><p class="monthnav">%s</p></details><aside class="cite"' % months, 1)
    for fn in (lambda: space_page(ref, live, today), lambda: ammo_page(ref, live, today), lambda: ammo_page(ref, live, today, True), lambda: monitoring_page(ref, today), lambda: monitoring_page(ref, today, True), lambda: samarium_page(ref, live, today), lambda: samarium_page(ref, live, today, True), lambda: gallium_europe_page(ref, live, today), lambda: gallium_europe_page(ref, live, today, True), lambda: crma_guide_page(ref, today), lambda: crma_guide_page(ref, today, True), lambda: ukraine_page(ref, today), lambda: ukraine_page(ref, today, True), lambda: crma_page(today), lambda: china_controls_page(today), lambda: faq_page(ref, live, cfg, today), lambda: faq_page_cs(ref, live, cfg, today)):
        try:
            pth, html = fn()
            out[pth] = html
        except Exception as ex:
            print("page failed:", ex)
    price = str(cfg.get("monitoringPrice") or "49").strip()
    for k in ("p/services.html", "p/services-cs.html", "p/about.html", "p/about-cs.html"):
        if k in out:
            h = out[k].replace("€390 / month", "€%s / month" % price).replace("390 € měsíčně", "%s € měsíčně" % price)
            h = h.replace('"price": "390"', '"price": "%s"' % price).replace('"price": 390', '"price": %s' % price)
            h = h.replace("Monitoring starts with your email on the atlas; David replies within one working day with a sample alert for your minerals.", "Monitoring starts on the atlas: choose your minerals, pay by card, and it runs from the same day. Cancel anytime. Not seeing the value? Ask within the first month and we refund you in full.")
            h = h.replace("Monitoring začíná e-mailem v atlasu; David se do jednoho pracovního dne ozve s ukázkovým upozorněním pro vaše suroviny.", "Monitoring spustíte v atlasu: zvolíte suroviny, zaplatíte kartou a běží ještě týž den. Zrušit ho můžete kdykoli. Nevidíte přínos? Během prvního měsíce vám na požádání vrátíme peníze.")
            out[k] = h
    czk = str(cfg.get("monitoringPriceCzk") or "1 200").strip()
    for k in list(out):
        if k.endswith("-cs.html"):
            h = out[k].replace("%s € měsíčně" % price, "%s € měsíčně (asi %s Kč)" % (price, czk)) if czk else out[k]
            out[k] = _nb_cs(h)
    if cfg.get("paidOffers") == "off":
        free_only(out, today)
    ep, eh = embed_page(live, today)
    if eh:
        out[ep] = eh
    if ser:
        out["p/dependency-index.csv"] = index_csv(ser, live)
        prev = (live or {}).get("depindex")
        if isinstance(prev, dict) and prev.get("version") == 3:      # once, on the switch to version 4: keep the old vintages
            out["live-data/live/depindex3.json"] = json.dumps(prev, ensure_ascii=False, separators=(",", ":"))
        out["live-data/live/depindex.json"] = json.dumps(vintages(ser, prev, today), ensure_ascii=False, separators=(",", ":"))
    out["sitemap.xml"] = sitemap({k: v for k, v in out.items() if k.endswith(".html") and k != "p/embed-index.html" and not (cfg.get("paidOffers") == "off" and k in ("p/services.html", "p/services-cs.html"))}, today, (live or {}).get("sitemap", ""))
    return out
