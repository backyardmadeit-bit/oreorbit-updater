#!/usr/bin/env python3
"""Render every email variant the robot can send and check each one. Sends nothing.

Matrix: language (en, cs) x client minerals (each of the 12 alone, all, none, a mixed pair) x kind
(free brief, paid edition, day-4 sample, alert triggered by a deadline, news, site event, price move, river).
Edge data: no brief fields, no trade series, no site pictures, no deadlines, no news.

Checks per email: no exception; subject not empty and cut to 70; no leaked template junk (None, nan, undefined,
{...}, %s, "1 days", "inf"); plain-text part is not a stub; unsubscribe link present; every image it points to
resolves; Czech mails keep a non-breaking space after one-letter words; no typed price.

Run it on Linux (CI): strftime "%-d" and the picture code do not work on Windows.
Data comes from the live site (as the robot reads it). Offline, the live files are missing and the edge cases
still run.

    python tools/mail_matrix.py            # exit 1 when any check fails
    python tools/mail_matrix.py -v         # list every variant
"""
import copy, os, re, sys, types, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "updater"))
os.environ.setdefault("DRY_RUN", "1")
os.environ.pop("ATLAS_KEY", None)
import oreorbit_update as U   # noqa: E402

_cur, _orig = {}, U.current
def _cached(path):    # every variant reads the same live files: fetch each once
    if path not in _cur:
        _cur[path] = _orig(path)
    return copy.deepcopy(_cur[path])
U.current = _cached

VERBOSE = "-v" in sys.argv
fails, count = [], [0]


def check(label, subj, html):
    count[0] += 1
    cs = "|cs|" in label
    probs = []
    if not subj or not str(subj).strip():
        probs.append("empty subject")
    cut = U._cut_subject(subj or "")
    if len(cut) > 71:
        probs.append("subject too long after cut: %d" % len(cut))
    plain = U._plain(html)
    if len(plain) < 200:
        probs.append("plain text is a stub (%d chars)" % len(plain))
    for what, rx in (("None", r"\bNone\b"), ("nan", r"\bnan\b"), ("undefined", r"undefined"), ("inf", r"\binf\b"),
                     ("unfilled %s", r"%[sd]"), ("braces", r"\{[a-z_]+\}"), ("1 days", r"\b1 days\b"),
                     ("1 dní", r"\b1 dní\b"), ("-0 ", r"(?<![\d.])-0\b(?!\.)")):
        txt = re.sub(r"(?is)<style.*?</style>", "", html) if what != "unfilled %s" else plain
        if re.search(rx, txt if what != "unfilled %s" else plain):
            probs.append("leaked: " + what)
    if "unsubscribe" not in html and "Manage or cancel" not in html and "Spravovat" not in html:
        probs.append("no unsubscribe or manage link")
    for cid in re.findall(r'src="cid:([^"]+)"', html):
        pass   # inline pictures are resolved below
    try:
        out, shots = U._inline_pictures(html)
        have = {c for c, _k, _d in shots}
        for cid in re.findall(r'src="cid:([^"]+)"', out):
            if cid not in have:
                probs.append("image %s not attached" % cid)
    except Exception as ex:
        probs.append("inline pictures failed: %s" % str(ex)[:80])
    if cs:
        body = re.sub(r"(?is)<(style|script)[^>]*>.*?</\1>", "", html)
        body = re.sub(r"<[^>]+>", " ", body)
        bad = re.findall(r"(?<![\w\u00c0-\u017f])([ksvzouiaKSVZOUIA]) (?=[\w\u00c0-\u017f])", body)
        if len(bad) > 3:
            probs.append("Czech: %d one-letter words without a non-breaking space" % len(bad))
    if re.search(r"(?<![\d])(49|1\s?200)\s?(€|EUR|Kč)\s*(/|za|a)?\s*(měs|month)", plain, re.I):
        probs.append("a price typed in the mail")
    if probs:
        fails.append((label, probs))
    if VERBOSE:
        print(("FAIL " if probs else "ok   ") + label + " | " + str(subj)[:70])


def sub(lang, mins, plan="monitoring"):
    return {"email": "test@example.com", "lang": lang, "minerals": mins, "plan": plan, "token": "t", "since": dt.date.today().isoformat()}


def safe(label, fn):
    try:
        r = fn()
        subj, html = r[0], r[1]
        check(label, subj, html)
    except Exception as ex:
        import traceback
        count[0] += 1
        fails.append((label, ["EXCEPTION %s: %s" % (type(ex).__name__, str(ex)[:120]), traceback.format_exc().splitlines()[-3].strip()]))


