/*
 * XIAO Seed Studio ESP32-C3 Multi-Sensor Project
 * Sensors: PM, CO2 (MH-Z19), TVOC, DHT11, MQ-135 (Air Quality)
 * 
 * Libraries Required:
 * - DHT sensor library
 * - Wire (I2C)
 * - HardwareSerial (built-in for ESP32-C3)
 * - MHZ19 library (for CO2 sensor)
 */

#include <Wire.h>
#include <DHT.h>
#include <HardwareSerial.h>
#include <MHZ19.h>
#include <WiFi.h>
#include <WebServer.h>
#include <ArduinoJson.h>

// Pin Definitions - CORRECTED for PMS5003 and ESP32-C3
#define DHT_PIN 6
#define MQ135_SENSOR_PIN A0  // MQ-135 Air Quality sensor analog pin
#define PM_RX_PIN 20  // PMS5003 TXD -> ESP32-C3 RX (GPIO20)
#define PM_TX_PIN 21  // PMS5003 RXD -> ESP32-C3 TX (GPIO21)
#define CO2_TX_PIN 4  // CO2 sensor TX (ESP32-C3 TX)
#define CO2_RX_PIN 3  // CO2 sensor RX (ESP32-C3 RX)
#define ESP_TX_PIN 8  // ESP32-C3 TX for communication
#define ESP_RX_PIN 9  // ESP32-C3 RX for communication

// Access Point Configuration
const char* ap_ssid = "Grax_server";     // Access Point name
const char* ap_password = "12345678";    // Access Point password (8+ characters)

// Web Server Configuration
WebServer server(80);
const int port = 80;
// I2C Addresses (check your sensor datasheets)
#define TVOC_SENSOR_ADDR 0x58 // Example address
#define TVOC_SDA_PIN 6  // Use dedicated I2C SDA pin (GPIO6)
#define TVOC_SCL_PIN 7  // Use dedicated I2C SCL pin (GPIO7)

// DHT Configuration
#define DHT_TYPE DHT11
DHT dht(DHT_PIN, DHT_TYPE);

// PM Sensor UART - Using HardwareSerial0 for PMS5003
HardwareSerial pmsSerial(0); // UART0 for PMS5003

// PMS5003 data structure
struct pms5003data {
  uint16_t framelen;
  uint16_t pm10_standard, pm25_standard, pm100_standard;
  uint16_t pm10_env, pm25_env, pm100_env;
  uint16_t particles_03um, particles_05um, particles_10um;
  uint16_t particles_25um, particles_50um, particles_100um;
  uint16_t unused;
  uint16_t checksum;
};

struct pms5003data data;

// CO2 Sensor UART - Using HardwareSerial1 for ESP32-C3
HardwareSerial co2Serial(1);
MHZ19 myMHZ19;
const unsigned long CO2_WARMUP_MS = 180000UL;     // Winsen datasheet: ~3 min preheat
const unsigned long CO2_READ_INTERVAL_MS = 5000UL; // Erriez/Winsen: min 5 s between UART reads
unsigned long co2ReadyAt = 0;
unsigned long lastCo2ReadMs = 0;
int sensorCo2RangePpm = 5000;

// MH-Z19 command 0x86 returns CO2 directly in ppm (MSB=byte2, LSB=byte3). No unit conversion.
static bool isValidCo2Ppm(int co2Value, int rangePpm) {
  if (co2Value <= 0) {
    return false; // WifWaf library returns 0 on timeout/CRC/match errors
  }
  if (co2Value < 400) {
    return false; // Below outdoor baseline; invalid per MH-Z19B docs
  }
  if (co2Value >= 32767) {
    return false; // Library overflow guard
  }
  const int upper = (rangePpm > 0) ? rangePpm : 5000;
  return co2Value <= upper;
}

// ESP32-C3 Communication UART - Using HardwareSerial2
HardwareSerial espSerial(2);

