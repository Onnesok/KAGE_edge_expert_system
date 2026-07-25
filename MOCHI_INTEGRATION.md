# Mochi Hardware Integration - Complete Guide

This document describes the complete integration between Agentic Vision and the Mochi ESP32 hardware device.

## Overview

The system automatically:
1. **Connects to Mochi network** on startup
2. **Fetches all sensor data** from the Mochi server API
3. **Makes data available to the agent** for environmental awareness
4. **Switches WiFi** as needed for internet operations

## Components

### 1. WiFi Manager (`utils/wifi_manager.py`)
- Automatically connects to Mochi network on startup
- Switches to regular WiFi before internet operations
- Manages network connections seamlessly

### 2. Mochi Client (`utils/mochi_client.py`)
- Fetches sensor data from Mochi ESP32 server
- Provides data in multiple formats (raw, summary, detailed report)
- Maintains sensor data history
- Makes data available for agent awareness

### 3. Agent Integration (`agents/chat_agent.py`)
- Agent automatically receives Mochi sensor data context
- Can answer questions about environmental conditions
- Uses real-time sensor readings to provide accurate information

## Mochi Server API

The Mochi ESP32 server provides:
- **Server IP**: `192.168.4.1` (default)
- **Sensor Endpoint**: `/api/sensors/json`
- **Status Endpoint**: `/api/status`

### Sensor Data Structure

```json
{
  "temperature": 25.5,
  "humidity": 60.2,
  "pm25": 15,
  "pm10": 25,
  "co2": 450,
  "tvoc": 120,
  "airQuality": 85.5,
  "timestamp": 1234567890,
  "uptime": 3600000
}
```

## Configuration

### Environment Variables

Create a `.env` file or set environment variables:

```env
# WiFi Configuration
MOCHI_SSID=Grax_server
MOCHI_PASSWORD=12345678
REGULAR_WIFI_SSID=YourRegularWiFi
ENABLE_WIFI_AUTO_SWITCH=true

# Mochi Hardware Configuration
MOCHI_SERVER_IP=192.168.4.1
ENABLE_MOCHI_DATA_FETCH=true
```

### Configuration File (`config.py`)

All settings are configurable via `config.py`:

```python
# WiFi Network Configuration
MOCHI_SSID = os.getenv("MOCHI_SSID", "Grax_server")
MOCHI_PASSWORD = os.getenv("MOCHI_PASSWORD", "12345678")
REGULAR_WIFI_SSID = os.getenv("REGULAR_WIFI_SSID", "")
ENABLE_WIFI_AUTO_SWITCH = os.getenv("ENABLE_WIFI_AUTO_SWITCH", "true").lower() == "true"

# Mochi Hardware Configuration
MOCHI_SERVER_IP = os.getenv("MOCHI_SERVER_IP", "192.168.4.1")
ENABLE_MOCHI_DATA_FETCH = os.getenv("ENABLE_MOCHI_DATA_FETCH", "true").lower() == "true"
```

## How It Works

### Startup Sequence

1. **Agentic Vision starts** (`main.py`)
2. **WiFi Manager connects** to Mochi network (`Grax_server`)
3. **Waits for network stabilization** (3 seconds)
4. **Mochi Client fetches data** from `http://192.168.4.1/api/sensors/json`
5. **Data is stored** and made available to agent
6. **Agent receives context** with current sensor readings

### During Operation

- **Normal operations**: Agent has access to latest Mochi sensor data
- **Internet operations**: WiFi switches to regular network, then back (optional)
- **Agent awareness**: Agent can answer questions about:
  - Current temperature
  - Humidity levels
  - Air quality (PM2.5, PM10)
  - CO2 levels
  - TVOC levels
  - Overall air quality index

## Usage Examples

### Agent Interactions

Once connected, you can ask the agent:

- "What's the current temperature?"
- "How's the air quality?"
- "What's the humidity level?"
- "Check the CO2 levels"
- "Is the air quality good?"
- "What are the current sensor readings?"

The agent will respond with real-time data from the Mochi hardware.

### Programmatic Access

```python
from utils.mochi_client import get_mochi_client, get_mochi_summary, get_mochi_agent_context

# Get client instance
client = get_mochi_client()

# Fetch latest data
data = client.fetch_sensor_data()

# Get formatted summary
summary = client.get_formatted_summary()
print(summary)

# Get detailed report
report = client.get_detailed_report()
print(report)

# Get agent context
context = get_mochi_agent_context()
print(context)
```

## Data Storage

- **Current data**: Stored in `MochiClient.current_data`
- **History**: Last 100 readings stored in `MochiClient.data_history`
- **Persistence**: Can save to JSON file using `client.save_data_to_file()`

## Agent Awareness

The agent automatically receives Mochi sensor data in its system prompt:

```
MOCHI HARDWARE STATUS:
You are connected to the Mochi hardware device and have access to real-time sensor data:
- Temperature: 25.5°C
- Humidity: 60.2%
- PM2.5: 15 μg/m³
- PM10: 25 μg/m³
- CO2: 450 ppm
- TVOC: 120 ppb
- Air Quality: 85.5%
- Last Update: 2024-01-01T12:00:00

You can provide information about the environment based on this sensor data.
```

## Troubleshooting

### Connection Issues

1. **Cannot connect to Mochi network**:
   - Check that Mochi hardware is powered on
   - Verify SSID and password in config
   - Check WiFi range

2. **Cannot fetch sensor data**:
   - Verify server IP is correct (default: 192.168.4.1)
   - Check that ESP32 server is running
   - Wait a few seconds after connection (network needs time to stabilize)
   - Check firewall settings

3. **No data available**:
   - Ensure `ENABLE_MOCHI_DATA_FETCH` is set to `true`
   - Check Mochi client logs for errors
   - Verify ESP32 is sending data correctly

### Data Quality Issues

1. **Invalid sensor readings**:
   - Check sensor connections on ESP32
   - Verify sensor calibration
   - Check ESP32 logs for sensor errors

2. **Stale data**:
   - Data is fetched once on startup
   - To refresh, manually call `fetch_mochi_data()`
   - Consider implementing periodic refresh if needed

## Advanced Usage

### Custom Data Fetching

```python
from utils.mochi_client import get_mochi_client

client = get_mochi_client()

# Fetch with custom timeout
client.timeout = 10  # seconds

# Fetch data
data = client.fetch_sensor_data()

# Access raw data
if data:
    temp = data.get('temperature')
    print(f"Temperature: {temp}°C")
```

### Data Analysis

```python
# Get data history
client = get_mochi_client()
history = client.data_history

# Analyze trends
temps = [d.get('temperature') for d in history if d.get('temperature')]
avg_temp = sum(temps) / len(temps) if temps else None
```

### Save Sensor Data

```python
# Save to default location
client.save_data_to_file()

# Save to custom location
client.save_data_to_file("my_sensor_data.json")
```

## Integration Points

1. **Startup**: `main.py` → `connect_to_mochi_on_startup()` → Fetches data
2. **Agent Context**: `chat_agent.py` → `_get_mochi_context()` → Adds to system prompt
3. **WiFi Switching**: `wifi_manager.py` → Manages connections
4. **Data Fetching**: `mochi_client.py` → Handles all API communication

## Requirements

- Windows OS (for WiFi management)
- Python `requests` library
- Network connectivity to Mochi ESP32 server
- Mochi hardware powered on and configured

## Future Enhancements

Possible improvements:
- Periodic data refresh
- Data visualization
- Alert system for threshold breaches
- Historical data analysis
- Multi-device support
- MQTT integration
