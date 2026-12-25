#!/usr/bin/env python3
"""Builds atlas/oreorbit-sample-assessment.pdf: the sample readiness review (fictional company, real public figures).
Run from the repo root: python tools/sample_review.py   (needs playwright with Chromium).
Figures are typed here on purpose: the sample is a dated document. Update DATE and the figures together."""
import base64, pathlib
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
ATLAS = ROOT / "atlas"
DATE = "25 December 2026"
INK, PAPER, DIM, LINE, GREEN = "#0b0d0e", "#f4f5f2", "#5d656a", "#c9ccc7", "#0f6b46"


def uri(path, mime):
    return "data:%s;base64,%s" % (mime, base64.b64encode(path.read_bytes()).decode())


def mark(colour, size=26):
    cells = "".join('<rect x="%d" y="%d" width="10" height="10" fill="%s"/>' % (c * 12, r * 12, colour)
                    for r in range(3) for c in range(4) if not (r == 2 and c > 1))
    hollow = "".join('<rect x="%.2f" y="24.75" width="8.5" height="8.5" fill="none" stroke="%s" stroke-width="1.5"/>' % (c * 12 + .75, colour) for c in (2, 3))
    return '<svg width="%d" height="%.1f" viewBox="0 0 46 34">%s%s</svg>' % (size, size * 34 / 46, cells, hollow)


def table(head, rows, widths):
    h = "".join('<th style="width:%s">%s</th>' % (w, x) for x, w in zip(head, widths))
    b = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % x for x in r) for r in rows)
    return "<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (h, b)


def page(n, label, inner):
    return ('<section class="pg"><header>%s<b>OreOrbit</b><span>%s · sample, fictional company</span></header>%s'
            '<footer><span>Sample report · fictional company · Bohemia Defense</span><span>%d / 7</span></footer></section>') % (mark(INK, 22), label, inner, n)


def bar(name, colour, pct, note):
    fill = '<i style="width:%d%%;background:%s"></i>' % (pct, colour) if pct else ""
    return '<div class="bar"><span>%s</span><div>%s</div><em>%s</em></div>' % (name, fill, note)


def stress():
    W, x0 = 26, ['Brushless motors, 4 per aircraft', 'Battery pack, Li-ion cells', 'Thermal camera lens', 'RF data link amplifier (GaN)']
    rows = [(x0[0], 6, "#7c5ce0", "runs out, week 6"), (x0[1], 8, "#7d8288", "runs out, week 8"), (x0[2], 10, "#2f9e63", "runs out, week 10"), (x0[3], 26, "#0f97ad", "second source keeps it going")]
    axis = "".join('<span style="left:%.2f%%">%d</span>' % (k / W * 100, k) for k in range(0, 27, 2))
    body = "".join('<div class="st"><span>%s</span><div><i style="width:%.2f%%;background:%s">%s</i><b style="left:%.2f%%">%s</b></div></div>'
                   % (n, w / W * 100, c, t if w == 26 else "", w / W * 100 + 1, t if w < 26 else "") for n, w, c, t in rows)
    return '<div class="stress"><div class="st axis"><span>weeks after the halt</span><div>%s</div></div>%s</div>' % (axis, body)


