#!/usr/bin/env python3
"""
OreOrbit free updater.

Fetches the atlas's live feeds from free public sources and sends them to the website's update.php,
in the same formats the page already reads. Runs on GitHub Actions on a schedule, so it needs no
Claude plan at all.

Safety rules:
  * a feed that fails, or returns too little, is NOT uploaded: the website keeps its last good file,
    and the data health panel shows its age;
  * every file is first read back from the website, and fields this script does not produce are kept;
  * files that did not change are not sent again.

Environment:
  ATLAS_BASE      the atlas address, default https://bohemiadefense.com/atlas/
  ATLAS_KEY       the update key whose SHA-256 is in update-config.php (without it: dry run)
  FIRMS_MAP_KEY   NASA FIRMS key (heat at the plants)          optional
  FRED_API_KEY    FRED key (prices)                            optional
  AISSTREAM_KEY   AISStream.io key (ships near chokepoints)    optional
  FORCE=1         refresh every feed now, ignoring its interval
  ONLY=a,b        run only these feeds
  DRY_RUN=1       fetch and write to ./out/ but upload nothing
"""
import asyncio
import csv
import datetime as dt
import hashlib
import io
import re
import json
import math
import os
import sys
import unicodedata
from http import client as http_client      # plain `import http` would clash with http() below
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
try:      # atlas/config.js paidOffers "off": only the free atlas, so the emails carry no paid offer either
    PAID_OFFERS = not re.search(r'^\s*paidOffers:\s*"off"', open(os.path.join(HERE, "..", "atlas", "config.js"), encoding="utf-8").read(), re.M)
except OSError:
    PAID_OFFERS = False
BASE = (os.environ.get("ATLAS_BASE") or "https://bohemiadefense.com/atlas/").rstrip("/") + "/"
KEY = os.environ.get("ATLAS_KEY", "").strip()
DRY = os.environ.get("DRY_RUN") == "1" or not KEY
FORCE = os.environ.get("FORCE") == "1"
ONLY = {x.strip() for x in os.environ.get("ONLY", "").split(",") if x.strip()}
UA = "OreOrbit-updater/1.0 (+https://bohemiadefense.com/atlas)"
START = time.time()
BUDGET = float(os.environ.get("TIME_BUDGET_MIN") or "22") * 60   # GitHub stops a run at 30 minutes
HEAVY = {"tenders", "clouds", "so2", "imagery", "radar", "memory", "social"}


def time_left():
    return BUDGET - (time.time() - START)
NOW = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
TODAY = NOW.date()
SEND_FROM_UTC = 5      # Monday emails leave from 05:00 UTC (06:00 or 07:00 in Prague), not at 01:17 in the night


def iso(t=None):
    return (t or NOW).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    try:
        return dt.datetime.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- HTTP

# Requests to our own website share one connection. A new TLS connection for every file made the host
# leave some handshakes hanging for the whole two-minute timeout, and a library build sends 150 files.
CONNECT_TIMEOUT = 15
_own_conn = None


def _own_close():
    global _own_conn
    if _own_conn is not None:
        _own_conn.close()
    _own_conn = None


def _own_request(url, data, headers, method, timeout):
    """One request to the website over the kept connection. Raises what urllib would raise."""
    global _own_conn
    u = urllib.parse.urlsplit(url)
    target = (u.path or "/") + ("?" + u.query if u.query else "")
    verb = method or ("POST" if data is not None else "GET")
    send = dict(headers)
    if data is not None and not any(k.lower() == "content-type" for k in send):
        send["Content-Type"] = "application/x-www-form-urlencoded"      # urllib's default
    while True:
        reused = _own_conn is not None
        try:
            if not reused:
                cls = http_client.HTTPSConnection if u.scheme == "https" else http_client.HTTPConnection
                _own_conn = cls(u.netloc, timeout=min(CONNECT_TIMEOUT, timeout))
                _own_conn.connect()
            _own_conn.sock.settimeout(timeout)
            _own_conn.request(verb, target, body=data, headers=send)
            r = _own_conn.getresponse()
            body = r.read()
        except (OSError, http_client.HTTPException) as e:
            _own_close()
            if reused and not isinstance(e, TimeoutError):
                continue                       # the server had closed the idle connection: open a new one
            raise urllib.error.URLError(e)
        if r.will_close:
            _own_close()
        if 300 <= r.status < 400:              # rare; urllib knows how to follow it
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as f:
                return f.read()
        if r.status >= 400:
            raise urllib.error.HTTPError(url, r.status, r.reason, r.headers, io.BytesIO(body))
        return body


def http(url, data=None, headers=None, timeout=60, method=None, tries=3):
    h = {"User-Agent": UA, "Accept": "*/*"}
    h.update(headers or {})
    if isinstance(data, (dict, list)):
        data = json.dumps(data).encode("utf-8")
        h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    last = None
    for attempt in range(tries):
        try:
            if url.startswith(BASE):
                return _own_request(url, data, h, method, timeout)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = e
            if url.startswith(BASE):      # our own website: say why a request had to be repeated
                log("   website answered %s, attempt %d of %d" % (e.code, attempt + 1, tries))
            if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                time.sleep(6 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
            if url.startswith(BASE):
                log("   website did not answer (%s), attempt %d of %d" % (str(e)[:80], attempt + 1, tries))
            if attempt < tries - 1:
                time.sleep(6 * (attempt + 1))
                continue
            raise
    raise last


def jget(url, **kw):
    return json.loads(http(url, **kw).decode("utf-8"))


def km(lat1, lng1, lat2, lng2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lng2 - lng1) * p / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(a)))


# ---------------------------------------------------------------- the website

REMOTE = {}

# Runs in a row in which the website did not answer. Kept in the repo (the website is the
# usual place for state, but it is the thing that is down); the workflow commits it.
SITE_DOWN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".github", "site-down.txt")
SITE_DOWN_FAIL_AFTER = 3   # about nine hours at one run every three hours


def site_down_count():
    try:
        return int(open(SITE_DOWN_FILE, encoding="utf-8").read().split()[0])
    except Exception:
        return 0


def site_up():
    if os.path.exists(SITE_DOWN_FILE):
        log("website answers again after %d run(s) without it" % site_down_count())
        os.remove(SITE_DOWN_FILE)


def site_down(err):
    n = site_down_count() + 1
    os.makedirs(os.path.dirname(SITE_DOWN_FILE), exist_ok=True)
    with open(SITE_DOWN_FILE, "w", encoding="utf-8") as f:
        f.write("%d %s\n" % (n, iso()))
    msg = "Website %s not reachable from GitHub (%s), %d run(s) in a row. The last good data stays online." % (BASE, err, n)
    if n >= SITE_DOWN_FAIL_AFTER:
        print("::error::" + msg + " The run is marked as failed so GitHub emails you.", flush=True)
        sys.exit(1)
    print("::warning::" + msg + " Run skipped.", flush=True)
    sys.exit(0)


def remote_listing():
    """What update.php already has (names and md5), so unchanged files are not re-sent."""
    global REMOTE
    if DRY:
        return
    try:
        j = json.loads(http(BASE + "update.php", headers={"X-Atlas-Key": KEY}, timeout=60).decode("utf-8"))
        REMOTE = j.get("files", {}) if j.get("ok") else {}
        if j.get("pruned"):
            log("server removed old files:", ", ".join(j["pruned"]))
    except urllib.error.HTTPError as e:
        if e.code == 403:
            sys.exit("update.php refused the key (403). Check the ATLAS_KEY secret against update-config.php.")
        log("could not read the file list:", e)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        # The website did not answer, even after http()'s own retries (about three minutes).
        # Every result goes to update.php, so this run has nothing to do. Wait once more, then
        # skip the run with a warning; only several runs in a row without the site fail it.
        log("website not reachable (%s); trying again in 90 s" % e)
        time.sleep(90)
        try:
            j = json.loads(http(BASE + "update.php", headers={"X-Atlas-Key": KEY}, timeout=60).decode("utf-8"))
            REMOTE = j.get("files", {}) if j.get("ok") else {}
        except urllib.error.HTTPError as e2:
            if e2.code == 403:
                sys.exit("update.php refused the key (403). Check the ATLAS_KEY secret against update-config.php.")
            log("could not read the file list:", e2)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e2:
            site_down(e2)
    site_up()


def current(path):
    """The file as the website serves it now, or None."""
    try:
        return json.loads(http(BASE + path + "?u=" + str(int(time.time())), timeout=30).decode("utf-8"))
    except Exception:
        return None


def upload(path, obj):
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if DRY:
        out = os.path.join(os.getcwd(), "out", path)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "wb").write(body)
        return "dry run: written to out/" + path
    md5 = hashlib.md5(body).hexdigest()
    if REMOTE.get(path, {}).get("md5") == md5:
        return "unchanged"
    r = json.loads(http(BASE + "update.php?f=" + urllib.parse.quote(path, safe="/"), data=body,
                        headers={"X-Atlas-Key": KEY, "Content-Type": "application/json"}, method="POST", timeout=120).decode("utf-8"))
    if not r.get("ok"):
        raise RuntimeError("update.php: " + str(r))
    return "uploaded %d kB" % (len(body) // 1024)


# ---------------------------------------------------------------- feeds

def feed_orbits(prev):
    old = {s.get("norad"): s for s in (prev or {}).get("sats", []) if isinstance(s, dict)}
    sats, fresh = [], 0
    for s in CFG["sats"]:
        try:
            lines = [l.strip() for l in http("https://celestrak.org/NORAD/elements/gp.php?CATNR=%d&FORMAT=TLE" % s["norad"]).decode().splitlines() if l.strip()]
            l1 = next(l for l in lines if l.startswith("1 "))
            l2 = next(l for l in lines if l.startswith("2 "))
            sats.append({"id": s["id"], "l1": l1, "l2": l2, "name": s["name"], "norad": s["norad"]})
            fresh += 1
        except Exception as e:
            log("  orbit %s: %s" % (s["name"], e))
            if s["norad"] in old:
                sats.append(old[s["norad"]])
        time.sleep(1)
    if fresh < max(1, len(CFG["sats"]) // 2):
        raise RuntimeError("only %d of %d orbits fetched" % (fresh, len(CFG["sats"])))
    return {"fetchedAt": iso(), "sats": sats, "source": "CelesTrak"}, "ok (%d of %d)" % (fresh, len(CFG["sats"]))


GDACS_TYPES = {"EQ", "TC", "FL", "VO", "DR", "WF"}


GDACS_NS = {"gdacs": "http://www.gdacs.org", "geo": "http://www.w3.org/2003/01/geo/wgs84_pos#"}


def why(e):
    """A short reason for the log, with the start of the server's answer when there is one."""
    if isinstance(e, urllib.error.HTTPError):
        try:
            body = e.read()[:160].decode("utf-8", "replace").replace("\n", " ").strip()
        except Exception:
            body = ""
        return "HTTP %s%s" % (e.code, (": " + body) if body else "")
    return str(e)[:160]


def gdacs_from_features(gd, since):
    alerts, seen = [], set()
    for f in (gd or {}).get("features", []):
        p, c = f.get("properties") or {}, (f.get("geometry") or {}).get("coordinates") or []
        t, lvl = str(p.get("eventtype", "")).upper(), str(p.get("alertlevel", "")).lower()
        if t not in GDACS_TYPES or lvl not in ("orange", "red") or len(c) < 2 or not isinstance(c[0], (int, float)):
            continue
        if str(p.get("todate") or p.get("fromdate") or "")[:10] < since or (t, p.get("eventid")) in seen:
            continue
        seen.add((t, p.get("eventid")))
        sev = p.get("severitydata") or {}
        url = (p.get("url") or {}).get("report") if isinstance(p.get("url"), dict) else p.get("url")
        alerts.append({"id": "%s%s" % (t, p.get("eventid")), "type": t, "lat": round(c[1], 4), "lng": round(c[0], 4),
                       "from": p.get("fromdate"), "to": p.get("todate"), "name": p.get("name") or p.get("eventname") or "",
                       "country": p.get("country") or "", "level": lvl, "severity": sev.get("severitytext") or "",
                       "url": url if isinstance(url, str) and url.startswith("https://") else None})
    return alerts


def gdacs_from_rss(xml_bytes, since):
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime
    def when(txt):
        try:
            return parsedate_to_datetime(txt).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        except Exception:
            return None
    alerts, seen = [], set()
    for it in ET.fromstring(xml_bytes).iter("item"):
        g = lambda tag: (it.findtext(tag, default="", namespaces=GDACS_NS) or "").strip()
        t, lvl, eid = g("gdacs:eventtype").upper(), g("gdacs:alertlevel").lower(), g("gdacs:eventid")
        try:
            lat, lng = float(g("geo:Point/geo:lat")), float(g("geo:Point/geo:long"))
        except ValueError:
            continue
        frm, to = when(g("gdacs:fromdate")), when(g("gdacs:todate"))
        if t not in GDACS_TYPES or lvl not in ("orange", "red") or (t, eid) in seen or str(to or frm or "")[:10] < since:
            continue
        seen.add((t, eid))
        link = (it.findtext("link") or "").strip()
        alerts.append({"id": "%s%s" % (t, eid), "type": t, "lat": round(lat, 4), "lng": round(lng, 4), "from": frm, "to": to,
                       "name": g("gdacs:eventname") or (it.findtext("title") or "").strip(), "country": g("gdacs:country"),
                       "level": lvl, "severity": g("gdacs:severity"), "url": link if link.startswith("https://") else None})
    return alerts


def gdacs_alerts(since):
    """Tries GDACS's addresses in turn; returns (alerts, which one answered)."""
    q = "eventlist=EQ;TC;FL;VO;DR;WF&fromdate=%s&todate=%s&alertlevel=orange;red" % (since, TODAY.isoformat())
    tries = [
        ("search", "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH?" + q),
        ("search2", "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH?" + q.replace(";", "%3B")),
        ("app", "https://www.gdacs.org/gdacsapi/api/events/geteventlist/events4app"),
    ]
    errors = []
    for name, url in tries:
        try:
            raw = http(url, headers={"Accept": "application/json"}, timeout=30, tries=1).decode("utf-8", "replace").strip()
            return gdacs_from_features(json.loads(raw) if raw else {"features": []}, since), name
        except Exception as e:
            errors.append("%s %s" % (name, why(e)))
    try:
        return gdacs_from_rss(http("https://www.gdacs.org/xml/rss.xml", timeout=30, tries=1), since), "rss"
    except Exception as e:
        errors.append("rss " + why(e))
    raise RuntimeError("; ".join(errors))


def feed_hazards(prev):
    prev = prev or {}
    g = jget("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson")
    quakes = []
    for f in g.get("features", []):
        p, c = f.get("properties") or {}, (f.get("geometry") or {}).get("coordinates") or []
        if not isinstance(p.get("mag"), (int, float)) or p["mag"] < 5 or len(c) < 2:
            continue
        quakes.append({"alert": p.get("alert") or "green", "depth": round(c[2]) if len(c) > 2 and c[2] is not None else None,
                       "id": f.get("id"), "lat": round(c[1], 4), "lng": round(c[0], 4), "mag": round(p["mag"], 1),
                       "place": p.get("place") or "", "t": p.get("time"), "tsunami": p.get("tsunami") or 0, "url": p.get("url")})
    quakes.sort(key=lambda q: -(q["t"] or 0))
    out = dict(prev)
    out.update({"fetchedAt": iso(), "quakes": quakes[:150], "sources": ["USGS", "GDACS"]})
    note = "ok (%d quakes M5+)" % len(quakes)
    try:
        out["rivers"], rn = river_levels(prev.get("rivers") or [])
        note += ", %s" % rn
    except Exception as e:
        note += ", rivers kept from last run (%s)" % str(e)[:120]
    try:
        alerts, how = gdacs_alerts((TODAY - dt.timedelta(days=10)).isoformat())
        out["alerts"] = alerts
        out["gdacsAt"] = iso()
        note += ", %d GDACS alerts (%s)" % (len(alerts), how)
    except Exception as e:
        note += ", GDACS kept from last run (%s)" % str(e)[:400]
    return out, note


RIVERS = [  # the inland routes that carry ores, metals and parts into Central European industry
    {"id": "kaub", "station": "KAUB", "name": "Kaub", "river": "Rhine", "river_cs": "Rýn", "lat": 50.085, "lng": 7.765},
    {"id": "duisburg", "station": "DUISBURG-RUHRORT", "name": "Duisburg", "river": "Rhine", "river_cs": "Rýn", "lat": 51.455, "lng": 6.73},
    {"id": "dresden", "station": "DRESDEN", "name": "Dresden", "river": "Elbe", "river_cs": "Labe", "lat": 51.054, "lng": 13.739},
]

def river_levels(prev):
    """Current water level at each gauge and whether it is below mean low water or above mean high water."""
    old = {r.get("id"): r for r in prev if isinstance(r, dict)}
    out, ok = [], 0
    for r in RIVERS:
        try:
            j = jget("https://www.pegelonline.wsv.de/webservices/rest-api/v2/stations/%s/W/currentmeasurement.json" % urllib.parse.quote(r["station"]))
            st = str(j.get("stateMnwMhw") or "unknown").lower()
            out.append(dict(r, cm=round(float(j["value"])), state=st if st in ("low", "normal", "high") else "unknown", t=j.get("timestamp"),
                            url="https://www.pegelonline.wsv.de/gast/stammdaten?pegelnr=" + urllib.parse.quote(r["station"])))
            ok += 1
        except Exception:
            if r["id"] in old:
                out.append(old[r["id"]])
    return out, "%d of %d river gauges" % (ok, len(RIVERS))

def _river_txt(r, cs):
    """One gauge as an email line: "Rhine, Kaub: 78 cm · low water: barges carry less cargo"."""
    what = {"low": ("nízká voda: lodě vezou méně nákladu" if cs else "low water: barges carry less cargo"), "high": ("vysoká voda: plavba může být omezená" if cs else "high water: shipping may be restricted")}.get(r.get("state"), "")
    return _esc("%s, %s: %s cm%s" % ((r.get("river_cs") if cs else r.get("river")) or "", r.get("name", ""), r.get("cm", "?"), (" · " + what) if what else ""))

def river_lines(cs, only_unusual=True):
    """For the emails: the gauges that are low or high (a line each)."""
    rv = (current("live-data/live/hazards.json") or {}).get("rivers") or []
    return [_river_txt(r, cs) for r in rv if not only_unusual or r.get("state") in ("low", "high")]

def feed_scenes(prev):
    prev = prev or {}
    sites = dict((prev.get("sites") or {}))
    start = (NOW - dt.timedelta(days=40)).strftime("%Y-%m-%dT%H:%M:%SZ")
    done = 0
    for s in CFG["sites"]:
        try:
            body = {"collections": ["sentinel-2-l2a"], "intersects": {"type": "Point", "coordinates": [s["lng"], s["lat"]]},
                    "datetime": start + "/" + iso(), "limit": 60,
                    "fields": {"include": ["properties.datetime", "properties.eo:cloud_cover", "properties.platform"], "exclude": ["assets", "links"]}}
            j = jget("https://earth-search.aws.element84.com/v1/search", data=body, timeout=90)
            items = []
            for f in j.get("features", []):
                p = f.get("properties") or {}
                if p.get("datetime"):
                    items.append((p["datetime"], p.get("eo:cloud_cover"), p.get("platform")))
            if not items:
                continue
            items.sort(reverse=True)
            d, cc, plat = items[0]
            clear = next((x[0][:10] for x in items if isinstance(x[1], (int, float)) and x[1] <= 20), None)
            rec = {"date": d[:16] + "Z", "cloud": round(cc) if isinstance(cc, (int, float)) else None,
                   "n40": len({x[0][:10] for x in items}), "platform": plat}
            if clear:
                rec["clearDate"] = clear
            elif sites.get(s["id"], {}).get("clearDate"):
                rec["clearDate"] = sites[s["id"]]["clearDate"]
            sites[s["id"]] = rec
            done += 1
        except Exception as e:
            log("  scenes %s: %s" % (s["id"], str(e)[:120]))
        time.sleep(0.5)
    if done < len(CFG["sites"]) // 3:
        raise RuntimeError("only %d sites answered" % done)
    return {"fetchedAt": iso(), "sites": sites}, "ok (%d sites)" % done


def feed_hotspots(prev, hist):
    key = os.environ.get("FIRMS_MAP_KEY", "").strip()
    if not key:
        return None, "skipped: no FIRMS_MAP_KEY"
    prev = prev or {}
    radius = CFG.get("hotspotRadiusKm", 6)
    sites = dict(prev.get("sites") or {})
    sources = ["VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT"]
    calls_ok, fetched_days = 0, set()
    per_site = {}
    for s in CFG["sites"]:
        d = 0.12 / max(0.2, math.cos(s["lat"] * math.pi / 180))
        area = "%.3f,%.3f,%.3f,%.3f" % (s["lng"] - d, s["lat"] - 0.12, s["lng"] + d, s["lat"] + 0.12)
        days = {}
        ok_any = False
        for src in sources:
            try:
                txt = http("https://firms.modaps.eosdis.nasa.gov/api/area/csv/%s/%s/%s/2" % (key, src, area), timeout=60).decode("utf-8", "replace")
                if txt.lstrip().lower().startswith(("invalid", "error")):
                    raise RuntimeError(txt[:80])
                ok_any = True
                for row in csv.DictReader(io.StringIO(txt)):
                    try:
                        la, lo = float(row["latitude"]), float(row["longitude"])
                    except Exception:
                        continue
                    if km(s["lat"], s["lng"], la, lo) > radius:
                        continue
                    day = row.get("acq_date", "")[:10]
                    rec = days.setdefault(day, {"n": 0, "frp": 0.0})
                    rec["n"] += 1
                    try:
                        rec["frp"] += float(row.get("frp") or 0)
                    except ValueError:
                        pass
            except Exception as e:
                log("  FIRMS %s %s: %s" % (s["id"], src, str(e)[:100]))
            time.sleep(0.3)
        if not ok_any:
            continue
        calls_ok += 1
        per_site[s["id"]] = days
    if calls_ok < len(CFG["sites"]) // 2:
        raise RuntimeError("FIRMS answered for only %d sites" % calls_ok)
    covered = [(TODAY - dt.timedelta(days=i)).isoformat() for i in range(2)]
    for sid, days in per_site.items():
        rec = dict(sites.get(sid) or {})
        by = dict(rec.get("byDay") or {})
        for day in covered:
            v = days.get(day)
            by[day] = {"frp": round(v["frp"], 1), "n": v["n"]} if v else {"frp": 0, "n": 0}
            fetched_days.add(day)
        cut = (TODAY - dt.timedelta(days=34)).isoformat()
        by = {k: by[k] for k in sorted(by) if k >= cut}
        hot = lambda v: (v.get("n") or v.get("px") or 0) > 0
        d7, d30 = (TODAY - dt.timedelta(days=6)).isoformat(), (TODAY - dt.timedelta(days=29)).isoformat()
        rec["byDay"] = by
        rec["daysHot7"] = sum(1 for k, v in by.items() if k >= d7 and hot(v))
        rec["daysHot30"] = sum(1 for k, v in by.items() if k >= d30 and hot(v))
        rec["last"] = max([k for k, v in by.items() if hot(v)], default=rec.get("last"))
        sites[sid] = rec
        for day in covered:
            v = days.get(day)
            if v and v["n"] > 0:
                hist.setdefault(day, {}).setdefault("hot", {})[sid] = [v["n"], round(v["frp"], 1)]
            elif day in hist and "hot" in hist[day]:
                hist[day]["hot"].pop(sid, None)
    out = dict(prev)
    out.update({"fetchedAt": iso(), "radiusKm": radius, "sites": sites, "source": "NASA FIRMS (VIIRS 375 m, NRT)",
                "url": "https://firms.modaps.eosdis.nasa.gov",
                "note": prev.get("note") or "A detection is a pixel much hotter than its surroundings: a furnace, a flare or a fire."})
    lit = sum(1 for r in sites.values() if r.get("daysHot7"))
    return out, "ok (%d sites, %d hot this week)" % (calls_ok, lit)


YATECH = "https://www.yatechmaterials.com/tungsten-price/"


def _china_spot(items):
    """Chinese spot prices for tungsten (APT) and cobalt metal, from the Yatech Materials daily compilation of public
    Chinese market sources (its latest.json and history.json are published as public reference data). Indicative only:
    domestic China spot, not a settlement price. Rows the compiler marks stale or under review are skipped.
    Returns how many were refreshed; a failure leaves the old values in place."""
    n = 0
    try:
        latest = jget(YATECH + "latest.json", timeout=30)
        rows = {r.get("id"): r for r in latest.get("series") or []}
        hist = jget(YATECH + "history.json", timeout=30)
    except Exception as e:
        log("  China spot: %s" % str(e)[:120])
        return 0
    for m, rid, hkey, label in (("w", "apt", "apt_usd_t", "China APT spot"), ("co", "cobalt_metal", None, "China cobalt metal spot")):
        r = rows.get(rid)
        if not r or r.get("stale") or r.get("review") or not isinstance(r.get("usd"), (int, float)):
            continue
        it = dict(items.get(m) or {})
        ser = [list(x) for x in (it.get("series") or []) if x and x[0] != r["asof"]]
        if hkey:
            ser = [[h["date"], round(h[hkey])] for h in hist if isinstance(h.get(hkey), (int, float))]
        ser = [x for x in ser if x[0] != r["asof"]] + [[r["asof"], round(r["usd"])]]
        if len(ser) < 2:      # a chart needs two points: the series fills up one day at a time
            continue
        it.update({"asOf": r["asof"], "freq": "daily", "price": round(r["usd"]), "series": ser[-60:], "label": label,
                   "source": "Yatech Materials (Chinese public market sources)", "unit": "USD/t", "url": YATECH})
        items[m] = it
        n += 1
    return n


def feed_prices(prev):
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        return None, "skipped: no FRED_API_KEY"
    prev = prev or {}
    items = dict(prev.get("items") or {})
    start = (TODAY.replace(day=1) - dt.timedelta(days=3 * 366)).isoformat()
    done = 0
    for m, f in CFG["fred"].items():
        try:
            q = urllib.parse.urlencode({"series_id": f["series"], "api_key": key, "file_type": "json", "observation_start": start})
            obs = jget("https://api.stlouisfed.org/fred/series/observations?" + q).get("observations", [])
            ser = []
            for o in obs:
                try:
                    v = float(o["value"])
                except (ValueError, KeyError, TypeError):
                    continue
                ser.append([o["date"], round(v) if abs(v) >= 100 else round(v, 2)])
            if not ser:
                continue
            it = dict(items.get(m) or {})
            it.update({"asOf": ser[-1][0], "freq": f.get("freq") or it.get("freq") or "monthly", "price": ser[-1][1], "series": ser[-36:],
                       "source": f.get("source") or "FRED", "unit": f.get("unit") or it.get("unit"), "url": "https://fred.stlouisfed.org/series/" + f["series"]})
            items[m] = it
            done += 1
        except Exception as e:
            log("  FRED %s: %s" % (f["series"], str(e)[:120]))
    china = _china_spot(items)
    if not done and not china:
        raise RuntimeError("no price series fetched")
    out = dict(prev)
    out.update({"fetchedAt": iso(), "items": items, "sources": ["FRED"] + (["China spot"] if china else [])})
    return out, "ok (%d series, %d China spot)" % (done, china)


PW = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/%s/FeatureServer/0/query"


def pw_rows(service, portid, since):
    rows, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"where": "portid='%s' AND date >= DATE '%s'" % (portid, since), "outFields": "*",
                                    "orderByFields": "date", "f": "json", "resultOffset": offset, "resultRecordCount": 1000})
        j = json.loads(http(PW % service + "?" + q, timeout=30, tries=1).decode("utf-8", "replace"))   # one try, 30 s: feed_traffic retries once itself
        if j.get("error"):
            raise RuntimeError(str(j["error"])[:120])
        feats = j.get("features") or []
        rows += [f.get("attributes") or {} for f in feats]
        if not feats or not j.get("exceededTransferLimit"):
            return rows
        offset += len(feats)


def pw_day(v):
    if isinstance(v, (int, float)):
        return dt.datetime.fromtimestamp(v / 1000, dt.timezone.utc).date().isoformat()
    return str(v)[:10]


def pw_series(rows, fields):
    """Daily arrays from the first day to the last, gaps filled with 0."""
    by = {}
    for r in rows:
        d = pw_day(r.get("date"))
        by[d] = r
    if not by:
        return None
    days = sorted(by)
    d0, d1 = dt.date.fromisoformat(days[0]), dt.date.fromisoformat(days[-1])
    out = {"d0": days[0], "last": days[-1]}
    for name, keys in fields.items():
        key = next((k for k in keys if k in by[days[-1]]), None)
        if key is None:
            raise RuntimeError("PortWatch field missing: %s" % "/".join(keys))
        arr, d = [], d0
        while d <= d1:
            v = (by.get(d.isoformat()) or {}).get(key)
            arr.append(round(v) if isinstance(v, (int, float)) else 0)
            d += dt.timedelta(days=1)
        out[name] = arr
    return out


