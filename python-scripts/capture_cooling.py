"""Read-only Windows/NVIDIA cooling telemetry. Run with Python 3.12."""
import argparse
import csv
import ctypes as c
from datetime import datetime, timezone
import json
from pathlib import Path
import time

tools = Path(r"C:\Tools")
kernel = c.WinDLL("kernel32")
kernel.CreateFileW.restype = c.c_void_p


def read_shared(path):
    # Allow atomic replacement by the sensor service even during a read.
    h = c.c_void_p(kernel.CreateFileW(str(path), 0x80000000, 7, None, 3, 0, None))
    if h.value == c.c_void_p(-1).value:
        raise OSError(path)
    try:
        buf, size = c.create_string_buffer(4096), c.c_ulong()
        if not kernel.ReadFile(h, buf, len(buf), c.byref(size), None):
            raise OSError(path)
        return buf.raw[:size.value].decode("utf-8-sig")
    finally:
        kernel.CloseHandle(h)


def cpu_times():
    idle, system, user = (c.c_uint64() for _ in range(3))
    if not kernel.GetSystemTimes(c.byref(idle), c.byref(system), c.byref(user)):
        return 0, 0
    return idle.value, system.value + user.value


def thermal(now):
    try:
        status = json.loads(read_shared(tools / "radiator-status.json"))
    except (ValueError, OSError):
        status = {}
    values, ages = [], []
    for key, suffix in zip(("radiator", "intake", "room"), ("temp", "intake", "room")):
        try:
            age = (now - datetime.fromisoformat(status[key]["lastUpdateUtc"])).total_seconds()
            val = float(read_shared(tools / f"radiator-{suffix}.sensor"))
            values.append(val if -2 <= age <= 120 else None)
            ages.append(round(age, 1))
        except (KeyError, TypeError, ValueError, OSError):
            values.append(None)
            ages.append(None)
    rad, intake, room = values
    delta = None if None in values else round(rad - min(intake, room), 3)
    return values + [delta] + ages


def capture(path, hours):
    nv = c.WinDLL("nvml.dll")
    device = c.c_void_p()
    if nv.nvmlInit_v2() or nv.nvmlDeviceGetHandleByIndex_v2(0, c.byref(device)):
        raise RuntimeError("NVIDIA GPU 0 unavailable")

    def get(name, *args):
        data = (c.c_uint * 2)()
        if not getattr(nv, "nvmlDeviceGet" + name)(device, *args, data):
            return data[0]

    def rpm(index):
        data = (c.c_uint * 3)((1 << 24) | 12, index, 0)
        if hasattr(nv, "nvmlDeviceGetFanSpeedRPM") and not nv.nvmlDeviceGetFanSpeedRPM(device, data):
            return data[2]

    stop = path.with_suffix(".stop")
    tick = time.monotonic()
    end = tick + hours * 3600
    idle, total = cpu_times()
    with path.open("x", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow("utc rad_C intake_C room_C delta_C rad_status_age_s intake_status_age_s room_status_age_s cpu_busy_pct gpu_C gpu_W gpu_busy_pct gpu_fan_pct gpu0_fan0_rpm gpu0_fan1_rpm".split())
        while time.monotonic() < end and not stop.exists():
            now = datetime.now(timezone.utc)
            i, t = cpu_times()
            busy = round(100 * (1 - (i-idle)/(t-total)), 1) if t > total else None
            idle, total = i, t
            power = get("PowerUsage")
            writer.writerow([now.isoformat(timespec="milliseconds"), *thermal(now), busy,
                             get("Temperature", 0), power/1000 if power is not None else None,
                             get("UtilizationRates"), get("FanSpeed"), rpm(0), rpm(1)])
            out.flush()
            tick += 2
            if tick < time.monotonic():
                tick = time.monotonic() + 2
            time.sleep(max(0, tick - time.monotonic()))
    nv.nvmlShutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--hours", type=float, default=3)
    args = parser.parse_args()
    capture(args.output, args.hours)
