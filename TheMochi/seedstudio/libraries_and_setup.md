# Required Libraries and Setup Guide

## Arduino IDE Setup

### 1. Install ESP32 Board Package
1. Open Arduino IDE
2. Go to File → Preferences
3. Add this URL to "Additional Board Manager URLs":
   ```
   https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json
   ```
4. Go to Tools → Board → Boards Manager
5. Search for "ESP32" and install "esp32 by Espressif Systems"

### 2. Select Your Board
- Go to Tools → Board → ESP32 Arduino → XIAO_ESP32C3

## Required Libraries

### Install via Library Manager:
1. Go to Tools → Manage Libraries
2. Search and install these libraries:

#### Core Libraries:
- **DHT sensor library** by Adafruit
- **Adafruit Unified Sensor** (dependency for DHT)
- **Wire** (built-in, for I2C)
- **HardwareSerial** (built-in, for UART on ESP32-C3)
- **MHZ19** by WifWaf (for CO2 sensor)

#### Optional Libraries:
- **ArduinoJson** (for data formatting)
- **WiFi** (built-in, for network connectivity)
- **HTTPClient** (built-in, for web requests)

### Manual Installation (if needed):
If libraries aren't found in Library Manager, download from:
- [DHT Sensor Library](https://github.com/adafruit/DHT-sensor-library)
- [Adafruit Unified Sensor](https://github.com/adafruit/Adafruit_Sensor)

## Sensor-Specific Libraries

### PM Sensor Libraries:
Depending on your PM sensor model, you might need:
- **PMS Library** (for PMS5003/PMS7003)
- **SDS011 Library** (for SDS011)

### CO2 Sensor Libraries:
- **SCD30 Library** (for Sensirion SCD30)
- **MH-Z19 Library** (for MH-Z19B)
- **CCS811 Library** (for CCS811)

### TVOC Sensor Libraries:
- **CCS811 Library** (for CCS811)
- **SGP30 Library** (for SGP30)

## Installation Steps:

### Method 1: Arduino IDE Library Manager
1. Open Arduino IDE
2. Go to Tools → Manage Libraries
3. Search for each library name
4. Click "Install" for each library

### Method 2: Manual Installation
1. Download library ZIP files
2. Go to Sketch → Include Library → Add .ZIP Library
3. Select the downloaded ZIP files

## Board Configuration

### ESP32-C3 Settings:
- **Board**: XIAO_ESP32C3
- **Upload Speed**: 921600
- **CPU Frequency**: 160MHz
- **Flash Size**: 4MB
- **Partition Scheme**: Default 4MB with spiffs
- **Core Debug Level**: None
- **PSRAM**: Disabled
- **Arduino Runs On**: Core 1
- **Events Run On**: Core 1

## Troubleshooting

### Common Issues:

#### 1. "Board not found" error:
- Make sure ESP32 board package is installed
- Check if you selected the correct board

#### 2. "Library not found" error:
- Install missing libraries via Library Manager
- Check library names are correct

#### 3. Upload errors:
- Hold BOOT button while uploading
- Try different USB cable
- Check COM port selection

#### 4. I2C communication issues:
- Check wiring connections
- Verify sensor addresses
- Add pull-up resistors (4.7kΩ) to SDA and SCL

#### 5. UART communication issues:
- Verify TX/RX connections are correct
- Check baud rate settings
- Ensure proper voltage levels

## Pin Reference for ESP32-C3

### Digital Pins:
- GPIO0-GPIO21 (21 pins available)
- Some pins have special functions

### Analog Pins:
- A0-A5 (6 analog inputs)
- 12-bit ADC resolution

### Communication:
- I2C: GPIO4 (SDA), GPIO5 (SCL)
- SPI: GPIO10 (MOSI), GPIO11 (MISO), GPIO12 (SCK), GPIO13 (CS)
- UART: GPIO8 (TX), GPIO9 (RX)

### Power:
- 3.3V output
- 5V input (if available)
- GND

## Next Steps:
1. Install all required libraries
2. Upload the sensor code
3. Check Serial Monitor for readings
4. Adjust sensor addresses if needed
5. Calibrate sensors according to their datasheets
