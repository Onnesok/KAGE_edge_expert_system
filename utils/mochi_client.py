"""
Mochi Hardware Client - Fetches and manages sensor data from Mochi ESP32 server
"""

import requests
import json
import time
from typing import Optional, Dict, Any, List
from datetime import datetime
from pathlib import Path

# Default Mochi server configuration
DEFAULT_MOCHI_SERVER_IP = "192.168.4.1"
DEFAULT_MOCHI_API_ENDPOINT = "/api/sensors/json"
DEFAULT_MOCHI_STATUS_ENDPOINT = "/api/status"
DEFAULT_MOCHI_TIMEOUT = 5


class MochiClient:
    """Client for communicating with Mochi ESP32 hardware server."""
    
    def __init__(self, server_ip: str = None, base_url: str = None):
        """
        Initialize Mochi client.
        
        Args:
            server_ip: IP address of Mochi server (default: "192.168.4.1")
            base_url: Base URL for API (optional, will be constructed from server_ip)
        """
        self.server_ip = server_ip or DEFAULT_MOCHI_SERVER_IP
        if base_url:
            self.base_url = base_url
        else:
            self.base_url = f"http://{self.server_ip}"
        
        self.sensor_endpoint = f"{self.base_url}{DEFAULT_MOCHI_API_ENDPOINT}"
        self.status_endpoint = f"{self.base_url}{DEFAULT_MOCHI_STATUS_ENDPOINT}"
        self.timeout = DEFAULT_MOCHI_TIMEOUT
        
        # Current sensor data
        self.current_data: Optional[Dict[str, Any]] = None
        self.last_update: Optional[float] = None
        self.data_history: List[Dict[str, Any]] = []
        self.max_history = 100  # Keep last 100 readings
        
        # Connection status
        self.is_connected = False
        self.last_connection_attempt: Optional[float] = None
    
    def check_server_availability(self) -> bool:
        """
        Check if Mochi server is available.
        
        Returns:
            True if server responds, False otherwise
        """
        try:
            response = requests.get(self.status_endpoint, timeout=self.timeout)
            self.is_connected = response.status_code == 200
            self.last_connection_attempt = time.time()
            return self.is_connected
        except Exception as e:
            self.is_connected = False
            self.last_connection_attempt = time.time()
            return False
    
    def fetch_sensor_data(self) -> Optional[Dict[str, Any]]:
        """
        Fetch sensor data from Mochi server.
        
        Returns:
            Dictionary with sensor data, or None if fetch failed
        """
        try:
            print(f"[INFO] Fetching sensor data from Mochi server: {self.sensor_endpoint}")
            
            response = requests.get(self.sensor_endpoint, timeout=self.timeout)
            response.raise_for_status()
            
            data = response.json()
            
            # Add metadata
            data['_fetched_at'] = time.time()
            data['_fetched_datetime'] = datetime.now().isoformat()
            data['_server_ip'] = self.server_ip
            data['_is_valid'] = True
            
            # Store current data
            self.current_data = data
            self.last_update = time.time()
            self.is_connected = True
            
            # Add to history
            self.data_history.append(data.copy())
            if len(self.data_history) > self.max_history:
                self.data_history.pop(0)
            
            print(f"[OK] Successfully fetched sensor data from Mochi")
            print(f"   Temperature: {data.get('temperature', 'N/A')}°C")
            print(f"   Humidity: {data.get('humidity', 'N/A')}%")
            print(f"   PM2.5: {data.get('pm25', 'N/A')} μg/m³")
            print(f"   CO2: {data.get('co2', 'N/A')} ppm")
            return data
            
        except requests.exceptions.Timeout:
            print(f"[TIMEOUT] Timeout connecting to Mochi server")
            self.is_connected = False
            return None
        except requests.exceptions.ConnectionError:
            print(f"[ERROR] Connection error: Mochi server not reachable at {self.server_ip}")
            self.is_connected = False
            return None
        except requests.exceptions.RequestException as e:
            print(f"[ERROR] Error fetching sensor data: {e}")
            self.is_connected = False
            return None
        except json.JSONDecodeError as e:
            print(f"[ERROR] Error parsing JSON response: {e}")
            self.is_connected = False
            return None
        except Exception as e:
            print(f"[ERROR] Unexpected error fetching sensor data: {e}")
            self.is_connected = False
            return None
    
    def get_current_data(self) -> Optional[Dict[str, Any]]:
        """
        Get the most recently fetched sensor data.
        
        Returns:
            Current sensor data dictionary, or None if not available
        """
        return self.current_data
    
    def get_formatted_summary(self) -> str:
        """
        Get a formatted summary of current sensor data.
        
        Returns:
            Human-readable summary string
        """
        if not self.current_data:
            return "[WARNING] No sensor data available. Fetch data first using fetch_sensor_data()."
        
        data = self.current_data
        
        # Format timestamp
        timestamp_str = "Unknown"
        if 'timestamp' in data:
            ts = data['timestamp']
            if isinstance(ts, (int, float)):
                timestamp_str = f"{ts}ms"
        
        uptime_str = "Unknown"
        if 'uptime' in data:
            uptime = data.get('uptime', 0)
            if isinstance(uptime, (int, float)):
                hours = uptime // 3600000
                minutes = (uptime % 3600000) // 60000
                uptime_str = f"{hours}h {minutes}m"
        
        summary = f"""Mochi Sensor Data Summary
{'=' * 50}
Temperature: {data.get('temperature', 'N/A'):.2f}°C
Humidity: {data.get('humidity', 'N/A'):.2f}%
PM2.5: {data.get('pm25', 'N/A')} μg/m³
PM10: {data.get('pm10', 'N/A')} μg/m³
CO2: {data.get('co2', 'N/A')} ppm
TVOC: {data.get('tvoc', 'N/A')} ppb
Air Quality: {data.get('airQuality', 'N/A'):.1f}%
Timestamp: {timestamp_str}
Uptime: {uptime_str}
Server: {self.server_ip}
Fetched: {data.get('_fetched_datetime', 'Unknown')}
{'=' * 50}"""
        
        return summary
    
    def get_detailed_report(self) -> str:
        """
        Get a detailed report of all sensor data and status.
        
        Returns:
            Detailed report string
        """
        if not self.current_data:
            return "[WARNING] No sensor data available."
        
        data = self.current_data
        
        # Analyze data quality
        issues = []
        warnings = []
        
        # Temperature checks
        temp = data.get('temperature')
        if temp is not None:
            if temp < -10 or temp > 50:
                issues.append(f"Temperature out of normal range: {temp}°C")
            elif temp < 0 or temp > 40:
                warnings.append(f"Temperature unusual: {temp}°C")
        
        # Humidity checks
        humidity = data.get('humidity')
        if humidity is not None:
            if humidity < 0 or humidity > 100:
                issues.append(f"Humidity invalid: {humidity}%")
            elif humidity > 80 or humidity < 20:
                warnings.append(f"Humidity unusual: {humidity}%")
        
        # Air quality checks
        pm25 = data.get('pm25')
        pm10 = data.get('pm10')
        if pm25 is not None and pm25 > 55:
            warnings.append(f"PM2.5 high: {pm25} μg/m³")
        if pm10 is not None and pm10 > 155:
            warnings.append(f"PM10 high: {pm10} μg/m³")
        
        co2 = data.get('co2')
        if co2 is not None:
            if co2 < 0:
                issues.append(f"CO2 reading invalid: {co2}")
            elif co2 > 1000:
                warnings.append(f"CO2 elevated: {co2} ppm")
        
        # Build detailed report
        report = f"""Mochi Sensor Data - Detailed Report
{'=' * 60}

ENVIRONMENTAL DATA
─────────────────────────────────────────────────────────
Temperature:        {data.get('temperature', 'N/A'):>8.2f} °C
Humidity:           {data.get('humidity', 'N/A'):>8.2f} %
Air Quality Index:  {data.get('airQuality', 'N/A'):>8.1f} %

PARTICULATE MATTER (PM)
─────────────────────────────────────────────────────────
PM2.5:              {data.get('pm25', 'N/A'):>8} μg/m³
PM10:               {data.get('pm10', 'N/A'):>8} μg/m³

AIR COMPOSITION
─────────────────────────────────────────────────────────
CO2 (Carbon Dioxide):  {data.get('co2', 'N/A'):>8} ppm
TVOC (Total VOC):      {data.get('tvoc', 'N/A'):>8} ppb

SYSTEM STATUS
─────────────────────────────────────────────────────────
Server IP:          {self.server_ip}
Connection Status:  {'Connected' if self.is_connected else 'Disconnected'}
Last Update:        {data.get('_fetched_datetime', 'Unknown')}
Device Timestamp:   {data.get('timestamp', 'N/A')}
Device Uptime:      {data.get('uptime', 'N/A')} ms

"""
        
        if warnings:
            report += f"\n[WARNINGS]:\n"
            for warning in warnings:
                report += f"   • {warning}\n"
        
        if issues:
            report += f"\n[ISSUES]:\n"
            for issue in issues:
                report += f"   • {issue}\n"
        
        if not warnings and not issues:
            report += "\n[OK] All sensor readings are within normal ranges.\n"
        
        report += f"\n{'=' * 60}\n"
        report += f"History: {len(self.data_history)} readings stored\n"
        
        return report
    
    def save_data_to_file(self, filepath: str = None) -> str:
        """
        Save current sensor data to a JSON file.
        
        Args:
            filepath: Path to save file (optional, uses default)
        
        Returns:
            Path to saved file
        """
        if not self.current_data:
            raise ValueError("No sensor data available to save")
        
        if filepath is None:
            data_dir = Path("data")
            data_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filepath = data_dir / f"mochi_sensor_data_{timestamp}.json"
        
        filepath = Path(filepath)
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(self.current_data, f, indent=2, ensure_ascii=False)
            
            print(f"[OK] Sensor data saved to: {filepath}")
            return str(filepath)
        except Exception as e:
            print(f"[ERROR] Error saving data: {e}")
            raise
    
    def get_data_for_agent(self) -> Dict[str, Any]:
        """
        Get sensor data formatted for agent context.
        
        Returns:
            Dictionary with sensor data and metadata suitable for agent awareness
        """
        if not self.current_data:
            return {
                "available": False,
                "status": "No data fetched yet",
                "connected": self.is_connected
            }
        
        data = self.current_data.copy()
        
        # Remove internal metadata for agent context
        agent_data = {
            "available": True,
            "connected": self.is_connected,
            "server_ip": self.server_ip,
            "last_update": data.get('_fetched_datetime'),
            "sensors": {
                "temperature": data.get('temperature'),
                "humidity": data.get('humidity'),
                "pm25": data.get('pm25'),
                "pm10": data.get('pm10'),
                "co2": data.get('co2'),
                "tvoc": data.get('tvoc'),
                "air_quality": data.get('airQuality'),
            },
            "device": {
                "timestamp": data.get('timestamp'),
                "uptime": data.get('uptime'),
            },
            "history_count": len(self.data_history)
        }
        
        return agent_data


