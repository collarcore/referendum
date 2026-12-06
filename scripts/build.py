#!/usr/bin/env python3
"""Fetch DVK referendum results and write docs/data.json.

Exit codes:
  0   new data written (DVK timestamp changed)
  10  nothing new
  20  fetch failed or DVK served an incomplete/older file (nothing written)

  build.py --check   exit 0 if polling should continue (inside window, not final), else 1
"""
import datetime
import json
import os
import sys
import time
import urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# CONFIG / OUT / STATE env vars let scripts/archive.py reuse this for past elections.
CFG = json.load(open(os.environ.get("CONFIG") or os.path.join(ROOT, "config.json"), encoding="utf-8"))
TZ = ZoneInfo("Europe/Ljubljana")
OUT = os.environ.get("OUT") or os.path.join(ROOT, "docs", "data.json")
STATE = os.environ.get("STATE") or os.path.join(ROOT, "state")
HIST_P = os.path.join(STATE, "history.json")
SNAP_P = os.path.join(STATE, "snaps.json")
UA = "Mozilla/5.0 (compatible; referendum-tracker; +https://github.com/collarcore/referendum)"


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def local_dt(s):
    return datetime.datetime.fromisoformat(s).replace(tzinfo=TZ)


def check():
    now = datetime.datetime.now(TZ)
    w = CFG.get("window", {})
    if w.get("start") and now < local_dt(w["start"]):
        print("before window"); return 1
    if w.get("end") and now > local_dt(w["end"]):
        print("after window"); return 1
    old = load(OUT, {})
    if old.get("refs") and all(r.get("final") for r in old["refs"]):
        print("all final"); return 1
    return 0


def fetch(slug):
    url = f"https://volitve.dvk-rs.si/{slug}/data/data.json?t={int(time.time())}"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Cache-Control": "no-cache", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8-sig"))


def nice(naz):
    t = naz.split(" - ", 1)[-1].title()
    for w in (" Pri ", " Na ", " Ob ", " V "):
        t = t.replace(w, w.lower())
    return t.replace("Novo Mesto", "Novo mesto")


def votes(rez):
    if not rez:
        return {}
    g = {r["st"]: r["gl"] for r in rez.get("rez", [])}
    return {"za": g.get(1, 0), "proti": g.get(0, 0), "glas": rez.get("glas") or 0,
            "velj": rez.get("velj") or 0, "nev": rez.get("nev") or 0}


def ud(x, k="prc"):
    return (x or {}).get(k) or 0


def ts_epoch(ts):
    # DVK writes Ljubljana wall-clock time with a misleading "Z" suffix.
    return int(local_dt(ts[:19]).timestamp() * 1000)


def project(s, ss, ts):
    """District-level projections of the final ZA share and PROTI votes."""
    def zv(o):
        return {r["st"]: r["gl"] for r in (o.get("rez") or {}).get("rez", [])}

    cur_ok = {o["rpeid"]: [zv(o).get(1, 0), (o.get("rez") or {}).get("velj") or 0]
              for e in s.get("enote") or [] for o in e.get("okraji") or []}
    if ss and ss[-1]["ts"] == ts:
        ss.pop()
    prev_ok = ss[-1]["ok"] if ss else None
    ss.append({"ts": ts, "ok": cur_ok})
    del ss[:-2]

    have_m = prev_ok is not None
    pz = pp = mz = mp = 0.0
    for e in s.get("enote") or []:
        er = e.get("rez") or {}
        eg = zv(e)
        e_v, e_g = er.get("velj") or 0, er.get("glas") or 0
        for o in e.get("okraji") or []:
            og = zv(o)
            orz = o.get("rez") or {}
            g, v = orz.get("glas") or 0, orz.get("velj") or 0
            total = (o.get("udel") or {}).get("gl") or g
            rem = max(total - g, 0)
            if v:
                zs, vr = og.get(1, 0) / v, v / g
            elif e_v:
                zs, vr = eg.get(1, 0) / e_v, e_v / e_g
            else:
                zs, vr = 0.5, 0.99
            pz += og.get(1, 0) + rem * vr * zs
            pp += og.get(0, 0) + rem * vr * (1 - zs)
            if have_m:
                z0, v0 = prev_ok.get(o["rpeid"], [0, 0])
                dz, dv = og.get(1, 0) - z0, v - v0
                if dv >= 150:
                    ms = dz / dv
                else:
                    ez0 = sum((prev_ok.get(x["rpeid"]) or [0, 0])[0] for x in e["okraji"])
                    ev0 = sum((prev_ok.get(x["rpeid"]) or [0, 0])[1] for x in e["okraji"])
                    ms = (eg.get(1, 0) - ez0) / (e_v - ev0) if e_v - ev0 >= 400 else zs
                ms = min(max(ms, 0), 1)
                mz += og.get(1, 0) + rem * vr * ms
                mp += og.get(0, 0) + rem * vr * (1 - ms)
    # Votes counted outside the districts (special polling stations): national minus districts.
    nat = zv(s)
    xz = max(nat.get(1, 0) - sum(v[0] for v in cur_ok.values()), 0)
    xp = max(nat.get(0, 0) - sum(zv(o).get(0, 0) for e in s.get("enote") or [] for o in e.get("okraji") or []), 0)
    pz += xz; pp += xp
    proj = {"dz": round(pz / (pz + pp), 6) if pz + pp else None, "dProti": round(pp)}
    if have_m and mz + mp:
        mz += xz; mp += xp
        proj["mz"] = round(mz / (mz + mp), 6)
        proj["mProti"] = round(mp)
    return proj


