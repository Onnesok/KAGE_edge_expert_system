# ESP32-C3 GPIO Pin Compatibility Check

## Current Pin Usage Analysis

### **Current Pin Assignments:**
| Sensor | Pin | Function | ESP32-C3 Status |
|--------|-----|----------|-----------------|
| PM Sensor | GPIO8 | UART TX | ✅ Compatible |
| PM Sensor | GPIO9 | UART RX | ✅ Compatible |
| CO2 Sensor | GPIO3 | UART TX | ✅ Compatible |
| CO2 Sensor | GPIO4 | UART RX | ✅ Compatible |
| TVOC Sensor | GPIO2 | I2C SDA | ✅ Compatible |
| TVOC Sensor | GPIO5 | I2C SCL | ✅ Compatible |
| DHT11 | GPIO6 | Digital | ✅ Compatible |
| Gas Sensor | A0/GPIO1 | Analog | ✅ Compatible |

## ✅ **All Pins Are Compatible!**

### **ESP32-C3 Pin Capabilities:**
- **GPIO0-GPIO21**: All available for general use
- **GPIO1**: ADC1_CH0 (analog input)
- **GPIO2**: ADC1_CH1 (analog input) + I2C SDA
- **GPIO3**: ADC1_CH2 (analog input) + UART TX
- **GPIO4**: ADC1_CH3 (analog input) + I2C SDA + UART RX
- **GPIO5**: ADC1_CH4 (analog input) + I2C SCL
- **GPIO6**: ADC1_CH5 (analog input) + Digital I/O
- **GPIO8**: UART TX
- **GPIO9**: UART RX

## 🔧 **Key Fixes Applied:**

### **1. Added `co2Serial.listen()`**
```cpp
// In setup() and readCO2Sensor()
co2Serial.listen();  // Critical for ESP32-C3
```

### **2. Proper UART Initialization**
```cpp
// HardwareSerial1 for CO2 sensor
co2Serial.begin(9600, SERIAL_8N1, CO2_RX_PIN, CO2_TX_PIN);
```

### **3. Pin Mapping (ESP32-C3 Compatible)**
```
CO2 Sensor:
- TX → GPIO3 (UART TX)
- RX → GPIO4 (UART RX)
- VCC → 5V
- GND → GND
```

## 🚨 **Important Notes:**

### **Power Requirements:**
- **MH-Z19 CO2 sensor**: Needs 5V (not 3.3V)
- **Other sensors**: 3.3V is fine

### **UART Communication:**
- ESP32-C3 uses HardwareSerial (not SoftwareSerial)
- `co2Serial.listen()` is required for proper communication
- Pin assignments are correct for ESP32-C3

### **I2C Communication:**
- GPIO2 (SDA) and GPIO5 (SCL) are compatible
- Pull-up resistors (4.7kΩ) recommended

## ✅ **Verification:**

All GPIO pins used in the project are:
- ✅ Available on ESP32-C3
- ✅ Support required functions (UART, I2C, Analog, Digital)
- ✅ Properly configured in code
- ✅ Compatible with sensor requirements

The pin assignments are correct and should work with your ESP32-C3!
