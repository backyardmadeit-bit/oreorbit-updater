#!/usr/bin/env python3
"""Writes home-en.html and home-cs.html (pasted into WordPress by hand) from home.tpl.html.
The scroll story's scripts and pictures live in atlas/home/ and are deployed with the atlas.
Bump V after any change there."""
import html
import json
import pathlib
import re

HERE = pathlib.Path(__file__).parent
ATLAS = HERE.parent.parent / "atlas"
V = "2"
H = "/atlas/home/"


def localize(t, lang):
    def text(m):
        return "<%s%s%s>%s</%s>" % (m[1], m[2], m[5], m[3] if lang == "en" else m[4], m[1])
    t = re.sub(r'<(\w+)([^<>]*?) data-en="([^"]*)" data-cs="([^"]*)"([^<>]*)>.*?</\1>', text, t, flags=re.S)
    def link(m):
        tag = m[0]
        cs = re.search(r' data-href-cs="([^"]*)"', tag)
        tag = re.sub(r' data-href-(?:en|cs)="[^"]*"', "", tag)
        return re.sub(r' href="[^"]*"', lambda _: ' href="%s"' % cs[1], tag) if lang == "cs" and cs else tag
    t = re.sub(r"<a [^<>]*>", link, t)
    other, code = ("/cs/", "cs") if lang == "en" else ("/", "en")
    t = re.sub(r'<a id="bd-lang" data-en-href="[^"]*" data-cs-href="[^"]*"', '<a id="bd-lang" href="%s" hreflang="%s" lang="%s"' % (other, code, code), t)
    return t


def faq(t, lang):
    plain = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\xa0", " ").strip()
    qa = re.findall(r"<div><h3>(.*?)</h3><div><p>(.*?)</p>", t, flags=re.S)
    data = {"@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": plain(q), "acceptedAnswer": {"@type": "Answer", "text": plain(a)}} for q, a in qa]}
    if lang == "cs":  # Rank Math dává WebPage jen anglické úvodní stránce
        url = "https://bohemiadefense.com/cs/"
        data.update({"@type": ["WebPage", "FAQPage"], "@id": url + "#webpage", "url": url, "inLanguage": "cs-CZ",
                     "name": "Bohemia Defense · Obranný průmysl a kritické suroviny, Praha",
                     "isPartOf": {"@id": "https://bohemiadefense.com/#website"},
                     "about": {"@id": "https://bohemiadefense.com/#organization"}})
    return '<script type="application/ld+json">%s</script>' % json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def page(lang):
    t = localize((HERE / "home.tpl.html").read_text(encoding="utf-8"), lang)
    cs = lang == "cs"
    t = t.replace('<div id="bd">', '<div id="bd" lang="%s">' % lang)
    t = t.replace("<h1>", '<h1><span class="sr">Bohemia Defense: </span>')
    alts = {"vystrel": ("A tank firing", "Tank při výstřelu"), "scheelit": ("Scheelite under ultraviolet light", "Scheelit pod ultrafialovým světlem"),
            "dul": ("Tungsten and molybdenum pits at Luanchuan", "Doly na wolfram a molybden u města Luanchuan"), "david": ("David Madali", "David Madali")}
    for n, a in alts.items():
        t = t.replace('<img class="still" data-img="%s" alt="">' % n,
                      '<img class="still" data-img="%s" data-no-lazy="1" src="%s%s.webp?v=%s" alt="%s"%s>'
                      % (n, H, n, V, a[cs], ' fetchpriority="high"' if n == "vystrel" else ' loading="lazy"'))
    sites = json.loads((ATLAS / "data" / "reference.json").read_text(encoding="utf-8"))["sites"]
    img = {p.stem: "%s%s?v=%s" % (H, p.name, V) for p in sorted((ATLAS / "home").glob("*.jpg"))}
    img.update({p.stem: "%s%s?v=%s" % (H, p.name, V) for p in sorted((ATLAS / "home").glob("*.webp"))})
    data = {"img": img, "tall": round(1473 / 1100, 4),
            "sites": [[round(s["lat"], 3), round(s["lng"], 3), int(s["id"] == "ganzhou")] for s in sites]}
    # skripty se vkládají až odsud, aby je cache WordPressu neslučovala a editor Elementoru nespouštěl
    boot = """<script data-no-optimize="1">
(function () {
  if (/elementor-preview/.test(location.search)) return;
  var root = document.getElementById("bd"), c = document.createElement("canvas");
  window.DATA = %s;
  if (window.WebGLRenderingContext && (c.getContext("webgl2") || c.getContext("webgl"))) root.classList.add("live");
  ["/atlas/vendor/three/three.min.js", "%sscena.js?v=%s", "%sglobus.js?v=%s", "%shome.js?v=%s"].forEach(function (src) {
    var s = document.createElement("script"); s.src = src; s.async = false;
    s.onerror = function () { root.classList.remove("live"); };
    document.body.appendChild(s);
  });
})();
</script>""" % (json.dumps(data, separators=(",", ":")), H, V, H, V, H, V)
    return t + faq(t, lang) + "\n" + boot + "\n"


for lang in ("en", "cs"):
    (HERE / ("home-%s.html" % lang)).write_text(page(lang), encoding="utf-8", newline="\n")