def build():
    old = load(OUT, {})
    old_ts = {r["slug"]: r.get("ts") for r in old.get("refs", [])}
    hist = load(HIST_P, {})
    snaps = load(SNAP_P, {})
    out, changed = [], False

    for ref in CFG["refs"]:
        slug = ref["slug"]
        try:
            d = fetch(slug)
            s, n = d["slovenija"], d["nastavitve"]
        except Exception as ex:
            print(f"{slug}: fetch failed: {ex!r}")
            return 20
        ts = n["timestamp"]
        if old_ts.get(slug) and ts < old_ts[slug]:
            print(f"{slug}: DVK served an older file ({ts} < {old_ts[slug]})")
            return 20
        has_rez = bool(n.get("has_rezultat"))
        if has_rez and (not s.get("rez") or any(not e.get("rez") for e in s.get("enote") or [])):
            print(f"{slug}: incomplete file at {ts}")
            return 20
        if ts != old_ts.get(slug):
            changed = True

        enote = []
        for e in s.get("enote") or []:
            enote.append({
                "naz": nice(e["naz"]), "id": e["rpeid"], **votes(e.get("rez")),
                "udel": ud(e.get("udel")), "udelGl": ud(e.get("udel"), "gl"), "upr": ud(e.get("udel"), "upr"),
                "presteto": e.get("prestetih_glasov") or 0,
                "okraji": [{"naz": nice(o["naz"]), **votes(o.get("rez")),
                            "udel": ud(o.get("udel")), "udelGl": ud(o.get("udel"), "gl"),
                            "presteto": o.get("prestetih_glasov") or 0}
                           for o in e.get("okraji") or []],
            })
        r = {**ref, "url": f"https://volitve.dvk-rs.si/{slug}/#/rezultati",
             "ts": ts, "tsEpoch": ts_epoch(ts), "final": bool(n.get("is_final")), "hasRez": has_rez,
             **votes(s.get("rez")),
             "upr": ud(s.get("udel"), "upr"), "udelGl": ud(s.get("udel"), "gl"), "udel": ud(s.get("udel")),
             "udelCas": n.get("cas_udelezba"), "udel11": ud(s.get("udel_11")) or None, "udel16": ud(s.get("udel_16")) or None,
             "presteto": s.get("prestetih_glasov") or 0, "enote": enote}

        h = hist.setdefault(slug, [])
        if has_rez and r.get("velj"):
            proj = project(s, snaps.setdefault(slug, []), ts)
            t = ts[11:16]
            pt = {"t": t, "p": round(r["presteto"], 4), "z": round(r["za"] / r["velj"], 6)}
            if h and h[-1]["t"] == t:
                h[-1] = pt
            elif not h or pt["p"] >= h[-1]["p"]:
                h.append(pt)
            pts = h[-4:]
            if len(pts) >= 3:
                mx = sum(q["p"] for q in pts) / len(pts)
                my = sum(q["z"] for q in pts) / len(pts)
                den = sum((q["p"] - mx) ** 2 for q in pts)
                if den:
                    proj["tz"] = round(my + sum((q["p"] - mx) * (q["z"] - my) for q in pts) / den * (1 - mx), 6)
            vals = [v for v in (proj.get("dz"), proj.get("tz"), proj.get("mz")) if v is not None]
            if proj.get("mz") is not None:
                proj["point"] = proj["mz"]
            elif proj.get("dz") is not None and proj.get("tz") is not None:
                proj["point"] = round((proj["dz"] + proj["tz"]) / 2, 6)
            else:
                proj["point"] = proj.get("dz")
            proj["lo"], proj["hi"] = (min(vals), max(vals)) if vals else (None, None)
            proj["proti"] = proj.get("mProti") or proj.get("dProti")
            r["proj"] = proj
        r["hist"] = h
        out.append(r)
        status = f'ZA {r["za"] / r["velj"]:.2%} PROTI {r["proti"]} counted {r["presteto"]:.1%}' if r.get("velj") else f'turnout {r["udel"]:.2%} ({r["udelCas"]})'
        print(f"{slug} {ts} {'FINAL ' if r['final'] else ''}{status}")

    if not changed:
        print("unchanged")
        return 10
    os.makedirs(STATE, exist_ok=True)
    payload = {"title": CFG["title"], "date": CFG["date"], "compare": CFG.get("compare"), "note": CFG.get("note"),
               "generated": int(time.time() * 1000), "refs": out}
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    with open(HIST_P, "w", encoding="utf-8") as f:
        json.dump(hist, f, indent=0)
    with open(SNAP_P, "w", encoding="utf-8") as f:
        json.dump(snaps, f)
    print("written")
    return 0


if __name__ == "__main__":
    sys.exit(check() if "--check" in sys.argv else build())
