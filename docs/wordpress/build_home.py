#!/usr/bin/env python3
"""Writes home-en.html and home-cs.html (pasted into WordPress by hand). Edit here, not in the HTML."""
import pathlib

HERE = pathlib.Path(__file__).parent
A = "https://bohemiadefense.com/atlas/"
IMG = "https://madali.cz/"
CAL = "https://calendly.com/david-madali/30min"
EXT = ' target="_blank" rel="noopener"'
MINES = (("cinovec", "Cínovec"), ("chvaletice-mn", "Chvaletice"), ("mittersill", "Mittersill"), ("panasqueira", "Panasqueira"),
         ("tellnes", "Tellnes"), ("kokkola", "Kokkola"), ("terrafame", "Terrafame"), ("umicore-olen", "Olen"),
         ("metlen-gallium", "Metlen"), ("narva", "Narva"), ("sillamae", "Sillamäe"), ("jadar", "Jadar"),
         ("irshansk", "Irshansk"), ("vilnohirsk", "Vilnohirsk"))

L = {
    "en": dict(
        atlas=A, lib=A + "p/index.html", svc=A + "p/services.html", teams=A + "#teams", book="https://bohemiadefense.com/book/",
        legal="/legal/", founder="/david-madali/", other=("/cs/", "Česky", "cs"), locale="en-GB",
        h1=("Every rocket", "was once a rock."), open="Open OreOrbit",
        nav=("OreOrbit", "Services", "Analysis", "Contact"),
        lede="The critical minerals behind Europe’s drones, satellites and ammunition.",
        sat=(("Bayan Obo, China", "Rare earths"), ("Mittersill, Austria", "Tungsten"), ("Mountain Pass, United States", "Rare earths")),
        oo_h="43 mines and plants, watched from orbit.", oo_p="A live atlas, free for everyone.", lib_t="Library", mines="In Europe:",
        sv_h="Know what stops first.",
        plans=(("Atlas", "€0", "The atlas and the Monday brief."),
               ("Monitoring", "€49 / month", "Same-day alerts for your minerals and a personal Monday edition."),
               ("Readiness review", "For your board", "One product line, checked in two to three weeks.")),
        note="Cancel anytime. Money back within the first month.",
        call="Book a free 30-minute intro call", start="Start monitoring", full="Services in detail",
        bk_h="The Quiet War", bk_p="A book on who controls Europe’s critical raw materials. Free to read.", bk_a="Read the book",
        an_h="Latest analysis", mon_alt="A sample Monday e-mail from OreOrbit", mon_cap="This is your Monday.", mon_hint="Scroll to read the whole e-mail.", mon_full="Read the whole e-mail",
        fd_h="David Madali", fd_p="Prague-based analyst of the defence industry and critical raw materials. Founded Bohemia Defense in 2024 and built OreOrbit.",
        fd_a="Founder page",
        rf_q="“He worked fast, to the point and with a&nbsp;good knowledge of the field.”",
        rf_t="“David Madali prepared an overview of ten Czech defence and space companies where our technology could be used, including how to approach them.”",
        rf_n="Prof. Dalibor Štys", rf_f="Spectral Spaces", copy="Copy email", copied="Copied", li="LinkedIn", intro="Book a 30-minute intro call",
        foot="Bohemia Defense, defence-industry analysis from Prague", ft=("Legal", "OreOrbit", "OreOrbit library", "Data licences"),
        cred="Contains modified Copernicus Sentinel data 2026",
    ),
    "cs": dict(
        atlas=A + "?lang=cs", lib=A + "p/index.html", svc=A + "p/services-cs.html", teams=A + "?lang=cs#teams",
        book="https://bohemiadefense.com/kniha/", legal="/pravni-informace/", founder="/david-madali-cz/",
        other=("/", "English", "en"), locale="cs-CZ",
        h1=("Každá raketa", "začíná v&nbsp;dole."), open="Otevřít OreOrbit",
        nav=("OreOrbit", "Služby", "Analýzy", "Kontakt"),
        lede="Kritické suroviny, ze kterých se vyrábějí evropské drony, družice a&nbsp;munice.",
        sat=(("Bayan Obo, Čína", "Vzácné zeminy"), ("Mittersill, Rakousko", "Wolfram"), ("Mountain Pass, USA", "Vzácné zeminy")),
        oo_h="43 dolů a&nbsp;závodů sledovaných z&nbsp;oběžné dráhy.", oo_p="Živý atlas, zdarma pro všechny.", lib_t="Knihovna (anglicky)", mines="V&nbsp;Evropě:",
        sv_h="Zjistěte, co se zastaví jako první.",
        plans=(("Atlas", "0 €", "Atlas a&nbsp;pondělní přehled."),
               ("Monitoring", "49 € měsíčně", "Upozornění v&nbsp;den změny a&nbsp;každé pondělí osobní vydání k&nbsp;vašim surovinám. Asi 1 200 Kč."),
               ("Posouzení připravenosti", "Pro vaše vedení", "Jedna produktová řada prověřená za dva až tři týdny.")),
        note="Zrušíte kdykoli. Do měsíce vrátíme peníze.",
        call="Domluvit úvodní 30minutový hovor", start="Spustit monitoring", full="Služby podrobně",
        bk_h="Na čem stojí evropská obrana", bk_p="Kniha o&nbsp;tom, kdo ovládá kritické suroviny pro Evropu. Zdarma ke čtení.", bk_a="Číst knihu",
        an_h="Nejnovější analýzy", mon_alt="Ukázka pondělního e-mailu OreOrbit", mon_cap="Takhle vypadá vaše pondělí.", mon_hint="Posouváním si přečtete celý e-mail.", mon_full="Otevřít celý e-mail",
        fd_h="David Madali", fd_p="Analytik obranného průmyslu a&nbsp;kritických surovin z&nbsp;Prahy. V&nbsp;roce 2024 založil Bohemia Defense a&nbsp;vytvořil OreOrbit.",
        fd_a="Stránka zakladatele",
        rf_q="„Pracoval rychle, věcně a&nbsp;s&nbsp;dobrou znalostí oboru.“",
        rf_t="„David Madali pro nás připravil přehled deseti českých firem z&nbsp;obranného a&nbsp;kosmického průmyslu, kde by naše technologie mohla najít uplatnění, včetně postupu, jak je oslovit.“",
        rf_n="Prof. RNDr. Dalibor Štys, CSc.", rf_f="Spectral Spaces s.r.o.", copy="Zkopírovat e-mail", copied="Zkopírováno", li="LinkedIn", intro="Domluvit 30minutový hovor",
        foot="Bohemia Defense, analýzy obranného průmyslu z&nbsp;Prahy", ft=("Právní informace", "OreOrbit", "Knihovna OreOrbit", "Licence dat"),
        cred="Obsahuje upravená data Copernicus Sentinel 2026",
    ),
}

