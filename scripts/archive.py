#!/usr/bin/env python3
"""Freeze a past election into docs/arhiv/<id>.json.

  python3 scripts/archive.py 2026-10-11

Reads archive/<id>/config.json and the trend recorded on the night
(archive/<id>/state/history.json), fetches DVK's final data, and lists the
result in docs/arhiv/index.json so the page shows it as a tab.
"""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
eid = sys.argv[1]
src = os.path.join(ROOT, "archive", eid)
out = os.path.join(ROOT, "docs", "arhiv", f"{eid}.json")
if os.path.exists(out):
    os.remove(out)
env = {**os.environ, "CONFIG": os.path.join(src, "config.json"), "OUT": out, "STATE": os.path.join(src, "state")}
rc = subprocess.call([sys.executable, os.path.join(ROOT, "scripts", "build.py")], env=env)
if rc != 0:
    sys.exit(rc)

d = json.load(open(out, encoding="utf-8"))
for r in d["refs"]:
    if r["final"] and r["hist"]:
        r["hist"][-1]["t"] = "končni"   # final result was published days later
    r.pop("proj", None)                 # no forecast for a finished count
json.dump(d, open(out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

idx_p = os.path.join(ROOT, "docs", "arhiv", "index.json")
idx = json.load(open(idx_p, encoding="utf-8")) if os.path.exists(idx_p) else []
idx = [e for e in idx if e["id"] != eid] + [{"id": eid, "label": d["date"], "title": d["title"], "file": f"arhiv/{eid}.json"}]
idx.sort(key=lambda e: e["id"], reverse=True)
json.dump(idx, open(idx_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("archived", eid, [(r["slug"], r["final"], round(r["za"] / r["velj"], 4)) for r in d["refs"]])