// Sensor Data Structure
struct SensorData {
  float temperature;
  float humidity;
  float pm25;
  float pm10;
  float co2;
  float tvoc;
  float airQuality;  // MQ-135 air quality reading (0-100%)
  unsigned long timestamp;
};

SensorData sensorData;

static void markCo2Ready(int co2Ppm) {
  co2ReadyAt = millis();
  if (isValidCo2Ppm(co2Ppm, sensorCo2RangePpm)) {
    sensorData.co2 = co2Ppm;
  }
  Serial.print("CO2 warm-up complete — publishing enabled (");
  Serial.print(co2Ppm);
  Serial.println(" ppm).");
}

void setup() {
  Serial.begin(115200);
  Serial.println("XIAO ESP32-C3 Multi-Sensor System Starting...");
  
  // Initialize Access Point
  setupAccessPoint();
  
  // Initialize I2C for TVOC sensor
  Wire.begin(TVOC_SDA_PIN, TVOC_SCL_PIN);
  
  // Initialize DHT
  dht.begin();
  
  // Initialize PM Sensor UART - Using HardwareSerial0 for PMS5003
  pmsSerial.begin(9600, SERIAL_8N1, PM_RX_PIN, PM_TX_PIN);
  
  // Wait for PMS5003 startup
  delay(3000);
  Serial.println("PMS5003 sensor initialized (GPIO 20 & 21)");
  
  // Initialize CO2 Sensor UART - Using HardwareSerial1
  // Wiring (unchanged): sensor TX -> GPIO3 (ESP RX), sensor RX -> GPIO4 (ESP TX)
  co2Serial.begin(9600, SERIAL_8N1, CO2_RX_PIN, CO2_TX_PIN);
  myMHZ19.begin(co2Serial);
  myMHZ19.autoCalibration(false);
  co2ReadyAt = millis() + CO2_WARMUP_MS;
  
  // Initialize ESP32-C3 Communication UART - Using HardwareSerial2
  espSerial.begin(115200, SERIAL_8N1, ESP_RX_PIN, ESP_TX_PIN);
  Serial.println("ESP32-C3 communication initialized (GPIO 8 & 9)");
  
  // Wait for sensor warm-up (critical for MH-Z19); ends early if startup test is stable
  Serial.println("CO2 warm-up: up to 3 min, or sooner if startup readings are stable.");
  Serial.println("CO2 publishes -1 only while warm-up is in progress.");
  
  // Initialize sensors
  initializeSensors();
  
  // Test CO2 sensor specifically
  testCO2Sensor();
  
  // Setup web server routes
  setupWebServer();
  
  Serial.println("All sensors initialized successfully!");
  Serial.println("=====================================");
  
  // Print network information
  Serial.println("=== ACCESS POINT INFORMATION ===");
  Serial.print("AP SSID: ");
  Serial.println(ap_ssid);
  Serial.print("AP Password: ");
  Serial.println(ap_password);
  Serial.print("AP IP Address: ");
  Serial.println(WiFi.softAPIP());
  Serial.print("MAC Address: ");
  Serial.println(WiFi.softAPmacAddress());
  Serial.println("================================");
  Serial.print("Web Dashboard: http://");
  Serial.println(WiFi.softAPIP());
  Serial.print("JSON API: http://");
  Serial.print(WiFi.softAPIP());
  Serial.println("/api/sensors/json");
  Serial.print("Status API: http://");
  Serial.print(WiFi.softAPIP());
  Serial.println("/api/status");
}

void loop() {
  // Service web/API clients on EVERY iteration. The ESP32 WebServer only
  // answers requests inside handleClient(), so this must run continuously —
  // never gate it behind a blocking delay() or the JSON endpoint becomes
  // unreachable for whole seconds at a time.
  server.handleClient();

  // Non-blocking sensor cadence: do the sensor work every CO2_READ_INTERVAL_MS
  // using millis() instead of delay(), so handleClient() keeps running in
  // between (the /api/* endpoints stay responsive at all times).
  static unsigned long lastSensorCycleMs = 0;
  unsigned long nowMs = millis();
  if (lastSensorCycleMs == 0 || (nowMs - lastSensorCycleMs) >= CO2_READ_INTERVAL_MS) {
    lastSensorCycleMs = nowMs;

    readAllSensors();
    printSensorData();
    sendDataToESP();
  }
}