FONT = "".join(
    '@font-face{font-family:"BDL";font-display:swap;font-weight:100 900;src:url(%sfonts/hanken-grotesk-%s-wght-normal.woff2) format("woff2")%s}' % (A, s, r)
    for s, r in (("latin", ""), ("latin-ext", ";unicode-range:U+0100-024F,U+1E00-1EFF")))

CSS = FONT + """
html,body{background:#050607!important;overflow-x:hidden}
.bdl{position:relative;width:100vw;left:50%;margin-left:-50vw;background:#050607;color:#eceee9;font-size:18px;line-height:1.5;text-align:left;-webkit-font-smoothing:antialiased;overflow:hidden}
.bdl *{box-sizing:border-box;margin:0;padding:0}
.bdl,.bdl h1,.bdl h2,.bdl h3,.bdl p,.bdl a,.bdl span,.bdl li,.bdl button,.bdl time,.bdl small{font-family:"BDL",system-ui,sans-serif!important;text-transform:none!important;letter-spacing:0}
.bdl a{color:#eceee9!important;text-decoration:none;box-shadow:none!important}
.bdl a:hover{text-decoration:underline}
.bdl h1,.bdl h2,.bdl h3{color:#eceee9!important;font-weight:400!important}
.bdl h1{font-size:clamp(52px,8.4vw,136px);line-height:.98;letter-spacing:-.032em!important}
.bdl h2{font-size:clamp(38px,5vw,76px);line-height:1.04;letter-spacing:-.025em!important;max-width:16em}
.bdl h3{font-size:clamp(24px,2.2vw,32px);line-height:1.15}
.bdl .sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.bdl .w{padding:clamp(88px,11vw,176px) clamp(20px,4vw,56px);border-top:1px solid rgba(236,238,233,.1)}
.bdl .u{display:inline-block;text-decoration:underline!important;text-underline-offset:6px;padding:10px 0}
.bdl .row{display:flex;flex-wrap:wrap;gap:4px 32px;margin-top:28px}
.bdl .hero{position:relative;height:100vh;height:100svh;min-height:620px}
.bdl .hero picture img{position:absolute;inset:0;width:100%;height:100%;max-width:none;object-fit:cover;object-position:50% 100%}
.bdl nav.top{position:absolute;z-index:2;left:0;right:0;top:0;display:flex;align-items:center;gap:clamp(18px,3vw,40px);padding:13px 88px 24px clamp(20px,4vw,56px);font-size:15px}
.bdl nav.top b{margin-right:auto;font-size:18px;font-weight:600}
.bdl .hero .t{position:relative;z-index:1;padding:clamp(104px,15vh,180px) clamp(20px,4vw,56px) 0}
.bdl .hero p{margin-top:22px;max-width:30em;color:#c3c9cc}
.bdl .hero .u{margin-top:14px}
.bdl .sat{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:2px}
.bdl .sat figure{position:relative}
.bdl .sat img{display:block;width:100%;height:auto;aspect-ratio:1}
.bdl .sat figcaption{position:absolute;left:0;right:0;bottom:0;padding:64px 24px 20px;background:linear-gradient(transparent,rgba(5,6,7,.85));font-size:clamp(19px,1.8vw,26px);line-height:1.25;color:#eceee9}
.bdl .sat figcaption span{display:block;font-size:15px;color:#c3c9cc}
.bdl .bk{display:flex;gap:clamp(20px,5vw,72px);align-items:flex-start;justify-content:space-between}
.bdl .bk .cov{flex:none;width:clamp(110px,22vw,260px)}
.bdl .bk img{display:block;width:100%;height:auto}
@media(max-width:760px){
.bdl .sat{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none}
.bdl .sat figure{flex:0 0 78%;scroll-snap-align:start}
.bdl .hero{height:auto!important;min-height:0!important}
.bdl .hero picture{display:block;position:relative;height:112vw;overflow:hidden;margin-top:12px}
.bdl .hero picture img{position:absolute!important;inset:0!important;width:100%;height:100%!important;margin:0!important;transform:none!important;object-fit:cover;object-position:50% 8%}
.bdl .hero .t{padding-top:96px!important}
.bdl .hero{display:flex;flex-direction:column}
.bdl .hero picture{order:2}
.bdl .hero .t{order:1}
}
.bdl .cred{padding:10px clamp(20px,4vw,56px) 14px;font-size:13px;color:#6f777c;text-align:right}
.bdl .lead{margin-top:20px;font-size:clamp(19px,1.6vw,23px);color:#a3aaae}
.bdl .mines{display:flex;flex-wrap:wrap;gap:0 20px;margin-top:40px;font-size:15px;color:#6f777c}
.bdl .mines a{color:#a3aaae!important;padding:8px 0}
.bdl .plans{margin-top:clamp(48px,6vw,88px)}
.bdl .plan{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr) minmax(0,1.3fr);gap:24px;align-items:baseline;padding:36px 0;border-top:1px solid rgba(236,238,233,.14)}
.bdl .plan .pr{font-size:clamp(30px,3.4vw,52px);font-weight:300;line-height:1.1}
.bdl .plan p{color:#a3aaae}
.bdl .note{margin-top:8px;font-size:15px;color:#a3aaae}
.bdl ul.posts{list-style:none;margin-top:56px}
.bdl ul.posts li{display:grid;grid-template-columns:140px minmax(0,1fr);gap:24px;align-items:baseline;padding:26px 0;border-top:1px solid rgba(236,238,233,.14)}
.bdl ul.posts time{font-size:15px;color:#6f777c}
.bdl ul.posts li.pic{grid-template-columns:200px 140px minmax(0,1fr);align-items:center}.bdl ul.posts a.th img{display:block;width:100%;height:auto;aspect-ratio:16/9;object-fit:cover;object-position:left}.bdl .monrow{display:grid;grid-template-columns:minmax(0,390px) minmax(0,1fr);gap:clamp(28px,6vw,96px);align-items:center;margin-top:clamp(48px,6vw,80px);padding-top:36px;border-top:1px solid rgba(236,238,233,.14)}.bdl .monside h3{font-size:clamp(28px,3.4vw,52px);font-weight:300;line-height:1.1;max-width:14em}.bdl .monside .note{margin-top:20px}.bdl figure.mon{margin:0;max-width:390px}.bdl .mon .win{height:620px;overflow-y:auto;border:1px solid rgba(236,238,233,.14);scrollbar-width:thin;scrollbar-color:#3a4145 transparent}.bdl .mon .win img{border:0}.bdl .mon figcaption{margin-top:12px;font-size:15px;color:#a3aaae}.bdl .mon .full{display:none}.bdl figure.mon img{display:block;width:100%;height:auto;border:1px solid rgba(236,238,233,.14)}.bdl figure.mon figcaption{margin-top:12px;font-size:15px;color:#6f777c}.bdl h2{text-wrap:balance}.bdl ul.posts a{font-size:clamp(20px,2vw,30px);line-height:1.3}
.bdl .who{display:grid;grid-template-columns:minmax(0,320px) minmax(0,1fr);gap:clamp(28px,5vw,80px);align-items:end}
.bdl .who img{display:block;width:100%;height:auto}
.bdl .who p{margin-top:18px;max-width:30em;color:#a3aaae}
.bdl .ref{display:grid;grid-template-columns:minmax(0,320px) minmax(0,1fr);gap:24px clamp(28px,5vw,80px);align-items:baseline;margin-top:clamp(48px,6vw,80px);padding-top:clamp(36px,4vw,56px);border-top:1px solid rgba(236,238,233,.14)}
.bdl .ref blockquote{grid-column:2;grid-row:1;border:0!important;background:none!important;font-style:normal!important;quotes:none}.bdl .ref blockquote:before,.bdl .ref blockquote:after{content:none!important}
.bdl .ref .by{grid-column:1;grid-row:1}.bdl .ref .by p{font-size:15px;color:#a3aaae}.bdl .ref .by p:first-child{font-size:18px;color:#eceee9}
.bdl .ref .q{font-size:clamp(28px,3.4vw,52px);font-weight:300;line-height:1.15;max-width:17em;color:#eceee9;text-wrap:balance;text-indent:-.42em}
.bdl .ref .full{margin-top:20px;max-width:34em;color:#a3aaae;text-indent:-.42em;text-wrap:pretty}
.bdl .mail{display:block;margin-top:36px;font-size:clamp(34px,7vw,112px);font-weight:300;line-height:1.1;letter-spacing:-.03em!important;overflow-wrap:anywhere}
.bdl button{background:none!important;border:0!important;color:#eceee9!important;cursor:pointer;font-size:18px;text-decoration:underline;text-underline-offset:6px;padding:10px 0!important;border-radius:0!important}
.bdl footer{display:flex;flex-wrap:wrap;gap:16px 40px;justify-content:space-between;padding:32px clamp(20px,4vw,56px);border-top:1px solid rgba(236,238,233,.1);font-size:14px;color:#6f777c}
.bdl footer a{margin-right:20px;color:#a3aaae!important}
@media(max-width:760px){
.bdl nav.top span{display:none}
.bdl .hero picture img{transform:translateY(46%)}
.bdl nav.top{gap:18px;padding-top:4px}
.bdl h1{font-size:11.4vw}
.bdl .sat,.bdl .plan,.bdl .who,.bdl .monrow,.bdl .ref{grid-template-columns:minmax(0,1fr)}
.bdl .ref blockquote,.bdl .ref .by{grid-column:1;grid-row:auto}
.bdl .plan{gap:8px}
.bdl ul.posts li{grid-template-columns:minmax(0,1fr);gap:4px}.bdl ul.posts li.pic{grid-template-columns:minmax(0,1fr)}.bdl ul.posts a.th{margin-bottom:12px}
.bdl .who img{max-width:240px}
.bdl .mon .win{height:520px;overflow:hidden}.bdl .mon .hint{display:none}.bdl .mon .full{display:inline-block}
}
"""

