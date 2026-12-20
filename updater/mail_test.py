"""TEMPORARY test harness: sends one of every OreOrbit email to MAIL_TEST_TO through the real SMTP account. Not for main."""
import sys, os, copy, types, datetime as dt, smtplib
sys.path.insert(0, os.path.dirname(__file__))
import oreorbit_update as u
TO = os.environ["MAIL_TEST_TO"]
u.DRY = False
u.time.sleep = lambda x: None
_orig = smtplib.SMTP_SSL.send_message
def _send(self, m, *a, **k):
    subj = m["Subject"]; del m["To"]; m["To"] = TO
    return _orig(self, m, *a, **k)
smtplib.SMTP_SSL.send_message = _send
smtplib.SMTP.send_message = _send

def at(day, hour):
    u.NOW = dt.datetime.fromisoformat(day + "T%02d:17:00+00:00" % hour); u.TODAY = u.NOW.date()

def sub(n, plan, lang, mins, since):
    return {"email": "%s@example.test" % n, "plan": plan, "minerals": mins, "lang": lang, "since": since, "token": "tk"}

orig_current = u.current
def run(label, day, hour, subs, active, st, patch=None):
    at(day, hour)
    state = copy.deepcopy(st)
    def api(s=None):
        if s is not None: return {}
        return {"subs": subs, "active": active, "welcomed": [], "state": state}
    u._subs_api = api
    u.current = (lambda path: patch(path, orig_current)) if patch else orig_current
    print("==", label, "->", u.send_mail(), flush=True)

def welcomed(subs, paid=()):
    return [("%s|brief" % s["email"]) for s in subs] + [("%s|paid" % e) for e in paid]

# 2. Monday: free, paid, day-4 sample, day-14 question, EN + CS (Mon 21 Dec)
m = [sub("f1", "brief", "en", ["ree", "w"], "2026-11-01"), sub("f2", "brief", "cs", ["ga", "ge", "li"], "2026-11-01"),
     sub("p1", "monitoring", "en", ["ree", "w", "ni"], "2026-11-01"), sub("p2", "monitoring", "cs", ["co", "gr", "mg"], "2026-11-01"),
     sub("s1", "brief", "en", ["ti"], "2026-12-17T10:00:00+01:00"), sub("s2", "brief", "cs", ["mn"], "2026-12-17T10:00:00+01:00"),
     sub("q1", "brief", "en", ["ree"], "2026-12-07T10:00:00+01:00"), sub("q2", "brief", "cs", ["w"], "2026-12-07T10:00:00+01:00")]
wl = ["%s@example.test|brief" % x for x in ("f1", "f2", "s1", "s2", "q1", "q2")] + ["p1@example.test|paid", "p2@example.test|paid", "p1@example.test|brief", "p2@example.test|brief"]
run("monday", "2026-12-21", 6, m, ["p1@example.test", "p2@example.test"], {"welcomed": wl, "alerts": {}, "other": {}, "log": []})

print("done")