void initializeSensors() {
  Serial.println("Initializing sensors...");
  
  // Check I2C devices
  scanI2CDevices();
  
  // Initialize CO2 sensor (example)
  initializeCO2Sensor();
  
  // Initialize TVOC sensor (example)
  initializeTVOCSensor();
  
  Serial.println("Sensor initialization complete.");
}

void scanI2CDevices() {
  Serial.println("Scanning I2C devices...");
  byte error, address;
  int nDevices = 0;
  
  for(address = 1; address < 127; address++ ) {
    Wire.beginTransmission(address);
    error = Wire.endTransmission();
    
    if (error == 0) {
      Serial.print("I2C device found at address 0x");
      if (address < 16) Serial.print("0");
      Serial.print(address, HEX);
      Serial.println(" !");
      nDevices++;
    }
  }
  
  if (nDevices == 0) {
    Serial.println("No I2C devices found");
  }
}

void initializeCO2Sensor() {
  Serial.println("Initializing MH-Z19 CO2 sensor...");
  delay(2000);

  sensorCo2RangePpm = myMHZ19.getRange();
  if (sensorCo2RangePpm <= 0) {
    sensorCo2RangePpm = 5000;
  }

  char fwVersion[4] = {0};
  myMHZ19.getVersion(fwVersion);

  Serial.print("MH-Z19 firmware: ");
  Serial.println(fwVersion);
  Serial.print("Detection range: ");
  Serial.print(sensorCo2RangePpm);
  Serial.println(" ppm");
  Serial.print("ABC enabled: ");
  Serial.println(myMHZ19.getABC() ? "yes" : "no");
  Serial.print("Background CO2 (sensor): ");
  Serial.print(myMHZ19.getBackgroundCO2());
  Serial.println(" ppm");

  if (millis() >= co2ReadyAt) {
    int testValue = myMHZ19.getCO2(false, true);  // 0x86 limited mode -> ppm
    Serial.print("Initial CO2 reading: ");
    Serial.print(testValue);
    Serial.println(" ppm");
    if (!isValidCo2Ppm(testValue, sensorCo2RangePpm)) {
      Serial.println("WARNING: CO2 outside valid ppm range — check 5V power, wiring, or run outdoor zero cal.");
    } else {
      Serial.println("CO2 sensor communication OK");
    }
  } else {
    Serial.println("CO2 warm-up in progress; skipping initial ppm check.");
  }

  Serial.println("CO2 sensor initialized");
}

void initializeTVOCSensor() {
  // Add your TVOC sensor initialization code here
  // This is a placeholder - check your sensor's datasheet
  Serial.println("TVOC sensor initialized");
}

void readAllSensors() {
  sensorData.timestamp = millis();
  
  // Read DHT11
  readDHT11();
  
  // Read CO2 before PMS UART traffic (5 s interval enforced inside)
  readCO2Sensor();
  
  // Read PM Sensor
  readPMSensor();
  
  // Read TVOC Sensor
  readTVOCSensor();
  
  // Read MQ-135 Air Quality Sensor
  readMQ135Sensor();
}

void readDHT11() {
  float h = dht.readHumidity();
  float t = dht.readTemperature();
  
  if (isnan(h) || isnan(t)) {
    Serial.println("Failed to read from DHT sensor!");
    return;
  }
  
  sensorData.humidity = h;
  sensorData.temperature = t;
}

