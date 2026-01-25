import serial
import time
import os
import logging
import requests  # Added for Awair
from logging.handlers import RotatingFileHandler

# --- CONFIGURATION ---
SERIAL_PORT = 'COM4'
BAUD_RATE = 115200
WATER_FILE_PATH = r"C:\Tools\radiator-temp.sensor"
ROOM_FILE_PATH = r"C:\Tools\radiator-room.sensor"
LOG_FILE = r"C:\Tools\sensor_service.log"

# Awair Configuration
AWAIR_IP = "192.168.1.207"  # <--- Verify this is correct
AWAIR_URL = f"http://{AWAIR_IP}/air-data/latest"
DEFAULT_ROOM_TEMP = 21.0
AWAIR_UPDATE_INTERVAL = 60 # Only poll Awair every 60 seconds

# Your specific Piston sensor ID
WATER_SENSOR_ID = "16035A" 

# --- SETUP LOGGING ---
logging.basicConfig(
    handlers=[RotatingFileHandler(LOG_FILE, maxBytes=100_000, backupCount=1)],
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

def get_awair_temp():
    """Fetches temp from Awair local API with a fallback."""
    try:
        response = requests.get(AWAIR_URL, timeout=3)
        response.raise_for_status()
        data = response.json()
        return data.get("temp", DEFAULT_ROOM_TEMP)
    except Exception as e:
        logging.warning(f"Could not reach Awair ({e}). Using fail-safe {DEFAULT_ROOM_TEMP}C")
        return DEFAULT_ROOM_TEMP

def update_sensor_file(file_path, temp_value):
    """Writes to a temp file then renames it to ensure data integrity."""
    try:
        temp_path = file_path + ".tmp"
        with open(temp_path, "w") as f:
            f.write(str(temp_value))
        os.replace(temp_path, file_path)
    except Exception as e:
        logging.error(f"Failed to write to {file_path}: {e}")

def main():
    logging.info("Surgical Sensor Service with Awair integration started.")
    last_awair_update = 0
    
    while True:
        try:
            with serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=2) as ser:
                logging.info(f"Connected to {SERIAL_PORT}")
                ser.reset_input_buffer()

                while True:
                    # 1. Handle Awair Room Temp (Timed)
                    current_time = time.time()
                    if current_time - last_awair_update > AWAIR_UPDATE_INTERVAL:
                        room_temp = get_awair_temp()
                        update_sensor_file(ROOM_FILE_PATH, room_temp)
                        last_awair_update = current_time

                    # 2. Handle Serial Water Temp
                    try:
                        line = ser.readline().decode('utf-8', errors='ignore').strip()
                        
                        if not line or ":" not in line:
                            continue
                        
                        readings = line.split(',')
                        for entry in readings:
                            if ":" in entry:
                                sensor_id, val_str = entry.split(':')
                                
                                # Route Water Sensor to file
                                if sensor_id == WATER_SENSOR_ID:
                                    # Validate it's a number before writing
                                    float(val_str)
                                    update_sensor_file(WATER_FILE_PATH, val_str)
                                    
                    except ValueError:
                        continue 
                    except serial.SerialException:
                        logging.warning("Serial connection lost. Reconnecting...")
                        break 

        except Exception as e:
            logging.error(f"Connection failed: {e}. Retrying in 5s...")
            time.sleep(5)

if __name__ == "__main__":
    main()