def main():
    ids = [m for m, s, c in U.MAIL_COL]
    briefs = U.current("live-data/briefs.json") or []
    news_raw = U.current("live-data/news.json") or []
    news = news_raw if isinstance(news_raw, list) else (news_raw.get("items") or [])
    live = bool(briefs)
    latest = max(briefs, key=lambda b: str(b.get("week", ""))) if briefs else {"week": dt.date.today().isoformat()}
    try:
        import oreorbit_pages as P
        ser = P.dependency_series(U.current("live-data/live/trade.json"))
    except Exception:
        ser = []
    ref = U.current("data/reference.json") or {}
    pics = U._site_pics()
    dls = [d for d in U.deadlines_from_page() if d.get("date", "") >= dt.date.today().isoformat()] if live else []
    sev = U._site_events() if live else {}
    print("data: live=%s, brief week=%s, %d series months, %d site pictures, %d deadlines, %d news, %d site events" %
          (live, latest.get("week"), len(ser), len(pics), len(dls), len(news), len(sev)))

    minsets = [[m] for m in ids] + [[], ids, ["ga", "ge"], ["zz-unknown"]]
    unsub = "https://bohemiadefense.com/atlas/unsubscribe.php?e=x&t=y"
    # data states: everything, then each thing missing
    states = {"full": (latest, dls, ser, ref, pics, news),
              "no-series": (latest, dls, [], ref, pics, news),
              "no-pics": (latest, dls, ser, ref, {}, news),
              "no-ref": (latest, dls, ser, {}, pics, news),
              "no-deadlines": (latest, [], ser, ref, pics, news),
              "bare-brief": ({"week": latest.get("week")}, [], [], {}, {}, [])}
    for lang in ("en", "cs"):
        for mins in minsets:
            tag = "|%s|%s" % (lang, ",".join(mins) or "all")
            for sname, (lt, dl, sr, rf, pc, nw) in states.items():
                if sname != "full" and mins not in ([["w"]], ["ga"], [], ids):
                    continue    # the data-state variants run on four minerals sets, not on every one
                st = {}
                safe("free%s|%s" % (tag, sname), lambda: U._mail_free(sub(lang, mins, "brief"), lt, dl, sr, rf, unsub, pics=pc))
                safe("paid%s|%s" % (tag, sname), lambda: U._mail_paid(sub(lang, mins), lt, dl, sr, rf, nw, sev, st, [8], unsub, pics=pc))
                safe("sample%s|%s" % (tag, sname), lambda: U._mail_paid(sub(lang, mins, "brief"), lt, dl, sr, rf, nw, sev, {}, [0], unsub, pics=pc, sample=True))
            # alerts: one trigger at a time, plus all at once
            m0 = (mins or ["w"])[0] if mins != ["zz-unknown"] else "w"
            sid = next((s["id"] for s in U.CFG["sites"] if s.get("m") == m0), U.CFG["sites"][0]["id"])
            fake_dl = {"date": (dt.date.today() + dt.timedelta(days=14)).isoformat(), "title": "Export licences for %s tighten" % m0,
                       "title_cs": "Zpřísnění vývozních licencí", "materials": [m0], "url": "https://example.com/x"}
            fake_news = {"title": "China bans exports of %s to the US" % m0, "materials": [m0], "url": "https://example.com/n",
                         "date": dt.date.today().isoformat()}
            fake_news_cs = dict(fake_news, title_cs="Čína zakazuje vývoz")
            ev = {"sid": sid, "m": m0, "kind": "quiet", "en": "Site X: no heat detected for 7 days, after 5 hot days in the 14 days before. A stoppage, or simply clouds.",
                  "cs": "Lokalita X: 7 dní bez tepelné anomálie, předtím 5 dní. Odstávka, nebo jen oblačnost."}
            ev2 = dict(ev, kind="flare", en="Site X: heat detected on 3 of the last 7 days. A start-up.", cs="Lokalita X: tepelná anomálie 3× za týden. Najíždění.")
            px = {"m": m0, "pct": 22, "series": [["2026-%02d" % i, 100 + i * 3] for i in range(1, 13)], "price": 4120.0, "unit": "USD/t", "asOf": "2026-12-01"}
            pxn = dict(px, pct=-31)
            riv = {"id": "kaub", "state": "low", "river": "Kaub", "river_cs": "Kaub", "cm": 38}
            riv_hi = dict(riv, state="high", cm=640)
            riv_nocm = {"id": "x", "state": "low", "river": "Duisburg"}
            cases = {"deadline-14": dict(due=[(fake_dl, 14)]), "deadline-3": dict(due=[(fake_dl, 3)]), "deadline-1": dict(due=[(fake_dl, 1)]),
                     "deadline-0": dict(due=[(fake_dl, 0)]),
                     "news": dict(fresh=[fake_news]), "news-cs-title": dict(fresh=[fake_news_cs]),
                     "news-nomat": dict(fresh=[dict(fake_news, materials=[])]),
                     "site-quiet": dict(se_new=[ev]), "site-flare": dict(se_new=[ev2]),
                     "price-up": dict(px=[px]), "price-down": dict(px=[pxn]), "price-noseries": dict(px=[dict(px, series=[])]),
                     "river-low": dict(riv=[riv]), "river-high": dict(riv=[riv_hi]), "river-nocm": dict(riv=[riv_nocm]),
                     "other": dict(oth=[("Cobalt China", {"t": "Congo extends the cobalt export quota", "u": "https://example.com/o", "s": "Reuters", "d": "2026-12-18"})]),
                     "everything": dict(due=[(fake_dl, 14)], fresh=[fake_news, fake_news_cs], se_new=[ev, ev2], px=[px, pxn], riv=[riv, riv_hi])}
            for cname, kw in cases.items():
                for pname, (pc2, sr2, rf2) in {"full": (pics, ser, ref), "bare": ({}, [], {})}.items():
                    args = dict(fresh=[], due=[], oth=[], se_new=[], riv=[], px=[]); args.update(kw)
                    safe("alert%s|%s|%s" % (tag, cname, pname), lambda: U._mail_alert(sub(lang, mins), mins if mins != ["zz-unknown"] else ["zz-unknown"], dt.date.today().isoformat(),
                         args["fresh"], args["due"], args["oth"], args["se_new"], args["riv"], unsub, ser=sr2, ref=rf2, pics=pc2, px=args["px"]))
    # real deadlines and real news, one alert each, for the client who owns the mineral
    for d in dls:
        for lang in ("en", "cs"):
            for left in (14, 3, 1):
                mm = [m for m in (d.get("materials") or []) if m in U.MAT_NAME]
                safe("alert|%s|real-deadline %s %d" % (lang, d.get("id") or d.get("title", "")[:30], left),
                     lambda: U._mail_alert(sub(lang, mm), mm, dt.date.today().isoformat(), [], [(d, left)], [], [], [], unsub, ser=ser, ref=ref, pics=pics))
    for n in [n for n in news if U._decisive(n)][:40]:
        for lang in ("en", "cs"):
            mm = [m for m in (n.get("materials") or []) if m in U.MAT_NAME]
            safe("alert|%s|real-news %s" % (lang, str(n.get("title"))[:30]),
                 lambda: U._mail_alert(sub(lang, mm), mm, dt.date.today().isoformat(), [n], [], [], [], [], unsub, ser=ser, ref=ref, pics=pics))
    # real site events, as the robot sees them now
    for k, v in sev.items():
        for lang in ("en", "cs"):
            safe("alert|%s|real-site %s" % (lang, k),
                 lambda: U._mail_alert(sub(lang, [v["m"]]), [v["m"]], dt.date.today().isoformat(), [], [], [], [v], [], unsub, ser=ser, ref=ref, pics=pics))
    # subject cut
    for s_ in ("a" * 200, "ab cd " * 40, "x"):
        c = U._cut_subject(s_)
        count[0] += 1
        if len(c) > 71:
            fails.append(("cut_subject", ["too long: %d" % len(c)]))
    # the art module itself
    try:
        import subprocess
        r = subprocess.run([sys.executable, os.path.join(ROOT, "updater", "mail_art.py")], capture_output=True, text=True, timeout=120)
        count[0] += 1
        if r.returncode:
            fails.append(("mail_art.py", [(r.stdout + r.stderr)[-300:]]))
    except Exception as ex:
        fails.append(("mail_art.py", [str(ex)]))

    print("%d variants checked, %d failed" % (count[0], len(fails)))
    seen = {}
    for label, probs in fails:
        key = tuple(p.split(":")[0] if p.startswith("EXCEPTION") else p for p in probs)
        seen.setdefault(key, []).append(label)
    for key, labels in seen.items():
        print("\n- %s  (%d variants)" % (" / ".join(key), len(labels)))
        for l in labels[:4]:
            print("    " + l)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