def feed_traffic(prev):
    """IMF PortWatch: daily ship counts at the chokepoints and port calls at the supply-chain ports. Series that fail keep
    their last figures; the next run asks again only for those, gently, until all are fresh."""
    prev = prev or {}
    since = (TODAY - dt.timedelta(days=425)).isoformat()
    cps, ports = dict(prev.get("chokepoints") or {}), dict(prev.get("ports") or {})
    jobs = [("cp", k, pid, None) for k, pid in CFG["portwatch"]["chokepoints"].items()] + \
           [("port", k, p["id"], p["name"]) for k, p in CFG["portwatch"]["ports"].items()]
    stale = set(prev.get("stale") or [])
    last = parse_iso(prev.get("fetchedAt"))
    if stale and not FORCE and last and (NOW - last).total_seconds() < 6 * 86400:
        jobs = [j for j in jobs if j[1] in stale]            # a retry: only the series that failed last time
    ok, failed, t0 = 0, [], time.time()
    for n, (kind, k, pid, name) in enumerate(jobs):
        if time.time() - t0 > 180 or time_left() < 6 * 60:     # never let PortWatch hold up the run: the rest waits for the next one
            failed += [j[1] for j in jobs[n:]]
            log("  PortWatch: %d series left for the next run (time limit)" % (len(jobs) - n))
            break
        if n:
            time.sleep(1.5)
        for attempt in (0, 1):
            try:
                if kind == "cp":
                    srs = pw_series(pw_rows("Daily_Chokepoints_Data", pid, since), {"total": ["n_total"], "bulk": ["n_dry_bulk", "n_bulk"]})
                    if srs:
                        srs["id"] = pid
                        cps[k] = srs
                else:
                    srs = pw_series(pw_rows("Daily_Ports_Data", pid, since), {"calls": ["portcalls", "portcalls_total"], "export": ["export", "export_total"]})
                    if srs:
                        srs.update({"id": pid, "name": name})
                        ports[k] = srs
                ok += 1
                break
            except Exception as e:
                if attempt == 0:
                    time.sleep(8)
                    continue
                failed.append(k)
                log("  PortWatch %s: %s" % (pid, str(e)[:120]))
    if not ok and not (cps or ports):
        raise RuntimeError("PortWatch returned nothing usable")
    out = dict(prev)
    out.update({"chokepoints": cps, "ports": ports, "stale": failed})
    if not stale or ok:
        out["fetchedAt"] = iso()
    out.setdefault("source", "IMF PortWatch (IMF, University of Oxford)")
    out.setdefault("url", "https://portwatch.imf.org")
    if failed:
        out["_retry"] = True        # the failed series are tried again on the next run, not in a week
        return out, "ok (%d of %d series refreshed, %d kept from the last run and retried next run)" % (ok, ok + len(failed), len(failed))
    return out, "ok (%d series%s)" % (ok, ", the ones that failed last time" if stale and len(jobs) < 14 else "")

def in_box(b, lat, lng):
    (la1, lo1), (la2, lo2) = b["bbox"]
    return min(la1, la2) <= lat <= max(la1, la2) and min(lo1, lo2) <= lng <= max(lo1, lo2)


async def ais_listen(key, seconds):
    import websockets
    boxes = CFG["shipBoxes"]
    sub = {"APIKey": key, "BoundingBoxes": [b["bbox"] for b in boxes], "FilterMessageTypes": ["PositionReport", "ShipStaticData"]}
    pos, static = {}, {}
    end = time.time() + seconds
    async with websockets.connect("wss://stream.aisstream.io/v0/stream", open_timeout=30, max_size=2 ** 22) as ws:
        await ws.send(json.dumps(sub))
        while time.time() < end:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(1, end - time.time()))
            except asyncio.TimeoutError:
                break
            try:
                m = json.loads(raw)
            except Exception:
                continue
            meta, typ = m.get("MetaData") or {}, m.get("MessageType")
            mmsi = meta.get("MMSI")
            if not mmsi:
                continue
            if typ == "PositionReport":
                p = (m.get("Message") or {}).get("PositionReport") or {}
                lat, lng = meta.get("latitude", p.get("Latitude")), meta.get("longitude", p.get("Longitude"))
                if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)):
                    continue
                pos[mmsi] = {"cog": p.get("Cog"), "hdg": p.get("TrueHeading"), "lat": round(lat, 4), "lng": round(lng, 4), "mmsi": mmsi,
                             "name": (meta.get("ShipName") or "").strip() or str(mmsi), "nav": p.get("NavigationalStatus"),
                             "sog": p.get("Sog"), "t": meta.get("time_utc")}
            elif typ == "ShipStaticData":
                s = (m.get("Message") or {}).get("ShipStaticData") or {}
                dim = s.get("Dimension") or {}
                ln = (dim.get("A") or 0) + (dim.get("B") or 0)
                static[mmsi] = {"type": s.get("Type"), "len": ln or None}
    return pos, static


def ais_pick(pos, static, boxes):
    """Keep cargo vessels (AIS types 70-79) that are inside one of the boxes; count them per box."""
    ships, counts = [], {b["id"]: [0, 0] for b in boxes}
    for mmsi, s in pos.items():
        b = next((b for b in boxes if in_box(b, s["lat"], s["lng"])), None)
        if not b:
            continue
        s = dict(s, box=b["name"])
        st = static.get(mmsi) or {}
        if st.get("type") is not None:
            s["type"] = st["type"]
        if st.get("len"):
            s["len"] = st["len"]
        # minerals travel as bulk and general cargo (AIS types 70-79); tankers, ferries, fishing and tugs are left out.
        # A vessel whose type has not arrived yet is kept only if it is large.
        try:
            t = int(s.get("type")) if s.get("type") is not None else None
        except (TypeError, ValueError):
            t = None
        if (t is not None and not (70 <= t <= 79)) or (t is None and (s.get("len") or 0) < 150):
            continue
        if b.get("mins"):
            s["mins"] = b["mins"]
        counts[b["id"]][0] += 1
        if isinstance(s.get("sog"), (int, float)) and s["sog"] >= 0.5:
            counts[b["id"]][1] += 1
        ships.append(s)
    return ships, counts


def feed_ships(prev):
    """Cargo vessels in the port and strait boxes, from the Open Waters AIS snapshot (AISHub, Norwegian and Finnish public
    feeds and volunteer receivers). AISStream, the earlier source, sent nothing for small boxes and closes on 31 Dec 2026.
    One request per box, each under the 100 square degrees the keyless tier allows; OPENWATERS_TOKEN (optional) lifts the limits."""
    boxes = CFG["shipBoxes"]
    token = os.environ.get("OPENWATERS_TOKEN", "").strip()
    hdr = {"User-Agent": "oreorbit-atlas/1.0 (+https://bohemiadefense.com/atlas/)"}
    if token:
        hdr["Authorization"] = "Bearer " + token
    pos, static, ok, failed = {}, {}, 0, []
    for b in boxes:
        (la1, lo1), (la2, lo2) = b["bbox"]
        q = "bbox=%s,%s,%s,%s&max_age=30m" % (min(la1, la2), min(lo1, lo2), max(la1, la2), max(lo1, lo2))
        fc = None
        for attempt in range(3):   # the keyless tier answers 429 after a burst: wait between boxes, back off and retry
            time.sleep(1.5 if attempt == 0 else 20 * attempt)
            try:
                fc = jget("https://ais.openwaters.io/v1/vessels?" + q, headers=hdr, timeout=40)
                break
            except Exception as e:
                if "429" not in str(e) or attempt == 2:
                    failed.append(b["id"]); log("  AIS %s: %s" % (b["id"], str(e)[:100])); break
        if fc is None:
            continue
        ok += 1
        for f in fc.get("features") or []:
            pr, g = f.get("properties") or {}, (f.get("geometry") or {}).get("coordinates") or []
            mmsi = pr.get("mmsi")
            if not mmsi or len(g) < 2 or not isinstance(g[0], (int, float)) or not isinstance(g[1], (int, float)):
                continue
            pos[mmsi] = {"cog": pr.get("cog"), "hdg": pr.get("heading"), "lat": round(g[1], 4), "lng": round(g[0], 4), "mmsi": mmsi,
                         "name": (pr.get("name") or "").strip() or str(mmsi), "nav": pr.get("nav_status"), "sog": pr.get("sog"), "t": pr.get("seen")}
            static[mmsi] = {"type": pr.get("type"), "len": pr.get("length")}
    if not ok:
        raise RuntimeError("the AIS service answered for none of the %d boxes" % len(boxes))
    ships, counts = ais_pick(pos, static, boxes)
    if not ships:
        if prev and prev.get("ships"):
            return prev, "kept the last data (no cargo vessels in %d boxes)" % ok
        raise RuntimeError("no cargo vessels heard in %d boxes" % ok)
    # a fair share for every area: the largest ships of each, ports of critical minerals first
    per = {}
    for x in sorted(ships, key=lambda s: -(s.get("len") or 0)):
        per.setdefault(x["box"], []).append(x)
    cap = max(12, 400 // max(1, len(per)))
    ships = [x for b in sorted(per, key=lambda k: (not any(bx.get("mins") and bx["name"] == k for bx in boxes), k)) for x in per[b][:cap]]
    out = dict(prev or {})
    out.update({"boxes": boxes, "counts": counts, "fetchedAt": iso(), "seconds": 0, "ships": ships[:400], "source": "Open Waters AIS (AISHub and public feeds)"})
    return out, "ok (%d vessels, %d of %d boxes%s)" % (len(ships), ok, len(boxes), (", failed: " + ",".join(failed)) if failed else "")


# ---------------------------------------------------------------- part two: clouds, conflict, tenders

def need_pillow():
    """The robot installs its picture tool itself, so the workflow file does not have to change."""
    try:
        from PIL import Image  # noqa: F401
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "pillow"], check=True)
    from PIL import Image, ImageChops
    return Image, ImageChops


GIBS_LAYERS = [("NOAA20", "VIIRS_NOAA20_CorrectedReflectance_TrueColor"), ("NOAA21", "VIIRS_NOAA21_CorrectedReflectance_TrueColor"),
               ("SNPP", "VIIRS_SNPP_CorrectedReflectance_TrueColor")]


def cloud_mask(img, Image, ImageChops):
    """White, colourless pixels become cloud (255); everything else, including the black gaps between passes, 0."""
    r, g, b = img.convert("RGB").split()
    lo = ImageChops.darker(ImageChops.darker(r, g), b)
    hi = ImageChops.lighter(ImageChops.lighter(r, g), b)
    sat = ImageChops.subtract(hi, lo)
    bright = lo.point(lambda v: 0 if v < 120 else 255 if v > 215 else int((v - 120) * 255 / 95))
    grey = sat.point(lambda v: 255 if v < 18 else 0 if v > 60 else int((60 - v) * 255 / 42))
    return ImageChops.multiply(bright, grey)


def data_url(img, quality=82):
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True)
    import base64
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def feed_clouds(prev):
    """Yesterday's cloud cover from NASA GIBS: clouds.json (1024 x 512) and cloudshi0-3.json (2048 x 1024 in four strips)."""
    day = (TODAY - dt.timedelta(days=1)).isoformat()
    if (prev or {}).get("date") == day and not FORCE:
        return None, "skipped: already has yesterday"
    Image, ImageChops = need_pillow()
    W, H = 2048, 1024
    mask, used, errors = None, [], []
    for name, layer in GIBS_LAYERS:
        url = ("https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0"
               "&LAYERS=%s&STYLES=&CRS=EPSG:4326&BBOX=-90,-180,90,180&WIDTH=%d&HEIGHT=%d&FORMAT=image/jpeg&TIME=%s" % (layer, W, H, day))
        try:
            raw = http(url, timeout=180)
            img = Image.open(io.BytesIO(raw))
            img.load()
            if img.size != (W, H):
                img = img.resize((W, H))
            m = cloud_mask(img, Image, ImageChops)
            mask = m if mask is None else ImageChops.lighter(mask, m)
            used.append(name)
        except Exception as e:
            errors.append("%s %s" % (name, why(e)))
    if mask is None:
        raise RuntimeError("; ".join(errors) or "no picture")
    files = {}
    base = {"date": day, "fetchedAt": iso()}
    lo = mask.resize((1024, 512), Image.LANCZOS)
    files["live-data/live/clouds.json"] = dict(base, **{
        "h": 512, "hi": 4, "image": data_url(lo), "w": 1024, "satellites": used,
        "note": "Bright white ground in that day's pictures: clouds, but also snow, ice and salt flats.",
        "source": "NASA GIBS: VIIRS corrected reflectance (true colour) from " + ", ".join(used), "url": "https://worldview.earthdata.nasa.gov"})
    for i in range(4):
        strip = mask.crop((i * 512, 0, (i + 1) * 512, H))
        files["live-data/live/cloudshi%d.json" % i] = dict(base, **{"H": H, "W": W, "h": H, "image": data_url(strip), "of": 4, "part": i, "w": 512, "x": i * 512})
    note = "ok (%s from %s)" % (day, ", ".join(used)) + ("; missing " + "; ".join(errors) if errors else "")
    return files, note


# conflict: the areas the atlas watches, as (centre points, radius in km)
def conflict_areas():
    areas = {s["id"]: ([(s["lat"], s["lng"])], 100) for s in CFG["sites"]}
    areas["choke:suez"] = ([(12.58, 43.33)], 400)
    areas["choke:malacca"] = ([(2.5, 101.4), (4.2, 99.6), (1.3, 103.8)], 150)
    areas["route:lobito"] = ([(-12.36, 13.54), (-12.77, 15.73), (-12.38, 16.93), (-11.78, 19.92), (-10.71, 22.22)], 100)
    areas["route:lobito-cd"] = ([(-10.70, 22.33), (-10.72, 25.47), (-10.98, 26.73), (-9.2, 25.85)], 120)
    return areas


def ucdp_files():
    """The newest UCDP candidate files: this year's January-to-month file and any newer monthly files.
    Early in a year, before UCDP has published anything for it, last year's files are used instead.
    Returns (year used, [(file name, bytes)])."""
    base = "https://ucdp.uu.se/downloads/candidateged/"
    for year in (TODAY.year, TODAY.year - 1):
        yy, last_month = year % 100, (TODAY.month if year == TODAY.year else 12)
        got, upto = [], 0
        for mm in range(last_month, 0, -1):
            name = "GEDEvent_v%02d_01_%02d_%02d.csv" % (yy, yy, mm)
            try:
                got.append((name, http(base + name, timeout=180)))
                upto = mm
                break
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
        for mm in range(upto + 1, last_month + 1):
            name = "GEDEvent_v%02d_0_%d.csv" % (yy, mm)
            try:
                got.append((name, http(base + name, timeout=180)))
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
        if got:
            return year, got
    raise RuntimeError("no UCDP candidate file found for %d or %d at %s" % (TODAY.year, TODAY.year - 1, base))


def feed_conflict(prev):
    areas, rows, files = conflict_areas(), {}, []
    year, got = ucdp_files()
    for name, raw in got:
        files.append(name)
        for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig", "replace"))):
            rows[r.get("id") or r.get("relid") or str(len(rows))] = r
    out_areas, clusters, recent = {}, {}, []
    for r in rows.values():
        try:
            la, lo, d = float(r["latitude"]), float(r["longitude"]), str(r.get("date_start", ""))[:10]
            deaths, typ = int(float(r.get("best") or 0)), str(r.get("type_of_violence") or "")
        except (KeyError, ValueError):
            continue
        best_w, best_km = None, None
        for w, (pts, rad) in areas.items():
            k = min(km(la, lo, a, b) for a, b in pts)
            if k <= rad and (best_km is None or k < best_km):
                best_w, best_km = w, k
        if not best_w:
            continue
        a = out_areas.setdefault(best_w, {"byMonth": {}, "deaths": 0, "first": d, "last": d, "n": 0, "types": {}})
        a["n"] += 1
        a["deaths"] += deaths
        a["byMonth"][d[:7]] = a["byMonth"].get(d[:7], 0) + 1
        a["types"][typ] = a["types"].get(typ, 0) + 1
        a["first"], a["last"] = min(a["first"], d), max(a["last"], d)
        where = (r.get("where_coordinates") or r.get("adm_1") or "").strip()
        c = clusters.setdefault((best_w, where), {"country": r.get("country", ""), "deaths": 0, "last": d, "lat": round(la, 3), "lng": round(lo, 3), "n": 0, "w": best_w, "where": where})
        c["n"] += 1
        c["deaths"] += deaths
        c["last"] = max(c["last"], d)
        recent.append({"a": r.get("side_a", ""), "b": r.get("side_b", ""), "country": r.get("country", ""), "d": d, "deaths": deaths,
                       "km": round(best_km), "lat": round(la, 3), "lng": round(lo, 3), "type": int(typ) if typ.isdigit() else None, "w": best_w, "where": where})
    if not rows:
        raise RuntimeError("the UCDP files were empty")
    for a in out_areas.values():
        a["byMonth"] = dict(sorted(a["byMonth"].items()))
        a["types"] = dict(sorted(a["types"].items()))
    recent.sort(key=lambda x: (x["d"], x["deaths"]), reverse=True)
    dates = [str(r.get("date_start", ""))[:10] for r in rows.values() if r.get("date_start")]
    out = dict(prev or {})
    out.update({"areas": out_areas, "clusters": sorted(clusters.values(), key=lambda c: (-c["n"], c["where"]))[:80],
                "fetchedAt": iso(), "files": files, "from": "%d-01-01" % year, "to": max(dates) if dates else None,
                "recent": recent[:30], "source": "UCDP Candidate Events Dataset (Uppsala Conflict Data Program)", "url": "https://ucdp.uu.se/downloads/",
                "note": "Candidate events are preliminary and can change when UCDP finalises them. Type 1 = state-based, 2 = non-state, 3 = one-sided violence."})
    return out, "ok (%d events in the year, %d near the supply chain, files %s)" % (len(rows), sum(a["n"] for a in out_areas.values()), ", ".join(files))


TED_CPV = {
    "weapons": "35300000 35310000 35311000 35312000 35320000 35321000 35322000 35340000",
    "ammunition": "35330000 35331000 35332000 35333000 35334000 35335000",
    "explosives": "24610000 24611000 24612000 24613000",
}


TED_DROPPED = set()


def ted_count(codes, d0, d1):
    """How many notices TED published with these CPV codes between d0 and d1 (inclusive, YYYYMMDD).
    A code TED does not know is dropped (and remembered for the rest of the run), then the question is asked again."""
    import re
    for _ in range(12):
        use = [c for c in codes.split() if c not in TED_DROPPED]
        if not use:
            raise RuntimeError("TED accepted none of the codes")
        q = "classification-cpv IN (%s) AND publication-date>=%s AND publication-date<=%s" % (" ".join(use), d0, d1)
        body = {"query": q, "fields": ["publication-number"], "page": 1, "limit": 1, "scope": "ALL", "paginationMode": "PAGE_NUMBER"}
        try:
            j = jget("https://api.ted.europa.eu/v3/notices/search", data=body, timeout=90)
        except urllib.error.HTTPError as e:
            msg = why(e)
            m = re.search(r"Value '(\d+)' is not supported for search field 'classification-cpv'", msg)
            if e.code == 400 and m:
                TED_DROPPED.add(m.group(1))
                continue
            raise RuntimeError(msg)
        for k in ("totalNoticeCount", "total", "totalCount"):
            if isinstance(j.get(k), int):
                return j[k]
        raise RuntimeError("no count in the answer: " + str(list(j.keys()))[:120])
    raise RuntimeError("TED kept refusing codes: " + ", ".join(sorted(TED_DROPPED)))


def feed_tenders(prev):
    first = dt.date(TODAY.year, TODAY.month, 1)
    months = []
    for i in range(29, -1, -1):
        y, m = first.year, first.month - i
        while m <= 0:
            y, m = y - 1, m + 12
        months.append(dt.date(y, m, 1))
    series = {k: [] for k in TED_CPV}
    for d in months:
        nxt = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        last = min(nxt - dt.timedelta(days=1), TODAY)
        for k, codes in TED_CPV.items():
            series[k].append(ted_count(codes, d.strftime("%Y%m%d"), last.strftime("%Y%m%d")))
            time.sleep(0.4)
    out = dict(prev or {})
    out.update({"fetchedAt": iso(), "months": [d.strftime("%Y-%m") for d in months], "series": series,
                "source": "TED, Tenders Electronic Daily (EU Publications Office)", "unit": "notices published (calls for tender and awards) per month",
                "url": "https://ted.europa.eu"})
    dropped = (" · codes TED does not know, left out: " + ", ".join(sorted(TED_DROPPED))) if TED_DROPPED else ""
    return out, "ok (%d months, last month: %s)%s" % (len(months), ", ".join("%s %d" % (k, v[-2]) for k, v in series.items()), dropped)


# ---------------------------------------------------------------- part three: EU imports (Comext) and sulphur dioxide

COMEXT = "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-045409?"
EU27 = set("AT BE BG CY CZ DE DK EE ES FI FR GR EL HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split())
TRADE_CODES = {
    "co": [("810520", "Cobalt mattes and unwrought cobalt"), ("282200", "Cobalt oxides and hydroxides")],
    "ga": [("81129289", "Unwrought gallium")], "ge": [("81129295", "Unwrought germanium")],
    "gr": [("380110", "Artificial graphite"), ("250410", "Natural flake graphite")],
    "li": [("283691", "Lithium carbonate"), ("282520", "Lithium oxide and hydroxide")],
    "ni": [("750210", "Unwrought nickel"), ("750110", "Nickel mattes")],
    "ree": [("850511", "Permanent magnets of metal"), ("284690", "Rare-earth compounds"), ("280530", "Rare-earth metals")],
    "sb": [("811010", "Unwrought antimony"), ("282580", "Antimony oxides")],
    "ti": [("810820", "Unwrought titanium (sponge)"), ("261400", "Titanium ores")],
    "w": [("284180", "Ammonium paratungstate"), ("28499030", "Tungsten carbide"), ("810194", "Unwrought tungsten"), ("261100", "Tungsten ores")],
    "mg": [("810411", "Unwrought magnesium, 99.8% or more"), ("810419", "Other unwrought magnesium")],
    "mn": [("811100", "Manganese metal and articles"), ("260200", "Manganese ores")],
}
# Dependency Index version 3 (Dec 2026): further products of the index basket, fetched like TRADE_CODES and stored under
# trade.json["basket"] so the atlas's trade cards stay as they are. The pages decide which codes the index counts (INDEX_BASKET).
TRADE_BASKET = {
    "ti": [("810890", "Wrought titanium and articles")],
    "w": [("810110", "Tungsten powders"), ("810199", "Other tungsten articles"), ("28259040", "Tungsten oxides and hydroxides")],
    "ni": [("750220", "Unwrought nickel alloys")],
}
TRADE_FROM = "2022-01"      # monthly history kept from here on, so old months never roll off (index archive, vintages)
# Czech names of the trade items for Czech text (the same wording as the atlas's CS dictionary)
TRADE_CS = {"Cobalt mattes and unwrought cobalt": "kobaltové kamínky a surový kobalt", "Cobalt oxides and hydroxides": "oxidy a hydroxidy kobaltu",
            "Unwrought gallium": "surové gallium", "Unwrought germanium": "surové germanium", "Artificial graphite": "syntetický grafit",
            "Natural flake graphite": "přírodní vločkový grafit", "Lithium carbonate": "uhličitan lithný", "Lithium oxide and hydroxide": "oxid a hydroxid lithný",
            "Unwrought nickel": "surový nikl", "Nickel mattes": "niklové kamínky", "Permanent magnets of metal": "kovové permanentní magnety",
            "Rare-earth compounds": "sloučeniny vzácných zemin", "Rare-earth metals": "kovy vzácných zemin", "Unwrought antimony": "surový antimon",
            "Antimony oxides": "oxidy antimonu", "Unwrought titanium (sponge)": "surový titan (houba)", "Titanium ores": "titanové rudy",
            "Unwrought tungsten": "surový wolfram", "Tungsten ores": "wolframové rudy", "Unwrought magnesium, 99.8% or more": "neopracovaný hořčík, nejméně 99,8 %",
            "Other unwrought magnesium": "ostatní neopracovaný hořčík", "Manganese metal and articles": "kovový mangan a výrobky z něj", "Manganese ores": "manganové rudy",
            "Wrought titanium and articles": "tvářený titan a výrobky z něj", "Ammonium paratungstate": "parawolframan amonný",
            "Tungsten carbide": "karbid wolframu", "Tungsten powders": "wolframový prášek", "Other tungsten articles": "ostatní výrobky z wolframu",
            "Tungsten oxides and hydroxides": "oxidy a hydroxidy wolframu", "Unwrought nickel alloys": "surové slitiny niklu"}


def jsonstat_rows(j):
    """Rows of a JSON-stat answer as ({dimension: code}, value)."""
    ids, sizes = j["id"], j["size"]
    cats = []
    for d in ids:
        idx = j["dimension"][d]["category"]["index"]
        if isinstance(idx, list):
            cats.append(idx)
        else:
            codes = [None] * len(idx)
            for c, pos in idx.items():
                codes[pos] = c
            cats.append(codes)
    vals = j.get("value") or {}
    for flat, v in (vals.items() if isinstance(vals, dict) else enumerate(vals)):
        if v is None:
            continue
        flat, coords = int(flat), []
        for size in reversed(sizes):
            coords.append(flat % size)
            flat //= size
        coords.reverse()
        yield {d: cats[i][coords[i]] for i, d in enumerate(ids)}, v


REPORTER = []


def comext(params):
    """One Comext question. Tries the EU reporter codes in turn, waits when Comext answers 'later'."""
    errors = []
    for rep in (REPORTER or ["EU27_2020", "EU"]):
        q = dict(params, format="JSON", lang="EN", reporter=rep, flow="1")
        url = COMEXT + urllib.parse.urlencode(q, doseq=True)
        for attempt in range(4):
            try:
                j = jget(url, timeout=180)
            except Exception as e:
                errors.append("%s %s" % (rep, why(e)))
                break
            if "value" in j and "id" in j:
                if not REPORTER:
                    REPORTER.append(rep)
                return j
            time.sleep(30)   # Comext prepares big answers in the background
        else:
            errors.append("%s: no data after waiting" % rep)
    raise RuntimeError(" | ".join(errors))


def is_ext(p):
    return isinstance(p, str) and len(p) == 2 and p not in EU27 and not (p.startswith("Q") and p != "QA")


TRADE_TOP_PARTNERS = 8      # partners kept per product in monthly["by"]


def trade_one(code):
    y = TODAY.year
    tdim = lambda r: r.get("time") or r.get("TIME_PERIOD")
    # monthly, every partner, value and quantity, since TRADE_FROM (fixed, so history only grows)
    m = comext({"freq": "M", "product": code, "indicators": ["VALUE_IN_EUROS", "QUANTITY_IN_100KG"], "sinceTimePeriod": TRADE_FROM})
    cn, ext, by, cn_t, ext_t = {}, {}, {}, {}, {}
    for r, v in jsonstat_rows(m):
        t, p, ind = tdim(r), r.get("partner"), r.get("indicators")
        if ind == "QUANTITY_IN_100KG":
            if p == "CN":
                cn_t[t] = cn_t.get(t, 0) + v / 10
            if is_ext(p):
                ext_t[t] = ext_t.get(t, 0) + v / 10
            continue
        if p == "CN":
            cn[t] = cn.get(t, 0) + v
        if is_ext(p):
            ext[t] = ext.get(t, 0) + v
            row = by.setdefault(p, {})
            row[t] = row.get(t, 0) + v
    months = sorted(set(cn) | set(ext))
    if not months:
        raise RuntimeError("no monthly data for %s" % code)
    start, last = dt.date(int(TRADE_FROM[:4]), int(TRADE_FROM[5:7]), 1), months[-1]
    seq, d = [], start
    while d.strftime("%Y-%m") <= last:
        seq.append(d.strftime("%Y-%m"))
        d = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    monthly = {"cn": [round(cn.get(k, 0)) for k in seq], "ext": [round(ext.get(k, 0)) for k in seq], "from": seq[0],
               "cn_t": [round(cn_t.get(k, 0), 1) for k in seq], "ext_t": [round(ext_t.get(k, 0), 1) for k in seq]}
    # the biggest extra-EU suppliers of the last 12 months, month by month (the Dependency Index's "who supplies" list)
    recent = seq[-12:]
    big = sorted(by, key=lambda p: -sum(by[p].get(k, 0) for k in recent))[:TRADE_TOP_PARTNERS]
    monthly["by"] = {p: [round(by[p].get(k, 0)) for k in seq] for p in big if sum(by[p].get(k, 0) for k in recent) > 0}
    # the last two full years, every partner, value and quantity
    a = comext({"freq": "A", "product": code, "indicators": ["VALUE_IN_EUROS", "QUANTITY_IN_100KG"],
                "sinceTimePeriod": str(y - 2), "untilTimePeriod": str(y - 1)})
    years = {}
    for r, v in jsonstat_rows(a):
        t, p, ind = str(tdim(r)), r.get("partner"), r.get("indicators")
        if not is_ext(p):
            continue
        yr = years.setdefault(t, {"cn": 0, "eur": 0, "t": 0, "_by": {}})
        if ind == "VALUE_IN_EUROS":
            yr["eur"] += v
            yr["_by"][p] = yr["_by"].get(p, 0) + v
            if p == "CN":
                yr["cn"] += v
        elif ind == "QUANTITY_IN_100KG":
            yr["t"] += v / 10
    for yr in years.values():
        yr["top"] = [[p, round(v)] for p, v in sorted(yr.pop("_by").items(), key=lambda x: -x[1])[:6]]
        yr["cn"], yr["eur"], yr["t"] = round(yr["cn"]), round(yr["eur"]), round(yr["t"], 1)
    return monthly, dict(sorted(years.items()))


def feed_trade(prev):
    prev = prev or {}
    ok, errors, total = 0, [], 0
    out = dict(prev)
    for key, table in (("materials", TRADE_CODES), ("basket", TRADE_BASKET)):
        mats = {k: list(v) for k, v in (prev.get(key) or {}).items()}
        for m, codes in table.items():
            rows = []
            for code, label in codes:
                total += 1
                old = next((r for t in ("materials", "basket") for r in (prev.get(t) or {}).get(m, []) if r.get("code") == code), None)
                try:
                    monthly, years = trade_one(code)
                    rows.append({"code": code, "label": label, "monthly": monthly, "years": years})
                    ok += 1
                except Exception as e:
                    errors.append("%s %s" % (code, str(e)[:120]))
                    if old:
                        rows.append(old)
                time.sleep(1)
            if rows:
                mats[m] = rows
        out[key] = mats
    if not ok:
        raise RuntimeError("; ".join(errors[:3]))
    out.update({"fetchedAt": iso(), "source": "Eurostat Comext, EU trade by CN8 (DS-045409)", "unit": "EUR; tonnes",
                "url": "https://ec.europa.eu/eurostat/comext/newxtweb/"})
    return out, "ok (%d of %d products%s)" % (ok, total, ("; failed: " + "; ".join(errors[:3])) if errors else "")


SO2_SITES = ["ganzhou", "imip", "kokkola", "norilsk", "panzhihua", "xikuangshan"]


SO2_FALLBACK = ["OMPS_NOAA20_SO2_Planetary_Boundary_Layer", "OMPS_SO2_Planetary_Boundary_Layer", "OMI_SO2_Planetary_Boundary_Layer", "OMPS_NOAA20_SO2_Lower_Troposphere"]
SO2_LABEL = {
    "OMPS_NOAA20_SO2_Planetary_Boundary_Layer": "NOAA-20 OMPS sulphur dioxide, planetary boundary layer (NASA GIBS imagery)",
    "OMI_SO2_Planetary_Boundary_Layer": "Aura OMI sulphur dioxide, planetary boundary layer (NASA GIBS imagery)",
    "OMPS_NOAA20_SO2_Lower_Troposphere": "NOAA-20 OMPS sulphur dioxide, lower troposphere (NASA GIBS imagery)",
    "OMPS_SO2_Planetary_Boundary_Layer": "Suomi NPP OMPS sulphur dioxide, planetary boundary layer (NASA GIBS imagery)",
}


COLORMAP_INDEX = {}


def colormap_index(ver):
    """File names in one of NASA GIBS's public colour-scale folders (v1.3, v1.2, v1.0)."""
    import re
    if ver not in COLORMAP_INDEX:
        try:
            html = http("https://gibs.earthdata.nasa.gov/colormaps/%s/" % ver, timeout=60).decode("utf-8", "replace")
            COLORMAP_INDEX[ver] = sorted(set(re.findall(r'href="(?:[^"]*/)?([A-Za-z0-9_.\-]+\.xml)"', html)))
        except Exception as e:
            log("  colour-scale folder %s: %s" % (ver, why(e)))
            COLORMAP_INDEX[ver] = []
    return COLORMAP_INDEX[ver]


def colormap_candidates(lid):
    """Colour-scale files whose names best match a layer: same instrument, a sulphur dioxide product, most words in common."""
    norm = lambda x: set(x.upper().replace("SULFUR_DIOXIDE", "SO2").replace("SULPHUR_DIOXIDE", "SO2").split("_"))
    toks, inst, out = norm(lid), lid.split("_")[0].upper(), []
    for ver in ("v1.3", "v1.2", "v1.0"):
        for f in colormap_index(ver):
            stem = f[:-4]
            ft = norm(stem)
            if stem.split("_")[0].upper() != inst or "SO2" not in ft:
                continue
            score = len(toks & ft) - 0.1 * len(ft - toks) + (5 if stem == lid else 0) + (0.3 if ver == "v1.3" else 0)
            out.append((score, "https://gibs.earthdata.nasa.gov/colormaps/%s/%s" % (ver, f)))
    return [u for _, u in sorted(out, reverse=True)]


def so2_layers():
    """Daily sulphur dioxide layers in NASA GIBS, best first, each with the colour-scale address GIBS itself gives:
    Sentinel-5P TROPOMI when listed, then the NOAA-20 OMPS planetary-boundary-layer product."""
    import re
    cap = http("https://gibs.earthdata.nasa.gov/wmts/epsg4326/best/1.0.0/WMTSCapabilities.xml", timeout=180).decode("utf-8", "replace")
    ids = sorted(set(re.findall(r"<ows:Identifier>([^<]*(?:SO2|[Ss]ulfur|[Ss]ulphur|SULFUR)[^<]*)</ows:Identifier>", cap)))
    log("  SO2 layers in GIBS: " + ", ".join(ids))
    s5p = [i for i in ids if any(w in i.upper() for w in ("TROPOMI", "S5P", "SENTINEL"))]
    s5p.sort(key=lambda i: ("TOTAL" in i.upper()) or ("PLANETARY" in i.upper()), reverse=True)
    order = ([CFG["so2Layer"]] if CFG.get("so2Layer") else []) + s5p + [f for f in SO2_FALLBACK if f in ids]
    out = []
    for lid in order:
        block = re.search(r"<Layer>(?:(?!</Layer>).)*?<ows:Identifier>%s</ows:Identifier>(?:(?!</Layer>).)*?</Layer>" % re.escape(lid), cap, re.S)
        maps = re.findall(r'xlink:href="([^"]*colormaps[^"]*\.xml)"', block.group(0)) if block else []
        maps.sort(key=lambda u: ("v1.3" in u, "v1.2" in u), reverse=True)
        seen, urls = set(), []
        for u in maps + colormap_candidates(lid) + ["https://gibs.earthdata.nasa.gov/colormaps/v1.3/%s.xml" % lid]:
            if u not in seen:
                seen.add(u)
                urls.append(u)
        out.append((lid, urls))
    if not out:
        raise RuntimeError("no daily SO2 layer found; GIBS lists: " + ", ".join(ids))
    return out


def so2_colours(xml_bytes):
    """[(r, g, b, DU)] from a GIBS colour map; the open lowest step counts as 1 DU, like the earlier data."""
    import re
    out = []
    for m in re.finditer(r'<ColorMapEntry\b([^>]*)/?>', xml_bytes.decode("utf-8", "replace")):
        a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
        if a.get("transparent", "false").lower() == "true" or "rgb" not in a:
            continue
        nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:[eE]-?\d+)?", a.get("value", ""))]
        txt = a.get("value", "")
        if len(nums) >= 2:
            du = (nums[0] + nums[1]) / 2
        elif len(nums) == 1:
            du = 1.0 if "-INF" in txt.upper() or txt.strip().startswith("(") and nums[0] <= 2.01 else nums[0]
        else:
            continue
        r, g, b = [int(x) for x in a["rgb"].split(",")[:3]]
        out.append((r, g, b, round(du, 2)))
    if len(out) < 5:
        raise RuntimeError("could not read the SO2 colour scale")
    return out


