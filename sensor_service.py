import serial
import time
import os
import logging
from logging.handlers import RotatingFileHandler

# --- CONFIGURATION ---
SERIAL_PORT = 'COM4'
BAUD_RATE = 115200
WATER_FILE_PATH = r"C:\Tools\radiator-temp.sensor"
ROOM_FILE_PATH = r"C:\Tools\radiator-room.sensor"
LOG_FILE = r"C:\Tools\sensor_service.log"

# Your specific Piston sensor ID (last 6 chars of the hardware address)
WATER_SENSOR_ID = "16035A" 

# --- SETUP LOGGING ---
logging.basicConfig(
    handlers=[RotatingFileHandler(LOG_FILE, maxBytes=100_000, backupCount=1)],
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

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
    logging.info("Surgical Sensor Service started.")
    
    while True:
        try:
            with serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=2) as ser:
                logging.info(f"Connected to {SERIAL_PORT}")
                ser.reset_input_buffer()

                while True:
                    try:
                        line = ser.readline().decode('utf-8', errors='ignore').strip()
                        
                        # Skip headers or empty lines
                        if not line or ":" not in line:
                            continue
                        
                        # Split by comma in case multiple sensors are present
                        # Example: "16035A:25.500,ABC123:22.100"
                        readings = line.split(',')

                        for entry in readings:
                            if ":" in entry:
                                sensor_id, val_str = entry.split(':')
                                
                                # Validate temperature is a real number
                                float(val_str)

                                # Route to correct file based on ID
                                if sensor_id == WATER_SENSOR_ID:
                                    update_sensor_file(WATER_FILE_PATH, val_str)
                                else:
                                    # If a second sensor appears, it goes to the room file
                                    update_sensor_file(ROOM_FILE_PATH, val_str)
                                    
                    except ValueError:
                        continue # Skip malformed lines
                    except serial.SerialException:
                        logging.warning("Serial connection lost. Reconnecting...")
                        break 

        except Exception as e:
            logging.error(f"Connection failed: {e}. Retrying in 5s...")
            time.sleep(5)

if __name__ == "__main__":
    main()