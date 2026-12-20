"""The pictures inside the emails, in the brand fonts (mail apps cannot load fonts, so anything large is drawn here).

hero()    a satellite picture with one huge figure set into it
figure()  one huge figure over a hundred squares ("of every 100 EUR")
site()    a satellite picture with its coordinates and date
signet(), claim()  the mark in the header and the brand line at the foot

All are drawn at twice their width in the email (1200 px for 600). Run this file to test that the fonts load.
"""
import io
import pathlib

FONTS = pathlib.Path(__file__).resolve().parent.parent / "atlas" / "fonts"
BG, PAPER, GREEN, DIM, OFF = (11, 13, 14), (236, 238, 233), (61, 220, 151), (139, 147, 151), (35, 41, 44)
W = 1200
LOGO = pathlib.Path(__file__).resolve().parent / "assets" / "logo-oreorbit-360.png"
PORTRAIT = pathlib.Path(__file__).resolve().parent / "assets" / "david-144.jpg"
SIGNET_PNG = pathlib.Path(__file__).resolve().parent / "assets" / "signet-128.png"
_CACHE = {}


def _font(mono, ext, size, weight):
    from PIL import ImageFont
    key = (mono, ext, size, weight)
    if key not in _CACHE:
        sub = "latin-ext" if ext else "latin"
        name = ("dm-mono-%s-400-normal.woff2" % sub) if mono else ("hanken-grotesk-%s-wght-normal.woff2" % sub)
        f = ImageFont.truetype(str(FONTS / name), size)
        if not mono:
            f.set_variation_by_axes([weight])
        _CACHE[key] = f
    return _CACHE[key]


def _runs(text):
    """The fonts come in two files, so split the text where it moves between them (č, ř, ž live in the second one)."""
    out = []
    for ch in text:
        ext = 0x100 <= ord(ch) <= 0x24F and ord(ch) not in (0x131, 0x152, 0x153) or 0x1E00 <= ord(ch) <= 0x1EFF
        if out and out[-1][0] == ext:
            out[-1][1] += ch
        else:
            out.append([ext, ch])
    return out


def _width(text, size, weight, mono=False, track=0.0):
    return sum(_font(mono, e, size, weight).getlength(t) + track * size * len(t) for e, t in _runs(text))


def _text(d, x, y, text, size, weight=300, fill=PAPER, mono=False, track=0.0):
    """Draw on the baseline y; returns the x where the text ends."""
    for ext, t in _runs(text):
        f = _font(mono, ext, size, weight)
        if not track:
            d.text((x, y), t, font=f, fill=fill, anchor="ls")
            x += f.getlength(t)
        else:
            for ch in t:
                d.text((x, y), ch, font=f, fill=fill, anchor="ls")
                x += f.getlength(ch) + track * size
    return x


def _photo(jpg, w, h):
    """The satellite picture, cut to w x h from its middle, a little calmer in colour."""
    from PIL import Image, ImageEnhance
    im = Image.open(io.BytesIO(jpg)).convert("RGB")
    k = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * k + .5), int(im.height * k + .5)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    im = im.crop((x, y, x + w, y + h))
    return ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(.75)).enhance(1.08)


def _shade(im, stops):
    """Darken towards the background: stops are (position 0-1, opacity 0-1)."""
    from PIL import Image
    col = Image.new("L", (1, im.height))
    for y in range(im.height):
        p = y / (im.height - 1)
        for (a, va), (b, vb) in zip(stops, stops[1:]):
            if a <= p <= b:
                col.putpixel((0, y), int(255 * (va + (vb - va) * (p - a) / max(b - a, 1e-6))))
                break
    return Image.composite(Image.new("RGB", im.size, BG), im, col.resize(im.size))


def _jpg(im):
    out = io.BytesIO()
    im.save(out, "JPEG", quality=72, optimize=True, progressive=True)
    return out.getvalue()


def _png(im):
    out = io.BytesIO()
    im.convert("P", palette=1, colors=64).save(out, "PNG", optimize=True)
    return out.getvalue()


def _meta(d, left, right):
    if left:
        _text(d, 48, 66, left, 30, mono=True)
    if right:
        _text(d, W - 48 - _width(right, 30, 400, True), 66, right, 30, mono=True)