void readPMSensor() {
  // Read all available frames using while loop like your working code
  while (readPMSdata(&pmsSerial)) {
    // Reading data was successful!
    sensorData.pm25 = data.pm25_env;
    sensorData.pm10 = data.pm100_env;
    
    // Get air quality level
    String aqLevel = getAirQuality(data.pm25_env);
    
    Serial.print("PM1.0: "); Serial.print(data.pm10_env); Serial.print(" µg/m³ | ");
    Serial.print("PM2.5: "); Serial.print(data.pm25_env); Serial.print(" µg/m³ | ");
    Serial.print("PM10:  "); Serial.print(data.pm100_env); Serial.print(" µg/m³ | ");
    Serial.print("Air Quality: "); Serial.println(aqLevel);
  }
}
void readCO2Sensor() {
  if (millis() < co2ReadyAt) {
    sensorData.co2 = -1;
    Serial.println("CO2 warming up...");
    return;
  }

  if (millis() - lastCo2ReadMs < CO2_READ_INTERVAL_MS) {
    return;
  }
  lastCo2ReadMs = millis();

  while (co2Serial.available()) {
    co2Serial.read();
  }

  // Use limited CO2 command (0x86): bytes 2-3 are ppm per Winsen MH-Z19B datasheet
  int co2Value = myMHZ19.getCO2(false, true);
  byte err = myMHZ19.errorCode;

  Serial.print("CO2 (ppm): ");
  Serial.print(co2Value);
  Serial.print("  errorCode: ");
  Serial.println(err);

  if (isValidCo2Ppm(co2Value, sensorCo2RangePpm)) {
    sensorData.co2 = co2Value;
    Serial.println("CO2 reading OK");
    return;
  }

  sensorData.co2 = -1;
  if (co2Value == 0) {
    Serial.println("CO2 read failed (0) — UART timeout/CRC; check wiring and 5V supply");
  } else if (co2Value > sensorCo2RangePpm) {
    Serial.print("CO2 above configured range (");
    Serial.print(sensorCo2RangePpm);
    Serial.println(" ppm) — likely ABC/calibration drift; run outdoor zero cal at ~400 ppm");
  } else if (co2Value < 400) {
    Serial.println("CO2 below 400 ppm — invalid or still stabilizing");
  } else {
    Serial.println("CO2 rejected by validation");
  }
}

void readTVOCSensor() {
  // TVOC sensor reading via I2C
  Wire.beginTransmission(TVOC_SENSOR_ADDR);
  Wire.write(0x00); // Register address (check your sensor datasheet)
  Wire.endTransmission();
  
  Wire.requestFrom(TVOC_SENSOR_ADDR, 2);
  if (Wire.available() >= 2) {
    byte high = Wire.read();
    byte low = Wire.read();
    sensorData.tvoc = (high << 8) | low;
  } else {
    sensorData.tvoc = -1; // Error reading
  }
}

void readMQ135Sensor() {
  // MQ-135 Air Quality sensor reading
  int rawValue = analogRead(MQ135_SENSOR_PIN);
  float voltage = (rawValue * 3.3) / 4095.0; // Convert to voltage (0-3.3V)
  
  // MQ-135 calibration and air quality calculation
  // The sensor resistance changes with air quality
  // Higher resistance = better air quality
  float resistance = (3.3 - voltage) / voltage * 10000; // 10kΩ load resistor
  
  // Convert resistance to air quality percentage (0-100%)
  // This is a simplified calculation - you may need to calibrate based on your specific sensor
  if (resistance > 100000) {
    sensorData.airQuality = 100; // Excellent air quality
  } else if (resistance > 50000) {
    sensorData.airQuality = 80;  // Good air quality
  } else if (resistance > 20000) {
    sensorData.airQuality = 60;  // Fair air quality
  } else if (resistance > 10000) {
    sensorData.airQuality = 40;  // Poor air quality
  } else {
    sensorData.airQuality = 20;  // Very poor air quality
  }
  
  // Debug output
  Serial.print("MQ-135 Raw: ");
  Serial.print(rawValue);
  Serial.print(", Voltage: ");
  Serial.print(voltage, 3);
  Serial.print("V, Resistance: ");
  Serial.print(resistance, 0);
  Serial.print("Ω, Air Quality: ");
  Serial.print(sensorData.airQuality, 1);
  Serial.println("%");
}

