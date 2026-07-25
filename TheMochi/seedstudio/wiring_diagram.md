# XIAO Seed Studio ESP32-C3 Sensor Wiring Diagram

## Pin Connections

### Power Connections
- **3.3V**: Connect to all sensors that require 3.3V
- **5V**: Connect to sensors requiring 5V (if available)
- **GND**: Common ground for all sensors

### Sensor Connections

#### 1. PM Sensor (UART) - FIXED PINS
```
PM Sensor    →    ESP32-C3
VCC          →    3.3V or 5V
GND          →    GND
TX           →    GPIO20 (RX) - FIXED
RX           →    GPIO21 (TX) - FIXED
```

#### 2. CO2 Sensor (MH-Z19) - UART
```
CO2 Sensor   →    ESP32-C3
VCC          →    5V (MH-Z19 needs 5V) - EXTERNAL POWER!
GND          →    GND
TX           →    GPIO3 (RX)
RX           →    GPIO4 (TX)
```

#### 3. TVOC Sensor (I2C) - FIXED PINS
```
TVOC Sensor  →    ESP32-C3
VCC          →    3.3V
GND          →    GND
SDA          →    GPIO4 (SDA) - FIXED
SCL          →    GPIO5 (SCL) - FIXED
```

#### 4. DHT11 (Digital)
```
DHT11        →    ESP32-C3
VCC          →    3.3V
GND          →    GND
Data         →    GPIO6
```

#### 5. Gas Sensor (Analog)
```
Gas Sensor   →    ESP32-C3
VCC          →    3.3V or 5V
GND          →    GND
A0           →    A0 (GPIO1)
```

## Complete Wiring Summary

| Component | VCC | GND | Signal 1 | Signal 2 |
|-----------|-----|-----|----------|----------|
| PM Sensor | 5V  | GND | RXD→GPIO20| TXD→GPIO21| - PMS5003 (5V REQUIRED!)
| CO2 Sensor| 5V  | GND | TX→GPIO4 | RX→GPIO3 |
| TVOC Sensor|3.3V| GND | SDA→GPIO2| SCL→GPIO1| - FIXED (avoid conflicts)
| DHT11     | 3.3V| GND | Data→GPIO6| - |
| Gas Sensor| 3.3V| GND | A0→A0    | - |

## Power Distribution
- Use a breadboard for power distribution
- Connect 3.3V and GND rails
- Add decoupling capacitors (100nF) near each sensor
- Consider using a 5V to 3.3V level shifter if needed

## CRITICAL: PMS5003 Power Requirements
- **PMS5003 MUST be powered with 5V** (not 3.3V)
- Maximum current: 100mA
- Data interface: 3.3V logic levels (compatible with ESP32-C3)
- **You need a 5V power supply for the PMS5003 sensor!**

## Notes
- I2C sensors (CO2, TVOC) share the same bus
- Each I2C sensor needs a unique address
- UART communication for PM sensor
- Digital pin for DHT11
- Analog pin for gas sensor