def so2_day(lid, colours, site, day, Image):
    """DU near the site (max and mean within 50 km) and the mean in a ring 150-270 km out, as the atlas describes it;
    None when there is no usable picture."""
    lat, lng = site["lat"], site["lng"]
    hlat = 2.6
    hlng = min(8.0, hlat / max(0.15, math.cos(lat * math.pi / 180)))
    h, w = 200, max(200, min(600, round(200 * hlng / hlat)))
    bbox = "%.4f,%.4f,%.4f,%.4f" % (lat - hlat, lng - hlng, lat + hlat, lng + hlng)
    url = ("https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0&LAYERS=%s&STYLES="
           "&CRS=EPSG:4326&BBOX=%s&WIDTH=%d&HEIGHT=%d&FORMAT=image/png&TRANSPARENT=true&TIME=%s" % (lid, bbox, w, h, day))
    img = Image.open(io.BytesIO(http(url, timeout=90))).convert("RGBA")
    if img.size != (w, h):
        img = img.resize((w, h), Image.NEAREST)
    data, cache = img.load(), {}
    near, ring = [], []
    for yy in range(h):
        la = lat + hlat - (yy + 0.5) * 2 * hlat / h
        for xx in range(w):
            r, g, b, a = data[xx, yy]
            if a < 128:
                continue
            k = km(lat, lng, la, lng - hlng + (xx + 0.5) * 2 * hlng / w)
            if k > 270 or 50 < k < 150:
                continue
            key = (r, g, b)
            if key not in cache:
                cache[key] = min(colours, key=lambda c: (c[0] - r) ** 2 + (c[1] - g) ** 2 + (c[2] - b) ** 2)[3]
            (near if k <= 50 else ring).append(cache[key])
    if not near:
        return None
    return {"d": day, "near": round(max(near), 2), "nearMean": round(sum(near) / len(near), 2), "ring": round(sum(ring) / len(ring), 2) if ring else None}


def feed_so2(prev):
    prev = prev or {}
    Image, _ = need_pillow()
    sites_cfg = {s["id"]: s for s in CFG["sites"]}
    want = [sid for sid in (list((prev.get("sites") or {}).keys()) or SO2_SITES) if sid in sites_cfg]
    lid, colours, tried_layers, cmap_used = None, None, [], ""
    for cand, cmaps in so2_layers():
        try:
            colours = None
            for u in cmaps:
                try:
                    colours = so2_colours(http(u, timeout=60))
                    cmap_used = u.rsplit("/", 2)[-2] + "/" + u.rsplit("/", 1)[-1]
                    break
                except Exception as e:
                    tried_layers.append("%s colour scale %s" % (cand, why(e)))
            if not colours:
                continue
            # probe: the layer must give a usable picture for at least one of the last few days somewhere
            probe = [so2_day(cand, colours, sites_cfg[sid], (TODAY - dt.timedelta(days=k)).isoformat(), Image) for sid in want[:3] for k in (2, 3, 4)]
            if any(probe):
                lid = cand
                break
            tried_layers.append("%s gave no usable pictures" % cand)
        except Exception as e:
            tried_layers.append("%s %s" % (cand, why(e)))
    if not lid:
        raise RuntimeError("no SO2 layer worked: " + "; ".join(tried_layers))
    if tried_layers:
        log("  SO2 skipped: " + "; ".join(tried_layers))
    days = [(TODAY - dt.timedelta(days=i)).isoformat() for i in range(60, 1, -1)]   # up to two days ago
    same = prev.get("layer") == lid or (not prev.get("layer") and any(w in lid.upper() for w in ("TROPOMI", "S5P", "SENTINEL")))
    sites, fetched = (dict(prev.get("sites") or {}) if same else {}), 0
    if not same:
        log("  SO2: new layer %s, starting a fresh 60-day history" % lid)
    for sid in want:
        rec = dict(sites.get(sid) or {})
        tried, series = set(rec.get("tried") or []), {x["d"]: x for x in (rec.get("series") or []) if isinstance(x, dict) and x.get("d")}
        for day in days:
            if day in tried and day < (TODAY - dt.timedelta(days=5)).isoformat():
                continue
            try:
                v = so2_day(lid, colours, sites_cfg[sid], day, Image)
                fetched += 1
                tried.add(day)
                if v:
                    series[day] = v
            except Exception as e:
                log("  SO2 %s %s: %s" % (sid, day, why(e)))
            time.sleep(0.2)
        keep = set(days)
        ser = [series[d] for d in sorted(series) if d in keep]
        rec.update({"daysAbove2": sum(1 for x in ser if x["near"] >= 2), "daysSeen": len(ser), "maxDU": max([x["near"] for x in ser], default=0),
                    "series": ser, "tried": sorted(d for d in tried if d in keep)})
        sites[sid] = rec
    if not fetched:
        raise RuntimeError("no SO2 picture could be read")
    out = dict(prev)
    out.update({"days": 60, "fetchedAt": iso(), "radiusKm": 50, "sites": sites, "layer": lid, "unit": "DU",
                "source": SO2_LABEL.get(lid, "Copernicus Sentinel-5P TROPOMI sulphur dioxide, total column (NASA GIBS imagery)"), "url": "https://worldview.earthdata.nasa.gov",
                "note": "Values are read back from the published colour scale of the %s layer, in Dobson units (DU)." % lid})
    out["colourScale"] = cmap_used
    return out, "ok (layer %s, colour scale %s, %d pictures read, %d sites)" % (lid, cmap_used, fetched, len(want))


# ---------------------------------------------------------------- part four: mine pictures and radar (Microsoft Planetary Computer)

PC_STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
PC_DATA = "https://planetarycomputer.microsoft.com/api/data/v1"
PC_FORM = []          # which crop address form this server answers, found on the first picture
CLEAR_SCL = {2, 4, 5, 6, 7}   # Sentinel-2 scene classes counted as clear ground or water


def upload_bytes(path, body):
    if DRY:
        out = os.path.join(os.getcwd(), "out", path)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "wb").write(body)
        return "dry run"
    if REMOTE.get(path, {}).get("md5") == hashlib.md5(body).hexdigest():
        return "unchanged"
    ctype = {"png": "image/png", "jpg": "image/jpeg", "html": "text/html; charset=utf-8", "xml": "application/xml",
             "csv": "text/csv; charset=utf-8", "json": "application/json"}[path.rsplit(".", 1)[-1]]
    t0 = time.time()
    r = json.loads(http(BASE + "update.php?f=" + urllib.parse.quote(path, safe="/"), data=body,
                        headers={"X-Atlas-Key": KEY, "Content-Type": ctype}, method="POST", timeout=120).decode("utf-8"))
    if time.time() - t0 > 3:
        log("   slow upload: %s took %.0fs" % (path, time.time() - t0))
    if not r.get("ok"):
        raise RuntimeError("update.php: " + str(r))
    return "uploaded"


def box(lat, lng, span_km):
    h = span_km / 2
    dlat, dlng = h / 111.32, h / (111.32 * max(0.2, math.cos(lat * math.pi / 180)))
    return (lng - dlng, lat - dlat, lng + dlng, lat + dlat)


def pc_search(collection, lat, lng, start, end, query=None, limit=40):
    body = {"collections": [collection], "intersects": {"type": "Point", "coordinates": [lng, lat]},
            "datetime": "%sT00:00:00Z/%sT23:59:59Z" % (start, end), "limit": limit,
            "sortby": [{"field": "properties.datetime", "direction": "desc"}]}
    if query:
        body["query"] = query
    feats = jget(PC_STAC, data=body, timeout=90).get("features", [])
    feats.sort(key=lambda f: (f.get("properties") or {}).get("datetime", ""), reverse=True)
    return feats


def pc_crop(collection, item, bbox, w, h, fmt, params):
    """A picture of one scene cut to a box. Tries the known address forms once, then keeps the one that works."""
    qs = urllib.parse.urlencode(dict(params, collection=collection, item=item), doseq=True)
    b = "%.6f,%.6f,%.6f,%.6f" % bbox
    forms = ["%s/item/bbox/%s/%dx%d.%s?%s" % (PC_DATA, b, w, h, fmt, qs), "%s/item/crop/%s/%dx%d.%s?%s" % (PC_DATA, b, w, h, fmt, qs),
             "%s/item/bbox/%s.%s?%s&width=%d&height=%d" % (PC_DATA, b, fmt, qs, w, h), "%s/item/crop/%s.%s?%s&width=%d&height=%d" % (PC_DATA, b, fmt, qs, w, h)]
    order = PC_FORM + [i for i in range(len(forms)) if i not in PC_FORM]
    errors = []
    for i in order:
        try:
            data = http(forms[i], timeout=150)
            if not PC_FORM:
                PC_FORM.append(i)
            return data
        except urllib.error.HTTPError as e:
            errors.append("form %d %s" % (i, why(e)))
            if PC_FORM or e.code not in (404, 405):
                break
    raise RuntimeError("; ".join(errors))


def grey(img, Image):
    """(values 0-255, alpha) lists from a picture the server returned (grey or grey+alpha)."""
    img = img.convert("LA")
    return list(img.getchannel(0).tobytes()), list(img.getchannel(1).tobytes())


def scl_values(item_id, bbox, size, Image):
    raw = pc_crop("sentinel-2-l2a", item_id, bbox, size, size, "png", {"assets": "SCL", "rescale": "0,255"})
    return grey(Image.open(io.BytesIO(raw)), Image)


def ndvi_values(item_id, bbox, size, Image):
    raw = pc_crop("sentinel-2-l2a", item_id, bbox, size, size, "png",
                  {"expression": "(B08-B04)/(B08+B04)", "asset_as_band": "True", "rescale": "-1,1"})
    v, a = grey(Image.open(io.BytesIO(raw)), Image)
    return [x / 127.5 - 1 for x in v], a


def s2_clear_scene(site, rec, Image, relaxed=False):
    """The newest Sentinel-2 scene whose 7 km box is at least 90% clear, in the months the site allows.
    relaxed (v45, for a picture over 30 days old): scenes up to 80% cloud and a box at least 75% clear.
    A scene that does not cover the whole box is never used. Returns (feature, date, bbox, clear %, ids checked)."""
    months = set(rec.get("months") or range(1, 13))
    feats = pc_search("sentinel-2-l2a", site["lat"], site["lng"], (TODAY - dt.timedelta(days=150)).isoformat(), TODAY.isoformat(),
                      query={"eo:cloud_cover": {"lt": 80 if relaxed else 40}})
    bbox = box(site["lat"], site["lng"], rec.get("spanKm") or 7.0)
    need, most = (0.75, 12) if relaxed else (0.9, 6)
    checked, looked = [], 0
    for f in feats:
        d = (f.get("properties") or {}).get("datetime", "")[:10]
        if not d or int(d[5:7]) not in months:
            continue
        if len(checked) >= most or looked >= 3 * most:
            break
        looked += 1
        v, a = scl_values(f["id"], bbox, 120, Image)
        seen = [x for x, al in zip(v, a) if al > 0 and x > 0]   # class 0 is "no data": past the edge of the satellite's pass
        if len(seen) < 0.995 * len(v):
            continue   # a cut picture shows a black wedge; partial scenes do not count against the limit of clear checks
        checked.append(f["id"])
        clear = sum(1 for x in seen if x in CLEAR_SCL)
        if clear >= need * len(seen):
            return f, d, bbox, round(100 * clear / len(seen)), checked
    return None, None, bbox, None, checked


def feed_imagery(prev):
    """Fresh Sentinel-2 pictures of each mine and the map of ground cleared since the 2018 picture."""
    Image, _ = need_pillow()
    prev = prev or {}
    sites = {k: dict(v) for k, v in (prev.get("sites") or {}).items()}
    cfg = {s["id"]: s for s in CFG["sites"]}
    if not sites:
        raise RuntimeError("could not read data/imagery.json from the website, so nothing was changed")
    files, fresh, same, failed, done = {}, 0, 0, [], 0
    order = sorted(sites, key=lambda k: sites[k].get("checkedAt") or "")
    for sid in order:
        rec = sites[sid]
        if time_left() < 100:
            files["_partial"] = "%d of %d sites" % (done, len(order))
            break
        done += 1
        rec["checkedAt"] = iso()
        site = dict(cfg.get(sid) or {}, lat=rec.get("lat", (cfg.get(sid) or {}).get("lat")), lng=rec.get("lng", (cfg.get(sid) or {}).get("lng")))
        if site.get("lat") is None:
            continue
        try:
            f, d, bbox, clear, _ = s2_clear_scene(site, rec, Image)
            old = rec.get("nowDate")
            if not f and old and (TODAY - dt.date.fromisoformat(old)).days > 30:
                # v45: a month of clouds: a partly clear view is better than an old one (the atlas says how clear it is)
                f, d, bbox, clear, _ = s2_clear_scene(site, rec, Image, relaxed=True)
                if f and d < old:   # the same day is fine: a neighbouring tile may cover what the old picture cut off
                    f = None
                if f:
                    log("  imagery %s: relaxed pass found %s (%d%% clear)" % (sid, d, clear))
            if not f:
                continue
            restyle = bool(rec.get("thenDate")) and not rec.get("noThen") and not (rec.get("change") or {}).get("method", "").endswith("isolated pixels removed")
            if rec.get("nowScene") == f["id"] and not restyle:
                same += 1
                continue
            size, ymd = 700, d.replace("-", "")
            jpg = pc_crop("sentinel-2-l2a", f["id"], bbox, size, size, "jpg", {"assets": "visual", "asset_bidx": "visual|1,2,3", "nodata": "0"})
            now_path = "img/%s-now-%s.jpg" % (sid, ymd)
            if now_path == rec.get("now") and rec.get("nowScene") != f["id"]:
                now_path = now_path[:-4] + "b.jpg"   # same day, other tile: a new address, so caches do not keep the old picture
            files[now_path] = jpg
            new = {"now": now_path, "nowDate": d, "nowScene": f["id"], "nowClearPct": clear}
            # the change map against the 2018 picture, when the 2018 scene can be found again
            if rec.get("thenDate") and not rec.get("noThen"):
                then = [g for g in pc_search("sentinel-2-l2a", site["lat"], site["lng"], rec["thenDate"], rec["thenDate"], limit=10)]
                if then:
                    n0, a0 = ndvi_values(then[0]["id"], bbox, size, Image)
                    n1, a1 = ndvi_values(f["id"], bbox, size, Image)
                    s0, sa0 = scl_values(then[0]["id"], bbox, size, Image)
                    s1, sa1 = scl_values(f["id"], bbox, size, Image)
                    valid = veg = 0
                    raw_lost = [False] * (size * size)
                    for i in range(size * size):
                        if not (a0[i] and a1[i] and sa0[i] and sa1[i] and s0[i] in CLEAR_SCL and s1[i] in CLEAR_SCL):
                            continue
                        valid += 1
                        if n0[i] >= 0.25:
                            veg += 1
                            if n1[i] < 0.15 and n0[i] - n1[i] >= 0.18:
                                raw_lost[i] = True
                    kept = clean_mask(raw_lost, size)
                    lost = sum(kept)
                    over = Image.new("RGBA", (size, size), (0, 0, 0, 0))
                    px = over.load()
                    for i, on in enumerate(kept):
                        if on:
                            px[i % size, i // size] = (255, 61, 127, 215)
                    buf = io.BytesIO()
                    over.save(buf, "PNG", optimize=True)
                    chg_path = "img/%s-change-%s.png" % (sid, ymd)
                    files[chg_path] = buf.getvalue()
                    m = (rec.get("spanKm") or 7.0) * 1000 / size
                    new["change"] = {"lostHa": round(lost * m * m / 10000), "validPct": round(100 * valid / (size * size)),
                                     "method": "NDVI fell by at least 0.18, from vegetated (>= 0.25) to bare ground or water (< 0.15); isolated pixels removed",
                                     "file": chg_path, "from": rec["thenDate"], "to": d, "vegPct": round(100 * veg / valid) if valid else 0}
            rec.update(new)
            sites[sid] = rec
            fresh += 1
        except Exception as e:
            failed.append("%s: %s" % (sid, str(e)[:140]))
            log("  imagery %s: %s" % (sid, str(e)[:200]))
    if failed and not fresh and not same:
        raise RuntimeError("; ".join(failed[:3]))
    out = dict(prev)
    out.update({"sites": sites, "generated": TODAY.isoformat(),
                "source": "Copernicus Sentinel-2 L2A via Microsoft Planetary Computer; elevation: Copernicus DEM GLO-30 (ESA, from TanDEM-X data acquired 2011-2015)"})
    files["data/imagery.json"] = out
    return files, "ok (%d new pictures, %d unchanged, %d failed)" % (fresh, same, len(failed))



HEAT_STOPS = [(4.0, (255, 107, 20, 40)), (6.0, (255, 107, 20, 90)), (9.0, (255, 107, 20, 255)), (12.5, (255, 215, 106, 255)), (16.0, (255, 246, 220, 255))]


def heat_colour(an):
    """The page's legend: a faint orange at +4 C, then orange, gold and cream at +16 C and above.
    Weak anomalies stay faint, because sunny slopes alone can be a few degrees warmer than the valley."""
    if an >= HEAT_STOPS[-1][0]:
        return HEAT_STOPS[-1][1]
    for (a0, c0), (a1, c1) in zip(HEAT_STOPS, HEAT_STOPS[1:]):
        if an < a1:
            t = (an - a0) / (a1 - a0)
            return tuple(round(c0[k] + (c1[k] - c0[k]) * t) for k in range(4))
    return HEAT_STOPS[0][1]


def clean_mask(mask, size, need=3):
    """Keeps a pixel only if at least `need` of its 8 neighbours are also set: removes specks from shadows and snow."""
    out = [False] * (size * size)
    for i, on in enumerate(mask):
        if not on:
            continue
        x, y = i % size, i // size
        n = 0
        for dy in (-1, 0, 1):
            yy = y + dy
            if yy < 0 or yy >= size:
                continue
            row = yy * size
            for dx in (-1, 0, 1):
                xx = x + dx
                if (dx or dy) and 0 <= xx < size and mask[row + xx]:
                    n += 1
        out[i] = n >= need
    return out


def sun_cos_grid(terrain, span_km, sun_az, sun_el):
    """How directly the sun hits each cell of the site's height model (cosine of the incidence angle)."""
    n, h = terrain["n"], terrain["h"]
    d = span_km * 1000 / (n - 1)                        # metres between grid points
    az, el = math.radians(sun_az), math.radians(sun_el)
    sx, sy, sz = math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)   # east, north, up
    out = [0.0] * (n * n)
    for r in range(n):
        for c in range(n):
            e = (h[r * n + min(n - 1, c + 1)] - h[r * n + max(0, c - 1)]) / 10 / (d * (min(n - 1, c + 1) - max(0, c - 1)))
            no = (h[max(0, r - 1) * n + c] - h[min(n - 1, r + 1) * n + c]) / 10 / (d * (min(n - 1, r + 1) - max(0, r - 1)))   # row 0 is north
            norm = math.sqrt(e * e + no * no + 1)
            out[r * n + c] = (-e * sx - no * sy + sz) / norm
    return out