void printSensorData() {
  Serial.println("=== SENSOR READINGS ===");
  Serial.print("Temperature: ");
  Serial.print(sensorData.temperature);
  Serial.println(" °C");
  
  Serial.print("Humidity: ");
  Serial.print(sensorData.humidity);
  Serial.println(" %");
  
  Serial.print("PM2.5: ");
  Serial.print(sensorData.pm25);
  Serial.println(" μg/m³");
  
  Serial.print("PM10: ");
  Serial.print(sensorData.pm10);
  Serial.println(" μg/m³");
  
  Serial.print("CO2: ");
  Serial.print(sensorData.co2);
  Serial.println(" ppm");
  
  Serial.print("TVOC: ");
  Serial.print(sensorData.tvoc);
  Serial.println(" ppb");
  
  Serial.print("Air Quality: ");
  Serial.print(sensorData.airQuality);
  Serial.println(" %");
  
  Serial.print("Timestamp: ");
  Serial.print(sensorData.timestamp);
  Serial.println(" ms");
  
  Serial.println("=======================");
  Serial.println();
  
  // Optional: Print in CSV format for easy data logging
  Serial.print("CSV: ");
  Serial.print(sensorData.temperature);
  Serial.print(",");
  Serial.print(sensorData.humidity);
  Serial.print(",");
  Serial.print(sensorData.pm25);
  Serial.print(",");
  Serial.print(sensorData.pm10);
  Serial.print(",");
  Serial.print(sensorData.co2);
  Serial.print(",");
  Serial.print(sensorData.tvoc);
  Serial.print(",");
  Serial.print(sensorData.airQuality);
  Serial.print(",");
  Serial.println(sensorData.timestamp);
}

// Additional utility functions
void calibrateSensors() {
  Serial.println("Calibrating sensors...");
  // Add calibration routines for each sensor
  Serial.println("Calibration complete.");
}

void testCO2Sensor() {
  Serial.println("=== CO2 SENSOR TEST ===");
  Serial.println("Using command 0x86 (limited CO2, units = ppm)...");

  int lastValid = -1;
  int stableCount = 0;

  for (int i = 0; i < 3; i++) {
    int testValue = myMHZ19.getCO2(false, true);
    Serial.print("Test ");
    Serial.print(i + 1);
    Serial.print(": ");
    Serial.print(testValue);
    Serial.println(" ppm");

    if (isValidCo2Ppm(testValue, sensorCo2RangePpm)) {
      if (lastValid >= 0 && abs(testValue - lastValid) <= 50) {
        stableCount++;
      } else {
        stableCount = 1;
      }
      lastValid = testValue;
    }

    if (i < 2) {
      delay(CO2_READ_INTERVAL_MS);
    }
  }

  if (stableCount >= 2 && lastValid > 0) {
    markCo2Ready(lastValid);
  } else {
    Serial.println("CO2 still warming up — full 3 min gate remains active.");
  }

  Serial.print("Sensor temperature: ");
  Serial.println(myMHZ19.getTemperature(true));
  Serial.print("Detection range: ");
  Serial.print(myMHZ19.getRange());
  Serial.println(" ppm");
  Serial.print("Background CO2: ");
  Serial.print(myMHZ19.getBackgroundCO2());
  Serial.println(" ppm");
  Serial.println("=== END CO2 TEST ===");
}

// PMS5003 Reading Functions
// Reads one full valid frame from PMS5003
boolean readPMSdata(Stream *s) {
  if (!s->available()) return false;

  // Wait for start byte 0x42
  if (s->peek() != 0x42) {
    s->read();
    return false;
  }

  if (s->available() < 32) return false; // Wait for full frame

  uint8_t buffer[32];
  s->readBytes(buffer, 32);

  uint16_t sum = 0;
  for (uint8_t i = 0; i < 30; i++) sum += buffer[i];

  uint16_t buffer_u16[15];
  for (uint8_t i = 0; i < 15; i++) {
    buffer_u16[i] = buffer[2 + i * 2 + 1];
    buffer_u16[i] += (buffer[2 + i * 2] << 8);
  }

  memcpy((void *)&data, (void *)buffer_u16, 30);

  if (sum != data.checksum) return false; // Ignore bad frames
  return true;
}

