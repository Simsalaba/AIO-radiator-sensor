"""Build the V5 Adaptive Quiet FanControl profile from the V4 Quiet Gaming profile.

Only curve points, hysteresis settings and curve names change. Sensors, calibration, control
mapping, step limits and the GPU channels are copied unchanged. The source file is never written.

Usage: python v5_build.py "<V4 json>" "<output json>" [pump floor percent, default 30] [guard shift in C, default 0] [flat: V5.3 gaming band] [cpu: V5.4 CPU curves]
"""
import copy
import json
import sys

RENAME = {
    "V4 CPU steady": "V5 CPU steady", "V4 CPU high": "V5 CPU high", "V4 radiator high": "V5 radiator high",
    "V4 GPU intake": "V5 GPU intake", "V4 radiator max": "V5 radiator max", "V4 intake max": "V5 intake max",
}

# Radiator base on Water Delta. 0 % is about 600 RPM, 20 % about 990 RPM, 25 % about 1110 RPM.
RADIATOR = ["10.5,0", "11.5,6", "12.5,12", "13.5,17", "14.5,20", "15.5,23", "16,25", "16.5,27",
            "17,31", "17.5,37", "18,45", "19,65", "20,84", "22,100"]
RADIATOR_H = {"ResponseTimeUp": 10, "ResponseTimeDown": 45, "HysteresisValueUp": 0.5, "HysteresisValueDown": 0.8, "IgnoreHysteresisAtLimits": True}

# Front intake on Water Delta. Low end follows the user's Tystare variant.
INTAKE = ["0.3,20", "9,20", "12.5,31.8", "14,47.1", "16.5,47.1", "17.5,65", "18.5,84", "20.4,100"]

# Pump + VRM steps. One step covers the whole gaming band so the pump does not switch during play.
PUMP_BASE = ["10.9,30", "11,40", "12.7,40", "12.8,50", "16.4,50", "16.5,60", "17.9,60", "18,70"]
PUMP_BASE_H = {"ResponseTimeUp": 15, "ResponseTimeDown": 60, "HysteresisValueUp": 0.5, "HysteresisValueDown": 0.8, "IgnoreHysteresisAtLimits": True}

# Pump Spike on CCD1. First step raised from 40 to 50 % so sustained CPU work gets a steady pump level.
PUMP_SPIKE = ["20,0", "79,0", "79.1,50", "84,50", "84.1,70"]
# Thresholds unchanged. Release is slower (60 s, 6 C below) so the pump holds one level during sustained
# CPU load. Replay of the 22-23 December logs gave 16-22 pump changes per hour with the V4 release settings.
PUMP_SPIKE_H = {"ResponseTimeUp": 2, "ResponseTimeDown": 60, "HysteresisValueUp": 2, "HysteresisValueDown": 6, "IgnoreHysteresisAtLimits": False}


def main():
    src, dst = sys.argv[1], sys.argv[2]
    floor = sys.argv[3] if len(sys.argv) > 3 else "30"
    pump_base = ["10.9," + floor] + PUMP_BASE[1:]
    guard_shift = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
    radiator = RADIATOR
    if "flat" in sys.argv[5:]:
        # V5.3: V5.2 settled at 16.3-16.4 K, on the 16.4/16.5 K pump step and on the rising part of the radiator curve.
        radiator = RADIATOR[:5] + ["15.5,22", "16.5,24", "17.5,27", "18,33", "18.5,45", "19,65", "20,84", "22,100"]
        pump_base = pump_base[:4] + ["17.4,50", "17.5,60", "18.4,60", "18.5,70"]
    cfg = copy.deepcopy(json.load(open(src, encoding="utf-8-sig")))
    main_ = cfg["Main"]
    for c in main_["FanCurves"]:
        name = c["Name"]
        if name == "Radiator curve":
            c["Points"], c["HysteresisConfig"] = radiator, RADIATOR_H
        elif name == "Intake":
            c["Points"] = INTAKE
        elif name == "Pump Base":
            c["Points"], c["HysteresisConfig"] = pump_base, PUMP_BASE_H
        elif name == "Pump Spike":
            c["Points"], c["HysteresisConfig"] = PUMP_SPIKE, PUMP_SPIKE_H
        elif name == "V4 radiator high" and guard_shift:
            pts = [p.split(",") for p in c["Points"]]
            c["Points"] = [pts[0][0] + "," + pts[0][1]] + ["%g,%s" % (float(a) + guard_shift, v) for a, v in pts[1:]]
        elif name == "V4 CPU steady" and "cpu" in sys.argv[5:]:
            # V5.4: OCCT on V5.3 showed the radiator hunting 1,520-2,195 RPM because CPU high followed CCD1 noise
            # (84-88 C at 140 W). CPU steady now regulates with a flat plateau through that band and slow timing.
            c["Points"] = ["20,0", "78,0", "80,28", "84,31", "87,35", "89,45", "90.5,70", "92,100"]
            c["HysteresisConfig"] = {"ResponseTimeUp": 10, "ResponseTimeDown": 30, "HysteresisValueUp": 1, "HysteresisValueDown": 3, "IgnoreHysteresisAtLimits": False}
        elif name == "V4 CPU high" and "cpu" in sys.argv[5:]:
            # Emergency only: starts at 88 C instead of 84 C, still 100 % at 90 C. Three seconds up so one sample cannot trigger it.
            c["Points"] = ["20,0", "88,0", "89,50", "90,100"]
            c["HysteresisConfig"] = {"ResponseTimeUp": 3, "ResponseTimeDown": 15, "HysteresisValueUp": 0, "HysteresisValueDown": 2, "IgnoreHysteresisAtLimits": False}
        c["Name"] = RENAME.get(name, name)
        for ref in c.get("SelectedFanCurves", []):
            ref["Name"] = RENAME.get(ref["Name"], ref["Name"])
    for ctl in main_["Controls"]:
        ref = ctl.get("SelectedFanCurve")
        if ref:
            ref["Name"] = RENAME.get(ref["Name"], ref["Name"])
    names = {c["Name"] for c in main_["FanCurves"]}
    for c in main_["FanCurves"]:
        for ref in c.get("SelectedFanCurves", []):
            assert ref["Name"] in names, ref
        if "Points" in c:
            pts = [tuple(map(float, p.split(","))) for p in c["Points"]]
            assert all(b[0] > a[0] and b[1] >= a[1] for a, b in zip(pts, pts[1:])), (c["Name"], "not monotonic")
    for ctl in main_["Controls"]:
        if ctl["Enable"]:
            assert ctl["SelectedFanCurve"]["Name"] in names, ctl["NickName"]
    with open(dst, "x", encoding="utf-8") as f:   # "x": refuse to overwrite an existing profile
        json.dump(cfg, f, indent=2)
    print("written", dst)


if __name__ == "__main__":
    main()
