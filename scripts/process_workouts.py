#!/usr/bin/env python3
"""Workout data -> Jekyll pages + analytics.
Inputs: Apple export.zip and/or Health Auto Export JSON (workouts, Version 2).
Usage: python3 scripts/process_workouts.py [files...] --site DIR --store store.json
"""
import argparse, bisect, json, math, re, zipfile, xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

HR = "HKQuantityTypeIdentifierHeartRate"

def dt(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S %z")

def stream(z, name, tag):
    with z.open(name) as f:
        ctx = ET.iterparse(f, events=("start", "end"))
        _, root = next(ctx)
        depth = 0
        for event, el in ctx:
            if event == "start":
                depth += 1
                continue
            depth -= 1
            if el.tag == tag:
                yield el
            if depth == 0:
                root.clear()

def num(value, unit):
    """Normalise to km, kcal, minutes."""
    factor = {"mi": 1.609344, "m": 0.001, "yd": 0.0009144, "kJ": 0.239006, "s": 1/60, "hr": 60}
    return float(value or 0) * factor.get(unit, 1)

def parse(path, since):
    with zipfile.ZipFile(path) as z:
        name = max((i for i in z.infolist() if i.filename.endswith(".xml") and "cda" not in i.filename),
                   key=lambda i: i.file_size).filename
        out = []
        for w in stream(z, name, "Workout"):
            if since and w.get("startDate")[:10] < since:
                continue
            kind = w.get("workoutActivityType").replace("HKWorkoutActivityType", "")
            s = {"start": dt(w.get("startDate")), "end": dt(w.get("endDate")),
                 "sport": re.sub(r"(?<=[a-z])(?=[A-Z])", " ", kind),
                 "min": num(w.get("duration"), w.get("durationUnit")),
                 "km": num(w.get("totalDistance"), w.get("totalDistanceUnit")),
                 "kcal": num(w.get("totalEnergyBurned"), w.get("totalEnergyBurnedUnit")),
                 "avg": None, "max": None, "beats": []}
            for st in w.findall("WorkoutStatistics"):
                t = st.get("type")
                if "Distance" in t:
                    s["km"] = num(st.get("sum"), st.get("unit"))
                elif t.endswith("ActiveEnergyBurned"):
                    s["kcal"] = num(st.get("sum"), st.get("unit"))
                elif t == HR and st.get("average"):
                    s["avg"], s["max"] = float(st.get("average")), float(st.get("maximum", 0))
            out.append(s)
        out.sort(key=lambda s: s["start"])
        # fall back to raw heart rate records for workouts without statistics
        todo = [s for s in out if s["avg"] is None]
        if todo:
            starts = [s["start"] for s in todo]
            for r in stream(z, name, "Record"):
                if r.get("type") == HR:
                    when = dt(r.get("startDate"))
                    i = bisect.bisect_right(starts, when) - 1
                    if i >= 0 and when <= todo[i]["end"]:
                        todo[i]["beats"].append(float(r.get("value")))
            for s in todo:
                if s["beats"]:
                    s["avg"], s["max"] = sum(s["beats"]) / len(s["beats"]), max(s["beats"])
    return out

# Map app/localised names onto one label per sport; extend as needed.
ALIASES = {"Outdoor Cycling": "Cycling", "Indoor Cycling": "Cycling", "Outdoor Run": "Running",
           "Indoor Run": "Running", "Outdoor Walk": "Walking", "Indoor Walk": "Walking"}

def parse_json(path, since):
    """Health Auto Export JSON. Route and raw series are ignored."""
    raw = Path(path).read_text(encoding="utf-8-sig").strip()
    if not raw:
        return []
    try:
        doc = json.loads(raw)
    except json.JSONDecodeError:
        print(f"Skipping invalid JSON: {path}")
        return []
    doc = doc.get("data", doc)
    # ... keep the rest of parse_json unchanged
    out = []
    for w in doc.get("workouts", []):
        if since and w["start"][:10] < since:
            continue
        def q(*keys):
            v = w
            for k in keys:
                v = (v or {}).get(k)
            return v or {}
        dist, kcal = q("distance"), q("activeEnergyBurned")
        out.append({"detail": detail(w), "start": dt(w["start"]), "sport": ALIASES.get(w["name"], w["name"]),
                    "min": w["duration"] / 60,
                    "km": num(dist.get("qty"), dist.get("units")),
                    "kcal": num(kcal.get("qty"), kcal.get("units")),
                    "avg": q("heartRate", "avg").get("qty") or q("avgHeartRate").get("qty"),
                    "max": q("heartRate", "max").get("qty") or q("maxHeartRate").get("qty")})
    return out

TRIM_M = 300   # route points this close to the start or finish are never published
SKIP = {"id", "name", "start", "end", "duration", "route", "source"}

def meters(a, b):
    lat = math.radians((a[0] + b[0]) / 2)
    return 111_320 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(lat))