// Returns a simple air quality interpretation based on PM2.5
String getAirQuality(uint16_t pm25) {
  if (pm25 <= 12) return "Good";
  else if (pm25 <= 35) return "Moderate";
  else if (pm25 <= 55) return "Unhealthy for sensitive groups";
  else if (pm25 <= 150) return "Unhealthy";
  else if (pm25 <= 250) return "Very Unhealthy";
  else return "Hazardous";
}

// ESP32-C3 Communication Functions
void sendDataToESP() {
  // Create JSON-like data packet
  String dataPacket = "{";
  dataPacket += "\"temp\":" + String(sensorData.temperature, 2) + ",";
  dataPacket += "\"humidity\":" + String(sensorData.humidity, 2) + ",";
  dataPacket += "\"pm25\":" + String(sensorData.pm25) + ",";
  dataPacket += "\"pm10\":" + String(sensorData.pm10) + ",";
  dataPacket += "\"co2\":" + String(sensorData.co2) + ",";
  dataPacket += "\"tvoc\":" + String(sensorData.tvoc) + ",";
  dataPacket += "\"airQuality\":" + String(sensorData.airQuality, 1) + ",";
  dataPacket += "\"timestamp\":" + String(sensorData.timestamp);
  dataPacket += "}\n";
  
  // Send data to other ESP32-C3
  espSerial.print(dataPacket);
  
  // Debug: Print what we're sending
  Serial.print("Sent to ESP32-C3: ");
  Serial.print(dataPacket);
}

// Alternative: Send CSV format (simpler for parsing)
void sendDataToESP_CSV() {
  String csvData = String(sensorData.temperature, 2) + ",";
  csvData += String(sensorData.humidity, 2) + ",";
  csvData += String(sensorData.pm25) + ",";
  csvData += String(sensorData.pm10) + ",";
  csvData += String(sensorData.co2) + ",";
  csvData += String(sensorData.tvoc) + ",";
  csvData += String(sensorData.airQuality, 1) + ",";
  csvData += String(sensorData.timestamp) + "\n";
  
  espSerial.print(csvData);
  Serial.print("Sent CSV to ESP32-C3: ");
  Serial.print(csvData);
}

// Access Point Setup Function
void setupAccessPoint() {
  Serial.println("Setting up Access Point...");
  
  // Configure Access Point
  WiFi.mode(WIFI_AP);
  
  // Start Access Point with custom name and password
  bool apStarted = WiFi.softAP(ap_ssid, ap_password);
  
  if (apStarted) {
    Serial.println("Access Point started successfully!");
    Serial.print("AP SSID: ");
    Serial.println(ap_ssid);
    Serial.print("AP IP address: ");
    Serial.println(WiFi.softAPIP());
    Serial.print("AP MAC address: ");
    Serial.println(WiFi.softAPmacAddress());
  } else {
    Serial.println("Failed to start Access Point!");
  }
}

// Web Server Setup Function
void setupWebServer() {
  // Serve main dashboard
  server.on("/", handleRoot);
  
  // API endpoints
  server.on("/api/sensors", handleSensorData);
  server.on("/api/sensors/json", handleSensorDataJSON);
  server.on("/api/status", handleStatus);
  
  // Serve static files
  server.onNotFound(handleNotFound);
  
  server.begin();
  Serial.println("Web server started");
}