def _big(d, x, y, big, unit, size):
    x = _text(d, x, y, big, size, 200, track=-.045)
    if unit:
        _text(d, x + 30, y, unit, int(size * .27), 300)


def hero(jpg, big, unit, left="", right=""):
    """A figure such as "21 / dní" over the picture; without a picture, on the dark ground alone."""
    from PIL import Image, ImageDraw
    if jpg:
        h = 780
        im = _shade(_photo(jpg, W, h), [(0, .55), (.22, 0), (.45, .05), (1, 1)])
    else:
        h = 400
        im = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(im)
    _meta(d, left, right)
    _big(d, 40, h - 36, big, unit, 340)
    return _jpg(im)


def figure(n, unit, colour, before=""):
    """The number of the week: huge, then a hundred squares with n of them in the mineral's colour."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, 620), BG)
    d = ImageDraw.Draw(im)
    _big(d, 40, 320, before + str(n), unit, 380)
    c = tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))
    gap, cols = 10, 20
    s = (W - 96 - gap * (cols - 1)) / cols
    for i in range(100):
        x, y = 48 + (i % cols) * (s + gap), 370 + (i // cols) * (s * .82 + gap)
        d.rectangle([x, y, x + s, y + s * .82], fill=c if i < n else OFF)
    return _png(im)


def site(jpg, left="", right=""):
    from PIL import ImageDraw
    im = _shade(_photo(jpg, W, 900), [(0, .6), (.2, 0), (1, 0)])
    _meta(ImageDraw.Draw(im), left, right)
    return _jpg(im)


def chart(series, big, unit, colour, left="", right=""):
    """A price move: the figure on top, then the last months as one line ending in a dot in the mineral's colour."""
    from PIL import Image, ImageDraw
    h = 640
    im = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(im)
    _meta(d, left, right)
    _big(d, 40, 300, big, unit, 300)
    vals = [float(v) for _d, v in series if isinstance(v, (int, float))]
    if len(vals) >= 2:
        lo, hi = min(vals), max(vals)
        span = (hi - lo) or 1.0
        x0, x1, y0, y1 = 48, W - 60, 560, 350
        pts = [(x0 + (x1 - x0) * i / (len(vals) - 1), y0 - (y0 - y1) * (v - lo) / span) for i, v in enumerate(vals)]
        d.line(pts, fill=PAPER, width=5, joint="curve")
        c = tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))
        x, y = pts[-1]
        d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=c)
    return _png(im)


def portrait():
    """David's black and white portrait, square, for the line under a message that he answers himself."""
    from PIL import Image
    im = Image.open(PORTRAIT).convert("RGB").resize((168, 168), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=82, optimize=True)
    return out.getvalue()


def signet():
    """The brand signet (own file: the OreOrbit logo's first O is the mark, so it can no longer be cut from the left)."""
    from PIL import Image
    mark = Image.open(SIGNET_PNG).convert("RGBA")
    mark.thumbnail((64, 64), Image.LANCZOS)
    im = Image.new("RGB", (64, 64), (236, 238, 233))
    ink = Image.new("RGB", mark.size, (11, 13, 14))
    im.paste(ink, ((64 - mark.width) // 2, (64 - mark.height) // 2), mark.getchannel("A"))
    return _png(im)


def claim(cs=False):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, 250), (236, 238, 233))
    d = ImageDraw.Draw(im)
    _text(d, 46, 100, "Každá raketa" if cs else "Every rocket was", 104, 200, fill=(11, 13, 14), track=-.035)
    _text(d, 46, 212, "začíná v\u00a0dole." if cs else "once a rock.", 104, 200, fill=(11, 13, 14), track=-.035)
    return _png(im)


if __name__ == "__main__":
    # every Czech letter must come out as a real glyph, not as the empty box of a missing one
    for ch in "áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ€°%·0123456789":
        for mono in (False, True):
            f = _font(mono, _runs(ch)[0][0], 60, 300)
            assert bytes(f.getmask(ch)) != bytes(f.getmask("\U000F0000")), "missing glyph %r mono=%s" % (ch, mono)
    sizes = [len(x) for x in (hero(None, "21", "dní", "28.86° J", "7. 12. 2026"), figure(87, "€", "#a78bfa"), signet(), claim(), claim(True))]
    assert all(500 < n < 200000 for n in sizes), sizes  # flat marks pack small
    print("mail art ok", sizes)
