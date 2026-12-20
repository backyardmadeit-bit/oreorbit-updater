#!/usr/bin/env python3
"""Stop hook: fast local checks before Claude may finish a turn.

Exit 0  = nothing to check, or all checks passed.
Exit 2  = a check failed; the message on stderr is sent back to Claude, which keeps working.

Wired in the user-level ~/.claude/settings.json (the project-level settings.json did not fire in the app).
Only looks at files changed against HEAD (modified, staged, untracked). No changes in atlas/,
updater/ or tools/ means exit 0 at once, so a plain Q&A turn costs nothing.
Fast, local checks only: no network, no deploy, no robot run. The full list is the atlas-release skill.
"""
import json
import os
import re
import shutil
import subprocess
import sys

LIMIT = 60  # seconds per check


def run(cmd, cwd, timeout=LIMIT):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).rstrip()
    except subprocess.TimeoutExpired:
        return 1, "timed out after %ds: %s" % (timeout, " ".join(cmd))
    except OSError as e:
        return 1, "could not run %s: %s" % (cmd[0], e)


def main():
    # The app starts the hook with the main checkout as process cwd, but passes the session's real
    # folder (a worktree, usually) as "cwd" in the JSON on stdin. Use that one.
    here = os.getcwd()
    try:
        if not sys.stdin.isatty():
            payload = json.loads(sys.stdin.read() or "{}")
            if isinstance(payload, dict) and os.path.isdir(str(payload.get("cwd", ""))):
                here = payload["cwd"]
    except (ValueError, OSError):
        pass
    rc, top = run(["git", "rev-parse", "--show-toplevel"], here, 10)
    if rc != 0:
        return 0  # not a git repo: nothing to check
    root = top.strip()
    if not os.path.isdir(os.path.join(root, "atlas")) or not os.path.isdir(os.path.join(root, "updater")):
        return 0  # not oreorbit-updater

    rc, out = run(["git", "status", "--porcelain", "-uall"], root, 20)
    if rc != 0:
        return 0
    changed = []
    for line in out.splitlines():
        path = line[3:].split(" -> ")[-1].strip().strip('"')
        if path.startswith(("atlas/", "updater/", "tools/")):
            changed.append(path.replace("\\", "/"))
    if not changed:
        return 0

    problems = []

    def add(title, detail):
        problems.append("- %s\n%s" % (title, "\n".join("    " + l for l in detail.splitlines()[:12])))

    exists = lambda p: os.path.isfile(os.path.join(root, p))
    js = [p for p in changed if p.endswith(".js") and exists(p)]
    py = [p for p in changed if p.endswith(".py") and exists(p)]
    php = [p for p in changed if p.endswith(".php") and exists(p)]
    json_files = [p for p in changed if p.endswith(".json") and exists(p)]

    if js and shutil.which("node"):
        for p in js:
            rc, o = run(["node", "--check", p], root)
            if rc:
                add("node --check failed: " + p, o)

    for p in py:
        rc, o = run([sys.executable, "-I", "-c", "import sys;compile(open(sys.argv[1],encoding='utf-8').read(),sys.argv[1],'exec')", p], root)
        if rc:
            add("Python syntax error: " + p, o)

    if php:
        if shutil.which("php"):
            for p in php:
                rc, o = run(["php", "-l", p], root)
                if rc:
                    add("php -l failed: " + p, o)
        else:
            rc, o = run([sys.executable, "-I", ".claude/skills/atlas-release/scripts/php_balance.py"] + php, root)
            if rc:
                add("PHP brackets unbalanced (php not on PATH)", o)

    for p in json_files:
        try:
            with open(os.path.join(root, p), encoding="utf-8") as f:
                json.load(f)
        except Exception as e:  # noqa: BLE001
            add("invalid JSON: " + p, str(e))

    # Counts: computed from reference.json, repo sources only (no network, no page build).
    if any(p.startswith(("atlas/", "updater/")) for p in changed) and exists("tools/consistency_scan.py"):
        rc, o = run([sys.executable, "-I", "tools/consistency_scan.py"], root)
        if rc:
            add("consistency_scan.py found a stale count", o)

    # Cache-busters: a changed asset needs a new ?v= in atlas/index.html (see atlas-release, step 3).
    assets = {"atlas/atlas-main.js": "atlas-main.js", "atlas/atlas-v2.css": "atlas-v2.css", "atlas/config.js": "config.js"}
    rc, diff = run(["git", "diff", "HEAD", "-U0", "--", "atlas/index.html", "atlas/atlas-v2.js"], root, 20)
    for path, name in assets.items():
        if path in changed and not re.search(r"^\+.*%s\?v=" % re.escape(name), diff, re.M):
            add("%s changed but ?v= for it was not bumped in atlas/index.html" % name, "")
    if "atlas/atlas-v2.js" in changed and not re.search(r"^\+.*atlas-v2\.js\?v=", diff, re.M):
        add("atlas-v2.js changed but its ?v= was not bumped in atlas/index.html", "")

    if not problems:
        return 0
    sys.stderr.write(
        "Stop-hook checks failed. Fix these before finishing (or tell David plainly why a check does not apply):\n"
        + "\n".join(problems) + "\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