// Root page handler
void handleRoot() {
  String html = "<!DOCTYPE html>"
                "<html><head>"
                "<title>ESP32-C3 Sensor Dashboard</title>"
                "<meta name='viewport' content='width=device-width, initial-scale=1'>"
                "<style>"
                "* { margin: 0; padding: 0; box-sizing: border-box; }"
                "body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #1a1a1a; color: #ffffff; margin: 0; padding: 20px; min-height: 100vh; }"
                ".container { max-width: 1200px; margin: 0 auto; }"
                ".header { text-align: center; margin-bottom: 30px; }"
                ".header h1 { color: #00d4ff; font-size: 2.5em; margin-bottom: 10px; text-shadow: 0 0 10px rgba(0, 212, 255, 0.3); }"
                ".refresh-btn { background: linear-gradient(45deg, #00d4ff, #0099cc); color: white; border: none; padding: 12px 24px; border-radius: 8px; cursor: pointer; font-size: 16px; font-weight: bold; transition: all 0.3s ease; box-shadow: 0 4px 15px rgba(0, 212, 255, 0.3); }"
                ".refresh-btn:hover { transform: translateY(-2px); box-shadow: 0 6px 20px rgba(0, 212, 255, 0.4); }"
                ".sensor-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 20px; margin: 20px 0; }"
                ".sensor-card { background: linear-gradient(135deg, #2d2d2d 0%, #1e1e1e 100%); border-radius: 15px; padding: 25px; box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3); border: 1px solid #333; transition: all 0.3s ease; }"
                ".sensor-card:hover { transform: translateY(-5px); box-shadow: 0 12px 40px rgba(0, 0, 0, 0.4); }"
                ".sensor-card h3 { color: #00d4ff; margin: 0 0 15px 0; font-size: 1.3em; font-weight: 600; text-transform: uppercase; letter-spacing: 1px; }"
                ".sensor-value { font-size: 2.5em; font-weight: bold; margin: 15px 0; color: #ffffff; text-shadow: 0 0 10px rgba(255, 255, 255, 0.1); }"
                ".sensor-unit { font-size: 0.7em; opacity: 0.7; color: #888; margin-left: 5px; }"
                ".status-good { color: #4CAF50; }"
                ".status-moderate { color: #FF9800; }"
                ".status-poor { color: #F44336; }"
                ".last-update { text-align: center; color: #888; margin-top: 30px; font-size: 0.9em; }"
                ".error-card { background: linear-gradient(135deg, #4a1a1a 0%, #2d0f0f 100%); border: 1px solid #ff4444; }"
                ".error-card h3 { color: #ff4444; }"
                "@media (max-width: 768px) {"
                "  .sensor-grid { grid-template-columns: 1fr; }"
                "  .header h1 { font-size: 2em; }"
                "  .sensor-value { font-size: 2em; }"
                "}"
                "</style>"
                "</head><body>"
                "<div class='container'>"
                "<div class='header'>"
                "<h1>ESP32-C3 Multi-Sensor Dashboard</h1>"
                "<button class='refresh-btn' onclick='location.reload()'>Refresh Data</button>"
                "</div>"
                "<div class='sensor-grid' id='sensorGrid'>"
                "</div>"
                "<div class='last-update' id='lastUpdate'></div>"
                "</div>"
                "<script>"
                "function loadSensorData() {"
                "  fetch('/api/sensors/json')"
                "    .then(response => response.json())"
                "    .then(data => {"
                "      document.getElementById('sensorGrid').innerHTML = "
                "        '<div class=\"sensor-card\">'"
                "        + '<h3>Temperature</h3>'"
                "        + '<div class=\"sensor-value\">' + data.temperature.toFixed(1) + '<span class=\"sensor-unit\">°C</span></div>'"
                "        + '</div>'"
                "        + '<div class=\"sensor-card\">'"
                "        + '<h3>Humidity</h3>'"
                "        + '<div class=\"sensor-value\">' + data.humidity.toFixed(1) + '<span class=\"sensor-unit\">%</span></div>'"
                "        + '</div>'"
                "        + '<div class=\"sensor-card\">'"
                "        + '<h3>PM2.5</h3>'"
                "        + '<div class=\"sensor-value\">' + data.pm25 + '<span class=\"sensor-unit\">μg/m³</span></div>'"
                "        + '</div>'"
                "        + '<div class=\"sensor-card\">'"
                "        + '<h3>PM10</h3>'"
                "        + '<div class=\"sensor-value\">' + data.pm10 + '<span class=\"sensor-unit\">μg/m³</span></div>'"
                "        + '</div>'"
                "        + '<div class=\"sensor-card\">'"
                "        + '<h3>CO2</h3>'"
                "        + '<div class=\"sensor-value\">' + data.co2 + '<span class=\"sensor-unit\">ppm</span></div>'"
                "        + '</div>'"
                "        + '<div class=\"sensor-card\">'"
                "        + '<h3>TVOC</h3>'"
                "        + '<div class=\"sensor-value\">' + data.tvoc + '<span class=\"sensor-unit\">ppb</span></div>'"
                "        + '</div>'"
                "        + '<div class=\"sensor-card\">'"
                "        + '<h3>Air Quality</h3>'"
                "        + '<div class=\"sensor-value\">' + data.airQuality.toFixed(1) + '<span class=\"sensor-unit\">%</span></div>'"
                "        + '</div>';"
                "      document.getElementById('lastUpdate').innerHTML = 'Last updated: ' + new Date().toLocaleString();"
                "    })"
                "    .catch(error => {"
                "      console.error('Error:', error);"
                "      document.getElementById('sensorGrid').innerHTML = '<div class=\"sensor-card error-card\"><h3>Error loading sensor data</h3></div>';"
                "    });"
                "}"
                "loadSensorData();"
                "setInterval(loadSensorData, 5000);" // Auto-refresh every 5 seconds
                "</script>"
                "</body></html>";
  
  server.send(200, "text/html", html);
}

