import serial
import requests
import csv
import time
import keyboard 
import argparse
import os
from datetime import datetime

# --- ARGUMENT PARSING ---
parser = argparse.ArgumentParser()
parser.add_argument("--monitor", action="store_true", help="Ignore spacebar markers")
parser.add_argument("--sensor", action="store_true", help="Write Tw to C:\\Tools\\radiator-water.sensor")
args = parser.parse_args()

# --- CONFIGURATION ---
SERIAL_PORT = 'COM4'
BAUD_RATE = 115200
LHM_URL = "http://localhost:8085/data.json"
CSV_FILE = "transfer_function_data.csv"
WATER_FILE_PATH = r"C:\Tools\radiator-water.sensor"
ROOM_FILE_PATH = r"C:\Tools\radiator-room.sensor"

# Your specific Piston sensor ID
WATER_SENSOR_ID = "16035A" 

# fan/0 = Radiator (CPU Header), fan/1 = Pump (Chassis 1)
SENSOR_IDS = {
    "Tdie": "/amdcpu/0/temperature/2",
    "PkgPower": "/amdcpu/0/power/0",
    "Rad_Fan": "/lpc/nct6798d/0/fan/0",
    "Pump": "/lpc/nct6798d/0/fan/1"
}

is_stressing = False

def get_pc_stats():
    results = {k: 0.0 for k in SENSOR_IDS}
    try:
        response = requests.get(LHM_URL, timeout=0.2).json()
        def walk(node):
            for key, sensor_id in SENSOR_IDS.items():
                if node.get("SensorId") == sensor_id:
                    val_str = node.get("Value", "0").split(' ')[0].replace(',', '.')
                    results[key] = float(val_str)
            for child in node.get("Children", []):
                walk(child)
        walk(response)
        return results
    except:
        return results

def atomic_write(file_path, value):
    """Ensures FanControl never reads an empty file."""
    temp_path = file_path + ".tmp"
    with open(temp_path, "w") as f:
        f.write(str(value))
    os.replace(temp_path, file_path)

# Setup Serial
ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.1)

# Initialize CSV Header with Room Temp support
file_exists = os.path.isfile(CSV_FILE)
with open(CSV_FILE, 'a', newline='') as f:
    writer = csv.writer(f)
    if not file_exists or os.stat(CSV_FILE).st_size == 0:
        writer.writerow(["Timestamp", "Tw_Water", "Ta_Room", "Tdie_CPU", "Pkg_Power_W", "Pump_RPM", "Rad_Fan_RPM", "Event"])

print(f"--- SURGICAL LOGGER STARTING (Monitor: {args.monitor} | Sensor: {args.sensor}) ---")
print(f"Targeting Water Sensor: {WATER_SENSOR_ID}")
print("Use SPACE for markers, ESC to quit.")

try:
    while True:
        # 1. Handle Keyboard
        if not args.monitor:
            if keyboard.is_pressed('space'):
                is_stressing = not is_stressing
                event_marker = "STRESS_START" if is_stressing else "STRESS_STOP"
                print(f"\n[!] {event_marker} MARKER SET\n")
                time.sleep(0.6) 
            else:
                event_marker = "STRESS_ACTIVE" if is_stressing else "MONITORING"
        else:
            event_marker = "MONITORING"

        if keyboard.is_pressed('esc'):
            break

        # 2. Read Arduino (ID-stamped format)
        line = ser.readline().decode('utf-8', errors='ignore').strip()
        
        if ":" in line:
            try:
                tw_now = 0.0
                ta_now = 0.0
                readings = line.split(',')
                
                for entry in readings:
                    s_id, s_val = entry.split(':')
                    if s_id == WATER_SENSOR_ID:
                        tw_now = float(s_val)
                    else:
                        ta_now = float(s_val) # Any other ID is Room/Ambient

                pc = get_pc_stats()
                
                # 3. Update FanControl Files
                if args.sensor:
                    atomic_write(WATER_FILE_PATH, tw_now)
                    if ta_now > 0:
                        atomic_write(ROOM_FILE_PATH, ta_now)

                # 4. Log to CSV
                now = datetime.now().strftime("%H:%M:%S.%f")[:-3]
                with open(CSV_FILE, 'a', newline='') as f:
                    csv.writer(f).writerow([now, tw_now, ta_now, pc["Tdie"], pc["PkgPower"], pc["Pump"], pc["Rad_Fan"], event_marker])
                
                # 5. Feedback
                print(f"[{now}] Tw: {tw_now} | Ta: {ta_now} | Pwr: {pc['PkgPower']}W | Rad: {pc['Rad_Fan']} | {event_marker}")

            except (ValueError, IndexError):
                continue

finally:
    ser.close()
    print("\nSession ended. Data safely stored.")