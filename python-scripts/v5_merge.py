"""Merge HWiNFO CSV logs with the sensor service heartbeat log onto a 10 s grid.

Output columns: t (local ISO), cpu_w, gpu_w, rad_rpm, pump_rpm, front_rpm, opt_rpm,
ccd1, tctl, gpu_c, rad_c, intake_c, room_c, delta.
delta = rad_c - min(intake_c, room_c), the same definition FanControl uses for Water Delta.

Usage: python v5_merge.py out.csv hwinfo1.csv [hwinfo2.csv ...]
"""
import csv
import datetime as dt
import re
import sys
from bisect import bisect_left
from pathlib import Path

GRID = 10
HEARTBEATS = [Path(r"C:\Tools\sensor_service.log.2"), Path(r"C:\Tools\sensor_service.log.1"), Path(r"C:\Tools\sensor_service.log")]
HB = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\.\d+ \S+ \[Information\] Heartbeat: radiator=([\d.]+) intake=([\d.]+) room=([\d.]+)")
COLS = {
    "cpu_w": "CPU Package Power [W]", "gpu_w": "GPU Power [W]", "rad_rpm": "Chassis1 [RPM]",
    "pump_rpm": "CPU [RPM]", "front_rpm": "Chassis2 [RPM]", "opt_rpm": "CPU_OPT [RPM]",
    "ccd1": "CPU CCD1 (Tdie)", "tctl": "CPU (Tctl/Tdie)", "gpu_c": "GPU Temperature",
}


def load_heartbeats():
    rows = []
    for p in HEARTBEATS:
        if not p.exists():
            continue
        with open(p, encoding="utf-8", errors="ignore") as f:
            for line in f:
                m = HB.match(line)
                if m:
                    rows.append((dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"), float(m.group(2)), float(m.group(3)), float(m.group(4))))
    rows.sort()
    return rows


def load_hwinfo(path):
    out = []
    with open(path, newline="", encoding="latin-1") as f:
        r = csv.reader(f)
        h = next(r)
        ix = {}
        for k, name in COLS.items():
            ix[k] = next(i for i, x in enumerate(h) if x.startswith(name))
        for row in r:
            try:
                t = dt.datetime.strptime(row[0] + " " + row[1].split(".")[0], "%d.%m.%Y %H:%M:%S")
                out.append((t, {k: float(row[i]) for k, i in ix.items()}))
            except (ValueError, IndexError):
                continue
    return out


def interp(hb, times, t, col):
    i = bisect_left(times, t)
    if i == 0 or i >= len(hb):
        return None
    a, b = hb[i - 1], hb[i]
    span = (b[0] - a[0]).total_seconds()
    if span > 90:
        return None
    w = (t - a[0]).total_seconds() / span
    return a[col] + w * (b[col] - a[col])


def main():
    out_path, files = sys.argv[1], sys.argv[2:]
    hb = load_heartbeats()
    times = [x[0] for x in hb]
    buckets = {}
    for f in files:
        for t, d in load_hwinfo(f):
            key = t.replace(second=t.second - t.second % GRID)
            buckets.setdefault(key, []).append(d)
    n = 0
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t"] + list(COLS) + ["rad_c", "intake_c", "room_c", "delta"])
        for key in sorted(buckets):
            mid = key + dt.timedelta(seconds=GRID / 2)
            rad, intake, room = (interp(hb, times, mid, c) for c in (1, 2, 3))
            if rad is None:
                continue
            ds = buckets[key]
            vals = [round(sum(d[k] for d in ds) / len(ds), 2) for k in COLS]
            w.writerow([key.isoformat(sep=" ")] + vals + [round(rad, 3), round(intake, 3), round(room, 2), round(rad - min(intake, room), 3)])
            n += 1
    print("heartbeats", len(hb), hb[0][0], "->", hb[-1][0], "| merged rows", n)


if __name__ == "__main__":
    main()
