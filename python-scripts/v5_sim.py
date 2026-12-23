"""Simulate FanControl profiles: static effective-command tables, closed-loop scenarios and log replay.

Approximations (not FanControl's source code):
- Graph curves interpolate linearly between points.
- Hysteresis: a curve re-evaluates only after the temperature has stayed outside the hysteresis band,
  relative to the last applied temperature, for the whole response time.
- Controls move toward the mixed target by the configured step per second.
- Thermal plant: first-order Water Delta model from v5_model.py. Extrapolation below about 800 RPM at
  gaming load is outside the measured range.

Usage: python v5_sim.py merged.csv model.json profile1.json [profile2.json ...] [--replay hwinfo.csv ...]
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import v5_merge  # noqa: E402

CCD1 = "/amdcpu/0/temperature/3"
GPU = "NVApiWrapper/0-GB203-A/sensor/0"
RAD = "File/Radiator temp"
DELTA = "Mix/Water Delta"


def interp(pts, x):
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


class Curve:
    def __init__(self, c, shift=0.0):
        self.name = c["Name"]
        self.src = c["SelectedTempSource"]["Identifier"]
        self.pts = [(float(a) + shift, float(b)) for a, b in (p.split(",") for p in c["Points"])]
        h = c["HysteresisConfig"]
        self.ru, self.rd = h["ResponseTimeUp"], h["ResponseTimeDown"]
        self.hu, self.hd, self.lim = h["HysteresisValueUp"], h["HysteresisValueDown"], h["IgnoreHysteresisAtLimits"]
        self.reset()

    def reset(self):
        self.applied, self.out, self.tu, self.td = None, 0.0, 0.0, 0.0

    def static(self, temps):
        return interp(self.pts, temps[self.src])

    def step(self, temps, dt):
        t = temps[self.src]
        if self.applied is None:
            self.applied, self.out = t, interp(self.pts, t)
            return self.out
        at_lim = self.lim and (t <= self.pts[0][0] or t >= self.pts[-1][0])
        if t > self.applied + (0 if at_lim else self.hu):
            self.tu, self.td = self.tu + dt, 0.0
            if self.tu >= self.ru:
                self.applied, self.out, self.tu = t, interp(self.pts, t), 0.0
        elif t < self.applied - (0 if at_lim else self.hd):
            self.td, self.tu = self.td + dt, 0.0
            if self.td >= self.rd:
                self.applied, self.out, self.td = t, interp(self.pts, t), 0.0
        else:
            self.tu = self.td = 0.0
        return self.out


class Profile:
    def __init__(self, path, label=None, guard_shift=0.0):
        cfg = json.load(open(path, encoding="utf-8-sig"))["Main"]
        self.label = label or Path(path).stem.replace("AIO - ", "")
        self.curves, self.mixes = {}, {}
        for c in cfg["FanCurves"]:
            if "Points" in c:
                self.curves[c["Name"]] = Curve(c, guard_shift if "radiator high" in c["Name"] else 0.0)
            else:
                self.mixes[c["Name"]] = [x["Name"] for x in c["SelectedFanCurves"]]
        self.ctl = {}
        for c in cfg["Controls"]:
            if c["Enable"]:
                key = {"Radiator fans": "rad", "Pump + VRM": "pump", "Noctua front": "front"}[c["NickName"]]
                self.ctl[key] = {"curve": c["SelectedFanCurve"]["Name"], "up": c["SelectedCommandStepUp"], "down": c["SelectedCommandStepDown"],
                                 "cal": [(float(a), float(b)) for a, b in c["Calibration"]], "cmd": None}

    def members(self, name):
        return self.mixes.get(name, [name])

    def reset(self):
        for c in self.curves.values():
            c.reset()
        for c in self.ctl.values():
            c["cmd"] = None

    def static(self, temps):
        out = {}
        for key, c in self.ctl.items():
            parts = {n: self.curves[n].static(temps) for n in self.members(c["curve"])}
            out[key] = (max(parts.values()), parts)
        return out

    def step(self, temps, dt):
        out = {}
        for key, c in self.ctl.items():
            parts = {n: self.curves[n].step(temps, dt) for n in self.members(c["curve"])}
            target = max(parts.values())
            if c["cmd"] is None:
                c["cmd"] = target
            elif target > c["cmd"]:
                c["cmd"] = min(target, c["cmd"] + c["up"] * dt)
            else:
                c["cmd"] = max(target, c["cmd"] - c["down"] * dt)
            out[key] = (c["cmd"], max(parts, key=parts.get))
        return out

    def rpm(self, key, cmd):
        return interp(self.ctl[key]["cal"], max(cmd, self.ctl[key]["cal"][0][0]))


def fit_cpu(merged):
    rows = list(csv.DictReader(open(merged, encoding="utf-8")))
    w = np.array([float(r["cpu_w"]) for r in rows])
    p = np.clip(np.array([float(r["pump_rpm"]) for r in rows]), 500, None) / 1000
    y = np.array([float(r["ccd1"]) - float(r["rad_c"]) for r in rows])
    X = np.column_stack([np.ones(len(w)), w, w * w, w / p])
    k, *_ = np.linalg.lstsq(X, y, rcond=None)
    hi = w > 110
    print("ccd1 - probe = %.2f + %.4f W + %.6f W^2 + %.4f W/pump_krpm | rmse %.2f | bias at >110 W %+.2f (n=%d)" % (*k, np.sqrt(np.mean((X @ k - y) ** 2)), np.mean((X @ k - y)[hi]), hi.sum()))
    g = np.array([float(r["gpu_w"]) for r in rows])
    game = g > 200
    print("gaming medians: cpu %.0f W, gpu %.0f W, gpu temp %.0f C" % (np.median(w[game]), np.median(g[game]), np.median([float(r["gpu_c"]) for r, m in zip(rows, game) if m])))
    return (lambda cw, pk: k[0] + k[1] * cw + k[2] * cw * cw + k[3] * cw / pk), float(np.median(w[game])), float(np.median(g[game]))


def static_tables(profiles, ambients):
    deltas = [8, 9, 10, 11, 12, 13, 14, 15, 15.5, 16, 16.5, 17, 17.5, 18, 19]
    for amb in ambients:
        print("\n### Static effective command at reference air %.1f C, CPU and GPU curves idle (CCD1 60, GPU 60)" % amb)
        print("| Delta K | Probe C | " + " | ".join("%s rad %% (RPM) / pump %% / front %%" % p.label for p in profiles) + " |")
        print("|---|---|" + "---|" * len(profiles))
        for d in deltas:
            temps = {DELTA: d, RAD: amb + d, CCD1: 60, GPU: 60}
            cells = []
            for p in profiles:
                s = p.static(temps)
                guard = [v for n, v in s["rad"][1].items() if "radiator high" in n][0]
                cells.append("%.0f%s (%.0f) / %.0f / %.0f" % (s["rad"][0], "g" if guard >= s["rad"][0] and guard > 0 else "", p.rpm("rad", s["rad"][0]), s["pump"][0], s["front"][0]))
            print("| %.1f | %.1f | %s |" % (d, amb + d, " | ".join(cells)))
    print("\ng = the absolute radiator guard is the winning term.")
    print("\n### CPU curves alone (CCD1), any delta")
    print("| CCD1 C | " + " | ".join("%s steady / high / pump spike" % p.label for p in profiles) + " |")
    print("|---|" + "---|" * len(profiles))
    for t in (76, 78, 79.1, 80, 82, 84.1, 86, 88, 90, 92):
        cells = []
        for p in profiles:
            v = {n: c.static({CCD1: t}) for n, c in p.curves.items() if c.src == CCD1}
            cells.append(" / ".join("%.0f" % v[n] for n in sorted(v, key=lambda n: ("steady" not in n, "high" not in n))))
        print("| %.1f | %s |" % (t, " | ".join(cells)))


def closed_loop(p, model, cpu_dt, amb, load, minutes, start_delta, gpu_c=60.0):
    """load(t) -> (cpu_w, gpu_w). Returns trace rows (t, delta, rad_cmd, rad_rpm, pump_cmd, front_cmd, ccd1)."""
    p.reset()
    delta, pump_rpm, rad_rpm = start_delta, 1500.0, 900.0
    trace = []
    for t in range(int(minutes * 60)):
        cw, gw = load(t)
        ccd1 = amb + delta + cpu_dt(cw, pump_rpm / 1000)
        out = p.step({DELTA: delta, RAD: amb + delta, CCD1: ccd1, GPU: gpu_c}, 1.0)
        rad_rpm, pump_rpm = p.rpm("rad", out["rad"][0]), p.rpm("pump", out["pump"][0])
        eq = model["c0"] + model["a"] * cw / (rad_rpm / 1000) ** model["n"] + model["b"] * gw / (rad_rpm / 1000) ** model["m"]
        delta += (eq - delta) / model["tau"]
        trace.append((t, delta, out["rad"][0], rad_rpm, out["pump"][0], out["front"][0], ccd1, out["rad"][1], out["pump"][1]))
    return trace


def summarize(trace, tail_s=600):
    tail = trace[-tail_s:]
    pump = [r[4] for r in trace]
    changes = sum(1 for a, b in zip(pump, pump[1:]) if abs(b - a) >= 5)
    rr = [r[3] for r in tail]
    return "delta %.1f K | rad %.0f%% %.0f RPM (last 10 min %.0f-%.0f) | pump %.0f%% (%d steps) | front %.0f%% | CCD1 %.0f | rad by %s" % (
        tail[-1][1], tail[-1][2], tail[-1][3], min(rr), max(rr), tail[-1][4], changes, tail[-1][5], np.mean([r[6] for r in tail]), tail[-1][7])


def scenarios(profiles, model, cpu_dt, game_cpu, game_gpu):
    idle = lambda t: (40.0, 33.0)
    light = lambda t: (70.0, 40.0)
    game = lambda t: (game_cpu, game_gpu)
    occt = lambda t: (140.0, 35.0)
    spikes = lambda t: ((120.0, 33.0) if t % 45 < 8 else (40.0, 33.0))
    cases = [("Idle 40 W CPU, 33 W GPU, air 23.5", 23.5, idle, 60, 9.0, 45),
             ("Light desktop 70 W CPU, air 23.5", 23.5, light, 60, 9.5, 50),
             ("Desktop with 8 s 120 W bursts every 45 s", 23.5, spikes, 40, 9.5, 45),
             ("Gaming %.0f W CPU, %.0f W GPU, air 21.0" % (game_cpu, game_gpu), 21.0, game, 90, 10.0, 64),
             ("Gaming, air 23.5", 23.5, game, 90, 10.0, 64),
             ("Gaming, air 26.0", 26.0, game, 90, 10.0, 64)]
    for name, amb, load, minutes, start, gpu_c in cases:
        print("\n**%s**" % name)
        for p in profiles:
            tr = closed_loop(p, model, cpu_dt, amb, load, minutes, start, gpu_c)
            print("- %-22s %s" % (p.label, summarize(tr)))
    print("\n**OCCT-like 140 W CPU from gaming equilibrium, air 23.5, 20 min**")
    for p in profiles:
        warm = closed_loop(p, model, cpu_dt, 23.5, game, 90, 10.0, 64)[-1][1]
        p_trace = closed_loop_continue(p, model, cpu_dt, 23.5, game, occt, warm)
        print("- %-22s start delta %.1f | %s | peak CCD1 %.0f | peak probe %.1f" % (p.label, warm, summarize(p_trace, 300), max(r[6] for r in p_trace), 23.5 + max(r[1] for r in p_trace)))


def closed_loop_continue(p, model, cpu_dt, amb, first, second, start):
    switch = 20 * 60
    full = closed_loop(p, model, cpu_dt, amb, lambda t: first(t) if t < switch else second(t), 40, start, 55)
    return full[switch:]


def replay(profiles, files):
    """Open loop: what each profile would have commanded for the logged temperatures (2 s samples)."""
    hb = v5_merge.load_heartbeats()
    times = [x[0] for x in hb]
    rows = []
    for f in files:
        for t, d in v5_merge.load_hwinfo(f):
            rad, intake, room = (v5_merge.interp(hb, times, t, c) for c in (1, 2, 3))
            if rad is not None:
                rows.append((t, d, rad, rad - min(intake, room)))
    rows.sort(key=lambda r: r[0])
    print("\n### Open-loop replay over %d logged samples (%s to %s)" % (len(rows), rows[0][0], rows[-1][0]))
    classes = {"desktop (GPU < 70 W)": lambda d: d["gpu_w"] < 70 and d["cpu_w"] < 110, "gaming (GPU > 200 W)": lambda d: d["gpu_w"] > 200, "CPU load (> 110 W)": lambda d: d["cpu_w"] >= 110 and d["gpu_w"] < 200}
    print("logged CCD1 in desktop class: %s" % ", ".join("%s %.1f%%" % (k, 100 * np.mean([r[1]["ccd1"] >= v for r in rows if classes["desktop (GPU < 70 W)"](r[1])])) for k, v in ((">=78", 78), (">=79.1", 79.1), (">=84", 84))))
    for p in profiles:
        p.reset()
        prev_t, prev_pump, stats = None, None, {k: {"n": 0, "pump_steps": 0, "rad": [], "cpu_wins": 0, "spike_wins": 0, "hours": 0.0} for k in classes}
        for t, d, rad, delta in rows:
            dt = 2.0 if prev_t is None else (t - prev_t).total_seconds()
            if dt > 30 or dt <= 0:
                p.reset()
                prev_pump, dt = None, 2.0
            out = p.step({DELTA: delta, RAD: rad, CCD1: d["ccd1"], GPU: d["gpu_c"]}, dt)
            for k, test in classes.items():
                if test(d):
                    s = stats[k]
                    s["n"] += 1
                    s["hours"] += dt / 3600
                    s["rad"].append(p.rpm("rad", out["rad"][0]))
                    s["cpu_wins"] += "CPU" in out["rad"][1] and out["rad"][0] > 0
                    s["spike_wins"] += "Spike" in out["pump"][1]
                    if prev_pump is not None and abs(out["pump"][0] - prev_pump) >= 5:
                        s["pump_steps"] += 1
            prev_t, prev_pump = t, out["pump"][0]
        print("\n**%s**" % p.label)
        for k, s in stats.items():
            if s["n"]:
                r = np.array(s["rad"])
                print("- %-22s %.1f h | rad RPM p5/p50/p95 %.0f/%.0f/%.0f | pump changes %.1f per hour | CPU curve wins radiator %.1f%% | Pump Spike wins %.1f%%" % (
                    k, s["hours"], *np.percentile(r, [5, 50, 95]), s["pump_steps"] / max(s["hours"], 1e-6), 100 * s["cpu_wins"] / s["n"], 100 * s["spike_wins"] / s["n"]))


def main():
    args = sys.argv[1:]
    rp = args.index("--replay") if "--replay" in args else len(args)
    merged, model_path, prof_paths, replay_files = args[0], args[1], args[2:rp], args[rp + 1:]
    model = json.load(open(model_path))
    cpu_dt, game_cpu, game_gpu = fit_cpu(merged)
    profiles = [Profile(x) for x in prof_paths]
    v5 = [x for x in prof_paths if "V5" in x]
    if v5:
        profiles.append(Profile(v5[0], label="V5 guard +2 C (hypothetical)", guard_shift=2.0))
    static_tables(profiles, (21.0, 23.5, 26.0))
    print("\n### Closed-loop scenarios (model based, estimates)")
    scenarios(profiles, model, cpu_dt, game_cpu, game_gpu)
    if replay_files:
        replay(profiles, replay_files)


if __name__ == "__main__":
    main()
