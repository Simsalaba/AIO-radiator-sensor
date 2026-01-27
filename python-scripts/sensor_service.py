import serial
import time
import os
import logging
import threading
import sys
from logging.handlers import RotatingFileHandler

# --- 1. HARDENED CONFIGURATION ---
# Using os.path.join and absolute paths is mandatory for Task Scheduler success
BASE_DIR = r"C:\Tools"
PATHS = {
    "radiator": os.path.join(BASE_DIR, "radiator-temp.sensor"),
    "intake":   os.path.join(BASE_DIR, "radiator-intake.sensor"),
    "room":     os.path.join(BASE_DIR, "radiator-room.sensor")
}
LOG_FILE = os.path.join(BASE_DIR, "sensor_service.log")

SERIAL_PORT = 'COM4'
BAUD_RATE   = 115200
ID_RAD      = "16035A"
ID_INT      = "1604BE"

INTAKE_INTERVAL = 2
AWAIR_INTERVAL  = 60
AWAIR_URL = "http://192.168.1.207/air-data/latest"

# --- 2. SHARED DATA STORE ---
latest_data = {"radiator": None, "intake": None, "room": None}
data_lock = threading.Lock()

# --- 3. LOGGING SETUP ---
logging.basicConfig(
    handlers=[RotatingFileHandler(LOG_FILE, maxBytes=200_000, backupCount=1)],
    level=logging.INFO,
    format='%(asctime)s - [%(threadName)s] - %(message)s'
)

# --- 4. SHARED WRITER HELPER ---
def commit_to_file(key, value):
    """Safely writes values using atomic replacement (prevents file locking issues)."""
    if value is None: return
    try:
        path = PATHS[key]
        temp_path = path + ".tmp"
        with open(temp_path, "w") as f:
            f.write(str(value).strip())
        os.replace(temp_path, path)
    except Exception as e:
        logging.error(f"Write error on {key}: {e}")

# --- 5. THREADED PRODUCERS ---
def serial_producer():
    logging.info("Serial Thread: Started")
    while True:
        try:
            with serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1) as ser:
                logging.info(f"Serial Thread: Connected to {SERIAL_PORT}")
                ser.reset_input_buffer()
                while True:
                    line = ser.readline().decode('utf-8', errors='ignore').strip()
                    if ":" in line:
                        readings = line.split(',')
                        with data_lock:
                            for entry in readings:
                                if ":" in entry:
                                    sid, val = entry.split(':')
                                    if sid == ID_RAD: latest_data["radiator"] = val
                                    if sid == ID_INT: latest_data["intake"] = val
        except Exception as e:
            logging.error(f"Serial Thread Error: {e}")
            time.sleep(5)

def awair_producer():
    import requests
    logging.info("Awair Thread: Started")
    while True:
        try:
            response = requests.get(AWAIR_URL, timeout=5)
            response.raise_for_status()
            val = response.json().get("temp")
            with data_lock:
                latest_data["room"] = val
            logging.info(f"Awair Thread: Fetch Success ({val}C)")
        except Exception as e:
            logging.warning(f"Awair Thread: Fetch Failed ({e})")
        time.sleep(AWAIR_INTERVAL)

# --- 6. MAIN ENGINE (The Consumer) ---
def main():
    logging.info("--- SENSOR SERVICE STARTUP ---")
    logging.info(f"Execution Path: {sys.executable}")
    
    # Start the Producer Threads
    threading.Thread(target=serial_producer, name="SerialThread", daemon=True).start()
    threading.Thread(target=awair_producer, name="AwairThread", daemon=True).start()

    last_intake_write = 0
    last_room_val = None
    
    while True:
        try:
            # Thread-safe copy of the data
            with data_lock:
                rad_val = latest_data["radiator"]
                int_val = latest_data["intake"]
                rom_val = latest_data["room"]

            # RADIATOR: Real-time update
            if rad_val:
                commit_to_file("radiator", rad_val)

            # INTAKE: Throttled update (10s)
            now = time.time()
            if int_val and (now - last_intake_write >= INTAKE_INTERVAL):
                commit_to_file("intake", int_val)
                last_intake_write = now

            # ROOM: Only write if the value actually changed (prevents SSD wear/file locking)
            if rom_val and rom_val != last_room_val:
                commit_to_file("room", rom_val)
                last_room_val = rom_val

            time.sleep(0.5)
            
        except Exception as e:
            logging.error(f"Main Loop Error: {e}")
            time.sleep(1)

if __name__ == "__main__":
    main()