def thin(rows, limit=400):
    return rows[::max(1, len(rows) // limit)]

def detail(w):
    """Everything publishable about one workout from the app's JSON (v2)."""
    d = {"end": w.get("end"), "metrics": {}, "series": {}, "route": []}
    for key, v in w.items():
        if key in SKIP:
            continue
        label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key).capitalize()
        if isinstance(v, dict) and "qty" in v:
            q, u = v["qty"], v.get("units", "")
            if u == "degF":
                q, u = (q - 32) * 5 / 9, "degC"
            d["metrics"][label] = f"{round(q, 2)} {u}".strip()
        elif key == "heartRate":
            for k, x in v.items():
                d["metrics"][f"Heart rate {k}"] = f"{round(x['qty'])} bpm"
        elif isinstance(v, (str, int, float)):
            d["metrics"][label] = str(v)
        elif isinstance(v, list):
            pts = [[x["date"][11:16], x.get("qty", x.get("Avg"))] for x in v
                   if isinstance(x, dict) and "date" in x]
            pts = [x for x in pts if x[1] is not None]
            if pts:
                d["series"][label] = thin(pts)
    route = [(x.get("latitude", x.get("lat")), x.get("longitude", x.get("lon"))) for x in w.get("route", [])]
    if route and TRIM_M:
        ends = (route[0], route[-1])
        route = [p for p in route if all(meters(p, e) > TRIM_M for e in ends)]
    d["route"] = [list(p) for p in thin(route, 800)]
    return d

def svg(points, width, height, colour):
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return (f'<div><svg viewBox="-5 -5 {width+10} {height+10}" style="width:100%;max-width:{width}px">'
            f'<polyline fill="none" stroke="{colour}" stroke-width="2" points="{pts}"/></svg></div>')

def chart(label, rows):
    values = [v for _, v in rows]
    lo, hi = min(values), max(values)
    pts = [(i * 600 / max(1, len(values) - 1), 120 - (v - lo) * 120 / ((hi - lo) or 1))
           for i, v in enumerate(values)]
    return (f"#### {label}\n\n{rows[0][0]} to {rows[-1][0]}, min {lo:g}, max {hi:g}\n\n"
            + svg(pts, 600, 120, "#d9534f"))

def route_map(route):
    k = math.cos(math.radians(route[0][0]))
    xs, ys = [p[1] * k for p in route], [p[0] for p in route]
    scale = 400 / (max(max(xs) - min(xs), max(ys) - min(ys)) or 1)
    return "#### Route\n\n" + svg([((x - min(xs)) * scale, (max(ys) - y) * scale) for x, y in zip(xs, ys)],
                                  400, 400, "#0275d8")

def render(s, d):
    end = f" to {d['end'][11:16]}" if d.get("end") else ""
    out = [f"### {s['sport']}, {s['start']:%H:%M}{end}"]
    if d["metrics"]:
        out.append(table(["Metric", "Value"], sorted(d["metrics"].items())))
    out += [chart(k, v) for k, v in sorted(d["series"].items())]
    if len(d["route"]) > 1:
        out.append(route_map(d["route"]))
    return "\n\n".join(out)

def analytics(data):
    today = datetime.now(data[-1]["start"].tzinfo).date()
    def window(first, last):
        return [s for s in data if first <= (today - s["start"].date()).days < last]
    def ytd(year):
        return [s for s in data if s["start"].year == year
                and (s["start"].month, s["start"].day) <= (today.month, today.day)]
    head = ["", "Sessions", "Time", "km", "kcal"]
    names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    wd = grouped(data, lambda s: s["start"].weekday())
    hr = []
    for sport, g in sorted(grouped(data, lambda s: s["sport"]).items()):
        avgs = [s["avg"] for s in g if s["avg"]]
        maxs = [s["max"] for s in g if s["max"]]
        hr.append([sport, hm(sum(s["min"] for s in g) / len(g)),
                   f(sum(avgs) / len(avgs) if avgs else None), f(max(maxs) if maxs else None)])
    return [
        "## Trend", table(head, [totals("Last 28 days", window(0, 28)),
                                 totals("Previous 28 days", window(28, 56))]),
        "## Year to date", table(head, [totals(y, ytd(y)) for y in (today.year, today.year - 1)]),
        "## Intensity", table(["Sport", "Avg session", "Avg HR", "Peak HR"], hr),
        "## By weekday", table(head, [totals(names[d], wd[d]) for d in range(7) if d in wd]),
    ]

def hm(minutes):
    h, m = divmod(round(minutes), 60)
    return f"{h} h {m:02d}" if h else f"{m} min"

def f(v, digits=0):
    return f"{v:.{digits}f}" if v else "–"

def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(map(str, r)) + " |" for r in rows])

def totals(label, group):
    return [label, len(group), hm(sum(s["min"] for s in group)),
            f(sum(s["km"] for s in group), 1), f(sum(s["kcal"] for s in group))]

def grouped(items, key):
    g = defaultdict(list)
    for s in items:
        g[key(s)].append(s)
    return g

def page(title, extra, body):
    return f'---\nlayout: page\ntitle: "{title}"\n{extra}---\n\n{body}\n'