def sample_smooth(grid, n, size):
    """The n x n grid stretched over size x size pixels, blending smoothly between grid points
    (one flat block per cell left a stair-step pattern in the heat maps)."""
    out, k = [0.0] * (size * size), (n - 1) / size
    for y in range(size):
        gy = min(n - 1.0001, (y + 0.5) * k)
        r0, fy = int(gy), gy - int(gy)
        for x in range(size):
            gx = min(n - 1.0001, (x + 0.5) * k)
            c0, fx = int(gx), gx - int(gx)
            a, b = grid[r0 * n + c0], grid[r0 * n + c0 + 1]
            c, d = grid[(r0 + 1) * n + c0], grid[(r0 + 1) * n + c0 + 1]
            out[y * size + x] = (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy
    return out


def heat_for(lat, lng, span_km, rec_heat, Image, restyle=False, terrain=None):
    """Landsat 8/9 surface temperature in the same square as the mine photo. When the site's height model is known,
    the warmth that sunlit slopes get from the sun is removed first (a fit of temperature against how directly the sun
    hits each slope); then every pixel is compared with the median of the ground within about 1 km.
    Returns (record, png bytes) or (None, None) when nothing new."""
    feats = pc_search("landsat-c2-l2", lat, lng, (TODAY - dt.timedelta(days=60)).isoformat(), TODAY.isoformat(), limit=12,
                      query={"eo:cloud_cover": {"lt": 25}, "platform": {"in": ["landsat-8", "landsat-9"]}})
    bbox, size = box(lat, lng, span_km), 512
    for f in feats[:4]:
        if (rec_heat or {}).get("scene") == f["id"] and not restyle:
            return None, None          # the newest usable scene is the one already shown
        raw = pc_crop("landsat-c2-l2", f["id"], bbox, size, size, "png",
                      {"expression": "lwir11*0.00341802+149.0-273.15", "asset_as_band": "True", "rescale": "-40,80", "nodata": "0", "resampling": "bilinear"})
        v, a = grey(Image.open(io.BytesIO(raw)), Image)
        T = [x * 120 / 255 - 40 if al else None for x, al in zip(v, a)]
        temps = sorted(t for t in T if t is not None)
        if len(temps) < 0.8 * size * size:
            continue
        p = f.get("properties") or {}
        method = "local"
        # remove the sun's effect on slopes, if the height model and the sun's position are known
        sun_az, sun_el = p.get("view:sun_azimuth"), p.get("view:sun_elevation")
        if terrain and isinstance(terrain.get("h"), list) and len(terrain["h"]) == terrain.get("n", 0) ** 2 and sun_az is not None and sun_el:
            n = terrain["n"]
            cg = sun_cos_grid(terrain, span_km, float(sun_az), float(sun_el))
            ci = sample_smooth(cg, n, size)
            lo, hi = temps[int(len(temps) * 0.05)], temps[int(len(temps) * 0.95)]
            pts = [(ci[i], T[i]) for i in range(size * size) if T[i] is not None and lo <= T[i] <= hi]
            if len(pts) > 1000:
                mx, my = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
                sxx = sum((x - mx) ** 2 for x, _ in pts)
                sxy = sum((x - mx) * (y - my) for x, y in pts)
                syy = sum((y - my) ** 2 for _, y in pts)
                b = sxy / sxx if sxx else 0
                r2 = (sxy * sxy / (sxx * syy)) if sxx and syy else 0
                if b > 0 and r2 >= 0.05:
                    T = [t - b * (ci[i] - mx) if t is not None else None for i, t in enumerate(T)]
                    method = "local+terrain"
        # local reference: median of 16-pixel blocks, then the median of the blocks within about 1 km
        bs, nb = 16, size // 16
        blocks = [[None] * nb for _ in range(nb)]
        for by in range(nb):
            for bx in range(nb):
                vals = sorted(T[(by * bs + yy) * size + bx * bs + xx] for yy in range(bs) for xx in range(bs) if T[(by * bs + yy) * size + bx * bs + xx] is not None)
                blocks[by][bx] = vals[len(vals) // 2] if vals else None
        r = max(1, round(1000 / (span_km * 1000 / size) / bs))
        ref = [[None] * nb for _ in range(nb)]
        for by in range(nb):
            for bx in range(nb):
                near = sorted(blocks[y][x] for y in range(max(0, by - r), min(nb, by + r + 1)) for x in range(max(0, bx - r), min(nb, bx + r + 1)) if blocks[y][x] is not None)
                ref[by][bx] = near[len(near) // 2] if near else None
        over = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        px = over.load()
        hot = 0
        max_anom = -99.0
        for i in range(size * size):
            if T[i] is None:
                continue
            rf = ref[(i // size) // bs][(i % size) // bs]
            if rf is None:
                continue
            an = T[i] - rf
            max_anom = max(max_anom, an)
            if an > 8:
                hot += 1
            if an >= 4:
                px[i % size, i // size] = heat_colour(an)
        buf = io.BytesIO()
        over.save(buf, "PNG", optimize=True)
        m = span_km * 1000 / size
        rec = {"date": p.get("datetime", "")[:10], "scene": f["id"], "platform": p.get("platform"),
               "medianC": round(temps[len(temps) // 2], 1), "maxC": round(temps[-1], 1), "p995C": round(temps[int(len(temps) * 0.995) - 1], 1),
               "hotHa": round(hot * m * m / 10000, 1), "maxAnomC": round(max_anom, 1), "method": method, "time": p.get("datetime", "")[11:16]}
        return rec, buf.getvalue()
    return None, None


def feed_radar(prev):
    """The newest Sentinel-1 radar picture of each site (radar sees through cloud)."""
    Image, _ = need_pillow()
    prev = prev or {}
    sites = {k: dict(v) for k, v in (prev.get("sites") or {}).items()}
    img = current("data/imagery.json") or {}
    cfg = {s["id"]: s for s in CFG["sites"]}
    if not sites:
        raise RuntimeError("could not read data/orbit-extras.json from the website, so nothing was changed")
    files, fresh, same, failed, heat_new = {}, 0, 0, [], [0, 0]
    order, done = sorted(sites, key=lambda k: sites[k].get("checkedAt") or ""), 0
    for sid in order:
        if time_left() < 100:
            files["_partial"] = "%d of %d sites" % (done, len(order))
            break
        done += 1
        rec, irec = dict(sites[sid]), (img.get("sites") or {}).get(sid) or {}
        rec["checkedAt"] = iso()
        sites[sid] = rec
        lat, lng = irec.get("lat", (cfg.get(sid) or {}).get("lat")), irec.get("lng", (cfg.get(sid) or {}).get("lng"))
        if lat is None:
            continue
        try:
            changed = False
            feats = pc_search("sentinel-1-rtc", lat, lng, (TODAY - dt.timedelta(days=24)).isoformat(), TODAY.isoformat(), limit=10)
            if feats and (rec.get("radar") or {}).get("scene") != feats[0]["id"]:
                f = feats[0]
                p = f.get("properties") or {}
                d = p.get("datetime", "")[:10]
                jpg = pc_crop("sentinel-1-rtc", f["id"], box(lat, lng, irec.get("spanKm") or 7.0), 512, 512, "jpg", {"assets": "vv", "rescale": "0,0.35"})
                path = "img/%s-radar-%s.jpg" % (sid, d.replace("-", ""))
                files[path] = jpg
                rec["radar"] = {"file": path, "date": d, "scene": f["id"], "orbit": p.get("sat:orbit_state"), "platform": p.get("platform")}
                changed = True
            try:
                terrain = current(irec["terrain"]) if irec.get("terrain") else None
                hrec, png = heat_for(lat, lng, irec.get("spanKm") or 7.0, rec.get("heat"), Image, restyle=(rec.get("heat") or {}).get("style") != 5, terrain=terrain)
                if hrec:
                    path = "img/%s-heat-%s-5.png" % (sid, hrec["date"].replace("-", ""))   # a new name, so browsers cannot show an old copy
                    files[path] = png
                    rec["heat"] = dict(hrec, file=path, style=5)
                    heat_new[0] += 1
                    changed = True
            except Exception as e:
                log("  heat %s: %s" % (sid, str(e)[:200]))
                heat_new[1] += 1
            sites[sid] = rec
            if changed:
                fresh += 1
            else:
                same += 1
        except Exception as e:
            failed.append("%s: %s" % (sid, str(e)[:140]))
            log("  radar %s: %s" % (sid, str(e)[:200]))
    if failed and not fresh and not same:
        raise RuntimeError("; ".join(failed[:3]))
    out = dict(prev)
    srcs = dict(out.get("sources") or {})
    srcs["radar"] = "Copernicus Sentinel-1 RTC (Microsoft Planetary Computer)"
    srcs["heat"] = ("Landsat 8 and 9 Collection 2 Level-2 surface temperature, USGS (Microsoft Planetary Computer); "
                    "warmth from sunlit slopes removed using the Copernicus DEM, then each pixel compared with the median of the ground within about 1 km")
    out.update({"sites": sites, "generated": TODAY.isoformat(), "sources": srcs})
    files["data/orbit-extras.json"] = out
    return files, "ok (%d sites with new pictures, %d unchanged, %d failed; heat maps: %d new, %d failed)" % (fresh, same, len(failed), heat_new[0], heat_new[1])


# ---------------------------------------------------------------- part five: automatic news (GDELT) and the weekly summary

def _w_en(n):
    import oreorbit_pages as _P
    return _P.w_en(n)


def _w_cs(n):
    import oreorbit_pages as _P
    return _P.w_cs(n)


def _w_cs_gen(n):
    import oreorbit_pages as _P
    return _P.w_cs(n, gen=True)


MAT_NAME = {"ree": ("Rare earths", "Vzácné zeminy"), "ti": ("Titanium", "Titan"), "w": ("Tungsten", "Wolfram"), "sb": ("Antimony", "Antimon"),
            "ga": ("Gallium", "Gallium"), "ge": ("Germanium", "Germanium"), "li": ("Lithium", "Lithium"), "co": ("Cobalt", "Kobalt"),
            "ni": ("Nickel", "Nikl"), "gr": ("Graphite", "Grafit"), "mg": ("Magnesium", "Hořčík"), "mn": ("Manganese", "Mangan")}
NEWS_Q = {"ree": '("rare earth" OR "rare earths" OR neodymium OR dysprosium)', "ti": '("titanium sponge" OR "titanium supply" OR "titanium mine" OR "titanium export")',
          "w": "tungsten", "sb": "antimony", "ga": "gallium", "ge": "germanium",
          "li": '("lithium mine" OR "lithium supply" OR "lithium refinery" OR "lithium price" OR "lithium export")',
          "co": '("cobalt export" OR "cobalt supply" OR "cobalt mine" OR "cobalt price" OR "cobalt quota")',
          "ni": '("nickel mine" OR "nickel smelter" OR "nickel ore" OR "nickel price" OR "nickel supply")', "gr": "graphite",
          "mg": '("magnesium metal" OR "magnesium ingot" OR "magnesium smelter" OR "magnesium price" OR "magnesium supply")', "mn": '("manganese ore" OR "manganese mine" OR "manganese sulphate" OR "manganese sulfate" OR "electrolytic manganese")'}
NEWS_KW = {"ree": r"rare[ -]?earth|neodymium|dysprosium|terbium|praseodymium", "ti": r"titanium", "w": r"tungsten", "sb": r"antimony",
           "ga": r"gallium", "ge": r"germanium", "li": r"lithium", "co": r"cobalt", "ni": r"nickel", "gr": r"graphite",
           "mg": r"magnesium", "mn": r"manganese"}
NEWS_SPAM = (r"\bsupplements?\b|deficiency|vitamin|\bsleep\b|\bdiet\b|"
             r"market (size|share|report|research|analysis|outlook|growth|trends|insights)|\bCAGR\b|forecast (to|till|period)|\b20\d\d\s*[-–]\s*20\d\d\b|"
             r"press release|sponsored|price target|stock (price|forecast|analysis)|shares? (rise|fall|jump|drop|surge|slump|soar|plunge)|\bETF\b|dividend|horoscope")
NEWS_BLOCK = ("openpr.", "einpresswire.", "globenewswire.", "prnewswire.", "digitaljournal.", "marketsandmarkets.", "taiwannews.", "newstrail.", "whatech.",
              "benzinga.", "fool.com", "zacks.", "marketbeat.", "tipranks.", "investorsobserver.", "stocktitan.",
              # stock and commodity-price noise, not supply news (audit 14 Nov 2026)
              "themarketsdaily.", "oilprice.", "manilatimes.", "tickerreport.", "etfdailynews.", "americanbankingnews.", "thelincolnianonline.",
              "thecerbatgem.", "wkrb13.", "dailypolitical.", "modernreaders.", "theenterpriseleader.", "transcriptdaily.")


NEWS_GROUPS = [   # GDELT refuses long questions: about five terms each
    '("rare earth" OR "rare earths" OR neodymium OR dysprosium OR tungsten)',
    '(antimony OR gallium OR germanium OR "titanium sponge" OR graphite)',
    '("lithium mine" OR "lithium supply" OR "lithium price" OR "lithium refinery" OR "lithium export")',
    '("nickel mine" OR "nickel smelter" OR "nickel price" OR "cobalt price" OR "cobalt export")',
    '("magnesium metal" OR "magnesium smelter" OR "magnesium price" OR "manganese ore" OR "electrolytic manganese")',
]


def gdelt(q, span="3d"):
    """One GDELT question. GDELT allows one request every 5 seconds from an address, and GitHub's machines share
    addresses with many other users, so a 'slow down' answer gets one wait of 30 seconds and one more try."""
    url = "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(
        {"query": q + " sourcelang:english", "mode": "ArtList", "format": "json", "maxrecords": 250, "sort": "DateDesc", "timespan": span})
    for attempt in range(2):
        try:
            raw = http(url, timeout=30, tries=1).decode("utf-8", "replace").strip()
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:
                time.sleep(30)
                continue
            raise
        if raw.startswith("{"):
            return json.loads(raw).get("articles") or []
        if "limit requests" in raw.lower() and attempt == 0:
            time.sleep(30)
            continue
        raise RuntimeError("GDELT: " + raw[:120])
    return []


NEWS_RSS = [   # public feeds of mining, defence and space news sites; a feed that fails is skipped for that run
    ("im-mining.com", "https://im-mining.com/feed/"),
    ("politico.eu", "https://www.politico.eu/feed/"),
    ("mining-technology.com", "https://www.mining-technology.com/feed/"),
    ("northernminer.com", "https://www.northernminer.com/feed/"),
    ("breakingdefense.com", "https://breakingdefense.com/feed/"),
    ("defensenews.com", "https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml"),
    ("spacenews.com", "https://spacenews.com/feed/"),
]


def rss_items(url):
    """Title, link and date of each item in an RSS or Atom feed."""
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime
    raw = http(url, timeout=30, tries=1)
    root = ET.fromstring(raw)
    out = []
    for it in root.iter():
        tag = it.tag.rsplit("}", 1)[-1]
        if tag not in ("item", "entry"):
            continue
        get = lambda name: next((c for c in it if c.tag.rsplit("}", 1)[-1] == name), None)
        t, l = get("title"), get("link")
        link = (l.get("href") if l is not None and l.get("href") else (l.text if l is not None else "")) or ""
        d = next((x for x in (get("pubDate"), get("published"), get("updated")) if x is not None), None)   # an element without children is falsy
        day = ""
        if d is not None and d.text:
            try:
                day = parsedate_to_datetime(d.text.strip()).date().isoformat()
            except (TypeError, ValueError):
                day = d.text.strip()[:10]
        out.append(((t.text or "").strip() if t is not None else "", link.strip(), day))
    return out


NEWS_JOIN = r"(?:Led|Based|Owned|Backed|Linked|Funded|Run|Made|Listed|Focused|Grade|Term|Scale)"
NEWS_STOP = set("the and for with from into over under after ahead amid its their this that than more less new says said will has have are was were not but about".split())
NEWS_GENERIC = set("rare earth earths mineral minerals critical mining mine mines project projects metal metals supply chain chains plant deal".split())


NEWS_MATW = set(w for kw in NEWS_KW.values() for w in re.findall(r"[a-z]{4,}", kw.lower()))


def clean_title(t):
    """Undo the spaces GDELT puts around punctuation ("East Africa : Kenya Selects US - Led ...") without touching a real
    "Title - Source" dash."""
    import re
    t = re.sub(r"\s+", " ", t or "").strip()
    t = re.sub(r"(\d) ([.,]) (?=\d)", r"\1\2", t)                     # "2 . 9" -> "2.9"
    t = re.sub(r"(\w) ' s\b", r"\1's", t)                                # "Brazil ' s" -> "Brazil's"
    t = re.sub(r"\s+([,.:;!?%)\]])", r"\1", t)                           # "Africa : Kenya" -> "Africa: Kenya"
    t = re.sub(r"([(\[])\s+", r"\1", t)                                  # "[ SMM" -> "[SMM"
    t = re.sub(r"(\w) - (?=[a-z0-9]|%s\b)" % NEWS_JOIN, r"\1-", t)       # "US - Led", "high - grade", "9 - billion"
    return t


def news_words(t):
    import re
    return {w for w in re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).split() if len(w) >= 3 and w not in NEWS_STOP}


def same_story(a, b):
    """Two headlines tell the same story: most of the shorter one's words are in the other one, and at least two of the
    shared words are not the generic ones every mining story has ("rare earth", "lithium project" ...)."""
    if not a or not b or min(len(a), len(b)) < 4:
        return False
    both = a & b
    return len(both) / min(len(a), len(b)) >= 0.6 and len(both - NEWS_GENERIC - NEWS_MATW) >= 2


def news_dupe(title, day, items):
    """An automatic story already on the page tells the same story within two days (another outlet, another headline)."""
    try:
        d0 = dt.date.fromisoformat(day)
    except (TypeError, ValueError):
        return False
    w = news_words(title)
    for x in items:
        try:
            if abs((dt.date.fromisoformat(str(x.get("date"))[:10]) - d0).days) > 2:
                continue
        except ValueError:
            continue
        if same_story(w, news_words(x.get("title"))):
            return True
    return False


def feed_news(prev):
    """Recent English headlines for every tracked material from GDELT (two grouped questions), each sorted to its material(s)
    by the words in its title and marked as found automatically and not checked."""
    import re, html as H
    items = [x for x in (prev if isinstance(prev, list) else []) if isinstance(x, dict) and x.get("title")]
    # a domain added to NEWS_BLOCK also drops the automatic stories already on the page
    items = [x for x in items if not (x.get("auto") and any(b in str(x.get("source") or "").lower() for b in NEWS_BLOCK))]
    # tidy the automatic headlines already on the page and keep one story per event (the first one found)
    kept = []
    for x in items:
        if x.get("auto"):
            x = dict(x, title=clean_title(x["title"]))
            if news_dupe(x["title"], str(x.get("date") or "")[:10], [y for y in kept if y.get("auto")]):
                continue
        kept.append(x)
    items = kept
    have_url = {x.get("url") for x in items}
    norm = lambda t: re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()
    have_title = {norm(x["title"]) for x in items}
    per_mat, added, errors, answered, throttled = {}, 0, [], 0, 0
    feeds_ok = 0

    def take(title, url, dom, day):
        nonlocal added
        title = clean_title(H.unescape(title or ""))
        dom = (dom or "").lower()
        if not title or not url.startswith("https://") or url in have_url or norm(title) in have_title:
            return
        if news_dupe(title, day, [x for x in items if x.get("auto")]):
            return
        if re.search(NEWS_SPAM, title, re.I) or any(b in dom for b in NEWS_BLOCK):
            return
        mats = [k for k, kw in NEWS_KW.items() if re.search(kw, title, re.I)]
        if not mats or per_mat.get(mats[0], 0) >= 3:
            return
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", day or "") or day < (TODAY - dt.timedelta(days=7)).isoformat():
            return
        items.append({"id": "%s-auto-%s" % (day, hashlib.md5(url.encode()).hexdigest()[:8]), "date": day, "title": title[:220], "url": url,
                      "source": dom[4:] if dom.startswith("www.") else dom, "materials": mats, "lang": "en", "auto": True, "foundAt": TODAY.isoformat()})
        have_url.add(url)
        have_title.add(norm(title))
        per_mat[mats[0]] = per_mat.get(mats[0], 0) + 1
        added += 1

    for dom, url in NEWS_RSS:
        try:
            for title, link, day in rss_items(url):
                take(title, link, dom, day)
            feeds_ok += 1
        except Exception as e:
            errors.append("%s %s" % (dom, why(e)[:60]))
    # US export rules (BIS) from the Federal Register: rules that name one of the minerals, with the date they take effect
    try:
        since = (TODAY - dt.timedelta(days=21)).isoformat()
        q = urllib.parse.urlencode([("conditions[agencies][]", "industry-and-security-bureau"), ("conditions[publication_date][gte]", since), ("order", "newest"), ("per_page", "40"),
                                    ("fields[]", "title"), ("fields[]", "abstract"), ("fields[]", "html_url"), ("fields[]", "publication_date"), ("fields[]", "effective_on"), ("fields[]", "type")])
        for d in (jget("https://www.federalregister.gov/api/v1/documents.json?" + q).get("results") or []):
            title, url, day = (d.get("title") or "").strip(), d.get("html_url") or "", d.get("publication_date") or ""
            mats = [k for k, kw in NEWS_KW.items() if re.search(kw, title + " " + (d.get("abstract") or ""), re.I)]
            if not title or not mats or not url.startswith("https://") or url in have_url:
                continue
            eff = d.get("effective_on")
            items.append({"id": "%s-fr-%s" % (day, hashlib.md5(url.encode()).hexdigest()[:8]), "date": day, "url": url, "source": "US Federal Register (BIS)",
                          "title": ("US export rule: %s%s" % (title[:180], (" (takes effect %s)" % eff) if eff else ""))[:220], "materials": mats, "lang": "en", "auto": True, "foundAt": TODAY.isoformat(),
                          **({"effective": eff} if eff else {})})
            have_url.add(url); added += 1
    except Exception as e:
        errors.append("federalregister %s" % why(e)[:60])
    answered += feeds_ok
    first = int(time.time() // 3600) % len(NEWS_GROUPS)          # a different first question each run
    for k in range(min(2, len(NEWS_GROUPS))):
        gi = (first + k) % len(NEWS_GROUPS)
        q = NEWS_GROUPS[gi]
        if k:
            if time_left() < 150:
                errors.append("questions left for the next run")
                break
            time.sleep(20)
        try:
            arts = gdelt(q)
            answered += 1
        except Exception as e:
            msg = why(e)
            if "429" in msg or "limit requests" in msg.lower():
                throttled += 1
                msg = "busy"
            errors.append("question %d %s" % (gi + 1, msg))
            continue
        for a in arts:
            sd = str(a.get("seendate") or "")
            take(str(a.get("title") or ""), str(a.get("url") or ""), str(a.get("domain") or ""),
                 "%s-%s-%s" % (sd[0:4], sd[4:6], sd[6:8]) if len(sd) >= 8 else TODAY.isoformat())
    if not answered:
        last = parse_iso((current("live-data/meta/status.json") or {}).get("lastRun"))
        if throttled and last and (NOW - last).total_seconds() < 48 * 3600:
            return None, "skipped: GDELT asked to slow down; the next run tries again"
        raise RuntimeError("; ".join(errors[:4]))
    items.sort(key=lambda x: (str(x.get("date", "")), 0 if x.get("auto") else 1), reverse=True)
    cut = (TODAY - dt.timedelta(days=45)).isoformat()
    keep = [x for x in items if str(x.get("date", "")) >= cut]
    if len(keep) < 20:
        keep = items[:20]
    meta = current("live-data/meta/status.json") or {}
    meta = dict(meta, lastRun=iso(), news="GDELT, automatic")
    upload("live-data/meta/status.json", meta)
    return keep[:160], "ok (%d new stories: %s; %d of %d news feeds read%s)" % (added, ", ".join("%s %d" % (k, v) for k, v in sorted(per_mat.items())) or "none", feeds_ok, len(NEWS_RSS),
                                                       ("; " + "; ".join(errors[:2])) if errors else "")


MON_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MON_CS = ["ledna", "února", "března", "dubna", "května", "června", "července", "srpna", "září", "října", "listopadu", "prosince"]
MONTH_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
MONTH_CS = ["leden", "únor", "březen", "duben", "květen", "červen", "červenec", "srpen", "září", "říjen", "listopad", "prosinec"]
MONTH_CS_LOC = ["lednu", "únoru", "březnu", "dubnu", "květnu", "červnu", "červenci", "srpnu", "září", "říjnu", "listopadu", "prosinci"]  # "v září 2026"


def _cs_pl(n, one, few, many):
    """Czech plural: 1 zpráva, 2-4 zprávy, 5+ zpráv."""
    return one if n == 1 else few if 2 <= n <= 4 else many


def _cs_days(n):
    return "za %d %s" % (n, _cs_pl(n, "den", "dny", "dní"))


def _in_days(n, cs):
    """today / tomorrow / in 3 days, dnes / zítra / za 3 dny (no "in 1 days")."""
    if n == 0:
        return "dnes" if cs else "today"
    if n == 1:
        return "zítra" if cs else "tomorrow"
    return _cs_days(n) if cs else "in %d days" % n


def _cs_z(n):
    """Czech "z" or "ze" before a number, by how it is read ("ze 43", "z 59")."""
    n = abs(int(round(n)))
    t = n // 10
    if n < 10:
        ze = n in (2, 3, 4, 6, 7)
    elif n < 20:
        ze = n in (12, 13, 14, 16, 17)
    elif n < 100:
        ze = t in (2, 3, 4, 6, 7)
    else:
        ze = n < 200
    return "ze" if ze else "z"


def day_txt(d, cs):
    d = str(d)[:10]
    y, mo, dd = int(d[:4]), int(d[5:7]), int(d[8:10])
    return "%d. %s %d" % (dd, MON_CS[mo - 1], y) if cs else "%d %s %d" % (dd, MON_EN[mo - 1], y)


def deadlines_from_page():
    """The atlas's own list of upcoming deadlines, read from the page itself."""
    import re
    page = ""
    for f in ("index.html", "atlas-main.js"):      # the deadline list moved into atlas-main.js in v15.3
        try:
            page += http(BASE + f + "?u=%d" % time.time(), timeout=60).decode("utf-8", "replace") + "\n"
        except Exception:
            pass
    if not page:
        return []
    out = []
    for m in re.finditer(r'\{ date: "(\d{4}-\d{2}-\d{2})", materials: \[([^\]]*)\], title: "((?:[^"\\]|\\.)*)", title_cs: "((?:[^"\\]|\\.)*)"(?:, source: "((?:[^"\\]|\\.)*)")?(?:, url: "([^"]*)")?', page):
        un = lambda t: (t or "").replace("\\'", "'").replace('\\"', '"')
        out.append({"date": m.group(1), "materials": re.findall(r'"(\w+)"', m.group(2)), "title": un(m.group(3)), "title_cs": un(m.group(4)),
                    "source": un(m.group(5)), "url": m.group(6) or ""})
    return sorted(out, key=lambda x: x["date"])


AREA_NAME = {"choke:suez": ("the Bab-el-Mandeb strait", "úžiny Bab al-Mandab"), "choke:malacca": ("the Strait of Malacca", "Malacké úžiny"),
             "route:lobito": ("the Lobito corridor in Angola", "Lobitského koridoru v Angole"), "route:lobito-cd": ("the Lobito corridor in DR Congo", "Lobitského koridoru v DR Kongo")}


def feed_brief(prev):
    """Every Monday: a short summary of the week put together from the atlas's own data and headlines. No person or AI writes it."""
    briefs = [b for b in (prev if isinstance(prev, list) else []) if isinstance(b, dict)]
    monday = (TODAY - dt.timedelta(days=TODAY.weekday())).isoformat()
    this = next((b for b in briefs if b.get("week") == monday), None)
    if this and (not this.get("auto") or not FORCE):
        return None, "skipped: this week's brief exists"
    if TODAY.weekday() != 0 and not FORCE and any(b.get("week", "") >= (TODAY - dt.timedelta(days=7)).isoformat() for b in briefs):
        return None, "skipped: written on Mondays"
    names = {s["id"]: s["name"] for s in CFG["sites"]}
    smat = {s["id"]: s["m"] for s in CFG["sites"]}
    pts, watch_en, watch_cs = [], [], []
    # 1. the next deadline
    dls = [d for d in deadlines_from_page() if d["date"] >= TODAY.isoformat()]
    if dls:
        d = dls[0]
        # "Tungsten, rare earths": only the first name keeps its capital (audit 28 Nov 2026: "Wolfram, Vzácné zeminy")
        _nm = lambda i: ", ".join(n if k == 0 else n[:1].lower() + n[1:] for k, n in enumerate(MAT_NAME[m][i] for m in d["materials"] if m in MAT_NAME))
        mats_en = _nm(0) or "Deadline"
        mats_cs = _nm(1) or "Termín"
        pts.append({"materials": d["materials"], "source": d["source"] or "OreOrbit calendar", "url": d["url"],
                    # only the date: the brief stays on the page (and in the archive) for a week, so "in 3 days" goes stale; the atlas counts the days itself
                    "text": "%s: %s on %s." % (mats_en, d["title"], day_txt(d["date"], False)),
                    "text_cs": "%s: %s (%s)." % (mats_cs, d["title_cs"] or d["title"], day_txt(d["date"], True))})
        for x in dls[:3]:
            if x["date"] <= (TODAY + dt.timedelta(days=90)).isoformat():
                watch_en.append("%s: %s" % (day_txt(x["date"], False), x["title"]))
                watch_cs.append("%s: %s" % (day_txt(x["date"], True), x["title_cs"] or x["title"]))
    # 2. heat at the plants
    hs = (current("live-data/live/hotspots.json") or {}).get("sites") or {}
    hot = sorted(((v.get("daysHot7") or 0, k) for k, v in hs.items() if v.get("daysHot7")), reverse=True)
    if hs:
        if hot:
            d7, sid = hot[0]
            pts.append({"materials": [smat.get(sid)] if smat.get(sid) else [], "source": "NASA FIRMS", "url": "https://firms.modaps.eosdis.nasa.gov",
                        "text": "Heat at the plants: heat detected at %d of %d sites in the last 7 days, %s the most often (%d of 7 days)." % (len(hot), len(hs), names.get(sid, sid), d7),
                        "text_cs": "Tepelné anomálie u závodů: %d %s %d lokalit mělo za posledních 7 dní tepelnou anomálii, nejčastěji %s (%d× za 7 dní)." % (len(hot), _cs_z(len(hs)), len(hs), names.get(sid, sid), d7)})
    # 3. sulphur dioxide
    so = current("live-data/live/so2.json") or {}
    wk = (TODAY - dt.timedelta(days=9)).isoformat()
    so_hi = sorted(((sum(1 for x in (v.get("series") or []) if x.get("d", "") >= wk and (x.get("near") or 0) >= 2), k) for k, v in (so.get("sites") or {}).items()), reverse=True)
    if so_hi and so_hi[0][0]:
        n, sid = so_hi[0]
        pts.append({"materials": [smat.get(sid)] if smat.get(sid) else [], "source": "NASA GIBS", "url": "https://worldview.earthdata.nasa.gov",
                    "text": "Sulphur dioxide: %s read above 2 Dobson units on %d of the days seen this week." % (names.get(sid, sid), n),
                    "text_cs": "Oxid siřičitý: nad %s tento týden překročil 2 Dobsonovy jednotky %s s platným měřením." % (names.get(sid, sid), "v jeden den" if n == 1 else "v %d dnech" % n)})
    # 4. armed conflict
    cf = current("live-data/live/conflict.json") or {}
    if cf.get("areas") and cf.get("to"):
        mo = str(cf["to"])[:7]
        per = sorted(((v.get("byMonth") or {}).get(mo, 0), k) for k, v in cf["areas"].items())
        tot = sum(n for n, _ in per)
        if tot:
            n, w = per[-1]
            nm_en, nm_cs = AREA_NAME.get(w, (names.get(w, w), names.get(w, w)))
            y, mm = int(mo[:4]), int(mo[5:7])
            pts.append({"materials": [smat.get(w)] if smat.get(w) else [], "source": "UCDP", "url": "https://ucdp.uu.se/downloads/",
                        "text": "Armed conflict: %d events near the supply chain in %s %d, most of them around %s (%d)." % (tot, MONTH_EN[mm - 1], y, nm_en, n),
                        "text_cs": "Ozbrojené konflikty: %d %s poblíž dodavatelského řetězce v %s %d, nejvíc v okolí %s (%d)." % (tot, _cs_pl(tot, "událost", "události", "událostí"), MONTH_CS_LOC[mm - 1], y, nm_cs, n)})
    # 5. EU defence tenders
    td = current("live-data/live/tenders.json") or {}
    sr, mons = td.get("series") or {}, td.get("months") or []
    if sr and len(mons) >= 13:
        last = {k: v[-2] for k, v in sr.items() if len(v) >= 13}
        avg = {k: round(sum(v[-14:-2]) / 12) for k, v in sr.items() if len(v) >= 14}
        y, mm = int(mons[-2][:4]), int(mons[-2][5:7])
        if last and avg:
            pts.append({"materials": [], "source": "TED", "url": "https://ted.europa.eu",
                        "text": "EU defence tenders: %d weapons, %d ammunition and %d explosives notices in %s, against monthly averages of %d, %d and %d over the year before." % (
                            last.get("weapons", 0), last.get("ammunition", 0), last.get("explosives", 0), MONTH_EN[mm - 1], avg.get("weapons", 0), avg.get("ammunition", 0), avg.get("explosives", 0)),
                        "text_cs": "Obranné zakázky v EU: v %s %d oznámení na zbraně, %d na munici a %d na výbušniny (měsíční průměr za předchozí rok: %d, %d a %d)." % (
                            MONTH_CS_LOC[mm - 1], last.get("weapons", 0), last.get("ammunition", 0), last.get("explosives", 0), avg.get("weapons", 0), avg.get("ammunition", 0), avg.get("explosives", 0))})
    # 6. China's share of EU imports, the highest this month
    tr = (current("live-data/live/trade.json") or {}).get("materials") or {}
    best = None
    for m, rows in tr.items():
        for r in rows:
            mo = r.get("monthly") or {}
            cn, ext = mo.get("cn") or [], mo.get("ext") or []
            if cn and ext and ext[-1] and ext[-1] > 1e6:
                share = cn[-1] / ext[-1]
                if not best or share > best[0]:
                    best = (share, m, r.get("label", r.get("code")), mo.get("from"), len(ext))
    if best:
        share, m, label, frm, n = best
        y, mm = int(frm[:4]), int(frm[5:7]) + n - 1
        y, mm = y + (mm - 1) // 12, (mm - 1) % 12 + 1
        pts.append({"materials": [m], "source": "Eurostat Comext", "url": "https://ec.europa.eu/eurostat/comext/newxtweb/",
                    "text": "EU imports: China supplied %d%% of what the EU bought from outside the EU of %s (%s) in %s %d, the highest share among the products tracked." % (round(share * 100), label.lower(), MAT_NAME[m][0].lower(), MONTH_EN[mm - 1], y),
                    "text_cs": "Dovoz do EU: Čína v %s %d dodala %d %% dovozu ze zemí mimo EU u položky %s (%s), nejvíc ze sledovaných položek." % (MONTH_CS_LOC[mm - 1], y, round(share * 100), TRADE_CS.get(label, label), MAT_NAME[m][1].lower())})
    # 7. the week's headlines
    news = current("live-data/news.json") or []
    week_news = [x for x in news if isinstance(x, dict) and str(x.get("date", "")) >= (TODAY - dt.timedelta(days=7)).isoformat()]
    for x in week_news[:3]:
        pts.append({"materials": x.get("materials") or [], "source": "%s, %s" % (x.get("source", ""), day_txt(x.get("date", TODAY.isoformat()), False)[:-5]),
                    "source_cs": "%s, %s" % (x.get("source", ""), day_txt(x.get("date", TODAY.isoformat()), True)[:-5]),
                    "url": x.get("url", ""), "text": x.get("title", ""), "text_cs": x.get("title_cs") or x.get("title", "")})
    counts = {}
    for x in week_news:
        for m in x.get("materials") or []:
            counts[m] = counts.get(m, 0) + 1
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:2]
    if top:
        watch_en.append("Most covered this week: " + ", ".join("%s (%d stories)" % (MAT_NAME[m][0], n) for m, n in top if m in MAT_NAME))
        watch_cs.append("Nejvíc zpráv tento týden: " + ", ".join("%s (%d)" % (MAT_NAME[m][1], n) for m, n in top if m in MAT_NAME))
    alerts = len((current("live-data/live/hazards.json") or {}).get("alerts") or [])
    brief = {"id": monday, "week": monday, "auto": True, "writtenAt": TODAY.isoformat(),
             "title": "The week in data, %s" % day_txt(monday, False), "title_cs": "Týden v datech, %s" % day_txt(monday, True),
             "lede": ("%d stories on the " + _w_en(len(MAT_NAME)) + " materials in the last 7 days, %d of %d plants with heat detected, and %d serious disaster alerts worldwide.") % (len(week_news), len(hot), len(hs) or len(CFG["sites"]), alerts),
             "lede_cs": ("%d %s o " + _w_cs_gen(len(MAT_NAME)) + " surovinách za posledních 7 dní, %d %s %d závodů s tepelnou anomálií a %d %s před katastrofami ve světě.") % (len(week_news), _cs_pl(len(week_news), "zpráva", "zprávy", "zpráv"), len(hot), _cs_z(len(hs) or len(CFG["sites"])), len(hs) or len(CFG["sites"]), alerts, _cs_pl(alerts, "vážná výstraha", "vážné výstrahy", "vážných výstrah")),
             "points": pts[:8], "soWhat": "", "soWhat_cs": "", "watchNext": watch_en, "watchNext_cs": watch_cs}
    briefs = [b for b in briefs if b.get("week") != monday] + [brief]
    briefs.sort(key=lambda b: str(b.get("week") or b.get("id") or ""), reverse=True)
    return briefs[:60], "ok (week of %s, %d points)" % (monday, len(pts[:8]))   # a year of briefs, each also on its own page


def feed_memory(prev):
    """Once a week: opens the live atlas in an invisible Chrome and saves the page's own snapshot of the state of
    every material (window.__atlasSnapshot), which the page compares week on week. This is what the Monday task did."""
    import subprocess
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "playwright"], check=True, capture_output=True, timeout=180)
        from playwright.sync_api import sync_playwright

    def install(with_deps):
        """The browser alone (GitHub's machines already have nearly all its system libraries); the slower
        system-package step only if the browser cannot start without it. Both with a strict time limit."""
        cmd = [sys.executable, "-m", "playwright", "install"] + (["--with-deps"] if with_deps else []) + ["chromium"]
        limit = max(60, min(420 if with_deps else 240, int(time_left()) - 150))
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=limit)
        except subprocess.TimeoutExpired:
            raise RuntimeError("installing the browser took longer than %d s; the next run tries again" % limit)
        if r.returncode:
            raise RuntimeError("could not install the browser: " + (r.stderr or r.stdout)[-300:])
    exe = os.environ.get("CHROMIUM_PATH") or None
    def snapshot():
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=exe, args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            pg = b.new_page(viewport={"width": 1280, "height": 900})
            pg.goto(BASE + "?nobloom", wait_until="domcontentloaded", timeout=90000)
            pg.wait_for_function("typeof window.__atlasSnapshot === 'function'", timeout=90000)
            pg.wait_for_timeout(20000)                     # let the live data arrive
            snap = pg.evaluate("window.__atlasSnapshot()")
            b.close()
            return snap
    try:
        snap = snapshot()
    except Exception as e:
        if exe or ("Executable doesn't exist" not in str(e) and "playwright install" not in str(e)):
            raise
        install(False)
        try:
            snap = snapshot()
        except Exception as e2:
            if "shared librar" not in str(e2).lower() and "missing dependencies" not in str(e2).lower() and "install-deps" not in str(e2):
                raise
            if time_left() < 8 * 60:
                raise RuntimeError("the browser needs system libraries and too little time is left; the next run tries again")
            install(True)
            snap = snapshot()
    if not isinstance(snap, dict) or not isinstance(snap.get("mats"), dict) or len(snap["mats"]) < 5:
        raise RuntimeError("the page gave no usable snapshot")
    mem = [x for x in (prev if isinstance(prev, list) else []) if isinstance(x, dict) and x.get("date") != snap.get("date")]
    mem.append(snap)
    mem.sort(key=lambda x: str(x.get("date", "")), reverse=True)
    return mem[:12], "ok (snapshot of %s, %d materials, %d weeks kept)" % (snap.get("date"), len(snap["mats"]), len(mem[:12]))


def feed_watch(prev):
    """The dated watch list the atlas shows next to the news (live-data/watch.json), rebuilt from the deadlines kept in
    data/reference.json, so a changed deadline needs one edit in the repo and no upload by hand."""
    ref = current("data/reference.json")
    if not isinstance(ref, dict) or not isinstance(ref.get("materials"), dict):
        raise RuntimeError("could not read data/reference.json from the website")
    seen, out = set(), []
    for m in ref["materials"].values():
        for d in (m.get("deadlines") or []) if isinstance(m, dict) else []:
            if isinstance(d, dict) and d.get("id") and d.get("date") and d.get("title") and d["id"] not in seen:
                seen.add(d["id"])
                out.append(d)
    if not out:
        raise RuntimeError("data/reference.json has no deadlines")
    out.sort(key=lambda x: (str(x["date"]), str(x["id"])))
    return out, "ok (%d deadlines)" % len(out)       # upload() sends it only when it changed


def live_sitemap():
    try:
        return http(BASE + "sitemap.xml?u=%d" % time.time(), timeout=30).decode("utf-8")
    except Exception:
        return ""


INDEXNOW_KEY = "a5d7331f1d11f5dedd859d73b911e6b4"      # public by design: the same string is served at BASE + key + ".txt"


def indexnow(urls):
    """Tells Bing, Seznam and the other IndexNow engines which pages changed. Never fails the run."""
    if DRY or not urls:
        return ""
    try:
        body = {"host": urllib.parse.urlparse(BASE).netloc, "key": INDEXNOW_KEY,
                "keyLocation": BASE + INDEXNOW_KEY + ".txt", "urlList": urls[:10000]}
        http("https://api.indexnow.org/indexnow", data=json.dumps(body).encode("utf-8"),
             headers={"Content-Type": "application/json; charset=utf-8"}, method="POST", timeout=30)
        return " · IndexNow: %d" % len(urls)
    except Exception as ex:
        return " · IndexNow failed: %s" % str(ex)[:80]


# ---------------------------------------------------------------- part six: the readable pages (library, About, Legal, sitemap)

def feed_pages(prev):
    """Rebuilds the readable, citable pages from the same data as the atlas (see oreorbit_pages.py)."""
    import re
    import oreorbit_pages as P
    ref = current("data/reference.json")
    if not isinstance(ref, dict) or not ref.get("materials") or not ref.get("sites"):
        raise RuntimeError("could not read data/reference.json from the website")
    get = lambda path: current(path) or {}
    live = {"trade": get("live-data/live/trade.json"), "imagery": get("data/imagery.json"), "extras": get("data/orbit-extras.json"),
            "hotspots": get("live-data/live/hotspots.json"), "so2": get("live-data/live/so2.json"), "conflict": get("live-data/live/conflict.json"),
            "news": current("live-data/news.json") or [], "briefs": current("live-data/briefs.json") or [],
            "sitemap": live_sitemap(),                                          # to keep lastmod for unchanged pages
            "depindex": current("live-data/live/depindex.json") or {}}      # the index as first published, per month (vintages)
    cfg = {}
    try:
        txt = http(BASE + "config.js?u=%d" % time.time(), timeout=30).decode("utf-8", "replace")
        cfg = {k: v for k, v in re.findall(r'(\w+)\s*:\s*"([^"]*)"', txt) if v}
    except Exception:
        pass
    return P.build(ref, live, cfg, TODAY.isoformat()), "ok"




# ---------------------------------------------------------------- part seven: this week's LinkedIn cards

def feed_social(prev):
    """Three LinkedIn cards from this week's data, drawn in an invisible browser, on a private page with captions."""
    import subprocess
    import oreorbit_pages as P
    ref = current("data/reference.json")
    if not isinstance(ref, dict) or not ref.get("materials"):
        raise RuntimeError("could not read data/reference.json from the website")
    cards = P.social_cards(ref, {"trade": current("live-data/live/trade.json") or {}}, TODAY.isoformat())
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "playwright"], check=True, capture_output=True, timeout=180)
        from playwright.sync_api import sync_playwright
    exe = os.environ.get("CHROMIUM_PATH") or None
    def shoot():
        pngs = []
        with sync_playwright() as pw:
            b = pw.chromium.launch(executable_path=exe)
            pg = b.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=2)
            for c in cards:
                pg.set_content(c["html"], wait_until="load", timeout=60000)
                pg.wait_for_timeout(1200)                  # the fonts arrive from the website
                pngs.append(pg.screenshot(type="png"))
            b.close()
        return pngs
    try:
        pngs = shoot()
    except Exception as e:
        if exe or ("Executable doesn't exist" not in str(e) and "playwright install" not in str(e)):
            raise
        r = subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], capture_output=True, text=True, timeout=max(60, min(240, int(time_left()) - 150)))
        if r.returncode:
            raise RuntimeError("could not install the browser: " + (r.stderr or r.stdout)[-200:])
        pngs = shoot()
    ymd, files, names = TODAY.strftime("%Y%m%d"), {}, []
    for c, png in zip(cards, pngs):
        f = "img/social-%s-%s.png" % (ymd, c["slug"])
        files[f] = png
        names.append(f)
    path, html = P.social_page(cards, names, TODAY.isoformat())
    files[path] = html
    return files, "ok (%d cards: %s)" % (len(cards), ", ".join(c["title"] for c in cards))