JS = """<script>
(function () {
  var root = document.querySelector(".bdl"); if (!root || root.dataset.ready) return; root.dataset.ready = "1";
  function hit(e) { try { if (navigator.doNotTrack === "1" || navigator.globalPrivacyControl) return; var u = "https://bohemiadefense.com/atlas/count.php?e=" + encodeURIComponent(e); if (navigator.sendBeacon) navigator.sendBeacon(u); else fetch(u, { method: "POST", mode: "no-cors", keepalive: true }); } catch (x) {} }
  hit("home:" + root.getAttribute("lang"));
  root.addEventListener("click", function (ev) {
    var a = ev.target.closest("a,button"); if (!a) return; var h = a.getAttribute("href") || "";
    if (/^mailto:/.test(h)) hit("act:mail"); else if (/services(-cs)?\\.html/.test(h)) hit("act:services"); else if (/linkedin\\.com/.test(h)) hit("act:linkedin");
    if (a.tagName === "BUTTON" && navigator.clipboard) navigator.clipboard.writeText(a.dataset.addr).then(function () { var t = a.textContent; a.textContent = a.dataset.done; setTimeout(function () { a.textContent = t; }, 2200); });
  });
  var list = root.querySelector(".posts"), cs = root.getAttribute("lang") === "cs";
  fetch("/wp-json/wp/v2/posts?per_page=30&_embed=wp:featuredmedia&_fields=link,title,date,excerpt,_links,_embedded").then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (posts) {
    var tmp = document.createElement("div"), txt = function (h) { tmp.innerHTML = h || ""; return (tmp.textContent || "").trim(); };
    posts = posts.filter(function (p) { return ((txt(p.title.rendered + " " + p.excerpt.rendered).match(/[áčďěéíňřšťůúýž]/gi) || []).length >= 5) === cs; }).slice(0, 4);
    if (!posts.length) return;
    list.textContent = "";
    posts.forEach(function (p) {
      var li = document.createElement("li"), t = document.createElement("time"), a = document.createElement("a");
      t.textContent = new Date(p.date).toLocaleDateString(root.dataset.locale, { day: "numeric", month: "short", year: "numeric" });
      a.href = p.link; a.textContent = txt(p.title.rendered);
      var m = ((p._embedded || {})["wp:featuredmedia"] || [])[0], z = ((m || {}).media_details || {}).sizes || {}, src = (z.medium_large || z.medium || {}).source_url || (m || {}).source_url;
      if (src) { var f = document.createElement("a"), im = document.createElement("img"); f.href = p.link; f.tabIndex = -1; f.className = "th"; f.setAttribute("aria-hidden", "true"); im.src = src; im.alt = ""; im.loading = "lazy"; f.appendChild(im); li.appendChild(f); li.className = "pic"; }
      li.appendChild(t); li.appendChild(a); list.appendChild(li);
    });
  }).catch(function () {});
})();
</script>"""


