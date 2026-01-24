#include <OneWire.h>
#include <DallasTemperature.h>

OneWire oneWire(13);
DallasTemperature sensors(&oneWire);

unsigned long lastTime;
const int delayTime = 750; // 12-bit conversion time

void printAddress(DeviceAddress deviceAddress) {
  for (uint8_t i = 0; i < 8; i++) {
    Serial.print("0x");
    if (deviceAddress[i] < 16) Serial.print("0");
    Serial.print(deviceAddress[i], HEX);
    if (i < 7) Serial.print(", ");
  }
}

void setup() {
  Serial.begin(115200);
  sensors.begin();
  
  int count = sensors.getDeviceCount();
  Serial.print("FOUND_SENSORS:");
  Serial.println(count);

  if (sensors.isParasitePowerMode()) {
    Serial.println("POWER_MODE:Parasitic");
  }

  for (int i = 0; i < count; i++) {
    DeviceAddress tempAddress;
    if (sensors.getAddress(tempAddress, i)) {
      Serial.print("ID_"); Serial.print(i); Serial.print(":");
      printAddress(tempAddress);
      Serial.println();
    }
  }
  
  Serial.println("---DATA_START---");
  sensors.setResolution(12);
  sensors.setWaitForConversion(false); // Async mode
  sensors.requestTemperatures();
  lastTime = millis();
}

void loop() {
  if (millis() - lastTime >= delayTime) {
    int count = sensors.getDeviceCount();
    
    for (int i = 0; i < count; i++) {
      DeviceAddress addr;
      if (sensors.getAddress(addr, i) && sensors.requestTemperaturesByAddress(addr)) {
        float temp = sensors.getTempC(addr);
        if (temp != DEVICE_DISCONNECTED_C) {
          // Print the last 3 digits of the unique ID as a "Key"
          for (uint8_t j = 5; j < 8; j++) {
            if (addr[j] < 16) Serial.print("0");
            Serial.print(addr[j], HEX);
          }
          Serial.print(":");
          Serial.print(temp, 3);
          
          if (i < count - 1) Serial.print(",");
        }
      }
    }
    Serial.println();
    lastTime = millis();
  }
}