# ---------------------------------------------------------------- run

INTERVAL_H = {"orbits": 2.5, "hazards": 2.5, "scenes": 2.5, "ships": 2.5, "hotspots": 11, "prices": 23, "traffic": 144,
              "clouds": 2.5, "conflict": 144, "tenders": 144, "trade": 144, "so2": 144, "imagery": 144, "radar": 144, "news": 5.5, "brief": 2.5, "watch": 2.5, "memory": 160, "pages": 20, "social": 160}



# ---------------------------------------------------------------- v3.10: emails (the free Monday brief, paid monitoring alerts)
# Settings as GitHub secrets: SMTP_HOST, SMTP_PORT (465), SMTP_USER, SMTP_PASS, MAIL_FROM ("OreOrbit <brief@bohemiadefense.com>").
# Subscribers come from the website (subs-export.php, same key as update.php); nobody's address is stored in this repository.

def _subs_api(state=None):
    if state is None:
        return json.loads(http(BASE + "subs-export.php", headers={"X-Atlas-Key": KEY}, timeout=60).decode("utf-8"))
    return json.loads(http(BASE + "subs-export.php?state=1", data=json.dumps(state).encode("utf-8"),
                           headers={"X-Atlas-Key": KEY, "Content-Type": "application/json"}, timeout=60, method="POST").decode("utf-8"))