# Global Mochi client instance
_mochi_client: Optional[MochiClient] = None


def get_mochi_client() -> MochiClient:
    """Get or create the global Mochi client instance."""
    global _mochi_client
    if _mochi_client is None:
        try:
            from config import MOCHI_SERVER_IP
            _mochi_client = MochiClient(server_ip=MOCHI_SERVER_IP)
        except:
            _mochi_client = MochiClient()
    
    return _mochi_client


def fetch_mochi_data() -> Optional[Dict[str, Any]]:
    """
    Fetch sensor data from Mochi server.
    Call this after connecting to Mochi network.
    
    Returns:
        Sensor data dictionary, or None if fetch failed
    """
    try:
        client = get_mochi_client()
        return client.fetch_sensor_data()
    except Exception as e:
        print(f"[WARNING] Error fetching Mochi data: {e}")
        return None


def get_mochi_summary() -> str:
    """
    Get formatted summary of Mochi sensor data.
    
    Returns:
        Human-readable summary string
    """
    try:
        client = get_mochi_client()
        return client.get_formatted_summary()
    except Exception as e:
        return f"[WARNING] Error getting Mochi summary: {e}"


def get_mochi_agent_context() -> Dict[str, Any]:
    """
    Get Mochi data formatted for agent context/awareness.
    
    Returns:
        Dictionary with sensor data for agent awareness
    """
    try:
        client = get_mochi_client()
        return client.get_data_for_agent()
    except Exception as e:
        return {
            "available": False,
            "error": str(e)
        }


if __name__ == "__main__":
    # Test Mochi client
    print("Testing Mochi Client")
    print("=" * 50)
    
    client = MochiClient()
    
    # Check server availability
    print("\n1. Checking server availability...")
    if client.check_server_availability():
        print("[OK] Server is available")
    else:
        print("[ERROR] Server is not available")
    
    # Fetch sensor data
    print("\n2. Fetching sensor data...")
    data = client.fetch_sensor_data()
    
    if data:
        print("\n3. Current Data Summary:")
        print(client.get_formatted_summary())
        
        print("\n4. Detailed Report:")
        print(client.get_detailed_report())
        
        print("\n5. Agent Context:")
        agent_data = client.get_data_for_agent()
        print(json.dumps(agent_data, indent=2))
    else:
        print("[ERROR] Failed to fetch sensor data")
