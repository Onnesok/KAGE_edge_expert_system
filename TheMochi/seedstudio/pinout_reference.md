# XIAO Seed Studio ESP32-C3 Pinout Reference

## Complete Pin Mapping

### Power Pins
| Pin | Function | Voltage | Current |
|-----|----------|---------|---------|
| 3V3 | 3.3V Output | 3.3V | 500mA max |
| 5V  | 5V Input/Output | 5V | 500mA max |
| GND | Ground | 0V | - |

### Digital GPIO Pins (0-21)
| Pin | GPIO | Function | Notes |
|-----|------|----------|-------|
| D0  | GPIO0 | Digital I/O | Boot button |
| D1  | GPIO1 | Digital I/O | ADC1_CH0 |
| D2  | GPIO2 | Digital I/O | ADC1_CH1 |
| D3  | GPIO3 | Digital I/O | ADC1_CH2 |
| D4  | GPIO4 | Digital I/O | I2C SDA |
| D5  | GPIO5 | Digital I/O | I2C SCL |
| D6  | GPIO6 | Digital I/O | ADC1_CH3 |
| D7  | GPIO7 | Digital I/O | ADC1_CH4 |
| D8  | GPIO8 | Digital I/O | UART TX |
| D9  | GPIO9 | Digital I/O | UART RX |
| D10 | GPIO10 | Digital I/O | SPI MOSI |
| D11 | GPIO11 | Digital I/O | SPI MISO |
| D12 | GPIO12 | Digital I/O | SPI SCK |
| D13 | GPIO13 | Digital I/O | SPI CS |
| D14 | GPIO14 | Digital I/O | - |
| D15 | GPIO15 | Digital I/O | - |
| D16 | GPIO16 | Digital I/O | - |
| D17 | GPIO17 | Digital I/O | - |
| D18 | GPIO18 | Digital I/O | - |
| D19 | GPIO19 | Digital I/O | - |
| D20 | GPIO20 | Digital I/O | - |
| D21 | GPIO21 | Digital I/O | - |

### Analog Pins
| Pin | GPIO | ADC Channel | Resolution | Voltage Range |
|-----|------|-------------|------------|---------------|
| A0  | GPIO1 | ADC1_CH0 | 12-bit | 0-3.3V |
| A1  | GPIO2 | ADC1_CH1 | 12-bit | 0-3.3V |
| A2  | GPIO3 | ADC1_CH2 | 12-bit | 0-3.3V |
| A3  | GPIO6 | ADC1_CH3 | 12-bit | 0-3.3V |
| A4  | GPIO7 | ADC1_CH4 | 12-bit | 0-3.3V |
| A5  | GPIO10 | ADC1_CH5 | 12-bit | 0-3.3V |

## Communication Interfaces

### I2C (Inter-Integrated Circuit)
- **SDA**: GPIO4
- **SCL**: GPIO5
- **Voltage**: 3.3V
- **Speed**: Up to 400kHz (Fast Mode)
- **Pull-up resistors**: 4.7kΩ recommended

### SPI (Serial Peripheral Interface)
- **MOSI**: GPIO10
- **MISO**: GPIO11
- **SCK**: GPIO12
- **CS**: GPIO13 (or any GPIO)
- **Voltage**: 3.3V

### UART (Universal Asynchronous Receiver-Transmitter)
- **TX**: GPIO8
- **RX**: GPIO9
- **Voltage**: 3.3V
- **Baud rates**: 300-115200 bps

## Sensor Connection Guide

### For Your Project:

#### PM Sensor (UART)
```
PM Sensor → ESP32-C3
VCC → 3.3V
GND → GND
TX → GPIO8 (RX)
RX → GPIO9 (TX)
```

#### CO2 Sensor (I2C)
```
CO2 Sensor → ESP32-C3
VCC → 3.3V
GND → GND
SDA → GPIO4
SCL → GPIO5
```

#### TVOC Sensor (I2C)
```
TVOC Sensor → ESP32-C3
VCC → 3.3V
GND → GND
SDA → GPIO4 (shared with CO2)
SCL → GPIO5 (shared with CO2)
```

#### DHT11 (Digital)
```
DHT11 → ESP32-C3
VCC → 3.3V
GND → GND
Data → GPIO6
```

#### Gas Sensor (Analog)
```
Gas Sensor → ESP32-C3
VCC → 3.3V
GND → GND
A0 → GPIO1 (A0)
```

## Pin Usage Summary

### Used Pins:
- **GPIO1**: Gas sensor (analog)
- **GPIO4**: I2C SDA (CO2, TVOC)
- **GPIO5**: I2C SCL (CO2, TVOC)
- **GPIO6**: DHT11 data
- **GPIO8**: UART RX (PM sensor)
- **GPIO9**: UART TX (PM sensor)

### Available Pins:
- **GPIO0, 2, 3, 7, 10-21**: Available for additional sensors or functions

## Power Considerations

### Current Draw:
- **ESP32-C3**: ~80mA (active)
- **DHT11**: ~2.5mA
- **PM Sensor**: ~100mA
- **CO2 Sensor**: ~50mA
- **TVOC Sensor**: ~50mA
- **Gas Sensor**: ~5mA
- **Total**: ~287.5mA (well within 500mA limit)

### Voltage Requirements:
- Most sensors work with 3.3V
- Some sensors may need 5V (use voltage regulator if needed)
- Check sensor datasheets for exact requirements

## Troubleshooting Tips

### I2C Issues:
- Add 4.7kΩ pull-up resistors to SDA and SCL
- Check sensor addresses with I2C scanner
- Verify wiring connections

### UART Issues:
- Ensure TX/RX connections are correct
- Check baud rate settings
- Verify voltage levels

### Analog Issues:
- Check ADC reference voltage (3.3V)
- Verify sensor output range
- Add filtering capacitors if needed

### Power Issues:
- Check current draw doesn't exceed limits
- Use external power supply if needed
- Add decoupling capacitors

## Additional Features

### Built-in Features:
- **WiFi**: 802.11 b/g/n
- **Bluetooth**: BLE 5.0
- **RTC**: Real-time clock
- **Touch**: Capacitive touch pins
- **PWM**: Multiple PWM channels
- **Interrupts**: GPIO interrupt support

### Expansion Options:
- **SD Card**: Via SPI
- **Display**: Via I2C or SPI
- **Additional Sensors**: Via I2C, SPI, or analog
- **Actuators**: Via GPIO or PWM