def _esc(t):
    return (str(t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def _day(iso, cs):
    try:
        d = dt.date.fromisoformat(str(iso)[:10])
    except Exception:
        return str(iso)
    return ("%d. %d. %d" % (d.day, d.month, d.year)) if cs else d.strftime("%-d %b %Y")


# ---- the email look (mail v2, 21 November 2026). Every mineral is a chip (its atlas colour + symbol, never the colour
# alone); numbers are the Dependency Index numbers, so the email, the atlas and the Excel file say the same thing.
MAIL_COL = [("ree", "Nd", "#a78bfa"), ("ti", "Ti", "#fb923c"), ("w", "W", "#facc15"), ("sb", "Sb", "#a9b8cc"), ("mg", "Mg", "#2dd4bf"),
            ("mn", "Mn", "#e879f9"), ("ga", "Ga", "#22d3ee"), ("ge", "Ge", "#4ade80"), ("li", "Li", "#f472b6"), ("co", "Co", "#60a5fa"),
            ("ni", "Ni", "#a3e635"), ("gr", "C", "#e4e4e7")]
_SYM = {m: s for m, s, c in MAIL_COL}
_CLR = {m: c for m, s, c in MAIL_COL}
# the same colours a shade darker, for symbols set as text on the paper ground (the pictures keep the bright ones)
_TXT = dict(_CLR, w="#a97f00", gr="#52525b", sb="#5f6f86", ni="#5f8a10", ge="#1f9a52", ti="#d4600a", ga="#0e9bb5", mg="#12a594", li="#d6307f", ree="#7c5cdb", mn="#c13fd6", co="#2f6fd0")
_BG, _INK, _MUTE, _LINE, _GREEN = "#eceee9", "#0b0d0e", "#5d656a", "#c9cdc6", "#0f6b46"
_FONT, _MONO = "Arial,Helvetica,sans-serif", "Menlo,Consolas,monospace"
_HEAD = "'Helvetica Neue',Helvetica,Arial,sans-serif"


def _chip(m):
    return '<span style="font:13px %s;color:%s;white-space:nowrap;margin-right:9px">%s&nbsp;</span>' % (_MONO, _TXT[m], _SYM[m])


def _chips(ms, mins=None):
    return "".join(_chip(m) for m in (ms or []) if m in _SYM and (not mins or m in mins))


def _mhead(txt):
    """A section's heading: a short sentence, set large and light."""
    return '<tr><td style="padding:40px 0 14px;font:300 24px/1.2 %s;color:%s">%s</td></tr>' % (_HEAD, _INK, _esc(txt.rstrip(".") + "."))


def _mrow(html):
    return '<tr><td style="padding:12px 0;border-top:1px solid %s;font:15px/1.5 %s;color:%s">%s</td></tr>' % (_LINE, _FONT, _INK, html)


def _mnote(txt):
    return '<tr><td style="padding:6px 0 0;font:13px/1.5 %s;color:%s">%s</td></tr>' % (_FONT, _MUTE, _esc(txt))


def _mbar(pct, w=110):
    """A small bar for a share (0-100), as two table cells so every mail app draws it."""
    pct = max(0, min(100, pct or 0))
    on = max(1, round(w * pct / 100)) if pct else 0
    cells = ('<td width="%d" style="width:%dpx;height:6px;background:%s;border-radius:3px 0 0 3px;font-size:0;line-height:0">&nbsp;</td>' % (on, on, _INK)) if on else ""
    cells += '<td style="height:6px;background:#c9cdc6;font-size:0;line-height:0">&nbsp;</td>'
    return '<table role="presentation" cellpadding="0" cellspacing="0" width="%d" style="width:%dpx;margin-top:6px"><tr>%s</tr></table>' % (w, w, cells)


def _mbox(html, soft=False):
    """A block set apart by one rule above it: dark ink for what matters, a hairline for the rest."""
    return ('<tr><td style="padding:22px 0 0"><table role="presentation" width="100%%" cellpadding="0" cellspacing="0"><tr><td style="border-top:%s;'
            'padding:14px 0 0;font:15px/1.55 %s;color:%s">%s</td></tr></table></td></tr>') % ("1px solid " + _LINE if soft else "1px solid #aeb3ab", _FONT, _INK, html)


def _pill(n, cs):
    """Days to a deadline; black when two weeks or less are left."""
    txt = ("dnes" if cs else "today") if n == 0 else ("zítra" if cs else "tomorrow") if n == 1 else \
          ("%d %s" % (n, _cs_pl(n, "den", "dny", "dní")) if cs else "%d days" % n)
    urgent = n <= 14
    return '<span style="display:inline-block;white-space:nowrap;font:600 13px %s;color:%s;background:%s;border-radius:999px;padding:2px 9px">%s</span>' % (
        _MONO, _BG if urgent else _INK, _INK if urgent else _LINE, _esc(txt))


def _pct(x, cs):
    return ("%d %%" if cs else "%d%%") % x


def _share(rec, m):
    """China's share for a mineral in a Dependency Index record: the twelve index minerals (version 4), then any mineral outside it."""
    v = ((rec or {}).get("per") or {}).get(m)
    return ((rec or {}).get("extra") or {}).get(m) if v is None else v


def _tshare(rec, m):
    """China's share by tonnes for a mineral in a Dependency Index record, or None where quantities are missing."""
    return ((rec or {}).get("tper") or {}).get(m)


def _moves(last, prev, mins):
    """Change in China's value share against `prev`, in points, per mineral, with whether the tonnes share agrees:
    {m: (points, True | False | None)}. True: tonnes moved the same way; False: tonnes stayed or moved the other way,
    so the change is prices or a single delivery; None: no tonnes to check."""
    out = {}
    for m in mins:
        a, b = _share(last, m), _share(prev, m)
        if a is None or b is None:
            continue
        d = round((a - b) * 100)
        ta, tb = _tshare(last, m), _tshare(prev, m)
        if ta is None or tb is None:
            ok = None
        else:
            td = round((ta - tb) * 100)
            ok = (td > 0) == (d > 0) and td != 0
        out[m] = (d, ok)
    return out


def _names_gen(ms):
    """Czech genitive list: "vzácných zemin, wolframu a germania" (for "týká se surovin: ...")."""
    n = [_CS_OF[m] for m in ms if m in _CS_OF]
    return n[0] if len(n) == 1 else (", ".join(n[:-1]) + " a " + n[-1]) if n else ""


def _names(ms, cs):
    """"Tungsten, gallium and germanium" / "Wolfram, gallium a germanium"."""
    n = [MAT_NAME[m][1 if cs else 0] for m in ms if m in MAT_NAME]
    n = n[:1] + [x.lower() for x in n[1:]]
    if len(n) <= 1:
        return "".join(n)
    return ", ".join(n[:-1]) + (" a " if cs else " and ") + n[-1]


def _cap(s):
    return s[:1].upper() + s[1:]


def _month(k, cs):
    """'2026-09' -> 'September 2026' / 'září 2026' (Czech in the genitive, as after "do")."""
    try:
        y, mo = int(str(k)[:4]), int(str(k)[5:7])
    except ValueError:
        return str(k)
    if not 1 <= mo <= 12:
        return str(k)
    return ("%s %d" % (MON_CS[mo - 1], y)) if cs else ("%s %d" % (MONTH_EN[mo - 1], y))


def _stage(ref, m, cs):
    """'Tightest stage: China 79% of mining', from reference.json, worded as on the library pages."""
    R = (ref.get("materials") or {}).get(m) or {}
    try:
        import oreorbit_pages as _P
        t = _P._tight(R, m, cs)
    except Exception:
        x = (R.get("worst") or {}).get("x") or {}
        t = ("%s %s" % (x.get("who"), x.get("txt") or ("%s%%" % x.get("pct")))) if x.get("pct") else ("Čína vede v rafinaci" if cs else "China leads refining")
    return ("Nejužší fáze: " if cs else "Tightest stage: ") + t


def _page_url(m):
    try:
        import oreorbit_pages as _P
        return BASE + "p/%s.html" % _P.SLUG.get(m, m)
    except Exception:
        return BASE


def _news_row(n, mins, cs):
    """A news item: its minerals as chips, date and source, the headline and a link."""
    t = (cs and n.get("title_cs")) or n.get("title") or ""
    d = str(n.get("date") or n.get("addedAt") or "")[:10]
    meta = " · ".join(x for x in (_day(d, cs) if d else "", n.get("source") or "", "EN" if (cs and not n.get("title_cs")) else "") if x)
    url = str(n.get("url") or "")
    link = (' <a href="%s" style="color:%s">%s</a>' % (_esc(url), _GREEN, "Číst" if cs else "Read")) if url.startswith("http") else ""
    return _mrow('%s<span style="font:13px %s;color:%s">%s</span><br>%s%s' % (_chips(n.get("materials"), mins), _MONO, _MUTE, _esc(meta), _esc(t), link))


def _other_row(term, it, cs):
    d = str(it.get("d") or "")[:10]
    meta = " · ".join(x for x in (_day(d, cs) if len(d) == 10 and d[0].isdigit() else "", it.get("s") or "", "EN" if cs else "") if x)
    url = str(it.get("u") or "")
    link = (' <a href="%s" style="color:%s">%s</a>' % (_esc(url), _GREEN, "Číst" if cs else "Read")) if url.startswith("http") else ""
    return _mrow('<b>%s</b> <span style="font:13px %s;color:%s">· %s</span><br>%s%s' % (_esc(_other_label(term, cs)), _MONO, _MUTE, _esc(meta), _esc(it.get("t") or ""), link))


_SUPPLY_RE = re.compile(r"\b(mine|mines|mined|miner|miners|mining|smelt\w*|refin\w*|export\w*|import\w*|supply|supplies|supplier\w*|price\w*|tariff\w*|"
                        r"output|production|produc\w*|ore|ores|metal\w*|market\w*|ban|bans|banned|quota\w*|shortage\w*|stockpil\w*|deposit\w*|concentrate\w*)\b")


def _other_clean(term, items):
    """Stories for an other mineral, kept only when the headline names the mineral and is about supply: clean titles, no
    repeats of the same story. A loose news search otherwise brings sport, celebrity and crime pages."""
    o = _other_list()["by_id"].get(term) or {}
    words = [str(w).lower() for w in (list(o.get("q") or []) + [o.get("en") or term] + list(o.get("aka") or [])) if w and len(str(w)) >= 3]
    words = words or [term.lower()]
    out, seen = [], []
    for it in items or []:
        t = clean_title(it.get("t") or "")
        tl = t.lower()
        if not t or not any(re.search(r"\b%s\b" % re.escape(w), tl) for w in words) or not _SUPPLY_RE.search(tl):
            continue
        if news_dupe(t, str(it.get("d") or "")[:10], seen):
            continue
        seen.append({"title": t, "date": str(it.get("d") or "")[:10]})
        out.append(dict(it, t=t))
    return out


def _button(url, label, bg="", fg=""):
    """The one call to action as a plain bold underlined link: no fixed colours, so every mail app paints it for its own mode."""
    return '<a href="%s" style="font:600 15px %s;text-decoration:underline">%s</a>' % (_esc(url), _FONT, _esc(label))


def _no_widow(t):
    """Keeps a short last word of a headline with the word before it (mail apps do not balance lines)."""
    return re.sub(r" (\S{1,9})$", "\u00a0\\1", t)


def _mail_html(cs, kicker, title, lede, sections, unsub, body="", cta=None, foot_extra="", pre="", hero=""):
    """An email in the OreOrbit style: dark ground, one large thing, light type. `hero` is a full-width picture row under
    the header; `sections` are simple (heading, [html items]) lists; `body` is ready table rows (_mhead, _mrow ...).
    Colours are set both as style and bgcolor, because Outlook reads only the second."""
    rows = ""
    for head, items in sections or []:
        if items:
            rows += _mhead(head) + "".join(_mrow(it) for it in items)
    rows += body or ""
    label, url = cta or (("Otevřít atlas" if cs else "Open the atlas"), BASE + ("?lang=cs" if cs else ""))
    mark = _art("signet", lambda M: M.signet(), "png")
    mark = ('<td width="33" style="padding-right:9px;line-height:0"><img src="%s" width="24" height="24" alt="" style="display:block;border:0"></td>' % mark) if mark else ""
    line = "Každá raketa začíná v\u00a0dole." if cs else "Every rocket was once a rock."
    claim = '<div style="padding:0 24px;font:300 30px/1.15 %s;color:%s">%s</div>' % (_HEAD, _INK, line)
    table = '<table role="presentation" width="100%%" cellpadding="0" cellspacing="0" border="0"'
    _h = ('<!doctype html><html lang="%(lang)s"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
          '<title>%(title)s</title></head>'
          '<body bgcolor="#eceee9" style="margin:0;padding:0;background:#eceee9;color:#0b0d0e">%(pre)s'
          '%(t)s bgcolor="#eceee9" style="background:#eceee9"><tr><td align="center">'
          '<!--[if mso]><table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0"><tr><td><![endif]-->'
          '%(t)s bgcolor="#eceee9" style="max-width:600px;background:#eceee9">'
          '<tr><td style="padding:20px 24px 18px">%(t)s><tr>%(mark)s<td style="font:500 17px %(head)s;color:#0b0d0e">OreOrbit</td>'
          '<td align="right" style="font:13px %(mono)s;color:#5d656a">%(kicker)s</td></tr></table></td></tr>'
          '%(hero)s'
          '<tr><td style="padding:24px 24px 0"><h1 style="margin:0;font:300 27px/1.22 %(head)s;color:#0b0d0e">%(h1)s</h1>%(lede)s</td></tr>'
          '<tr><td style="padding:0 24px">%(t)s>%(rows)s</table></td></tr>'
          '<tr><td style="padding:34px 24px 0">%(button)s</td></tr>'
          '<tr><td style="padding:40px 0 0">%(claim)s</td></tr>'
          '<tr><td style="padding:18px 24px 30px;font:13px/1.8 %(font)s;color:#5d656a">%(extra)s%(who)s<br><a href="%(unsub)s" style="color:#5d656a">%(unsub_l)s</a></td></tr>'
          '</table><!--[if mso]></td></tr></table><![endif]--></td></tr></table></body></html>') % {
        "lang": "cs" if cs else "en", "title": _esc(title), "t": table % (), "mark": mark, "head": _HEAD, "mono": _MONO, "font": _FONT,
        "pre": ("<div style=\"display:none;max-height:0;overflow:hidden;mso-hide:all\">%s</div>" % _esc(pre)) if pre else "",
        "kicker": _esc(kicker), "hero": hero, "h1": _no_widow(_esc(title)),
        "lede": ('<p style="margin:12px 0 0;font:16px/1.55 %s;color:#2b3135">%s</p>' % (_FONT, _esc(lede))) if lede else "",
        "rows": rows, "button": _button(url, label), "claim": claim, "extra": foot_extra,
        "who": _esc("Bohemia Defense · David Madali · IČO 22229957 · ") + '<a href="https://bohemiadefense.com/atlas" style="color:#5d656a;text-decoration:none">bohemiadefense.com/atlas</a>', "unsub": _esc(unsub),
        "unsub_l": _esc("Odhlásit odběr" if cs else "Unsubscribe")}
    import oreorbit_pages as _P
    return _P.curly(_nb_cs(_h) if cs else _h)


def _mins_ok(item_mins, mins):
    return not mins or not item_mins or any(m in mins for m in item_mins)


_OTHER = None


def _other_list():
    """The allow-list of other minerals (atlas/data/other-minerals.json): the same file the atlas and go-pay.php use."""
    global _OTHER
    if _OTHER is None:
        d = {}
        try:
            d = json.load(open(os.path.join(HERE, "..", "atlas", "data", "other-minerals.json"), encoding="utf-8"))
        except Exception:
            d = current("data/other-minerals.json") or {}
        norm = lambda x: unicodedata.normalize("NFD", str(x).lower()).encode("ascii", "ignore").decode().strip()
        by_id = {o["id"]: o for o in (d.get("other") or []) if isinstance(o, dict) and o.get("id")}
        alias = {}
        for o in by_id.values():
            for a in [o["id"], o.get("en", ""), o.get("cs", "")] + list(o.get("aka") or []):
                alias[norm(a)] = o["id"]
        _OTHER = {"by_id": by_id, "alias": alias, "norm": norm}
    return _OTHER


def _other_terms(sb):
    """A client's other minerals: allow-list ids ("cu,sn"); text typed before the allow-list is matched by name, or kept as typed."""
    L = _other_list(); out = []
    for t in str(sb.get("other") or "").replace(";", ",").split(","):
        t = t.strip().lower()
        if not t:
            continue
        k = t if t in L["by_id"] else L["alias"].get(L["norm"](t), t)
        if (k in L["by_id"] or 2 < len(k) <= 30) and k not in out:
            out.append(k)
    return out[:3]


def _other_label(term, cs=False):
    o = _other_list()["by_id"].get(term)
    return (o.get("cs" if cs else "en") or term) if o else term.capitalize()


def _other_quiet(state, term, days=14):
    """True when the news questions for this term have found nothing for `days` days."""
    ent = (state.get("other") or {}).get(term) or {}
    seen = ent.get("hit") or ent.get("first")
    return bool(seen) and (TODAY - dt.date.fromisoformat(seen)).days >= days


def _other_news(state, term, budget):
    c = state.setdefault("other", {}); ent = c.get(term) or {}
    if ent.get("d") == TODAY.isoformat() or budget[0] <= 0:
        return ent.get("items", [])
    budget[0] -= 1
    o = _other_list()["by_id"].get(term)
    words = (o.get("q") if o else None) or [term]
    q = ('"%s"' % words[0]) if len(words) == 1 else "(" + " OR ".join('"%s"' % w for w in words) + ")"
    try:
        arts = gdelt(q + " (mining OR mine OR smelter OR refinery OR export OR supply OR price)", span="7d")
        items = [{"t": a.get("title"), "u": a.get("url"), "s": a.get("domain"), "d": "%s-%s-%s" % (a.get("seendate", "")[:4], a.get("seendate", "")[4:6], a.get("seendate", "")[6:8])} for a in arts if a.get("title") and a.get("url")][:12]
        c[term] = {"d": TODAY.isoformat(), "items": items, "first": ent.get("first") or TODAY.isoformat(),
                   "hit": TODAY.isoformat() if items else ent.get("hit")}
        time.sleep(6)   # the news index allows one question every few seconds
        return items
    except Exception as ex:
        log("mail      other mineral '%s': %s" % (term, str(ex)[:80]))
        return ent.get("items", [])

# ---- the paid data pack: alerts for the sites of a client's minerals, and the weekly CSV with the history behind them

def _site_events():
    """Unusual states at the sites right now, from the daily heat (FIRMS) and SO2 files: {"<site>|<kind>": event}.
    quiet: no heat detected for 7 days after at least 4 hot days in the 14 before; flare: hot on 2+ of the last 7
    days after none in the 14 before; so2: the first reading above 2 DU in 30 days, within the last week."""
    hs = (current("live-data/live/hotspots.json") or {}).get("sites") or {}
    so_file = current("live-data/live/so2.json") or {}
    so, rad = so_file.get("sites") or {}, so_file.get("radiusKm") or 50
    ev = {}
    for s in CFG["sites"]:
        sid, nm = s.get("id"), s.get("name") or s.get("id")
        bd = (hs.get(sid) or {}).get("byDay") or {}
        days = sorted(bd)
        if len(days) >= 14:
            hot = lambda d: (bd[d].get("n") or bd[d].get("px") or 0) > 0
            last7 = sum(1 for d in days[-7:] if hot(d))
            prev = days[-21:-7]
            before = sum(1 for d in prev if hot(d))
            if last7 == 0 and before >= 4:
                ev[sid + "|quiet"] = {"sid": sid, "m": s.get("m"), "kind": "quiet",
                                      "en": "%s: no heat detected for 7 days, after %d hot days in the %d days before. A stoppage, or simply clouds." % (nm, before, len(prev)),
                                      "cs": "%s: 7 dní bez tepelné anomálie, předtím anomálie v %d %s %d dní. Odstávka, nebo jen oblačnost." % (nm, before, _cs_z(len(prev)), len(prev))}
            elif last7 >= 2 and before == 0:
                ev[sid + "|flare"] = {"sid": sid, "m": s.get("m"), "kind": "flare",
                                      "en": "%s: heat detected on %d of the last 7 days, none in the %d days before. A start-up or a ramp-up." % (nm, last7, len(prev)),
                                      "cs": "%s: tepelná anomálie %d× za posledních 7 dní, předtím %d dní žádná. Najíždění, nebo zvýšení výroby." % (nm, last7, len(prev))}
        ser = sorted((x.get("d"), x.get("near")) for x in ((so.get(sid) or {}).get("series") or [])
                     if x.get("d") and isinstance(x.get("near"), (int, float)))
        if len(ser) >= 2:
            d_last, v_last = ser[-1]
            try:
                age = (TODAY - dt.date.fromisoformat(d_last)).days
                earlier = [v for d, v in ser[:-1] if (dt.date.fromisoformat(d_last) - dt.date.fromisoformat(d)).days <= 30]
            except ValueError:
                continue
            if v_last > 2 and age <= 7 and earlier and max(earlier) <= 2:
                ev[sid + "|so2"] = {"sid": sid, "m": s.get("m"), "kind": "so2",
                                    "en": "%s: sulphur dioxide %.1f DU within %d km on %s, the first reading above 2 DU in 30 days. The smelter may be working harder." % (nm, v_last, rad, _day(d_last, False)),
                                    "cs": "%s: oxid siřičitý %s DU do %d km dne %s, první hodnota nad 2 DU za 30 dní. Huť možná jede naplno." % (nm, ("%.1f" % v_last).replace(".", ","), rad, _day(d_last, True))}
    return ev


def _site_lines(ev, mins, cs):
    """The Monday edition's "Your sites" section: what is unusual now at the sites of these minerals."""
    mine = [v for v in ev.values() if not mins or v.get("m") in mins]
    if mine:
        return [_esc(v["cs" if cs else "en"]) for v in mine][:8]
    n = sum(1 for s in CFG["sites"] if not mins or s.get("m") in mins)
    return [_esc(("Žádná neobvyklá změna u %d lokalit vašich surovin." % n) if cs else ("No unusual change at the %d sites for your minerals." % n))]


_LIVE = {}

def _live_files():
    """trade.json, hotspots.json and so2.json as the website serves them, fetched once per run for all clients."""
    if not _LIVE:
        _LIVE["trade"] = (current("live-data/live/trade.json") or {}).get("materials") or {}
        _LIVE["hs"] = current("live-data/live/hotspots.json") or {}
        _LIVE["so"] = current("live-data/live/so2.json") or {}
    return _LIVE["trade"], _LIVE["hs"], _LIVE["so"]


def _data_csv(mins):
    """The weekly data file for a paying client: monthly EU imports, daily heat and SO2 at their minerals' sites."""
    trade, hs_file, so_file = _live_files()
    hs, so = hs_file.get("sites") or {}, so_file.get("sites") or {}
    hs_src, so_src = hs_file.get("source") or "NASA FIRMS", so_file.get("source") or "NOAA-20 OMPS"
    ms = [m for m in (mins or list(MAT_NAME)) if m in MAT_NAME]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["section", "mineral", "item", "date", "metric", "value", "unit", "source"])
    for m in ms:
        for r in trade.get(m) or []:
            mo = r.get("monthly") or {}
            f, cn, ex = mo.get("from"), mo.get("cn") or [], mo.get("ext") or []
            if not f:
                continue
            y0, m0 = int(f[:4]), int(f[5:7])
            item = "%s (CN %s)" % (r.get("label") or "", r.get("code") or "")
            for i in range(min(len(cn), len(ex))):
                k = "%d-%02d" % (y0 + (m0 - 1 + i) // 12, (m0 - 1 + i) % 12 + 1)
                w.writerow(["eu_imports", MAT_NAME[m][0], item, k, "extra_eu_import_value", ex[i], "EUR", "Eurostat Comext"])
                w.writerow(["eu_imports", MAT_NAME[m][0], item, k, "from_china_value", cn[i], "EUR", "Eurostat Comext"])
                if ex[i]:
                    w.writerow(["eu_imports", MAT_NAME[m][0], item, k, "china_share", round(100.0 * cn[i] / ex[i], 1), "%", "Eurostat Comext"])
    for s in CFG["sites"]:
        if s.get("m") not in ms:
            continue
        for d, x in sorted(((hs.get(s["id"]) or {}).get("byDay") or {}).items()):
            w.writerow(["site_heat", MAT_NAME[s["m"]][0], s.get("name"), d, "hot_pixels", x.get("n", x.get("px", 0)), "count", hs_src])
            if "frp" in x:
                w.writerow(["site_heat", MAT_NAME[s["m"]][0], s.get("name"), d, "fire_radiative_power", x["frp"], "MW", hs_src])
        for x in sorted(((so.get(s["id"]) or {}).get("series") or []), key=lambda x: x.get("d") or ""):
            if isinstance(x.get("near"), (int, float)):
                w.writerow(["site_so2", MAT_NAME[s["m"]][0], s.get("name"), x.get("d"), "so2_within_%dkm" % (so_file.get("radiusKm") or 50), x["near"], "DU", so_src])
    return "\ufeff" + buf.getvalue()   # the BOM makes Excel read the accents right


def _data_files(mins, cs, week):
    """The paid Monday edition's attachments: the branded Excel workbook (oreorbit_xlsx.py) and the plain CSV.
    If the workbook fails (or XlsxWriter is missing), the client still gets the CSV."""
    text = _data_csv(mins)
    att = []
    try:
        import oreorbit_pages as _P
        import oreorbit_xlsx as _X
        trade, hs_file, so_file = _live_files()
        try:
            dep = _P.dependency_series(current("live-data/live/trade.json"))
        except Exception:
            dep = None
        att.append(("oreorbit-data-%s.xlsx" % week, _X.build(trade, hs_file, so_file, CFG["sites"], mins, "cs" if cs else "en", week, text,
                                                           MAT_NAME, TRADE_CS, _P.CC_EN, _P.CC_CS, dep=dep)))
    except Exception as ex:
        log("mail      Excel file for one client failed, sending the CSV only: %s" % str(ex)[:100])
    att.append(("oreorbit-data-%s.csv" % week, text))
    return att


MANAGE = "https://bohemiadefense.com/atlas/manage.php"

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


def _kind(subj):
    s = subj.lower()
    return "sample" if ("sample" in s or "ukázka" in s) else "welcome" if ("welcome" in s or "vítejte" in s) else "edition" if ("edition" in s or "vydání" in s) else "alert" if ("alert" in s or "upozornění" in s or "reminder" in s or "připomínka" in s) else "report" if "delivery" in s else "brief"

def _deliv(state, to, subj, ok, err="", kind=None):
    lg = state.setdefault("log", [])
    lg.append({"d": iso(), "e": (to or "").lower(), "k": kind or _kind(subj), "ok": 1 if ok else 0, **({"err": err} if err else {})})
    del lg[:-1500]

def _link(url, txt):
    return '<a href="%s" style="color:%s">%s</a>' % (_esc(url), _GREEN, _esc(txt))


def _two(left, right, rw=110):
    """A row with text on the left and a number + bar on the right (a table, so mail apps keep it side by side)."""
    return ('<table role="presentation" width="100%%" cellpadding="0" cellspacing="0"><tr><td valign="top" style="font:15px/1.5 %s;color:%s;padding-right:10px">%s</td>'
            '<td valign="top" align="right" width="%d" style="width:%dpx;white-space:nowrap">%s</td></tr></table>') % (_FONT, _INK, left, rw, rw, right)


def _thin(w, cs):
    if w <= 3:
        return ""
    return (" · delší okno (%d %s), malý objem obchodu" % (w, _cs_pl(w, "měsíc", "měsíce", "měsíců"))) if cs else (" · %d-month window, thin trade" % w)


def _dl_row(d, mins, cs):
    left = (dt.date.fromisoformat(d["date"]) - TODAY).days
    return '%s %s<br><b>%s</b> · %s' % (_pill(left, cs), _chips(d.get("materials"), mins), _esc(_day(d["date"], cs)), _esc((cs and d.get("title_cs")) or d.get("title")))


def _river_names(rv, cs):
    """"Rhine and Elbe" / "Rýn a Labe": the rivers with a gauge, each once."""
    n = []
    for r in rv:
        x = ((r.get("river_cs") if cs else r.get("river")) or "").strip()
        if x and x not in n:
            n.append(x)
    if len(n) <= 1:
        return "".join(n)
    return ", ".join(n[:-1]) + (" a " if cs else " and ") + n[-1]


def _short_day(iso, cs):
    """"1 Jan" / "1. 1.": a date inside a list, where the year is clear from the countdown next to it."""
    d = dt.date.fromisoformat(str(iso)[:10])
    return ("%d. %d." % (d.day, d.month)) if cs else ("%d %s" % (d.day, MONTH_EN[d.month - 1][:3]))


def _window(month, cs):
    """"July to September 2026" / "červenec až září 2026": the three months behind the import shares."""
    y, mo = int(str(month)[:4]), int(str(month)[5:7])
    a = (mo - 3) % 12
    nom = ["leden", "únor", "březen", "duben", "květen", "červen", "červenec", "srpen", "září", "říjen", "listopad", "prosinec"]
    first = (nom[a] if cs else MONTH_EN[a]) + ("" if mo >= 3 else " %d" % (y - 1))
    return ("%s až %s %d" if cs else "%s to %s %d") % (first, nom[mo - 1] if cs else MONTH_EN[mo - 1], y)


def _lower_name(m, cs):
    return MAT_NAME[m][1 if cs else 0].lower()


_CS_OF = {"ree": "vzácných zemin", "ti": "titanu", "w": "wolframu", "sb": "antimonu", "mg": "hořčíku", "mn": "manganu",
          "ga": "gallia", "ge": "germania", "li": "lithia", "co": "kobaltu", "ni": "niklu", "gr": "grafitu"}


# ---- the site of the week: a dated satellite picture of a real mine or plant. Only places where the works are easy to
# see at phone width are listed (checked by eye, December 2026); a cloudy or old picture is never shown.
MAIL_SITES = ["mountain-pass", "mutanda", "greenbushes", "bayan-obo", "terrafame", "mount-weld", "panzhihua", "irshansk"]
_ENDS_IN = {"ree": ("Rare earths end up in magnets for drone motors and missile fins.", "Vzácné zeminy končí v magnetech pro motory dronů a kormidla raket."),
            "li": ("Lithium ends up in batteries for drones and soldiers' equipment.", "Lithium končí v bateriích pro drony a výstroj vojáků."),
            "co": ("Cobalt ends up in jet engines and in magnets for missiles.", "Kobalt končí v proudových motorech a v magnetech pro rakety."),
            "ni": ("Nickel ends up in jet engines and armour steel.", "Nikl končí v proudových motorech a pancéřové oceli."),
            "ti": ("Titanium ends up in airframes, jet engines and armour.", "Titan končí v dracích letadel, proudových motorech a pancířích.")}


# Pictures made for emails, by name ("art:<hash>.jpg" -> bytes). The send loop attaches the ones a message uses.
ART = {}
_ART_OFF = []      # filled when the picture tool cannot be set up: then this run sends text only


def _art(key, draw, ext="jpg"):
    """Draw a picture with mail_art and return its src, or "" when it cannot be drawn: a picture never stops an email."""
    if _ART_OFF:
        return ""
    try:
        need_pillow()
        import mail_art
    except Exception as ex:
        _ART_OFF.append(1)
        log("mail      no pictures this run: %s" % str(ex)[:100])
        return ""
    try:
        data = draw(mail_art)
        name = "art:%s.%s" % (hashlib.sha1(data).hexdigest()[:16], ext)
        ART[name] = data
        return name
    except Exception as ex:
        log("mail      picture %s not drawn: %s" % (key, str(ex)[:100]))
        return ""


def _img(src, alt, width=600):
    return '<img src="%s" width="%d" alt="%s" style="display:block;width:100%%;max-width:%dpx;height:auto;border:0;color:#5d656a;font:14px %s">' % (src, width, _esc(alt), width, _FONT)


_JPG = {}


def _site_jpg(s):
    if s["path"] not in _JPG:
        _JPG[s["path"]] = http(BASE + s["path"], timeout=40)
    return _JPG[s["path"]]


def _coords(s, cs):
    """"28.86° J  122.55° V" in Czech (S is north there), "28.86° S  122.55° E" in English."""
    if s.get("lat") is None or s.get("lng") is None:
        return ""
    ns = (("S", "J") if cs else ("N", "S"))[s["lat"] < 0]
    ew = (("V", "Z") if cs else ("E", "W"))[s["lng"] < 0]
    return "%.2f° %s  %.2f° %s" % (abs(s["lat"]), ns, abs(s["lng"]), ew)


def _place(s, cs):
    import minerals_cs as C
    return "%s, %s" % (s["name"], C.COUNTRY.get(s["country"], s["country"]) if cs else s["country"])


def _credit(s, cs):
    """The caption under a picture: where, when, and the licence credit."""
    return '<tr><td style="padding:10px 24px 0;font:13px/1.7 %s;color:#5d656a">%s, %s. Contains modified Copernicus Sentinel data %s</td></tr>' % (
        _MONO, _esc(_place(s, cs)), _esc(_day(s["date"], cs)), s["date"][:4])


def _hero(big, unit, alt, s=None, cs=False):
    """A full-width row with one huge figure, over the site's picture when there is one. Falls back to large text."""
    src = ""
    if s:
        src = _art("hero", lambda M: M.hero(_site_jpg(s), big, unit, _coords(s, cs), "%s · %s" % (s["name"], _day(s["date"], cs))))
    credit = _credit(s, cs) if src else ""
    if not src:
        src = _art("hero", lambda M: M.hero(None, big, unit))
    if not src:
        return '<tr><td style="padding:10px 24px 0;font:300 80px/1 %s;color:#0b0d0e">%s <span style="font-size:28px">%s</span></td></tr>' % (_HEAD, _esc(big), _esc(unit))
    return '<tr><td style="padding:0;line-height:0">%s</td></tr>%s' % (_img(src, "%s %s: %s" % (big, unit, alt)), credit)


def _site_pics():
    """{site id: {path, date, name, country, stage, m}} for the listed sites with a clear picture under 75 days old."""
    try:
        im = (current("data/imagery.json") or {}).get("sites") or {}
        meta = {x["id"]: x for x in CFG["sites"]}
        out = {}
        for sid, r in im.items():
            s = meta.get(sid)
            if not s or not r.get("now") or not r.get("nowDate"):
                continue
            if (r.get("nowClearPct") is not None and r["nowClearPct"] < 94) or (TODAY - dt.date.fromisoformat(r["nowDate"])).days > 75:
                continue
            out[sid] = {"path": r["now"], "date": r["nowDate"], "lat": s.get("lat"), "lng": s.get("lng"), "name": s.get("name") or sid, "country": s.get("country") or "", "stage": s.get("stage") or "", "m": s.get("m")}
        return out
    except Exception as ex:
        log("mail      no site pictures: %s" % str(ex)[:80])
        return {}


def _pick_site(pics, mins, week, prefer=None):
    """This week's site among the listed ones for these minerals: one of the mineral `prefer` when there is one, a
    different one each week; None when there is none."""
    pool = [k for k in MAIL_SITES if k in pics and pics[k]["m"] in mins and pics[k]["m"] in _ENDS_IN]
    pool = [k for k in pool if pics[k]["m"] == prefer] or pool
    return pics[pool[dt.date.fromisoformat(week).isocalendar()[1] % len(pool)]] if pool else None


def _picture(s, cs, status=""):
    """A site seen from orbit, edge to edge, then its name and what its mineral ends up in. Body rows are inset by 24px,
    so the picture sits in a table that reaches back out. Without the picture the words still stand."""
    src = _art("site", lambda M: M.site(_site_jpg(s), _coords(s, cs), _day(s["date"], cs)))
    mname = MAT_NAME[s["m"]][1 if cs else 0] if s["m"] in MAT_NAME else ""
    ends = _ENDS_IN.get(s["m"])
    img = ('<tr><td style="padding:36px 0 0;line-height:0">%s</td></tr>' % _img(src, "%s · %s" % (_place(s, cs), mname), 552)) if src else ""
    out = img + '<tr><td style="padding:%s 0 0;font:300 24px/1.2 %s;color:%s">%s</td></tr>' % ("18px" if src else "36px", _HEAD, _INK, _esc(_place(s, cs) + "."))
    if ends:
        out += '<tr><td style="padding:8px 0 0;font:16px/1.55 %s;color:#2b3135">%s</td></tr>' % (_FONT, _esc(ends[1 if cs else 0]))
    if status:
        out += '<tr><td style="padding:6px 0 0;font:15px/1.55 %s;color:%s">%s</td></tr>' % (_FONT, _GREEN, _esc(status))
    if src:
        out += '<tr><td style="padding:10px 0 0;font:13px %s;color:#5d656a">Contains modified Copernicus Sentinel data %s</td></tr>' % (_MONO, s["date"][:4])
    return out


def _site_row(s, cs):
    """A site seen from orbit, edge to edge under the header, with its credit line. "" when it cannot be drawn."""
    src = _art("siterow", lambda M: M.site(_site_jpg(s), _coords(s, cs), "%s · %s" % (s["name"], _day(s["date"], cs))))
    return ('<tr><td style="padding:0;line-height:0">%s</td></tr>%s' % (_img(src, _place(s, cs)), _credit(s, cs))) if src else ""


def _top_site(mins, week, cs, prefer=None, strict=False):
    """The site picture for a message with no figure of its own: one of the reader's minerals when it has a picture, else any."""
    try:
        pics = _site_pics()
        every = [m for m, _s, _c in MAIL_COL]
        if strict:      # a picture of another mineral's site under this alert would mislead: only this mineral's own
            return _pick_site(pics, [prefer], week, prefer) if prefer else None
        return _pick_site(pics, [m for m in (mins or []) if m in MAT_NAME] or every, week, prefer) or _pick_site(pics, every, week)
    except Exception as ex:
        log("mail      no site picture: %s" % str(ex)[:80])
        return None


def _signoff(cs, text):
    """The line from David under a message: his portrait, one sentence, his name. Without the picture the words still stand."""
    src = _art("david", lambda M: M.portrait(), "jpg")
    face = ('<td width="68" valign="top" style="padding-right:16px;line-height:0"><img src="%s" width="52" height="52" alt="David Madali" style="display:block;border:0"></td>' % src) if src else ""
    return ('<tr><td style="padding:40px 0 0"><table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>%s'
            '<td valign="top" style="font:15px/1.55 %s;color:%s">%s<br><b style="font-weight:500">David Madali</b> <span style="color:%s">· %s</span></td></tr></table></td></tr>'
            % (face, _FONT, _INK, _esc(text), _MUTE, "zakladatel OreOrbit" if cs else "founder of OreOrbit"))


def _new_year(cs, wk):
    """One greeting row in the Monday emails of 28 December 2026, free and paid. Any other week gets nothing."""
    if wk != "2026-12-28":
        return ""
    return _mrow("PF 2027. Přeji vám klidný rok, plné sklady a\u00a0dodávky bez překvapení." if cs else
                 "Happy New Year. I wish you a calm 2027, full warehouses and deliveries without surprises.")


def _inline_pictures(html):
    """Put the pictures a message uses into the message itself. Returns (html, [(cid, subtype, bytes)])."""
    parts = []
    for name in dict.fromkeys(re.findall(r'src="(art:[0-9a-f]+\.(?:jpg|png))"', html)):
        if name in ART:
            cid = "p%d.%s@oreorbit" % (len(parts) + 1, name[4:20])
            html = html.replace('src="%s"' % name, 'src="cid:%s"' % cid)
            parts.append((cid, "png" if name.endswith("png") else "jpeg", ART[name]))
    return html, parts


def _hundred(ser, mins, week, cs, have=None):
    """The number of the week: one import share told as money. A different mineral of the reader's each week, taken from
    those where China supplies at least a fifth (all of them when none does) and the three-month window is full.
    Returns (mineral, headline, explanation) or None."""
    last = ser[-1] if ser else None
    if not last:
        return None
    full = [m for m in mins if _share(last, m) is not None and int(((last.get("win") or {}).get(m)) or 3) <= 3]
    pool = [m for m in full if _share(last, m) >= 0.2] or full
    # the number and the picture under it tell one story: prefer minerals that have a picture this week (same rule in the atlas, `.one`)
    pool = [m for m in pool if have and m in have] or pool
    if not pool:
        return None
    m = pool[dt.date.fromisoformat(week).isocalendar()[1] % len(pool)]
    v = round(_share(last, m) * 100)
    ya = next((x for x in ser if x.get("month") == "%d%s" % (int(last["month"][:4]) - 1, last["month"][4:])), None)
    b = _share(ya, m) if ya else None
    q = _share(ser[-4], m) if len(ser) >= 4 else None       # three months earlier: the change the reader should hear first
    qd = (v - round(q * 100)) if q is not None else None
    if cs:
        head = "Z každých 100 € dovozu %s ze zemí mimo EU je %d € z Číny." % (_CS_OF.get(m, _lower_name(m, True)), v)
        text = "Dovoz do EU podle hodnoty, %s." % _window(last["month"], True)
        if qd is not None:
            text += (" Před třemi měsíci to bylo %d €." % round(q * 100)) if abs(qd) >= 2 else " Za poslední tři měsíce beze změny."
        if b is not None and (q is None or abs(round(b * 100) - round(q * 100)) >= 3):
            text += " O rok dříve to bylo %d €." % round(b * 100)
    else:
        head = "Of every €100 of %s the EU imports from outside, €%d comes from China." % (_lower_name(m, False), v)
        text = "EU imports by value, %s." % _window(last["month"], False)
        if qd is not None:
            text += (" Three months earlier it was €%d." % round(q * 100)) if abs(qd) >= 2 else " No change in the last three months."
        if b is not None and (q is None or abs(round(b * 100) - round(q * 100)) >= 3):
            text += " A year earlier it was €%d." % round(b * 100)
    return m, head, text


def _mline(m, v, cs, arrow=""):
    """One mineral on one line: chip, name, bar, share."""
    right = ('<table role="presentation" cellpadding="0" cellspacing="0" align="right"><tr><td style="padding-right:10px">%s</td><td align="right" style="min-width:64px;white-space:nowrap;font:600 15px %s;color:%s">%s%s</td></tr></table>'
             % (_mbar(v * 100, 70).replace("margin-top:6px", "margin:0"), _FONT, _INK, _pct(round(v * 100), cs), arrow)) if v is not None else ""
    return ('<tr><td style="padding:8px 0;border-top:1px solid %s"><table role="presentation" width="100%%" cellpadding="0" cellspacing="0"><tr><td style="font:15px/1.4 %s;color:%s">%s%s</td>'
            '<td align="right">%s</td></tr></table></td></tr>') % (_LINE, _FONT, _INK, _chip(m), _esc(MAT_NAME[m][1 if cs else 0]), right)


def _dline(d, cs):
    """One deadline on one line: countdown, date, what happens."""
    left = (dt.date.fromisoformat(d["date"]) - TODAY).days
    return '%s &nbsp;<b>%s</b> · %s' % (_pill(left, cs), _esc(_short_day(d["date"], cs)), _esc(((cs and d.get("title_cs")) or d.get("title") or "").rstrip(".")))


def _point(x, mins, cs):
    ch = _chips(x.get("materials"), mins)
    src = (" " + _link(x["url"], (cs and x.get("source_cs")) or x.get("source") or ("Zdroj" if cs else "Source"))) if str(x.get("url", "")).startswith("https://") else ""
    return _mrow((ch + "<br>" if ch else "") + ("EN · " if cs and x.get("text_cs") in (None, "", x.get("text")) else "") + _esc((cs and x.get("text_cs")) or x.get("text")) + src)


def _points(latest, dl_shown, mins, n):
    """The week's points for these minerals, those about a mineral first, without repeating a deadline listed below."""
    titles = [str(d.get(k) or "").rstrip(".").lower()[:40] for d in dl_shown for k in ("title", "title_cs") if d.get(k)]
    pts = [x for x in (latest.get("points") or []) if _mins_ok(x.get("materials"), mins)
           and not any(t and t in (str(x.get("text") or "") + " " + str(x.get("text_cs") or "")).lower() for t in titles)]
    return sorted(pts, key=lambda x: not x.get("materials"))[:n]


def _date_block(d, cs):
    """One date, large: the days left, then what happens."""
    left = (dt.date.fromisoformat(d["date"]) - TODAY).days
    return ('<tr><td style="padding:12px 0;border-top:1px solid %s"><div style="font:300 40px/1.05 %s;color:#0b0d0e">%s</div>'
            '<div style="margin-top:6px;font:15px/1.5 %s;color:%s">%s <span style="color:%s;white-space:nowrap">%s.</span></div></td></tr>') % (
        _LINE, _HEAD, _esc(_cap(_in_days(left, cs))), _FONT, _INK, _esc(((cs and d.get("title_cs")) or d.get("title") or "").rstrip(".") + "."), _MUTE, _esc(_day(d["date"], cs)))


def _outlet(url):
    """The site a link goes to, without www."""
    m = re.match(r"https?://(?:www\.)?([^/?#]+)", str(url or ""))
    return m.group(1) if m and "bohemiadefense.com" not in m.group(1) else ""


def _line(chips, text, url, cs, source="", en=False):
    """A piece of news on one line: its minerals, the headline as the link. en: a headline left in English inside a Czech mail."""
    t = '<a href="%s" style="color:%s">%s</a>' % (_esc(url), _INK, _esc(text)) if str(url or "").startswith("http") else _esc(text)
    if en and cs:
        t += ' <span style="font-size:13px;color:%s;white-space:nowrap">(anglicky)</span>' % _MUTE
    if source:
        # a bare domain would be auto-linked in blue by Gmail on iPhone: make it our own link with our colour
        t += ' <span style="font-size:13px;white-space:nowrap"><a href="%s" style="color:%s;text-decoration:none">%s</a></span>' % (_esc(url), _MUTE, _esc(source))
    return _mrow(chips + t)


def _forward(subject, text, cs):
    """A few sentences ready to pass on, on a light sheet, with a button that opens them in a new email."""
    import urllib.parse as up
    href = "mailto:?subject=%s&body=%s" % (up.quote(subject), up.quote(text + ("\n\nZdroj: OreOrbit, bohemiadefense.com/atlas" if cs else "\n\nSource: OreOrbit, bohemiadefense.com/atlas")))
    return ('<tr><td style="padding:40px 0 0"><table role="presentation" width="100%%" cellpadding="0" cellspacing="0" border="0" style="border:1px solid #8a9096">'
            '<tr><td style="padding:22px 22px 24px"><div style="font:13px %s;opacity:.75">%s</div>'
            '<div style="margin-top:10px;font:17px/1.55 %s">%s</div>'
            '<div style="margin-top:18px">%s</div>'
            '</td></tr></table></td></tr>') % (_MONO, _esc("Text pro vedení firmy" if cs else "Ready to forward to your management"),
                                              _FONT, _esc(text), _button(href, "Přeposlat" if cs else "Forward"))


def _more(url, label):
    return '<tr><td style="padding:10px 0 0;font:14px %s">%s</td></tr>' % (_FONT, _link(url, label))


def _figure_html(n, unit, colour, before=""):
    """The number of the week as plain text and a hundred squares as table cells, so every mail app repaints it for its light or dark mode."""
    rows = ""
    for r in range(5):
        rows += "<tr>" + "".join('<td width="5%%" height="14" bgcolor="%s" style="background:%s;font-size:0;line-height:0">&nbsp;</td>' % ((colour if r * 20 + c < n else "#c9cdc6",) * 2) for c in range(20)) + "</tr>"
    return ('<tr><td style="padding:10px 24px 0;font:200 110px/1 %s;color:%s">%s%d<span style="font-size:30px;font-weight:300"> %s</span></td></tr>'
            '<tr><td style="padding:18px 24px 0"><table role="presentation" width="100%%" cellpadding="0" cellspacing="3" border="0">%s</table></td></tr>') % (_HEAD, _INK, before, n, unit, rows)


def _mail_free(sb, latest, dls, ser, ref, unsub_url, pics=None):
    """The free Monday brief, under a minute: one number (the headline), one place seen from orbit, one date, and one
    piece of news when there is one."""
    cs = sb.get("lang") == "cs"
    mins = [m for m in (sb.get("minerals") or []) if m in MAT_NAME]
    show = mins or [m for m, s, c in MAIL_COL]
    wk = latest["week"]
    atlas = BASE + ("?lang=cs" if cs else "")
    have = {pics[k]["m"] for k in MAIL_SITES if k in (pics or {}) and pics[k]["m"] in _ENDS_IN}
    num = _hundred(ser, show, wk, cs, have)
    dl = [d for d in dls if _mins_ok(d.get("materials"), mins)][:1]
    body = ""
    every = [m for m, s, c in MAIL_COL]
    site = _pick_site(pics or {}, show, wk, num[0] if num else None) or (None if mins else _pick_site(pics or {}, every, wk))
    if site:
        body += _picture(site, cs)
    if dl:
        body += _mhead("Co se blíží" if cs else "What is coming") + _date_block(dl[0], cs)
    body += _mrow(("Která surovina vás zajímá nejvíc? Odpovězte jedním slovem, každou odpověď čtu osobně." if cs else
                   "Which mineral matters most to you? Reply with one word. I read every reply."))
    if PAID_OFFERS and dt.date.fromisoformat(wk).day <= 7:      # the paid offer once a month, never every week
        body += _mbox(_link(atlas + "#teams", "Monitoring: stejné suroviny, ale dozvíte se to ten den a víte, co udělat." if cs else
                            "Monitoring: the same minerals, but you hear the same day and know what to do."), soft=True)
    kicker = ("Pondělí · " if cs else "Monday · ") + _day(wk, cs)
    hero = ""
    if num:
        title, lede = num[1], num[2]
        share = round(_share(ser[-1], num[0]) * 100)
        hero = _figure_html(share, "€" if cs else "", _CLR[num[0]], "" if cs else "€")
        subj = "%s · %s" % (title.rstrip("."), _short_day(wk, cs))
    else:
        title = "Váš týden v kritických surovinách." if cs else "Your week in critical minerals."
        lede = ""
        subj = ("OreOrbit · pondělní přehled · " if cs else "OreOrbit · Monday brief · ") + _day(wk, cs)
    pre = " · ".join(((cs and d.get("title_cs")) or d.get("title") or "").rstrip(".") for d in dl) or lede
    body += _new_year(cs, wk)
    body += _signoff(cs, "Chybí vám surovina, nebo něco nesedí? Stačí odpovědět." if cs else "Missing a mineral, or something off? Just reply.")
    return subj, _mail_html(cs, kicker, title, lede, [], unsub_url, body=body, pre=pre, hero=hero)


def _mail_paid(sb, latest, dls, ser, ref, news, sev, state, pbudget, unsub_url, pics=None, sample=False):
    """The paid Monday edition: the one thing that matters in the headline, what to do about it, then the numbers, dates
    and news in short form. The detail is in the attached file. Returns (subject, html, attachments)."""
    cs = sb.get("lang") == "cs"
    mins = [m for m in (sb.get("minerals") or []) if m in MAT_NAME] or [m for m, s, c in MAIL_COL]
    wk = latest["week"]
    att = []
    if not sample:
        try:
            att = _data_files(mins, cs, wk)
        except Exception as ex:
            log("mail      data file for one client failed: %s" % str(ex)[:100]); att = []
    last = ser[-1] if ser else None
    prev = ser[-4] if len(ser) >= 4 else None
    sh = {m: _share(last, m) for m in mins}
    mv = _moves(last, prev, mins)
    dpp = {m: d for m, (d, ok) in mv.items()}
    sure = {m for m, (d, ok) in mv.items() if ok}           # the tonnes share moved the same way: a real shift in supply
    mydl = [d for d in dls if _mins_ok(d.get("materials"), mins)]
    left_of = lambda d: (dt.date.fromisoformat(d["date"]) - TODAY).days
    affects = lambda d: [m for m in mins if m in (d.get("materials") or [])] or [m for m in (d.get("materials") or []) if m in MAT_NAME]
    mine_ev = [v for v in sev.values() if v.get("m") in mins]
    nsites = sum(1 for s in CFG["sites"] if s.get("m") in mins)
    rv = (current("live-data/live/hazards.json") or {}).get("rivers") or []
    rv_bad = [r for r in rv if r.get("state") in ("low", "high")]
    # the biggest move in a share, told in a sentence that says whether the tonnes agree
    move = None
    if dpp:
        m = max(dpp, key=lambda k: abs(dpp[k]))
        if abs(dpp[m]) >= 5:
            up, ok = dpp[m] > 0, mv[m][1]
            now, was = round(sh[m] * 100), round(sh[m] * 100) - dpp[m]
            if cs:
                t = "<b>%s</b>: ze 100 € dovozu ze zemí mimo EU bylo před třemi měsíci z Číny %d €, teď %d €." % (_esc(MAT_NAME[m][1]), was, now)
                t += "" if ok else (" Podle tun se ale tolik nezměnilo: spíš ceny nebo jedna dodávka." if ok is False else " Data v tunách nejsou úplná.")
            else:
                t = "<b>%s</b>: of every €100 imported from outside the EU, €%d came from China three months ago, now €%d." % (_esc(MAT_NAME[m][0]), was, now)
                t += "" if ok else (" The tonnes did not move the same way: more likely prices or a single delivery." if ok is False else " Tonnage data is incomplete.")
            move = (m, up, t)
    # headline: the nearest deadline within 45 days, else a real shift, else a site, else say that it is quiet
    soon = mydl[0] if mydl and left_of(mydl[0]) <= 45 else None
    dtitle = lambda d: ((cs and d.get("title_cs")) or d.get("title") or "").rstrip(".")
    if soon:
        title = "%s · %s." % (_cap(_in_days(left_of(soon), cs)), dtitle(soon))
        lede = ("Termín: %s. Týká se vašich surovin: %s." if cs else "The date is %s. It reaches you through %s.") % (
            _day(soon["date"], cs), _names_gen(affects(soon)) if cs else _names(affects(soon), cs).lower())
    elif move and move[0] in sure:
        m, up, _t = move
        title = ("%s: podíl Číny na dovozu %s." % (MAT_NAME[m][1], "roste" if up else "klesá")) if cs else ("%s: China's share of imports is %s." % (MAT_NAME[m][0], "rising" if up else "falling"))
        lede = re.sub(r"<[^>]+>", "", _t)
    elif mine_ev:
        title = "Neobvyklý signál u jedné z vašich lokalit." if cs else "Something unusual at one of your sites."
        lede = mine_ev[0]["cs" if cs else "en"]
    else:
        title = "Během 45 dnů vás nečeká žádný termín a u vašich lokalit se neděje nic neobvyklého." if cs else "No deadline within 45 days, nothing unusual at your sites."
        lede = ""
    # what to do
    todo = []
    if soon:
        todo.append("Spočítejte, na kolik týdnů vám vystačí zásoby (%s)." % _names(affects(soon), cs).lower() if cs else
                    "Count how many weeks your stock of %s covers." % _names(affects(soon), cs).lower())
        todo.append("Zeptejte se dodavatele, jestli se ho termín týká a co kvůli němu dělá." if cs else "Ask your supplier whether the date affects them and what they are doing about it.")
    if move and move[1] and move[0] in sure:
        todo.append(("Zeptejte se dodavatele, odkud přesně pochází materiál (%s)." if cs else "Ask where exactly your %s comes from.") % _lower_name(move[0], cs))
    high = sorted([m for m in mins if sh[m] is not None and sh[m] >= 0.5], key=lambda m: -sh[m])
    if high and len(todo) < 3:
        todo.append(("Druhý zdroj mimo Čínu hledejte hlavně u těchto surovin: %s." if cs else "A second source outside China matters most for %s.") % _names(high[:3], cs).lower())
    site = _pick_site(pics or {}, mins, wk)
    # the figure on top: days to the deadline, or the share that moved; a quiet week shows the site alone
    hero, h1, sub_ = "", title, lede
    if soon:
        n_ = left_of(soon)
        unit = _cs_pl(n_, "den", "dny", "dní") if cs else ("day" if n_ == 1 else "days")
        hero = _hero(str(n_), unit, dtitle(soon), site, cs)
        h1, sub_ = dtitle(soon) + ".", lede
    elif move and move[0] in sure:
        hero = _hero("%d" % round(sh[move[0]] * 100), "% z Číny" if cs else "% from China", title, site, cs)
    body = ""
    if sample:
        body += _mbox(("<b>Ukázka.</b> Takhle by vypadalo pondělní vydání Monitoringu pro vaše suroviny, s daty z tohoto týdne." if cs else
                       "<b>A sample.</b> This is what the Monitoring Monday edition would look like for your minerals, with this week's data."), soft=True)
    if todo:
        body += _mhead("Co udělat tento týden" if cs else "What to do this week")
        body += "".join('<tr><td style="padding:6px 0"><table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>'
                        '<td width="36" valign="top" style="font:300 26px/1.1 %s;color:%s">%d</td>'
                        '<td valign="top" style="font:17px/1.5 %s;color:%s;padding-top:2px">%s</td></tr></table></td></tr>' % (_HEAD, _GREEN, i + 1, _FONT, _INK, _esc(x))
                        for i, x in enumerate(todo[:1]))
    # where each mineral stands: only what moved, one line each; calm minerals together in one line
    if last:
        calm_l, rows_ = [], []
        for m in mins:
            near = [d for d in mydl if m in (d.get("materials") or []) and left_of(d) <= 45]
            if near:
                word = ("termín %s" % _in_days(left_of(near[0]), True)) if cs else ("deadline %s" % _in_days(left_of(near[0]), False))
            elif any(v.get("m") == m for v in mine_ev):
                word = "něco se děje u lokality" if cs else "something at a site"
            elif m in sure and dpp.get(m, 0) >= 5:
                word = "podíl Číny roste" if cs else "China's share rising"
            else:
                calm_l.append(m); continue
            rows_.append(_mrow("%s<b>%s</b> · %s" % (_chip(m), _esc(MAT_NAME[m][1 if cs else 0]), _esc(word))))
        if rows_ or calm_l:
            body += _mhead("Jak na tom jste" if cs else "Where you stand") + "".join(rows_)
        if calm_l:
            body += _mrow(("%s: klid." if cs else "%s: calm.") % _cap(_names(calm_l, cs)))
    if site and not hero:
        body += _picture(site, cs)
    # only what is unusual
    know = ["%s %s" % (_chip(v["m"]), _esc(v["cs" if cs else "en"])) for v in mine_ev[:3]]
    if rv_bad:
        know += river_lines(cs)
    if know:
        body += _mhead("Co je neobvyklé" if cs else "Something unusual") + "".join(_mrow(x) for x in know)
    # a few sentences the client can pass on
    if soon:
        who_ = _names_gen(affects(soon)) if cs else _names(affects(soon), cs).lower()
        note_ = ("%s: %s (%s). Týká se našich surovin: %s. Navrhuji spočítat zásoby a zeptat se dodavatele." % (_cap(_in_days(left_of(soon), True)), dtitle(soon), _day(soon["date"], True), who_)) if cs else (
                 "%s: %s (%s). It concerns our materials: %s. I suggest we count our stock and ask the supplier." % (_cap(_in_days(left_of(soon), False)), dtitle(soon), _day(soon["date"], False), who_))
        body += _forward(("Termín pro vaše suroviny: " if cs else "A materials deadline: ") + _day(soon["date"], cs), note_, cs)
    elif move and move[0] in sure:
        note_ = re.sub(r"<[^>]+>", "", move[2])
        body += _forward("Změna v dovozu surovin" if cs else "A shift in material imports", note_, cs)
    # news: two lines, what names the client's minerals
    allp = _points(latest, mydl[:1], mins, 8)
    items = [(_chips(x.get("materials"), mins), (cs and x.get("text_cs")) or x.get("text"), x.get("url"), bool(cs and not x.get("text_cs"))) for x in allp if x.get("materials")]
    seen_u = {i[2] for i in items}
    since = (TODAY - dt.timedelta(days=7)).isoformat()
    items += [(_chips(n.get("materials"), mins), (cs and n.get("title_cs")) or n.get("title"), n.get("url"), bool(cs and not n.get("title_cs"))) for n in news
              if str(n.get("date") or n.get("addedAt") or "") >= since and n.get("materials") and _mins_ok(n.get("materials"), mins) and n.get("url") not in seen_u]
    if items:
        body += _mhead("Co se stalo" if cs else "What happened")
        body += "".join(_line(c_, t_, u_, cs, _outlet(u_), e_) for c_, t_, u_, e_ in items[:1])
    # other minerals
    terms = [] if sample else _other_terms(sb)
    if terms:
        body += _mhead("Další suroviny" if cs else "Your other minerals")
        for t in terms:
            its = _other_clean(t, _other_news(state, t, pbudget))[:1]
            body += _other_row(t, its[0], cs) if its else _mrow("<b>%s</b> · %s" % (_esc(_other_label(t, cs)), _esc("tento týden nic nového o dodávkách." if cs else "nothing new on supply this week.")))
    # once a month: what the subscription did, counted from the delivery log, never typed
    if not sample and dt.date.fromisoformat(wk).day <= 7:
        em = (sb.get("email") or "").lower()
        since30 = (TODAY - dt.timedelta(days=30)).isoformat()
        mine_l = [x for x in (state.get("log") or []) if x.get("e") == em and x.get("ok") and x.get("d", "") >= since30]
        n_al, n_ed = sum(1 for x in mine_l if x.get("k") == "alert"), sum(1 for x in mine_l if x.get("k") == "edition")
        if n_al + n_ed:
            body += _mhead("Uplynulých 30 dní" if cs else "The last 30 days") + _mrow(
                (("Poslali jsme vám %d %s a %d %s. Čeká vás %d %s." % (n_al, _cs_pl(n_al, "upozornění", "upozornění", "upozornění"), n_ed, _cs_pl(n_ed, "pondělní vydání", "pondělní vydání", "pondělních vydání"),
                                                                           len(mydl), _cs_pl(len(mydl), "termín", "termíny", "termínů"))) if cs else
                 ("We sent you %d %s and %d Monday %s. %d %s ahead for your minerals." % (n_al, "alert" if n_al == 1 else "alerts", n_ed, "edition" if n_ed == 1 else "editions", len(mydl), "date" if len(mydl) == 1 else "dates"))))
    tail_ = []
    if sample:
        tail_.append(_link(BASE + ("?lang=cs" if cs else "") + "#teams", "Chci Monitoring pro tyto suroviny." if cs else "I want Monitoring for these minerals."))
    else:
        tail_.append(("Data najdete v příloze. Máte otázku? Stačí odpovědět na tento e-mail." if cs else "Data attached. A question? Reply to this email."))
    body += _mbox("<br>".join(tail_), soft=True)
    foot = '<a href="%s" style="color:#5d656a">%s</a> · %s<br>' % (MANAGE, "Spravovat nebo zrušit předplatné" if cs else "Manage or cancel your subscription",
                                                                 _esc("Chcete jiné suroviny? Stačí odpovědět na tento e-mail." if cs else "To change your minerals, reply to this email."))
    subj = ("Ukázka: vaše pondělí · " if cs and sample else "A sample: your Monday · " if sample else "Vaše pondělí · " if cs else "Your Monday · ") + title.rstrip(".")
    if sample:
        foot = ""
    else:
        body += _new_year(cs, wk)
    body += _signoff(cs, "Chcete změnit suroviny, nebo si o něčem promluvit? Odpovězte na tento e-mail, čtu ho osobně." if cs else "Want different minerals, or to talk something through? Reply to this email. I read it myself.")
    html = _mail_html(cs, ("Ukázka · " if cs and sample else "Sample · " if sample else "Vaše pondělí · " if cs else "Your Monday · ") + _day(wk, cs), h1, sub_, [], unsub_url, body=body, foot_extra=foot,
                      pre=todo[0] if todo else lede, hero=hero)
    return subj, html, att


_DECISIVE = re.compile(r"export (control|ban|licen[cs]|restriction|quota)|\bban(s|ned)?\b|sanction|embargo|\bquota|(?:impos|rais|hik|slap|announc|introduc|new)\w*\s+(?:\w+\s+){0,2}tariff|tariffs? (?:on|hike|increase)|DFARS|force majeure|\bsuspend|\bcurb|\bhalts?\b|nationali[sz]|\bstrike\b|shutdown|\bshut down", re.I)


def _decisive(n):
    """A news item that may need a decision (a rule, a ban, a stoppage); ordinary news waits for the Monday edition."""
    return bool(_DECISIVE.search(str(n.get("title") or "")))


def _price_moves(mins, st, first):
    """Price series in prices.json (one point per month or day): the last point against the one before, 15 % or more,
    for a mineral of the client, once per point. Returns [{"m", "pct", "price", "unit", "asOf"}]."""
    items = (current("live-data/live/prices.json") or {}).get("items") or {}
    seen = st.setdefault("px", [])
    out = []
    for m, it in items.items():
        ser = it.get("series") or []
        if m not in MAT_NAME or (mins and m not in mins) or len(ser) < 2:
            continue
        try:
            a_, b_ = float(ser[-2][1]), float(ser[-1][1])
        except (TypeError, ValueError, IndexError):
            continue
        key = "%s|%s" % (m, it.get("asOf") or ser[-1][0])
        if key in seen:
            continue
        seen.append(key)
        if not first and a_ > 0 and abs(b_ / a_ - 1) >= 0.15:
            out.append({"m": m, "pct": round((b_ / a_ - 1) * 100), "series": ser[-36:], "price": b_, "unit": it.get("unit") or "", "asOf": it.get("asOf") or ser[-1][0]})
    st["px"] = seen[-60:]
    return out


def _mail_alert(sb, mins, since, fresh, due, oth, se_new, riv, unsub_url, ser=None, ref=None, pics=None, px=()):
    """A same-day alert: the one most important event in the headline, why it matters and what to check; anything else
    new follows in short. fresh: news items; due: [(deadline, days left)]; oth: [(term, item)]; se_new: new site events;
    riv: river gauges whose state just turned low or high."""
    cs = sb.get("lang") == "cs"
    mine = lambda ms: [m for m in (ms or []) if m in MAT_NAME and (not mins or m in mins)]
    lead_m, title, check, source, report, shot, hero, h1 = [], "", "", "", "", None, "", ""
    en_note, px_hero, river_hero = False, "", ""
    rest_due, rest_news, rest_oth, rest_se, rest_riv = list(due), sorted(fresh, key=lambda n: str(n.get("date") or n.get("addedAt") or ""), reverse=True), list(oth), [v for v in se_new if v.get("m") in _SYM], list(riv)
    rest_px = list(px)
    if rest_due:
        d, left = rest_due.pop(0)
        lead_m = mine(d.get("materials"))
        title = "%s · %s." % (_cap(_in_days(left, cs)), ((cs and d.get("title_cs")) or d.get("title") or "").rstrip("."))
        if left > 1:
            h1 = ((cs and d.get("title_cs")) or d.get("title") or "").rstrip(".") + "."
            hero = _hero(str(left), _cs_pl(left, "den", "dny", "dní") if cs else "days", h1, _top_site(lead_m or mins, TODAY.isoformat(), cs, lead_m[0] if lead_m else None, True), cs)
        check = "Ověřte, na kolik týdnů vám vystačí zásoby a jestli se termín týká vašich dodavatelů." if cs else "How many weeks your stock covers, and whether the date affects your suppliers."
        source = str(d.get("url") or "")
    elif rest_news:
        n = rest_news.pop(0)
        lead_m = mine(n.get("materials"))
        title = (((cs and n.get("title_cs")) or n.get("title") or "").strip().rstrip(".") + ".")
        h1 = title
        if cs and not n.get("title_cs") and lead_m:
            title = "%s: důležitá zpráva (anglicky)." % _names(lead_m[:2], True)      # the subject says what it is; the headline stays as published
        lede = ""
        en_note = bool(cs and not n.get("title_cs"))
        if lead_m:
            nm = MAT_NAME[lead_m[0]][1 if cs else 0].lower()
            check = ("Zeptejte se dodavatele, odkud pochází %s v dílech, které od něj odebíráte, a jestli se zpráva týká tohoto zdroje." % nm) if cs else \
                    ("Ask your supplier where the %s in your parts comes from, and whether this reaches that source." % nm)
        else:
            check = "Zeptejte se dodavatele, jestli se to týká materiálu, který od něj odebíráte." if cs else "Ask your supplier whether this touches the material you buy from them."
        source = str(n.get("url") or "")
    elif rest_se:
        v = rest_se.pop(0)
        lead_m = [v["m"]]
        shot = (pics or {}).get(v.get("sid"))
        head, _sep, tail = v["cs" if cs else "en"].strip().partition(". ")      # the event text is a few sentences: the first is the headline
        title = head.rstrip(".") + "."
        check = ((tail.strip() + " ") if tail else "") + ("Ověřte, jestli dodávky z této lokality probíhají podle plánu." if cs else "Whether deliveries from this site are on schedule.")
    elif rest_px:
        x = rest_px.pop(0)
        lead_m = [x["m"]]
        title = ("%s: cena za měsíc %s o\u00a0%d\u00a0%%." % (MAT_NAME[x["m"]][1], "vzrostla" if x["pct"] > 0 else "klesla", abs(x["pct"]))) if cs else ("%s · price %+d%% in a month." % (MAT_NAME[x["m"]][0], x["pct"]))
        report = _mrow(("%s: %s %s, k %s." % (_esc(MAT_NAME[x["m"]][1]), ("{:,.0f}".format(x["price"])).replace(",", "\u00a0"), _esc(x["unit"]), _day(x["asOf"], True))) if cs else
                       ("%s: %s %s, as of %s." % (_esc(MAT_NAME[x["m"]][0]), "{:,.0f}".format(x["price"]), _esc(x["unit"]), _day(x["asOf"], False))))
        check = "Ověřte, jestli se změna promítne do nabídek a smluv vašich dodavatelů." if cs else "Whether the change reaches your suppliers' quotes and contracts."
        if x.get("series"):
            src_ = _art("pxchart", lambda M: M.chart(x["series"], "%+d" % x["pct"], "% / měsíc" if cs else "% / month", _CLR.get(x["m"], "#0b0d0e"), MAT_NAME[x["m"]][1 if cs else 0], _day(x["asOf"], cs)))
            px_hero = ('<tr><td style="padding:0;line-height:0">%s</td></tr>' % _img(src_, title)) if src_ else ""
    elif rest_riv:
        r = rest_riv.pop(0)
        title = (("%s: vysoká hladina." if r.get("state") == "high" else "%s: nízká hladina.") if cs else "%s: the water level has changed.") % ((cs and r.get("river_cs")) or r.get("river") or "")
        check = "Zkontrolujte zásilky, které k vám putují po této řece." if cs else "Any shipments that travel on this river."
        if isinstance(r.get("cm"), (int, float)):
            river_hero = _hero(str(round(r["cm"])), "cm", title, None, cs)
        rest_riv = [r]                          # the reading itself is shown below
    else:
        t, it = rest_oth.pop(0)
        title = "%s · %s%s." % (_other_label(t, cs), "nová zpráva" if cs else "new report", (" (%s)" % it["s"]) if it.get("s") else "")
        report = _other_row(t, it, cs)
        check = "Zeptejte se dodavatele, jestli se to týká materiálu, který od něj odebíráte." if cs else "Ask your supplier whether this touches the material you buy from them."
        source = str(it.get("u") or "")
    body = ""
    why = []
    last = ser[-1] if ser else None
    for m in lead_m[:1]:
        v = _share(last, m)
        if v is not None:
            why.append(("%s<b>%s</b>: z každých 100 € dovozu do EU ze zemí mimo EU je %d € z Číny." if cs else "%s<b>%s</b>: of every €100 the EU imports from outside, €%d comes from China.")
                       % (_chip(m), _esc(MAT_NAME[m][1 if cs else 0]), round(v * 100)) + ('<br><span style="font-size:13px;color:%s">%s</span>' % (_MUTE, _esc(_stage(ref, m, cs))) if ref else ""))
    if shot:
        body += _picture(shot, cs)
    if not hero and not shot:
        # news, price, river and the rest: a picture still belongs on top, drawn from what the alert is about
        top = _top_site(lead_m or mins, TODAY.isoformat(), cs, lead_m[0] if lead_m else None, True)
        hero = px_hero or river_hero or (_site_row(top, cs) if top else "")
        if not hero and lead_m and _share(ser[-1] if ser else None, lead_m[0]) is not None:
            # no site picture for this mineral: its China share, as one big figure, is still the news's context
            hero = _hero("%d" % round(_share(ser[-1], lead_m[0]) * 100), "% z Číny" if cs else "% from China", title, None, cs)
            if hero.startswith("<tr>"):
                hero += '<tr><td style="padding:8px 24px 0;font:13px/1.6 %s;color:%s">%s</td></tr>' % (_MONO, _MUTE, _esc(
                    ("Podíl Číny na dovozu %s do EU ze zemí mimo EU." % _CS_OF.get(lead_m[0], MAT_NAME[lead_m[0]][1].lower())) if cs else
                    ("%s: China's share of EU imports from outside the EU." % MAT_NAME[lead_m[0]][0])))
    if report:
        body += report
    body += _mrow("%s%s" % (_esc(check),
                  ('<div style="padding-top:10px">' + _link(source, "Zdroj" if cs else "Source") + "</div>") if source.startswith("http") else ""))
    more = [_line("", "%s · %s" % (_cap(_in_days(l_, cs)), (cs and d.get("title_cs")) or d.get("title")), d.get("url"), cs) for d, l_ in rest_due]
    more += [_line(_chips(n.get("materials"), mins), (cs and n.get("title_cs")) or n.get("title"), n.get("url"), cs, _outlet(n.get("url")), not n.get("title_cs")) for n in rest_news]
    more += [_line("", "%s: %s" % (_other_label(t_, cs), it.get("t")), it.get("u"), cs) for t_, it in rest_oth]
    more += [_mrow(_chip(v["m"]) + " " + _esc(v["cs" if cs else "en"])) for v in rest_se]
    more += [_mrow(_chip(x["m"]) + " " + _esc(("cena za měsíc %s o\u00a0%d\u00a0%%" % ("vzrostla" if x["pct"] > 0 else "klesla", abs(x["pct"]))) if cs else ("price %+d%% in a month" % x["pct"]))) for x in rest_px]
    more += [_mrow(_river_txt(r, cs)) for r in rest_riv]
    also = "".join(more[:1])
    if len(more) > 1:
        also += _more(BASE + ("?lang=cs" if cs else "") + "#monday", ("Další v atlasu (%d)" if cs else "And more in the atlas (%d)") % (len(more) - 1))
    if also:
        body += _mhead("Další novinky" if cs else "Also new") + also
    foot = '<a href="%s" style="color:#5d656a">%s</a><br>' % (MANAGE, "Spravovat nebo zrušit předplatné" if cs else "Manage or cancel your subscription")
    lede = _cap(_names(lead_m[:3], cs).lower()) if (lead_m and not report) else ""
    if en_note:
        lede = (lede + " · " if lede else "") + "zpráva je anglicky"
    return title.rstrip("."), _mail_html(cs, ("Upozornění · " if cs else "Alert · ") + _day(TODAY.isoformat(), cs), h1 or title, lede, [], unsub_url, body=body + _signoff(cs, "Potřebujete poradit? Odpovězte na tento e-mail, čtu ho osobně." if cs else "Want to talk it through? Reply to this email. I read it myself."), foot_extra=foot, pre=check, hero=hero)


def _cut_subject(s, n=70):
    """A subject a phone list can show: at most n characters, cut at a word."""
    s = re.sub(r"(?<=[A-Za-z])'(?=[A-Za-z])", "\u2019", s or "")
    s = " ".join(str(s).split())
    if len(s) <= n:
        return s
    return s[:n].rsplit(" ", 1)[0].rstrip(" ,;:·-") + "…"


def _utm(html, kind):
    """Mark the links to our own pages, so the atlas can count which email brought a visit (no cookie, no address)."""
    def one(m):
        url = m.group(1)
        if ".php" in url or "utm_" in url:
            return m.group(0)
        frag = ""
        if "#" in url:
            url, frag = url.split("#", 1)
            frag = "#" + frag
        return 'href="%s%sutm_source=email&amp;utm_medium=mail&amp;utm_campaign=%s%s"' % (url, "&amp;" if "?" in url else "?", kind, frag)
    return re.sub(r'href="(https://bohemiadefense\.com[^"]*)"', one, html)


def _plain(html):
    """A readable text version of an HTML email, so the plain-text part is not an empty stub."""
    import html as _h
    s = re.sub(r"(?is)<(style|script|head)[^>]*>.*?</\1>", "", html)
    s = re.sub(r'(?is)<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', lambda m: "%s (%s)" % (re.sub(r"<[^>]+>", "", m.group(2)).strip(), m.group(1)) if m.group(1).startswith("http") and "unsubscribe" not in m.group(1) else re.sub(r"<[^>]+>", "", m.group(2)), s)
    s = re.sub(r"(?i)</td>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|h[1-6]|li|table)>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = _h.unescape(s).replace("\xa0", " ")
    s = "\n".join(x.strip() for x in s.splitlines())
    return re.sub(r"\n{3,}", "\n\n", s).strip() + "\n"


def send_mail():
    host, user, pw = os.environ.get("SMTP_HOST", "").strip(), os.environ.get("SMTP_USER", "").strip(), os.environ.get("SMTP_PASS", "")
    if not (host and user and pw):
        return "skipped (add SMTP_HOST, SMTP_USER, SMTP_PASS and MAIL_FROM as GitHub secrets to send emails)"
    if DRY:
        return "skipped (dry run)"
    import smtplib, ssl, urllib.parse as up
    from email.message import EmailMessage
    port = int(os.environ.get("SMTP_PORT", "465") or 465)
    sender = os.environ.get("MAIL_FROM", "").strip() or ("OreOrbit <%s>" % user)
    from email.utils import formataddr, parseaddr
    _nm, _ad = parseaddr(sender)
    if _ad:     # the mail comes from a person: his name first, the product after it
        sender = formataddr(("David Madali · OreOrbit", _ad))
    data = _subs_api()
    subs, state = data.get("subs") or [], data.get("state") or {}
    if isinstance(state, list):
        state = {}
    # PHP (subs-export.php) stores an empty JSON object {} back as an empty list []: the maps keyed by email or
    # term must be dicts again, or the first paying client crashes the mail step (seen on 2026-11-05)
    for k in ("alerts", "other"):
        if not isinstance(state.get(k), dict):
            state[k] = {}
    for v in state["alerts"].values():
        if isinstance(v, dict) and not isinstance(v.get("riv"), dict):
            v["riv"] = {}
    active = set(e.lower() for e in (data.get("active") or []))
    briefs = current("live-data/briefs.json") or []
    news = current("live-data/news.json") or []
    news = news if isinstance(news, list) else (news.get("items") or [])
    dls = [d for d in deadlines_from_page() if d.get("date", "") >= TODAY.isoformat()]
    sev = _site_events()   # unusual states at the sites now (heat, SO2), for the paid data pack
    pics = _site_pics()
    unsub = lambda s: BASE + "unsubscribe.php?e=" + up.quote(s["email"]) + "&t=" + s.get("token", "")
    tokens = {(x.get("email") or "").lower(): x.get("token", "") for x in subs if x.get("token")}
    out = []
    # 0. welcome emails the website could not send (or anyone not yet welcomed): sent here, once
    done = set(x.lower() for x in (data.get("welcomed") or [])) | set(state.setdefault("welcomed", []))
    def _welcome(sb, paid):
        cs = sb.get("lang") == "cs"; mins = [m for m in (sb.get("minerals") or []) if m in MAT_NAME]
        names = ", ".join(MAT_NAME[m][1 if cs else 0] for m in mins) or (("všech %s surovin" % _w_cs(len(MAT_NAME))) if cs else ("all %s minerals" % _w_en(len(MAT_NAME))))
        top = _top_site(mins, TODAY.isoformat(), cs, mins[0] if mins else None)
        n_sites = len(CFG["sites"])
        w_hero = _hero(str(n_sites), _cs_pl(n_sites, "lokalita", "lokality", "lokalit") if cs else ("site" if n_sites == 1 else "sites"), "%d %s" % (n_sites, "lokalit sledujeme z oběžné dráhy" if cs else "sites we watch from orbit"), top, cs) if top else ""
        if paid:
            subj = "Vítejte v OreOrbit, jsme rádi, že jste s námi" if cs else "Welcome to OreOrbit, we're glad you're here"
            html = _mail_html(cs, "Vítejte v OreOrbit" if cs else "Welcome to OreOrbit",
                              "Vítejte v OreOrbit. Jsme rádi, že jste s námi." if cs else "Welcome to OreOrbit. We're glad you're here.",
                              ("Děkujeme, že jste se k nám přidali. Patříte k malému okruhu firem, které vidí změny u svých surovin dřív, než dorazí do dodavatelského řetězce. Hlídáme: " if cs else "Thank you for joining us. You are part of a small circle of companies that see changes to their minerals before they reach the supply chain. We watch: ") + names + ".",
                              [("Co pro vás děláme" if cs else "What we do for you", [_esc(x) for x in (["Upozornění ještě v den, kdy je potřeba se rozhodnout: nové pravidlo, zákaz, termín, cena nebo dění u lokality.", "Každé pondělí osobní vydání jen pro vás, s daty v příloze (Excel a CSV).", "Připomínka termínu 14 a 3 dny předem.", "Upozornění, když lokalita vašich surovin zastaví nebo zahájí výrobu.", "Jednou měsíčně se nás můžete na cokoli zeptat: stačí odpovědět. Odpoví člověk do dvou pracovních dnů."] if cs else ["An alert the same day something needs a decision: a new rule or ban, a deadline, a price, or something at a site.", "Every Monday a personal edition, just for you, with the data attached (Excel and CSV).", "A reminder 14 and 3 days before each deadline.", "An alert when a site for your minerals stops or starts production.", "One question a month: just reply, and a person answers within two working days."])])], unsub(sb), body=_signoff(cs, "Na tento e-mail odpovídám osobně. Chcete změnit suroviny, nebo si o něčem promluvit? Stačí odpovědět." if cs else "I answer this email myself. Want different minerals, or to talk anything through? Just reply."), hero=w_hero)
        else:
            subj = "Vítejte v pondělním přehledu OreOrbit" if cs else "Welcome to the OreOrbit Monday brief"
            html = _mail_html(cs, "Vítejte · Pondělní přehled" if cs else "Welcome · The Monday brief",
                              "Hotovo. První přehled přijde v pondělí." if cs else "You're in. Your first brief arrives on Monday.",
                              ("Každé pondělí ráno dostanete týden v kritických surovinách pro: " if cs else "Every Monday morning you get the week in critical minerals for: ") + names + ".",
                              [("Co v něm najdete" if cs else "What you'll get", [_esc(x) for x in (["Nejbližší termíny pro vaše suroviny", "Co se za týden změnilo, se zdroji", "Odkaz na plná data v atlasu"] if cs else ["The next deadlines for your minerals", "What moved this week, with sources", "A link to the full data on the atlas"])]),
                               ("Vaše suroviny" if cs else "Your minerals", [_esc("Jiné suroviny? V atlasu u pondělního přehledu klikněte na „změnit“ a přihlaste se znovu stejným e-mailem." if cs else "Different minerals? On the atlas, click “change” next to the Monday brief and sign up again with the same email.")])], unsub(sb), body=_signoff(cs, "Chybí vám surovina, nebo něco nesedí? Odpovězte na tento e-mail, čtu ho osobně." if cs else "Missing a mineral, or something off? Reply to this email. I read it myself."), hero=w_hero)
        return subj, html
    for sb in subs:
        e = (sb.get("email") or "").lower()
        if not e:
            continue
        if sb.get("plan") == "brief" and e + "|brief" not in done:
            subj, html = _welcome(sb, False); out.append((e, subj, html, [], "welcome")); done.add(e + "|brief")
    for e in sorted(active):
        if e + "|paid" not in done:
            sb = next((x for x in subs if (x.get("email") or "").lower() == e and x.get("plan") == "monitoring"), None) or next((x for x in subs if (x.get("email") or "").lower() == e), None) or {"email": e, "minerals": [], "lang": "en", "token": ""}
            subj, html = _welcome(sb, True); out.append((e, subj, html, [], "welcome")); done.add(e + "|paid")
    state["welcomed"] = sorted(done)[-5000:]
    # 1. the free Monday brief, once a week, to everyone who signed up for it (each for their minerals)
    latest = max(briefs, key=lambda b: str(b.get("week", ""))) if briefs else None
    try:
        import oreorbit_pages as _P
        ser = _P.dependency_series(current("live-data/live/trade.json"))
    except Exception:
        ser = []
    ref = current("data/reference.json") or {}
    if latest and latest.get("week") and latest["week"] != state.get("brief_week") and TODAY.weekday() in (0, 1, 2) and NOW.hour >= SEND_FROM_UTC:
        # a paying client gets the brief's points inside the paid Monday edition (2a), so no free brief on top
        for sb in [x for x in subs if x.get("plan") == "brief" and (x.get("email") or "").lower() not in active]:
            subj, html = _mail_free(sb, latest, dls, ser, ref, unsub(sb), pics=pics)
            out.append((sb["email"], subj, html, [], "brief"))
        state["brief_week"] = latest["week"]
    # 1b. the way from free to paid: a sample of the paid edition on day 4, one question on day 14 (once each, on a working
    # morning, never on the day the person already gets another email, and only for people who signed up recently)
    if latest and TODAY.weekday() < 5 and NOW.hour >= SEND_FROM_UTC:
        lf = state.setdefault("life", [])
        gone = {(x[0] or "").lower() for x in out}
        for sb in subs:
            e = (sb.get("email") or "").lower()
            if sb.get("plan") != "brief" or not e or e in active or e in gone or e + "|paid" in done:
                continue
            try:
                age = (NOW - dt.datetime.fromisoformat(str(sb.get("since") or "")).astimezone(dt.timezone.utc)).days
            except ValueError:
                continue
            cs = sb.get("lang") == "cs"
            if PAID_OFFERS and 4 <= age <= 9 and e + "|d4" not in lf and e + "|brief" in done:
                try:
                    subj, html, _a = _mail_paid(sb, latest, dls, ser, ref, news, sev, state, [0], unsub(sb), pics=pics, sample=True)
                    out.append((e, subj, html, [], "sample")); lf.append(e + "|d4"); gone.add(e)
                except Exception as ex:
                    log("mail      sample for one subscriber failed: %s" % str(ex)[:100])
            elif 14 <= age <= 21 and e + "|d14" not in lf:
                html = _mail_html(cs, "Jedna otázka" if cs else "One question",
                                  "Která surovina vás zajímá nejvíc?" if cs else "Which mineral matters most to you?",
                                  ("Kupujete, zpracováváte, nebo se bojíte o některou z dvanácti surovin? Odpovězte na tento e-mail jejím názvem. Každou odpověď čtu osobně a podle ní upravuji, co posíláme." if cs else
                                   "Do you buy, process or worry about one of the twelve minerals? Reply to this email with its name. We read every reply and shape what we send by it."),
                                  [], unsub(sb),
                                  body='<tr><td style="height:20px;font-size:0;line-height:0">&nbsp;</td></tr>' + _mrow("".join('<span style="font:20px %s;color:%s;white-space:nowrap;margin-right:14px;line-height:2">%s</span>' % (_MONO, _TXT[m], _SYM[m]) for m in _SYM)))
                out.append((e, "Jedna otázka k vašim surovinám" if cs else "One question about your minerals", html, [], "question")); lf.append(e + "|d14"); gone.add(e)
        state["life"] = lf[-2000:]
    edition = set()   # clients who got the Monday edition in this run: it already carries the news, so no alert on top
    # 2a. paid clients: a personal Monday edition (in short, status, what it means, deadlines, what moved, data), once a week
    if latest and latest.get("week") and (latest["week"] != state.get("paid_week") or os.environ.get("RESEND_PAID") == "1") and TODAY.weekday() in (0, 1, 2) and NOW.hour >= SEND_FROM_UTC and active:
        pbudget = [8]
        for e in sorted(active):
            edition.add(e)
            sb = next((x for x in subs if x.get("email") == e and x.get("plan") == "monitoring"), None) or next((x for x in subs if x.get("email") == e), None) or {"email": e, "minerals": [], "lang": "en", "token": ""}
            subj, html, att = _mail_paid(sb, latest, dls, ser, ref, news, sev, state, pbudget, unsub(sb), pics=pics)
            out.append((e, subj, html, att, "edition"))
        state["paid_week"] = latest["week"]
    # 2b. paid monitoring: an alert only when something new happens for the client's minerals
    al = state.setdefault("alerts", {})
    budget = [8]   # at most eight news questions for other minerals per run
    rivers = (current("live-data/live/hazards.json") or {}).get("rivers") or []
    for e in sorted(active):
        sb = next((x for x in subs if x.get("email") == e and x.get("plan") == "monitoring"), None) or next((x for x in subs if x.get("email") == e), None) or {"email": e, "minerals": [], "lang": "en", "token": ""}
        mins = sb.get("minerals") or []
        st = al.setdefault(e, {"since": TODAY.isoformat(), "dl": []})
        since = st.get("since", "")
        # an alert is for a decision: a rule or a ban, a date, a site, a price. Ordinary news waits for the Monday edition.
        fresh = [n for n in news if str(n.get("addedAt") or n.get("date") or "") > since and _mins_ok(n.get("materials"), mins) and n.get("materials") and _decisive(n)][:3]
        due = []
        for d in dls:
            left = (dt.date.fromisoformat(d["date"]) - TODAY).days
            k = "%s|%s|%d" % (d["date"], d.get("title", "")[:40], left)
            if left in (14, 3) and _mins_ok(d.get("materials"), mins) and k not in st["dl"]:
                due.append((d, left))
                st["dl"] = (st["dl"] + [k])[-200:]
        oth = []      # other minerals: in the Monday edition only
        st["ofirst"] = True
        mine = {k: v for k, v in sev.items() if not mins or v.get("m") in mins}
        se_new = []
        if "se" in st:   # the first run only learns the current state, so nobody gets an alert for something old
            se_new = [v for k, v in sorted(mine.items()) if k not in st["se"]][:4]
        st["se"] = sorted(mine)
        rv_now = {r.get("id"): r.get("state") for r in rivers}
        rv_was = st.get("riv") or {}
        riv = [r for r in rivers if rv_was and r.get("state") in ("low", "high") and rv_was.get(r.get("id")) != r.get("state")][:3]
        st["riv"] = rv_now
        px = _price_moves(mins, st, "pxfirst" not in st)
        st["pxfirst"] = 1
        # at most two alerts in any seven days; a deadline reminder always goes (it is about a date, not about news)
        sent7 = [x for x in st.get("sent", []) if x >= (TODAY - dt.timedelta(days=6)).isoformat()]
        if len(sent7) >= 2 and not due:
            fresh, se_new, riv, px = [], [], [], []
        if (fresh or due or oth or se_new or riv or px) and e not in edition:
            subj, html = _mail_alert(sb, mins, since or TODAY.isoformat(), fresh, due, oth, se_new, riv, unsub(sb), ser=ser, ref=ref, pics=pics, px=px)
            out.append((e, subj, html, [], "alert"))
            st["sent"] = (sent7 + [TODAY.isoformat()])[-10:]
        st["since"] = TODAY.isoformat()
    wk = (TODAY - dt.timedelta(days=TODAY.weekday())).isoformat()
    if TODAY.weekday() == 0 and active and state.get("report_week") != wk:
        lg = state.get("log") or []
        since = (TODAY - dt.timedelta(days=7)).isoformat()
        rows = []
        for e in sorted(active):
            mine = [x for x in lg if x.get("e") == e]
            last = max((x["d"] for x in mine if x.get("ok")), default="")
            n7 = sum(1 for x in mine if x.get("ok") and x["d"] >= since)
            fail = sum(1 for x in mine if not x.get("ok") and x["d"] >= since)
            flag = "⚠️ " if (not last or last < (TODAY - dt.timedelta(days=8)).isoformat() or fail) else "✓ "
            rows.append(_esc("%s%s · last email %s · %d in 7 days%s" % (flag, e, last[:10] or "never", n7, (" · %d failed" % fail) if fail else "")))
        quiet = []
        for e in sorted(active):
            sb = next((x for x in subs if x.get("email") == e), None) or {}
            quiet += [_esc("%s (%s) · %s" % (_other_label(t), t, e)) for t in _other_terms(sb) if _other_quiet(state, t)]
        out.append(("david@madali.cz", "OreOrbit · delivery report · %d paying clients" % len(active),
                    _mail_html(False, "Internal · delivery report", "Did every paying client get their emails?", "Week of %s. A ⚠️ means no email in 8 days or a failed send: check it before the client notices." % wk,
                               [("Paying clients", rows), ("Other minerals with no news found in 14 days", quiet or ["None."])], BASE), [], "report"))
        state["report_week"] = wk
    if not out:
        _subs_api(state)
        return "nothing to send (%d subscribers, %d monitoring clients)" % (len(subs), len(active))
    sent = 0
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=60) if port == 465 else smtplib.SMTP(host, port, timeout=60) as smtp:
        if port != 465:
            smtp.starttls(context=ssl.create_default_context())
        smtp.login(user, pw)
        for item in out:
            to, subj, html = item[:3]
            kind = item[4] if len(item) > 4 else _kind(subj)
            try:
                m = EmailMessage()
                m["From"], m["To"], m["Subject"] = sender, to, _cut_subject(subj)
                tk = tokens.get(to.lower())
                if tk:      # one-click unsubscribe (RFC 8058) for this very address
                    m["List-Unsubscribe"] = "<%s>, <mailto:david@madali.cz?subject=unsubscribe>" % (BASE + "unsubscribe.php?e=" + up.quote(to) + "&t=" + tk)
                    m["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
                else:       # internal emails: no list header needed
                    m["List-Unsubscribe"] = "<mailto:david@madali.cz?subject=unsubscribe>"
                m.set_content(_plain(html))
                html = _utm(html, kind)
                html, shots = _inline_pictures(html)
                m.add_alternative(html, subtype="html")
                part = m.get_payload()[-1]
                for cid, img_kind, data in shots:
                    part.add_related(data, "image", img_kind, cid="<%s>" % cid, disposition="inline", filename="%s.%s" % (cid.split("@")[0], "png" if img_kind == "png" else "jpg"))
                for fname, data in (item[3] if len(item) > 3 else []) or []:
                    if not data or len(data) > 5_000_000:
                        continue
                    if isinstance(data, bytes):
                        m.add_attachment(data, maintype="application", subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename=fname)
                    else:
                        m.add_attachment(data, subtype="csv", charset="utf-8", filename=fname)
                smtp.send_message(m)
                sent += 1
                _deliv(state, to, subj, True, kind=kind)
                time.sleep(1.2)          # gentle with the mail server
            except Exception as ex:
                log("mail      could not send to one address: %s" % str(ex)[:120])
                _deliv(state, to, subj, False, str(ex)[:100], kind=kind)
    _subs_api(state)
    return "ok (%d of %d emails sent)" % (sent, len(out))

def _mail_step(prev):
    # v46: the emails get the same safety net as the data feeds: their state goes into runstatus.json (stats.php
    # shows it), and two failed runs in a row turn the run red so GitHub emails David. The Monday delivery report
    # cannot do this job, because it travels the same way as the emails that failed.
    mst = dict(prev or {})
    mst["checked"] = iso()
    try:
        res = send_mail()
        m = re.match(r"ok \((\d+) of (\d+) emails sent\)", res)
        if res.startswith("skipped (add SMTP"):
            bad = "the SMTP secrets are missing, so no email can go out"
        elif m and int(m.group(2)) > 0 and int(m.group(1)) == 0:
            bad = "none of %s emails went out" % m.group(2)
        else:
            bad = None
        log("mail      " + res)
    except Exception as e:
        bad = str(e)[:200]
    if bad and not DRY:
        mst.update({"status": "failed: " + bad, "fails": int(mst.get("fails") or 0) + 1})
        log("mail      FAILED (%d run(s) in a row): %s" % (mst["fails"], bad))
    elif not DRY:
        mst.update({"status": res, "fails": 0, "ok": iso()})
    return mst


def main():
    log("OreOrbit updater v3.10 · %s · %s · %s" % (iso(), BASE, "DRY RUN" if DRY else "live"))
    remote_listing()
    rs = current("live-data/live/runstatus.json") or {}
    status = dict(rs.get("sources") or {})
    hist_file = current("live-data/live/history.json") or {}
    hist = dict(hist_file.get("days") or {})
    ran_hist = False

    def due(name):
        if ONLY and name not in ONLY:
            return False
        if FORCE:
            return True
        ok = parse_iso((status.get(name) or {}).get("ok"))
        return not ok or (NOW - ok).total_seconds() >= INTERVAL_H[name] * 3600

    for name, fn in [("orbits", feed_orbits), ("hazards", feed_hazards), ("scenes", feed_scenes), ("ships", feed_ships),
                     ("hotspots", feed_hotspots), ("prices", feed_prices), ("traffic", feed_traffic),
                     ("clouds", feed_clouds), ("conflict", feed_conflict), ("tenders", feed_tenders),
                     ("trade", feed_trade), ("so2", feed_so2), ("news", feed_news), ("brief", feed_brief), ("watch", feed_watch), ("imagery", feed_imagery), ("radar", feed_radar), ("memory", feed_memory), ("pages", feed_pages), ("social", feed_social)]:
        st = dict(status.get(name) or {})
        st["checked"] = iso()
        if ONLY and name not in ONLY:
            log("%-9s not in this run" % name)
            continue
        if name in HEAVY and time_left() < (8 if name == "memory" else 5) * 60:
            st["status"] = "postponed: this run's time was used up; it runs next time"
            status[name] = st
            log("%-9s %s" % (name, st["status"]))
            continue
        if not due(name):
            st["status"] = "skipped: refreshed less than %s ago" % (("%d hours" % INTERVAL_H[name]) if INTERVAL_H[name] < 48 else "%d days" % (INTERVAL_H[name] // 24))
            status[name] = st
            log("%-9s %s" % (name, st["status"]))
            continue
        path = {"imagery": "data/imagery.json", "radar": "data/orbit-extras.json", "news": "live-data/news.json", "brief": "live-data/briefs.json", "watch": "live-data/watch.json", "memory": "live-data/memory.json", "pages": "p/index.html", "social": "p/social.html"}.get(name, "live-data/live/%s.json" % name)
        t0 = time.time()
        try:
            prev = current(path)
            if name == "hotspots":
                obj, note = fn(prev, hist)
                ran_hist = obj is not None
            else:
                obj, note = fn(prev)
            if obj is None:
                st["status"] = note
            elif name in ("imagery", "radar"):
                partial = obj.pop("_partial", None)
                pics = [p for p in obj if p.startswith("img/")]
                for p in pics:
                    upload_bytes(p, obj[p])
                res = upload(path, obj[path])
                if partial:
                    note = note + " · partial: %s checked, the rest next run" % partial
                    st.update({"fails": 0, "status": note})       # not marked ok, so it continues next run
                else:
                    st.update({"ok": iso(), "fails": 0, "status": note})
                note = note + " · %d pictures sent · %s" % (len(pics), res)
            elif name == "social":
                for fp, body in obj.items():
                    upload_bytes(fp, body if isinstance(body, bytes) else body.encode("utf-8"))
                st.update({"ok": iso(), "fails": 0, "status": note})
                note = note + " · %d files sent" % len(obj)
            elif name == "pages":
                # pages first, the index CSV and the vintage file (live-data/live/depindex.json) last
                items = sorted(obj.items(), key=lambda kv: not kv[0].endswith((".html", ".xml")))
                before = live_sitemap()
                res = [upload_bytes(p, h if isinstance(h, bytes) else h.encode("utf-8")) for p, h in items]
                sent = sum(1 for r in res if r != "unchanged")
                npg = sum(1 for p in obj if p.endswith(".html"))
                st.update({"ok": iso(), "fails": 0, "status": "ok (%d pages)" % npg})
                note = "ok (%d pages, the sitemap and %d data files, %d changed)" % (npg, len(obj) - npg - 1, sent)
                import oreorbit_pages as P
                note += indexnow(P.changed_urls(before, obj.get("sitemap.xml", "")))
            elif name == "clouds":
                res = [upload(p, o) for p, o in obj.items()]
                st.update({"ok": iso(), "fails": 0, "status": note})
                for i in range(4):
                    status["cloudshi%d" % i] = {"checked": iso(), "fails": 0, "ok": iso(), "status": "ok"}
                note = note + " · " + ", ".join(sorted(set(res)))
            else:
                retry = isinstance(obj, dict) and obj.pop("_retry", False)
                res = upload(path, obj)
                if retry:
                    st.update({"fails": 0, "status": note})      # not marked ok, so it runs again next time
                else:
                    st.update({"ok": iso(), "fails": 0, "status": note})
                note = note + " · " + res
            log("%-9s %s (%ds)" % (name, note, time.time() - t0))
        except Exception as e:
            st["fails"] = int(st.get("fails") or 0) + 1
            st["status"] = "failed: " + str(e)[:160]
            log("%-9s FAILED: %s" % (name, e))
            traceback.print_exc(limit=1)
        status[name] = st

    # the daily history: heat from FIRMS and the ship counts per sea area
    try:
        ships_now = current("live-data/live/ships.json") if not DRY else None
        if ships_now and isinstance(ships_now.get("counts"), dict) and str(ships_now.get("fetchedAt", ""))[:10] == TODAY.isoformat():
            hist.setdefault(TODAY.isoformat(), {})["ships"] = ships_now["counts"]
            ran_hist = True
        if ran_hist:
            cut = (TODAY - dt.timedelta(days=13)).isoformat()
            hist = {k: hist[k] for k in sorted(hist) if k >= cut}
            hf = dict(hist_file)
            hf.update({"days": hist, "fetchedAt": iso()})
            log("history   " + upload("live-data/live/history.json", hf))
    except Exception as e:
        log("history   FAILED: %s" % e)

    if not ONLY or "mail" in ONLY:
        status["mail"] = _mail_step(status.get("mail"))

    try:
        out = dict(rs)
        out.update({"fetchedAt": iso(), "run": iso(), "sources": status, "runner": "github-actions"})
        log("runstatus " + upload("live-data/live/runstatus.json", out))
    except Exception as e:
        log("runstatus FAILED: %s" % e)
    failed = [k for k, v in status.items() if str(v.get("status", "")).startswith("failed") and k in INTERVAL_H and (not ONLY or k in ONLY)]
    if failed:
        log("feeds that failed this run (their last good data stays online): " + ", ".join(failed))
    stuck = [k for k, v in status.items() if k in INTERVAL_H and int(v.get("fails") or 0) >= 3]
    if int((status.get("mail") or {}).get("fails") or 0) >= 2:
        stuck.append("mail (emails to subscribers and paying clients)")
    if stuck:
        log("failing several runs in a row (feeds 3, emails 2): %s. The run is marked as failed so GitHub emails you." % ", ".join(stuck))
        sys.exit(1)


if __name__ == "__main__":
    main()