def html():
    faces = "".join('@font-face{font-family:HG;font-weight:100 900;src:url(%s) format("woff2");unicode-range:%s}' % (uri(ATLAS / "fonts" / f, "font/woff2"), r)
                    for f, r in (("hanken-grotesk-latin-wght-v2.woff2", "U+0000-00FF,U+2000-206F,U+20AC,U+2212"), ("hanken-grotesk-latin-ext-wght-normal.woff2", "U+0100-024F,U+1E00-1EFF")))
    photo = uri(ROOT / "tools" / "assets" / "sample-cover.jpg", "image/jpeg")
    css = faces + """
@page{size:A4;margin:0}*{margin:0;padding:0;box-sizing:border-box}
body{font:10.5pt/1.55 HG,sans-serif;color:%(ink)s;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.cover{width:210mm;height:297mm;background:#050607;color:#eceee9;position:relative;page-break-after:always;overflow:hidden}
.cover .top{position:absolute;left:18mm;top:16mm;display:flex;gap:10px;align-items:center;font-weight:600;font-size:12pt}
.cover img{position:absolute;left:0;top:34mm;width:210mm;height:128mm;object-fit:cover}
.cover .cap{position:absolute;left:18mm;top:165mm;font-size:8pt;color:#8d949a}
.cover h1{position:absolute;left:18mm;right:18mm;top:178mm;font-weight:300;font-size:38pt;line-height:1.06;letter-spacing:-.02em}
.cover .sub{position:absolute;left:18mm;top:215mm;width:140mm;font-size:12.5pt;color:#c6cbc8}
.cover .meta{position:absolute;left:18mm;right:18mm;bottom:16mm;border-top:1px solid rgba(236,238,233,.22);padding-top:5mm;font-size:9pt;color:#a3aaae;line-height:1.7}
.cover .meta b{color:#eceee9;font-weight:600}
.pg{width:210mm;height:297mm;background:%(paper)s;position:relative;padding:14mm 18mm;page-break-after:always;overflow:hidden}
.pg:last-child{page-break-after:auto}
.pg header{display:flex;gap:8px;align-items:center;font-size:10pt;padding-bottom:5mm;border-bottom:1px solid %(line)s}
.pg header span{margin-left:auto;color:%(dim)s;font-size:8.5pt}
.pg footer{position:absolute;left:18mm;right:18mm;bottom:10mm;display:flex;justify-content:space-between;font-size:8pt;color:%(dim)s}
h2{font-weight:300;font-size:24pt;line-height:1.12;letter-spacing:-.02em;margin:8mm 0 4mm;text-wrap:balance}
h3{font-weight:600;font-size:12pt;margin:6mm 0 2.5mm}
p{margin:0 0 3mm;text-wrap:pretty}.lead{font-size:12.5pt;line-height:1.5}.small{font-size:8.5pt;color:%(dim)s}
.nums{display:grid;grid-template-columns:1fr 1fr 1fr;margin:7mm 0 2mm;border-top:1px solid %(line)s;border-bottom:1px solid %(line)s}
.nums div{padding:5mm 4mm 5mm 0}.nums b{display:block;font-weight:300;font-size:32pt;line-height:1.05;letter-spacing:-.03em}.nums span{font-size:9pt;color:%(dim)s}
ol{padding-left:5mm}li{margin:0 0 2.5mm;padding-left:1mm}
table{width:100%%;border-collapse:collapse;font-size:9pt;line-height:1.45}
th{text-align:left;font-weight:600;font-size:8.5pt;color:%(dim)s;padding:0 3mm 2mm 0;border-bottom:1px solid %(ink)s;vertical-align:bottom}
td{padding:2mm 3mm 2mm 0;border-bottom:1px solid %(line)s;vertical-align:top}
.High{color:#a3231b;font-weight:600}.Medium{color:#8a5a00;font-weight:600}.Low{color:%(green)s;font-weight:600}
.dot{display:inline-block;width:7px;height:7px;margin-right:5px}
.bar{display:grid;grid-template-columns:34mm 1fr 40mm;gap:4mm;align-items:center;font-size:9pt;padding:.8mm 0}
.bar div{height:3.2mm;background:#e4e6e2}.bar i{display:block;height:100%%}.bar em{font-style:normal;font-weight:600}
.stress{margin:5mm 0}.st{display:grid;grid-template-columns:52mm 1fr;gap:3mm;align-items:center;font-size:8.8pt;padding:1.6mm 0}
.st div{position:relative;height:6mm;background:#e9e1dd}.st i{display:block;height:100%%;font-style:normal;color:#fff;font-weight:600;padding:0 2mm;white-space:nowrap}
.st b{position:absolute;top:.6mm;font-weight:600;color:#a3231b;white-space:nowrap}
.axis div{background:none;height:4mm;color:%(dim)s}.axis div span{position:absolute;transform:translateX(-50%%);font-size:8pt}.axis>span{color:%(dim)s;font-size:8pt}
""" % {"ink": INK, "paper": PAPER, "dim": DIM, "line": LINE, "green": GREEN}

    cover = ('<section class="cover"><div class="top">%s OreOrbit · Bohemia Defense</div><img src="%s" alt="">'
             '<div class="cap">Bayan Obo, China, from orbit. Contains modified Copernicus Sentinel-2 data 2026.</div>'
             '<h1>Critical raw materials:<br>supply-chain risk review.</h1>'
             '<div class="sub">Product line: RX-4 small reconnaissance drone. Which parts stop if supply from a single country stops, when, and what to do about it.</div>'
             '<div class="meta"><b>Sample report. The company and the product are fictional.</b><br><b>Client:</b> Sample Manufacturer s.r.o. (fictional) &nbsp; <b>Prepared by:</b> David Madali, Bohemia Defense, Prague<br>'
             '<b>Data:</b> OreOrbit, as of %s. Parts, stock levels and suppliers are invented to show the format; figures about minerals, countries, EU imports, sites and deadlines are real public data.</div></section>') % (mark("#eceee9", 30), photo, DATE)

    p2 = page(2, "Summary", """<h2>Summary for management.</h2>
<p class="lead">The RX-4 line depends on China for at least one stage of six of its seven critical parts. With today's stock, <b>a halt of Chinese exports would stop production in week 6</b>, when the motors run out. Three decisions within six months would push that to beyond week 26.</p>
<div class="nums"><div><b>2 high</b><span>parts rated high risk: motors and battery pack</span></div><div><b>Week 6</b><span>production stops in the stress test, with today's stock</span></div><div><b>94%</b><span>of sintered magnets made in China, the tightest link</span></div></div>
<h3>Key findings</h3><ol>
<li><b>Motors are the single point of failure.</b> Their magnets come from China (94% of world sintered magnets), stock covers 6 weeks and no second source is qualified.</li>
<li><b>The battery pack and the thermal lens follow.</b> Anode graphite (94% China) and germanium (China leads; no public world total) have alternatives identified but not qualified.</li>
<li><b>The RF amplifier and cable insulation are covered</b> by qualified second sources, despite China's weight in gallium and antimony.</li></ol>
<h3>Decisions we recommend</h3><ol>
<li>Raise motor stock to 26 weeks now, and qualify a motor built with European magnets within 6 months.</li>
<li>Qualify the second battery cell supplier for the whole RX-4 line, not one variant.</li>
<li>Qualify a chalcogenide-glass lens as an alternative to germanium within 9 months.</li>
<li>Write origin disclosure and 90-day change notice into supplier contracts, and monitor the deadlines on page 7.</li></ol>""")

    p3 = page(3, "Scope and method", """<h2>Scope and method.</h2>
<p>This review covers one product line, the RX-4, and its seven parts that contain critical raw materials. It was built in two working sessions with the client's engineering and purchasing teams, then tested against OreOrbit's live data on world production, EU imports, sites and export-control deadlines.</p>
<h3>How each part is rated</h3><p>Each part scores 0 to 9 from three questions, each worth 0 to 3.</p>""" + table(
        ["Question", "0", "1", "2", "3"],
        [["How concentrated is world supply at the tightest stage?", "under 50%", "50–69%", "70–89%", "90% or more"],
         ["How long does stock last?", "over 26 weeks", "14–26 weeks", "9–13 weeks", "8 weeks or less"],
         ["Is there a second source?", "qualified", "", "identified, not qualified", "none"]], ["40%", "15%", "15%", "15%", "15%"]) + """
<p style="margin-top:4mm">7–9 is <span class="High">High</span>, 4–6 <span class="Medium">Medium</span>, 0–3 <span class="Low">Low</span>. The scores are deliberately simple, so that engineers, buyers and the board can check and discuss them. Where no public world total exists, as for germanium, concentration is scored 2 and marked with an asterisk (*) as an estimate.</p>
<h3>Where this fits in EU law</h3>
<p>The EU Critical Raw Materials Act (Regulation (EU) 2024/1252) asks large companies that use strategic raw materials to make technologies such as drones, aircraft, satellites, rocket launchers and advanced chips to assess the risks in their raw-material supply chains regularly, act on significant vulnerabilities and, depending on national rules, report to their board (Article 24). Amendments under discussion in 2026 would extend the mapping to components that contain strategic raw materials.</p>
<p>This review supports that documentation. It is not legal advice; confirm your obligations with counsel.</p>""")

    d = lambda c, n: '<i class="dot" style="background:%s"></i>%s' % (c, n)
    r = lambda x: '<span class="%s">%s</span>' % (x, x)
    reg = table(["Part", "Material", "Origin chain", "Stock", "Second source", "Score", "Rating"], [
        ["Brushless motors, 4 per aircraft", d("#7c5ce0", "Rare earths"), "Magnets from China, motors assembled in Taiwan", "6 wk", "None", "3+3+3 = 9", r("High")],
        ["Battery pack, Li-ion cells", d("#7d8288", "Graphite"), "Cells from South Korea, anode graphite from China", "8 wk", "Identified, not qualified", "3+3+2 = 8", r("High")],
        ["Thermal camera lens", d("#2f9e63", "Germanium"), "Germanium from China, lens ground in Germany", "10 wk", "Identified, not qualified", "2*+2+2 = 6", r("Medium")],
        ["RF data link amplifier (GaN)", d("#0f97ad", "Gallium"), "Gallium from China, module from the United States", "12 wk", "Qualified", "3+2+0 = 5", r("Medium")],
        ["Gimbal counterweights, tungsten alloy", d("#b08900", "Tungsten"), "Tungsten from China, machined in Czechia", "20 wk", "Identified, not qualified", "2+1+2 = 5", r("Medium")],
        ["Cable insulation, flame retardant", d("#6f7f99", "Antimony"), "Antimony trioxide from China, cable from Poland", "8 wk", "Qualified", "0+3+0 = 3", r("Low")],
        ["Airframe fasteners, titanium", d("#d06a1c", "Titanium"), "Titanium sponge from several countries, fasteners from Italy", "16 wk", "Qualified", "2+1+0 = 3", r("Low")],
    ], ["17%", "14%", "23%", "8%", "15%", "13%", "10%"])
    bars = (bar("Rare earths", "#7c5ce0", 94, "94% China") + bar("Graphite", "#7d8288", 94, "94% China") + bar("Germanium", "#2f9e63", 0, "China leads; no total")
            + bar("Gallium", "#0f97ad", 99, "99% China") + bar("Tungsten", "#b08900", 79, "79% China") + bar("Antimony", "#6f7f99", 36, "36% China") + bar("Titanium", "#d06a1c", 70, "70% China"))
    p4 = page(4, "Register", "<h2>The register.</h2><p>Every part with a critical raw material, where it comes from, how long stock lasts, whether a second source exists, and its score.</p>" + reg
              + '<p class="small" style="margin-top:2mm">Score = concentration + stock + second source; * marks an estimate. Stock in weeks of planned production.</p><h3>Where the exposure sits</h3><p>Share of world output held by the leading country at the tightest stage of each material.</p>' + bars
              + '<p class="small" style="margin-top:2mm">Sources: USGS Mineral Commodity Summaries 2026, IEA, via OreOrbit.</p>')

    imports = table(["Material", "Product (Eurostat)", "China's share, 2025"], [
        ["Rare earths", "Permanent magnets of metal", "88%"], ["Graphite", "Artificial graphite", "65%"], ["Germanium", "Unwrought germanium", "56%"],
        ["Gallium", "Unwrought gallium", "77%"], ["Tungsten", "Ammonium paratungstate", "86%"], ["Antimony", "Antimony oxides", "28%"]], ["25%", "50%", "25%"])
    p5 = page(5, "Stress test", "<h2>Stress test: a 26-week halt of exports from China.</h2><p>Scenario: China stops licensing exports of rare-earth magnets, graphite, germanium and gallium to Europe for 26 weeks. It is modelled on the licensing measures of 2023 to 2025, when European manufacturers reported delays and shortages of rare-earth magnets.</p>" + stress()
              + "<p><b>With today's stock</b> the motors run out in week 6 and production stops. The battery pack would follow in week 8 and the thermal lens in week 10. The RF amplifier keeps going thanks to its qualified second source.</p><p><b>With the recommended decisions,</b> 26 weeks of motor stock and a qualified second battery supplier move the first stop to week 10, the thermal lens. Qualifying an alternative lens removes it, and the line gets through the full 26 weeks.</p><h3>What Europe imports today</h3>" + imports
              + '<p class="small" style="margin-top:2mm">China\'s share of the value of EU imports from outside the EU, full year 2025. Source: Eurostat Comext, via OreOrbit.</p>')

    opts = table(["Action", "Effect", "Effort", "Owner", "By"], [
        ["Raise motor stock from 6 to 26 weeks", "First stop moves from week 6 to week 8", "Working capital for about 20 weeks of motors", "Purchasing", "Now"],
        ["Qualify a motor with European magnets", "Removes the single point of failure", "Test campaign, 2–4 months", "Engineering", "6 months"],
        ["Qualify the second cell supplier for all variants", "Battery pack drops to Medium", "Qualification tests", "Engineering", "6 months"],
        ["Qualify a chalcogenide-glass lens", "Thermal lens drops to Low", "Optical and environmental tests", "Engineering", "9 months"],
        ["Origin disclosure and 90-day change notice in contracts", "Early warning of changes in the chain", "Contract update", "Legal, purchasing", "Next renewals"]], ["29%", "25%", "24%", "12%", "10%"])
    eu = table(["For", "Site", "Location", "Status"], [
        ["Rare-earth magnets", "Narva magnet plant", "Estonia", "Operating"], ["Germanium", "Umicore Olen", "Belgium", "Operating"],
        ["Gallium", "Metlen gallium project", "Greece", "Planned; first deliveries expected mid-2027"], ["Graphite", "Vittangi", "Sweden", "Planned; investment decision targeted early 2027"],
        ["Tungsten", "Mittersill", "Austria", "Operating"]], ["20%", "24%", "14%", "42%"])
    p6 = page(6, "Options", "<h2>Options and recommendations.</h2>" + opts + "<h3>European sources on the atlas</h3><p>Production in Europe that could shorten the chain, tracked on OreOrbit with satellite pictures and activity signals.</p>" + eu
              + '<p class="small" style="margin-top:2mm">Status and expected dates as published by the operators; planned projects can slip.</p>')

    dates = table(["Date", "Event", "Source"], [
        ["1 Jan 2027", "In US defence contracts awarded from this date, covered tungsten and magnets may not be mined, refined or separated in China, Russia, North Korea or Iran", "DFARS 252.225-7961"],
        ["10 Jan 2027", "China's extended pause on its October 2025 export controls is due to end", "MOFCOM, 9 November 2026"],
        ["27 Jan 2027", "China's suspended ban on gallium, germanium and antimony exports to the US is due to resume", "MOFCOM"],
        ["1 Jul 2027", "First gallium deliveries from Metlen in Greece expected (mid-2027)", "Metlen"],
        ["10 Jul 2027", "China's extended trade arrangements with the US run out", "MOFCOM, 24 December 2026"]], ["14%", "62%", "24%"])
    p7 = page(7, "Monitoring", "<h2>What to watch.</h2><p>Dates in the next months that could change this assessment, from OreOrbit's deadline tracker.</p>" + dates
              + """<h3>Triggers for a re-assessment</h3><ol><li>Any new export licensing or ban on a material in the register.</li><li>Stock of a High-rated part falling below 8 weeks.</li><li>A supplier changing the origin of a material.</li><li>A planned European source slipping by more than six months.</li></ol>
<h3>About this review</h3><p>Prepared by David Madali, Bohemia Defense, Prague, with OreOrbit, a free live atlas of the critical raw materials behind Europe's defence. A review of one product line takes two to three weeks. Contact: david@madali.cz · bohemiadefense.com/atlas · madali.cz</p>
<p class="small">The company, product, parts, suppliers and stock levels are fictional. Mineral, trade, site and deadline figures are real public data as of %s. Not investment or legal advice.</p>""" % DATE)

    return '<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><title>Sample critical raw materials review · Bohemia Defense</title><style>%s</style></head><body>%s</body></html>' % (css, cover + p2 + p3 + p4 + p5 + p6 + p7)


def main():
    out = ATLAS / "oreorbit-sample-assessment.pdf"
    with sync_playwright() as p:
        b = p.chromium.launch()
        g = b.new_page()
        g.set_content(html(), wait_until="load")
        g.evaluate("document.fonts.ready.then(()=>1)")
        over = g.evaluate("""[...document.querySelectorAll('.pg')].map((s,i)=>{const f=s.querySelector('footer').getBoundingClientRect().top;const last=Math.max(...[...s.children].filter(e=>e.tagName!=='FOOTER').map(e=>e.getBoundingClientRect().bottom));return last>f-6?i+2:0}).filter(Boolean)""")
        assert not over, "pages whose content reaches the footer: %s" % over
        g.pdf(path=str(out), format="A4", print_background=True, prefer_css_page_size=True)
        b.close()
    print(out, out.stat().st_size)


if __name__ == "__main__":
    main()
