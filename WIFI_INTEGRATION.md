# WiFi Auto-Switching Integration

This component automatically manages WiFi network connections to enable seamless integration between Agentic Vision and the Mochi hardware.

## Features

- **Automatic Mochi Connection**: On startup, automatically connects to the Mochi network
- **Smart Internet Switching**: Before browser/search operations, automatically switches to regular WiFi for internet access
- **Configurable**: Easy configuration via `config.py` or environment variables

## How It Works

1. **On Startup**: 
   - Agentic Vision automatically connects to the Mochi network (default: "Grax_server")
   - This enables communication with the Mochi hardware

2. **Before Internet Operations**:
   - When browser automation or web search is triggered, the system automatically switches to regular WiFi
   - Ensures internet connectivity for web operations

3. **After Operations** (optional):
   - Can be configured to reconnect to Mochi network after operations complete

## Configuration

### Via config.py

Edit `config.py` to customize WiFi settings:

```python
# WiFi Network Configuration
MOCHI_SSID = "Grax_server"  # Mochi hardware network SSID
MOCHI_PASSWORD = "12345678"  # Mochi network password
REGULAR_WIFI_SSID = ""  # Preferred regular WiFi SSID (optional, leave empty for auto)
ENABLE_WIFI_AUTO_SWITCH = True  # Enable automatic WiFi switching
```

### Via Environment Variables

Create a `.env` file in the project root:

```env
MOCHI_SSID=Grax_server
MOCHI_PASSWORD=12345678
REGULAR_WIFI_SSID=YourRegularWiFi
ENABLE_WIFI_AUTO_SWITCH=true
```

## Integration Points

The WiFi switching is automatically integrated at:

1. **Startup** (`main.py`): Connects to Mochi network when Agentic Vision starts
2. **Browser Search** (`tools/real_browser.py`): Switches to regular WiFi before search operations
3. **Web Search** (`tools/search.py`): Switches to regular WiFi before web search
4. **Async Browser** (`tools/async_real_browser.py`): Switches to regular WiFi before async browser operations

## Usage

No manual intervention needed! The system handles WiFi switching automatically:

- Start Agentic Vision → Connects to Mochi network
- Trigger browser/search → Switches to regular WiFi
- Complete operation → Stays on regular WiFi (or can reconnect to Mochi)

## Disabling Auto-Switch

To disable automatic WiFi switching, set in `config.py`:

```python
ENABLE_WIFI_AUTO_SWITCH = False
```

Or via environment variable:

```env
ENABLE_WIFI_AUTO_SWITCH=false
```

## Requirements

- Windows OS (WiFi switching currently supports Windows only via `netsh` commands)
- Administrator privileges may be required for WiFi profile creation
- Network must be in range and accessible

## Troubleshooting

1. **Connection fails**: Check that the Mochi network is in range and password is correct
2. **No regular WiFi found**: Ensure a regular WiFi network is available or set `REGULAR_WIFI_SSID`
3. **Permission errors**: Run as administrator if needed for profile creation
4. **Not switching**: Check that `ENABLE_WIFI_AUTO_SWITCH` is set to `True`

## Technical Details

The WiFi manager uses Windows `netsh wlan` commands to:
- List available networks
- Connect/disconnect from networks
- Create WiFi profiles with passwords
- Monitor current connection status

All operations are wrapped in try-catch blocks to ensure system continues functioning even if WiFi switching fails.