// JSON API handler
void handleSensorDataJSON() {
  DynamicJsonDocument doc(1024);
  
  doc["temperature"] = sensorData.temperature;
  doc["humidity"] = sensorData.humidity;
  doc["pm25"] = sensorData.pm25;
  doc["pm10"] = sensorData.pm10;
  doc["co2"] = sensorData.co2;
  doc["tvoc"] = sensorData.tvoc;
  doc["airQuality"] = sensorData.airQuality;
  doc["timestamp"] = sensorData.timestamp;
  doc["uptime"] = millis();
  
  String response;
  serializeJson(doc, response);
  
  server.send(200, "application/json", response);
}

// Sensor data API handler
void handleSensorData() {
  String response = "Temperature: " + String(sensorData.temperature, 2) + " °C\n";
  response += "Humidity: " + String(sensorData.humidity, 2) + " %\n";
  response += "PM2.5: " + String(sensorData.pm25) + " μg/m³\n";
  response += "PM10: " + String(sensorData.pm10) + " μg/m³\n";
  response += "CO2: " + String(sensorData.co2) + " ppm\n";
  response += "TVOC: " + String(sensorData.tvoc) + " ppb\n";
  response += "Air Quality: " + String(sensorData.airQuality, 1) + " %\n";
  response += "Timestamp: " + String(sensorData.timestamp) + " ms\n";
  
  server.send(200, "text/plain", response);
}

// Status API handler
void handleStatus() {
  DynamicJsonDocument doc(512);
  
  doc["ap_status"] = WiFi.softAPgetStationNum() > 0 ? "connected" : "no_clients";
  doc["ap_ip"] = WiFi.softAPIP().toString();
  doc["ap_ssid"] = ap_ssid;
  doc["uptime"] = millis();
  doc["free_heap"] = ESP.getFreeHeap();
  doc["chip_model"] = "ESP32-C3";
  
  String response;
  serializeJson(doc, response);
  
  server.send(200, "application/json", response);
}

// 404 handler
void handleNotFound() {
  String message = "File Not Found\n\n";
  message += "URI: ";
  message += server.uri();
  message += "\nMethod: ";
  message += (server.method() == HTTP_GET) ? "GET" : "POST";
  message += "\nArguments: ";
  message += server.args();
  message += "\n";
  
  for (uint8_t i = 0; i < server.args(); i++) {
    message += " " + server.argName(i) + ": " + server.arg(i) + "\n";
  }
  
  server.send(404, "text/plain", message);
}

