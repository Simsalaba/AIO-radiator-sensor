"""Fit a first-order thermal model of Water Delta from the merged log.

delta_eq = c0 + a * cpu_w / q**n + b * gpu_w / q**m      with q = rad_rpm / 1000
d(delta)/dt = (delta_eq - delta) / tau

For fixed (tau, n, m) the model is linear in (c0, a, b), so those are solved by least squares
on low-pass filtered features. tau, n and m are found by grid search.
Also fits CPU temperature above the radiator probe: ccd1 - rad_c = k0 + k1 * cpu_w + k2 * cpu_w / p
with p = pump_rpm / 1000.

Usage: python v5_model.py merged.csv
"""
import csv
import datetime as dt
import json
import sys

import numpy as np

GRID = 10.0


def load(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    t = np.array([dt.datetime.fromisoformat(r["t"]).timestamp() for r in rows])
    d = {k: np.array([float(r[k]) for r in rows]) for k in rows[0] if k != "t"}
    return t, d


def segments(t):
    cut = np.where(np.diff(t) > 3 * GRID)[0] + 1
    return [s for s in np.split(np.arange(len(t)), cut) if len(s) > 60]


def lowpass(x, tau):
    y = np.empty_like(x)
    y[0] = x[0]
    k = GRID / tau
    for i in range(1, len(x)):
        y[i] = y[i - 1] + k * (x[i - 1] - y[i - 1])
    return y


def fit(t, d, segs):
    q = np.clip(d["rad_rpm"], 400, None) / 1000.0
    best = None
    for tau in (120, 180, 240, 300, 400, 500, 650, 800):
        skip = int(2 * tau / GRID)
        for n in (0.4, 0.6, 0.8, 1.0, 1.2):
            for m in (0.0, 0.3, 0.6, 1.0):
                X, Y = [], []
                for s in segs:
                    if len(s) <= skip + 30:
                        continue
                    f1 = lowpass(d["cpu_w"][s] / q[s] ** n, tau)[skip:]
                    f2 = lowpass(d["gpu_w"][s] / q[s] ** m, tau)[skip:]
                    X.append(np.column_stack([np.ones(len(f1)), f1, f2]))
                    Y.append(d["delta"][s][skip:])
                X, Y = np.vstack(X), np.concatenate(Y)
                coef, *_ = np.linalg.lstsq(X, Y, rcond=None)
                rmse = float(np.sqrt(np.mean((X @ coef - Y) ** 2)))
                if best is None or rmse < best["rmse"]:
                    best = {"rmse": rmse, "tau": tau, "n": n, "m": m, "c0": float(coef[0]), "a": float(coef[1]), "b": float(coef[2]), "rows": len(Y)}
    return best


def main():
    t, d = load(sys.argv[1])
    segs = segments(t)
    print("rows", len(t), "segments", len(segs), [len(s) for s in segs])
    m = fit(t, d, segs)
    print("delta model:", json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in m.items()}))

    # residual check by load class
    q = np.clip(d["rad_rpm"], 400, None) / 1000.0
    pred = np.full(len(t), np.nan)
    for s in segs:
        pred[s] = m["c0"] + m["a"] * lowpass(d["cpu_w"][s] / q[s] ** m["n"], m["tau"]) + m["b"] * lowpass(d["gpu_w"][s] / q[s] ** m["m"], m["tau"])
    ok = ~np.isnan(pred)
    for name, mask in (("desktop gpu<70W cpu<60W", (d["gpu_w"] < 70) & (d["cpu_w"] < 60)),
                       ("desktop gpu<70W cpu 60-100W", (d["gpu_w"] < 70) & (d["cpu_w"] >= 60) & (d["cpu_w"] < 100)),
                       ("cpu load >110W", d["cpu_w"] > 110),
                       ("gaming gpu>200W", d["gpu_w"] > 200)):
        k = mask & ok
        if k.sum():
            e = pred[k] - d["delta"][k]
            print("%-30s n=%5d  delta mean %.2f  pred mean %.2f  bias %+.2f  rmse %.2f  rpm mean %.0f" % (name, k.sum(), d["delta"][k].mean(), pred[k].mean(), e.mean(), np.sqrt((e ** 2).mean()), d["rad_rpm"][k].mean()))

    # CPU temperature above probe
    p = np.clip(d["pump_rpm"], 500, None) / 1000.0
    X = np.column_stack([np.ones(len(t)), d["cpu_w"], d["cpu_w"] / p])
    for key in ("ccd1", "tctl"):
        y = d[key] - d["rad_c"]
        c, *_ = np.linalg.lstsq(X, y, rcond=None)
        print("%s - rad_c = %.2f + %.4f*W + %.4f*W/pump_krpm   rmse %.2f" % (key, c[0], c[1], c[2], np.sqrt(np.mean((X @ c - y) ** 2))))
    json.dump(m, open(sys.argv[1].replace(".csv", "-model.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