def page(lang):
    c = L[lang]
    sat = "".join('<figure><img src="%sorbit-%s-2026-12.jpg" alt="%s" width="700" height="700" loading="lazy" decoding="async"><figcaption>%s<span>%s</span></figcaption></figure>'
                  % (IMG, n, p, p, m) for n, (p, m) in zip(("bayan-obo", "mittersill", "mountain-pass"), c["sat"]))
    plans = "".join('<div class="plan"><h3>%s</h3><div class="pr">%s</div><p>%s</p></div>' % p for p in c["plans"])
    mines = "".join('<a href="%sp/%s.html">%s</a>' % (A, s, n) for s, n in MINES)
    nav = c["nav"]
    body = """<div class="bdl" lang="{lang}" data-locale="{locale}">
<header class="hero">
<picture><source media="(max-width:760px)" srcset="{img}globe-tall-2026-12.jpg"><img src="{img}globe-wide-2026-12.jpg" alt="OreOrbit" width="2573" height="1447" fetchpriority="high"></picture>
<nav class="top"><b>Bohemia Defense</b><span><a href="{atlas}">{n0}</a></span><span><a href="#services">{n1}</a></span><span><a href="#publications">{n2}</a></span><span><a href="#kontakt">{n3}</a></span><a href="{o0}" hreflang="{o2}">{o1}</a></nav>
<div class="t"><h1><span class="sr">Bohemia Defense: </span>{h0}<br>{h1}</h1><p>{lede}</p><a class="u" href="{atlas}">{open}</a></div>
</header>
<section id="about"><div class="sat">{sat}</div><p class="cred">{cred}</p></section>
<section class="w" id="oreorbit"><h2>{oo_h}</h2><p class="lead">{oo_p}</p><div class="row"><a class="u" href="{atlas}">{open}</a><a class="u" href="{lib}">{lib_t}</a></div>
<div class="mines"><span style="padding:8px 0">{mines_t}</span>{mines}</div></section>
<section class="w" id="services"><h2>{sv_h}</h2><div class="plans">{plans}</div><div class="monrow"><figure class="mon"><div class="win" tabindex="0" role="region" aria-label="{mon_alt}"><img src="{img}monday-{lang}-2026-12e.jpg" alt="{mon_alt}" width="780" height="{mon_h}" loading="lazy" decoding="async"></div><figcaption><span class="hint">{mon_hint}</span><a class="u full" href="{img}monday-{lang}-2026-12e.jpg" target="_blank" rel="noopener">{mon_full}</a></figcaption></figure><div class="monside"><h3>{mon_cap}</h3><p class="note">{note}</p>
<div class="row"><a class="u" href="{cal}"{ext}>{call}</a><a class="u" href="{teams}">{start}</a><a class="u" href="{svc}">{full}</a></div></div></div></section>
<section class="w" id="book"><div class="bk"><div><h2>{bk_h}</h2><p class="lead">{bk_p}</p><div class="row"><a class="u" href="{book}">{bk_a}</a></div></div><a class="cov" href="{book}"><img src="{book}img/cover.jpg?v=2412i" alt="{bk_h}" width="1600" height="2400" loading="lazy" decoding="async"></a></div></section>
<section class="w" id="publications"><h2>{an_h}</h2><ul class="posts"></ul></section>
<section class="w" id="founder"><div class="who"><img src="{a}img/david-madali-founder.jpg" alt="David Madali" width="600" height="750" loading="lazy" decoding="async">
<div><h2>{fd_h}</h2><p>{fd_p}</p><div class="row"><a class="u" href="{founder}">{fd_a}</a><a class="u" href="https://madali.cz/"{ext}>madali.cz</a><a class="u" href="https://www.bbc.com/zhongwen/articles/cy8gjpe7xp8o/trad"{ext}>BBC News</a></div></div></div>
<div class="ref"><blockquote><p class="q">{rf_q}</p><p class="full">{rf_t}</p></blockquote><div class="by"><p>{rf_n}</p><p>{rf_f}</p></div></div></section>
<section class="w" id="kontakt"><h2 id="contact">{n3}</h2><a class="mail" href="mailto:david@madali.cz">david@madali.cz</a>
<div class="row"><button type="button" data-addr="david@madali.cz" data-done="{copied}">{copy}</button><a class="u" href="{cal}"{ext}>{intro}</a><a class="u" href="https://www.linkedin.com/in/davidmadali/"{ext}>{li}</a></div></section>
<footer><span>{foot}<br>David Madali · IČO 22229957</span><nav><a href="{legal}">{f0}</a><a href="{atlas}">{f1}</a><a href="{lib}">{f2}</a><a href="{a}p/legal.html">{f3}</a></nav></footer>
</div>
""".format(lang=lang, img=IMG, a=A, sat=sat, plans=plans, mines=mines, mines_t=c["mines"], mon_h={"cs": 3978, "en": 3760}[lang], cal=CAL, ext=EXT,
           n0=nav[0], n1=nav[1], n2=nav[2], n3=nav[3], o0=c["other"][0], o1=c["other"][1], o2=c["other"][2],
           h0=c["h1"][0], h1=c["h1"][1], f0=c["ft"][0], f1=c["ft"][1], f2=c["ft"][2], f3=c["ft"][3],
           **{k: c[k] for k in ("locale", "atlas", "lib", "svc", "teams", "book", "legal", "founder", "lede", "open", "cred", "oo_h", "oo_p", "lib_t",
                                "sv_h", "note", "call", "start", "full", "bk_h", "bk_p", "bk_a", "an_h", "mon_alt", "mon_cap", "mon_hint", "mon_full", "fd_h", "fd_p", "fd_a", "rf_q", "rf_t", "rf_n", "rf_f", "copied", "copy", "intro", "li", "foot")})
    return "<style>" + CSS + "</style>\n" + body + JS + "\n"


for lang in L:
    (HERE / ("home-%s.html" % lang)).write_text(page(lang), encoding="utf-8", newline="\n")