def main():
    p = argparse.ArgumentParser()
    p.add_argument("inputs", nargs="*", help="export.zip and/or .json files")
    p.add_argument("--site", default=".")
    p.add_argument("--since")
    p.add_argument("--store", default="_data/workouts.json", help="history kept between runs, outside the repo")
    a = p.parse_args()
    data = []
    for item in a.inputs:
        p = Path(item)
        # Skip missing or 0-byte files
        if not p.exists() or p.stat().st_size == 0:
            print(f"Skipping empty or missing file: {item}")
            continue
        try:
            data += (parse if item.endswith(".zip") else parse_json)(item, a.since)
        except (json.JSONDecodeError, zipfile.BadZipFile) as e:
            print(f"Skipping invalid file {item}: {e}")

    # Stop early with exit code 0 if the new commit contained no workouts
    if not data:
        print("No new workouts in this commit. Skipping rebuild and AI summary.")
        return
    
    store = Path(a.store).expanduser()
    store.parent.mkdir(parents=True, exist_ok=True)
    merged = {}
    if store.exists():
        for s in json.loads(store.read_text(encoding="utf-8")):
            s["start"] = datetime.fromisoformat(s["start"])
            merged[s["start"]] = s
    details = store.parent / "workout_details"
    details.mkdir(parents=True, exist_ok=True)
    for s in data:
        if "detail" in s:
            (details / f"{s['start']:%Y%m%d-%H%M%S}.json").write_text(json.dumps(s.pop("detail")), encoding="utf-8")
        s.pop("beats", None)
        s.pop("end", None)
        if s["start"] in merged:      # same session from another source: keep its label
            s["sport"] = merged[s["start"]]["sport"]
        merged[s["start"]] = s
    data = sorted(merged.values(), key=lambda s: s["start"])
    if not data:
        raise SystemExit("No workout found.")
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps([{**s, "start": s["start"].isoformat()} for s in data], indent=1), encoding="utf-8")
    site = Path(a.site)
    days_dir = site / "_workouts"
    days_dir.mkdir(parents=True, exist_ok=True)

    days = grouped(data, lambda s: f"{s['start']:%Y-%m-%d}")
    for day, group in days.items():
        rows = [[f"{s['start']:%H:%M}", s["sport"], hm(s["min"]), f(s["km"], 2), f(s["kcal"]),
                 f(s["avg"]), f(s["max"])] for s in group]
        body = table(["Start", "Sport", "Duration", "km", "kcal", "Avg HR", "Max HR"], rows)
        for s in group:
            extra = details / f"{s['start']:%Y%m%d-%H%M%S}.json"
            if extra.exists():
                body += "\n\n" + render(s, json.loads(extra.read_text(encoding="utf-8")))
        (days_dir / f"{day}.md").write_text(
            page(f"Workouts {day}", f"date: {day}\n", body + "\n\n[Summary](/workouts/)"), encoding="utf-8")

    head = ["", "Sessions", "Time", "km", "kcal"]
    sports = sorted(grouped(data, lambda s: s["sport"]).items(), key=lambda kv: -sum(s["min"] for s in kv[1]))
    years = sorted(grouped(data, lambda s: s["start"].year).items(), reverse=True)
    months = sorted(grouped(data, lambda s: f"{s['start']:%Y-%m}").items(), reverse=True)
    top = max(sum(s["min"] for s in g) for _, g in months) or 1
    weeks = sorted({s["start"].date() - timedelta(days=s["start"].weekday()) for s in data})
    best = run = 1
    for prev, cur in zip(weeks, weeks[1:]):
        run = run + 1 if (cur - prev).days == 7 else 1
        best = max(best, run)
    longest = max(data, key=lambda s: s["min"])
    far = max(data, key=lambda s: s["km"])
    link = lambda s: f"[{s['start']:%Y-%m-%d}](/workouts/{s['start']:%Y-%m-%d}/)"

    body = [
        f"{len(data)} sessions over {len(days)} days, {hm(sum(s['min'] for s in data))} in total, "
        f"from {data[0]['start']:%Y-%m-%d} to {data[-1]['start']:%Y-%m-%d}.",
        "## By sport", table(head, [totals(k, g) for k, g in sports]),
        *analytics(data),
        "## By year", table(head, [totals(k, g) for k, g in years]),
        "## By month",
        table(["Month", "Time", ""], [[k, hm(sum(s["min"] for s in g)),
              "█" * max(1, round(20 * sum(s["min"] for s in g) / top))] for k, g in months]),
        "## Records",
        f"- Longest session: {longest['sport']}, {hm(longest['min'])}, {link(longest)}\n"
        + (f"- Longest distance: {far['sport']}, {far['km']:.1f} km, {link(far)}\n" if far["km"] else "")
        + f"- Longest streak: {best} consecutive active weeks",
        "## Daily log",
        "\n".join(f"- [{d}](/workouts/{d}/): " + ", ".join(s["sport"] for s in g)
                  for d, g in sorted(days.items(), reverse=True)),
    ]
    (site / "workouts.markdown").write_text(
        page("Workouts", "permalink: /workouts/\n", "\n\n".join(body)), encoding="utf-8")
    print(f"{len(data)} sessions, {len(days)} day pages -> {site}")

if __name__ == "__main__":
    main()
