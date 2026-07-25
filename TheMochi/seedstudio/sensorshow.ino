/*
 * XIAO Seed Studio ESP32-C3 Sensor Display
 * Connects to Grax_server WiFi and displays sensor data on OLED
 * 
 * Libraries Required:
 * - WiFi (built-in)
 * - HTTPClient (built-in)
 * - ArduinoJson
 * - Adafruit SSD1306
 * - Adafruit GFX
 * - Wire (built-in)
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// OLED Display Configuration
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_RESET -1
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);

// Auto page rotation
#define PAGE_ROTATION_INTERVAL 5000  // Switch pages every 5 seconds

// WiFi Configuration - Connect to the sensor server's AP
const char* ssid = "Grax_server";      // Access Point name from sensor code
const char* password = "12345678";      // AP password

// Server Configuration
const char* serverIP = "192.168.4.1";   // Default AP IP
const int serverPort = 80;
const char* apiEndpoint = "/api/sensors/json";

// Sensor Data Structure
struct SensorData {
  float temperature;
  float humidity;
  float pm25;
  float pm10;
  float co2;
  float tvoc;
  float airQuality;
  unsigned long timestamp;
  unsigned long uptime;
};

SensorData sensorData;
unsigned long lastUpdate = 0;
const unsigned long UPDATE_INTERVAL = 5000; // Update every 5 seconds
int wifiStatus = 0; // 0=connecting, 1=connected, 2=error

// Page navigation variables
int currentPage = 1;  // 1 = temp/humidity/PM, 2 = CO2/MQ135
unsigned long lastPageSwitch = 0;

void setup() {
  Serial.begin(115200);
  Serial.println("\n=== XIAO ESP32-C3 Sensor Display ===");
  
  // Initialize I2C for OLED (using pins 20, 21 as per TheMochi.ino)
  Wire.setPins(20, 21);  // SDA=20, SCL=21
  
  // Initialize OLED display
  if (!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
    Serial.println(F("SSD1306 allocation failed"));
    for(;;); // Don't proceed if OLED couldn't be initialized
  }
  
  // Clear display and show startup message
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 0);
  display.println("Sensor Display");
  display.println("Auto-rotation: 5s");
  display.println("Initializing...");
  display.display();
  
  // Initialize sensor data
  memset(&sensorData, 0, sizeof(SensorData));
  
  Serial.println("Connecting to WiFi...");
  Serial.print("SSID: ");
  Serial.println(ssid);
  
  // Connect to WiFi
  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 20) {
    delay(500);
    Serial.print(".");
    attempts++;
  }
  
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\nWiFi Connected!");
    Serial.print("IP Address: ");
    Serial.println(WiFi.localIP());
    wifiStatus = 1;
    
    // Show connection success on display
    display.clearDisplay();
    display.setCursor(0, 0);
    display.println("WiFi Connected!");
    display.setCursor(0, 10);
    display.print("IP: ");
    display.println(WiFi.localIP());
    display.display();
    delay(2000);
  } else {
    Serial.println("\nWiFi Connection Failed!");
    wifiStatus = 2;
    
    // Show error on display
    display.clearDisplay();
    display.setCursor(0, 0);
    display.println("WiFi Error!");
    display.println("Check credentials");
    display.display();
  }
  
  Serial.println("\nSetup Complete!");
}

void loop() {
  // Check WiFi connection
  if (WiFi.status() != WL_CONNECTED) {
    if (wifiStatus != 0) {
      Serial.println("WiFi disconnected. Reconnecting...");
      wifiStatus = 0;
      WiFi.begin(ssid, password);
    }
    
    // Show connecting screen
    display.clearDisplay();
    display.setCursor(0, 0);
    display.println("Connecting...");
    display.display();
    delay(1000);
    return;
  } else if (wifiStatus == 0) {
    // Just connected
    Serial.println("WiFi reconnected!");
    wifiStatus = 1;
  }
  
  // Auto-rotate pages every 5 seconds
  if (millis() - lastPageSwitch >= PAGE_ROTATION_INTERVAL) {
    currentPage = (currentPage == 1) ? 2 : 1;
    lastPageSwitch = millis();
    Serial.print("Auto-switched to page: ");
    Serial.println(currentPage);
  }
  
  // Check if it's time to update
  if (millis() - lastUpdate >= UPDATE_INTERVAL) {
    fetchSensorData();
    lastUpdate = millis();
  }
  
  // Update display
  updateDisplay();
  
  delay(100);
}

void fetchSensorData() {
  // Create HTTP client
  HTTPClient http;
  
  // Construct URL
  String url = "http://" + String(serverIP) + String(apiEndpoint);
  Serial.println("\nFetching sensor data...");
  Serial.print("URL: ");
  Serial.println(url);
  
  // Begin HTTP request
  http.begin(url);
  http.setTimeout(3000); // 3 second timeout
  
  // Send GET request
  int httpCode = http.GET();
  
  if (httpCode > 0) {
    Serial.print("HTTP Response Code: ");
    Serial.println(httpCode);
    
    if (httpCode == HTTP_CODE_OK) {
      // Get response payload
      String payload = http.getString();
      Serial.println("Response received:");
      Serial.println(payload);
      
      // Parse JSON
      DynamicJsonDocument doc(1024);
      DeserializationError error = deserializeJson(doc, payload);
      
      if (error) {
        Serial.print("JSON parsing failed: ");
        Serial.println(error.c_str());
      } else {
        // Extract sensor data
        sensorData.temperature = doc["temperature"] | 0.0;
        sensorData.humidity = doc["humidity"] | 0.0;
        sensorData.pm25 = doc["pm25"] | 0;
        sensorData.pm10 = doc["pm10"] | 0;
        sensorData.co2 = doc["co2"] | 0;
        sensorData.tvoc = doc["tvoc"] | 0;
        sensorData.airQuality = doc["airQuality"] | 0.0;
        sensorData.timestamp = doc["timestamp"] | 0;
        sensorData.uptime = doc["uptime"] | 0;
        
        Serial.println("Sensor data updated!");
        Serial.print("Temperature: ");
        Serial.print(sensorData.temperature);
        Serial.println(" °C");
        Serial.print("Humidity: ");
        Serial.print(sensorData.humidity);
        Serial.println(" %");
        Serial.print("PM2.5: ");
        Serial.print(sensorData.pm25);
        Serial.println(" μg/m³");
      }
    } else {
      Serial.print("HTTP Error Code: ");
      Serial.println(httpCode);
    }
  } else {
    Serial.print("HTTP Request Failed: ");
    Serial.println(http.errorToString(httpCode));
  }
  
  // Close connection
  http.end();
}

void updateDisplay() {
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  
  if (currentPage == 1) {
    drawPage1();
  } else {
    drawPage2();
  }
  
  // Draw status indicators at the top
  drawStatusBar();
  
  // Draw page indicator at bottom
  drawPageIndicator();
  
  display.display();
}

void drawPage1() {
  // Clean top section with temperature and humidity
  display.setTextSize(1);
  display.setCursor(4, 2);
  display.print("Temp");
  display.setCursor(50, 2);
  display.print("Humidity");
  
  // Temperature and humidity values (smaller size)
  display.setTextSize(1);
  display.setCursor(4, 12);
  display.print(sensorData.temperature, 1);
  display.print("o");
  display.print("C");
  
  display.setCursor(50, 12);
  display.print(sensorData.humidity, 0);
  display.print("%");
  
  // Subtle divider line
  display.drawLine(0, 22, SCREEN_WIDTH, 22, SSD1306_WHITE);
  
  // PM values with cleaner layout
  display.setTextSize(1);
  display.setCursor(4, 27);
  display.print("PM2.5");
  display.setCursor(70, 27);
  display.print(sensorData.pm25, 0);
  display.print(" ug/m3");
  
  display.setCursor(4, 36);
  display.print("PM10");
  display.setCursor(70, 36);
  display.print(sensorData.pm10, 0);
  display.print(" ug/m3");
  
  // Minimal divider
  display.drawLine(0, 45, SCREEN_WIDTH, 45, SSD1306_WHITE);
  
  // Air Quality with elegant progress bar
  display.setCursor(4, 49);
  display.print("Air Quality");
  display.setCursor(SCREEN_WIDTH - 24, 49);
  display.print(sensorData.airQuality, 0);
  display.print("%");
  
  // Sleek progress bar at the bottom
  int aqBarWidth = map(sensorData.airQuality, 0, 100, 0, SCREEN_WIDTH);
  display.fillRect(0, SCREEN_HEIGHT - 2, aqBarWidth, 2, SSD1306_WHITE);
}

void drawPage2() {
  // CO2 section
  display.setTextSize(1);
  display.setCursor(4, 2);
  display.print("Carbon Dioxide");
  
  // Large CO2 value
  display.setTextSize(3);
  display.setCursor(10, 14);
  display.print(sensorData.co2, 0);
  
  display.setTextSize(1);
  display.setCursor(80, 26);
  display.print("ppm");
  
  // Subtle divider
  display.drawLine(0, 36, SCREEN_WIDTH, 36, SSD1306_WHITE);
  
  // TVOC section with label
  display.setCursor(4, 40);
  display.print("TVOC");
  display.setCursor(88, 40);
  display.print(sensorData.tvoc, 0);
  display.print(" ppb");
  
  // Another divider
  display.drawLine(0, 49, SCREEN_WIDTH, 49, SSD1306_WHITE);
  
  // Status indicator with icon-like circle
  int statusX = 4;
  int statusY = 55;
  
  // Draw quality circle indicator
  if (sensorData.co2 < 400) {
    display.fillCircle(statusX + 2, statusY + 3, 3, SSD1306_WHITE);
    display.setCursor(statusX + 10, statusY);
    display.print("Excellent");
  } else if (sensorData.co2 < 1000) {
    display.fillCircle(statusX + 2, statusY + 3, 3, SSD1306_WHITE);
    display.setCursor(statusX + 10, statusY);
    display.print("Good");
  } else if (sensorData.co2 < 2000) {
    display.drawCircle(statusX + 2, statusY + 3, 3, SSD1306_WHITE);
    display.fillCircle(statusX + 2, statusY + 3, 1, SSD1306_WHITE);
    display.setCursor(statusX + 10, statusY);
    display.print("Fair");
  } else {
    display.drawCircle(statusX + 2, statusY + 3, 3, SSD1306_WHITE);
    display.setCursor(statusX + 10, statusY);
    display.print("Poor");
  }
}

void drawStatusBar() {
  // Minimal WiFi icon (signal bars)
  int wifiX = SCREEN_WIDTH - 14;
  int wifiY = 0;
  
  if (WiFi.status() == WL_CONNECTED) {
    // Draw 3 signal bars getting taller
    display.fillRect(wifiX, wifiY + 5, 2, 2, SSD1306_WHITE);
    display.fillRect(wifiX + 3, wifiY + 3, 2, 4, SSD1306_WHITE);
    display.fillRect(wifiX + 6, wifiY + 1, 2, 6, SSD1306_WHITE);
  } else {
    // Draw X for disconnected
    display.drawLine(wifiX, wifiY, wifiX + 7, wifiY + 7, SSD1306_WHITE);
    display.drawLine(wifiX + 7, wifiY, wifiX, wifiY + 7, SSD1306_WHITE);
  }
  
  // Subtle breathing dot indicator for updates
  if ((millis() / 1000) % 2 == 0) {
    display.fillCircle(SCREEN_WIDTH - 3, 3, 2, SSD1306_WHITE);
  } else {
    display.drawCircle(SCREEN_WIDTH - 3, 3, 2, SSD1306_WHITE);
  }
}

void drawPageIndicator() {
  // Minimalist page dots in center bottom
  int dotY = SCREEN_HEIGHT - 4;
  int centerX = SCREEN_WIDTH / 2;
  
  // Page 1 dot
  if (currentPage == 1) {
    display.fillCircle(centerX - 5, dotY, 2, SSD1306_WHITE);
  } else {
    display.drawCircle(centerX - 5, dotY, 2, SSD1306_WHITE);
  }
  
  // Page 2 dot
  if (currentPage == 2) {
    display.fillCircle(centerX + 5, dotY, 2, SSD1306_WHITE);
  } else {
    display.drawCircle(centerX + 5, dotY, 2, SSD1306_WHITE);
  }
}
