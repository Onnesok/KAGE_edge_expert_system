"""
WiFi Network Manager for automatic network switching
Handles connection to Mochi network and switching to regular WiFi for internet access
"""

import subprocess
import platform
import time
import re
from typing import Optional, List, Tuple
from pathlib import Path

# Default network configurations
DEFAULT_MOCHI_SSID = "Grax_server"  # Default Mochi network SSID
DEFAULT_MOCHI_PASSWORD = "12345678"  # Default Mochi network password

class WiFiManager:
    """Manages WiFi network connections for automatic switching between Mochi and regular WiFi."""
    
    def __init__(self, mochi_ssid: str = None, mochi_password: str = None):
        """
        Initialize WiFi Manager.
        
        Args:
            mochi_ssid: SSID of the Mochi network (default: "Grax_server")
            mochi_password: Password for the Mochi network (default: "12345678")
        """
        self.mochi_ssid = mochi_ssid or DEFAULT_MOCHI_SSID
        self.mochi_password = mochi_password or DEFAULT_MOCHI_PASSWORD
        self.current_network: Optional[str] = None
        self.previous_network: Optional[str] = None
        self.is_windows = platform.system() == "Windows"
        
        if not self.is_windows:
            print("[WARNING] WiFi Manager: Currently only supports Windows. Network switching will be skipped.")
    
    def get_current_wifi_network(self) -> Optional[str]:
        """
        Get the currently connected WiFi network SSID.
        
        Returns:
            SSID of currently connected network, or None if not connected or not Windows
        """
        if not self.is_windows:
            return None
        
        try:
            # Use netsh to get current WiFi profile
            result = subprocess.run(
                ['netsh', 'wlan', 'show', 'interfaces'],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                # Parse output for SSID
                for line in result.stdout.split('\n'):
                    if 'SSID' in line and 'BSSID' not in line:
                        match = re.search(r'SSID\s*:\s*(.+)', line)
                        if match:
                            ssid = match.group(1).strip()
                            if ssid and ssid != "":
                                return ssid
        except Exception as e:
            print(f"[WARNING] Error getting current WiFi network: {e}")
        
        return None
    
    def list_available_networks(self) -> List[str]:
        """
        List all available WiFi networks.
        
        Returns:
            List of SSID strings
        """
        if not self.is_windows:
            return []
        
        networks = []
        try:
            result = subprocess.run(
                ['netsh', 'wlan', 'show', 'networks'],
                capture_output=True,
                text=True,
                timeout=15
            )
            
            if result.returncode == 0:
                # Parse output for SSID names
                for line in result.stdout.split('\n'):
                    if 'SSID' in line and ':' in line:
                        match = re.search(r'SSID\s*\d+\s*:\s*(.+)', line)
                        if match:
                            ssid = match.group(1).strip()
                            if ssid:
                                networks.append(ssid)
        except Exception as e:
            print(f"[WARNING] Error listing WiFi networks: {e}")
        
        return networks
    
    def connect_to_network(self, ssid: str, password: str = None, timeout: int = 30) -> bool:
        """
        Connect to a WiFi network.
        
        Args:
            ssid: SSID of the network to connect to
            password: Password for the network (optional if already saved)
            timeout: Maximum time to wait for connection (seconds)
        
        Returns:
            True if connection successful, False otherwise
        """
        if not self.is_windows:
            print(f"[WARNING] Cannot connect to {ssid}: Windows only")
            return False
        
        try:
            current_ssid = self.get_current_wifi_network()
            if current_ssid == ssid:
                print(f"[OK] Already connected to {ssid}")
                self.current_network = ssid
                return True
            
            # Store previous network
            self.previous_network = current_ssid
            
            print(f"[INFO] Connecting to WiFi network: {ssid}...")
            
            # If password is provided, create/update profile
            if password:
                # Create XML profile for the network
                profile_xml = f'''<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
    <name>{ssid}</name>
    <SSIDConfig>
        <SSID>
            <name>{ssid}</name>
        </SSID>
    </SSIDConfig>
    <connectionType>ESS</connectionType>
    <connectionMode>auto</connectionMode>
    <MSM>
        <security>
            <authEncryption>
                <authentication>WPA2PSK</authentication>
                <encryption>AES</encryption>
                <useOneX>false</useOneX>
            </authEncryption>
            <sharedKey>
                <keyType>passPhrase</keyType>
                <protected>false</protected>
                <keyMaterial>{password}</keyMaterial>
            </sharedKey>
        </security>
    </MSM>
</WLANProfile>'''
                
                # Save profile to temp file
                temp_profile = Path.home() / f"wifi_profile_{ssid.replace(' ', '_')}.xml"
                try:
                    temp_profile.write_text(profile_xml, encoding='utf-8')
                    
                    # Add profile
                    add_result = subprocess.run(
                        ['netsh', 'wlan', 'add', 'profile', f'filename="{temp_profile}"'],
                        capture_output=True,
                        text=True,
                        timeout=10
                    )
                    
                    # Clean up temp file
                    try:
                        temp_profile.unlink()
                    except:
                        pass
                    
                    if add_result.returncode != 0:
                        print(f"[WARNING] Could not add profile (may already exist): {add_result.stderr}")
                
                except Exception as e:
                    print(f"[WARNING] Warning creating profile: {e}")
            
            # Connect to the network
            connect_result = subprocess.run(
                ['netsh', 'wlan', 'connect', f'name="{ssid}"'],
                capture_output=True,
                text=True,
                timeout=15
            )
            
            if connect_result.returncode != 0:
                print(f"[ERROR] Failed to connect to {ssid}: {connect_result.stderr}")
                return False
            
            # Wait for connection to establish
            start_time = time.time()
            while time.time() - start_time < timeout:
                time.sleep(2)
                current_ssid = self.get_current_wifi_network()
                if current_ssid == ssid:
                    print(f"[OK] Successfully connected to {ssid}")
                    self.current_network = ssid
                    return True
            
            print(f"[TIMEOUT] Connection to {ssid} timed out")
            return False
            
        except Exception as e:
            print(f"[ERROR] Error connecting to {ssid}: {e}")
            return False
    
    def connect_to_mochi_network(self) -> bool:
        """
        Connect to the Mochi network.
        
        Returns:
            True if connection successful, False otherwise
        """
        return self.connect_to_network(self.mochi_ssid, self.mochi_password)
    
    def switch_to_regular_wifi(self, preferred_ssid: str = None) -> bool:
        """
        Switch to regular WiFi (for internet access).
        If preferred_ssid is provided, connects to that network.
        Otherwise, tries to reconnect to the previous network.
        
        Args:
            preferred_ssid: Preferred WiFi network SSID (optional)
        
        Returns:
            True if switch successful, False otherwise
        """
        # First check if we're already on a regular network
        current = self.get_current_wifi_network()
        if current and current != self.mochi_ssid:
            print(f"[OK] Already connected to regular WiFi: {current}")
            return True
        
        if preferred_ssid:
            # Connect to preferred network
            success = self.connect_to_network(preferred_ssid)
            if success:
                return True
            print(f"[WARNING] Failed to connect to preferred network: {preferred_ssid}")
            # Fall through to try alternatives
        
        # Try to reconnect to previous network
        if self.previous_network and self.previous_network != self.mochi_ssid:
            print(f"[INFO] Attempting to reconnect to previous network: {self.previous_network}")
            success = self.connect_to_network(self.previous_network)
            if success:
                return True
            print(f"[WARNING] Failed to reconnect to previous network: {self.previous_network}")
            # Connection might require password or network might be unavailable
            # Try disconnect and auto-connect instead
        
        # If manual connection failed, disconnect and let Windows auto-connect
        print("[INFO] Manual connection failed. Disconnecting to allow Windows auto-connect...")
        if self.disconnect_current():
            print("[INFO] Waiting for Windows to auto-connect to a saved network...")
            import time
            time.sleep(5)  # Give Windows time to auto-connect
            
            # Check if we're now connected to a regular network
            current = self.get_current_wifi_network()
            if current and current != self.mochi_ssid:
                print(f"[OK] Windows auto-connected to: {current}")
                return True
        
        # Last resort: list available networks
        print("[INFO] Searching for available WiFi networks...")
        available = self.list_available_networks()
        
        # Filter out Mochi network
        regular_networks = [net for net in available if net != self.mochi_ssid]
        
        if regular_networks:
            print(f"[INFO] Available networks: {', '.join(regular_networks[:5])}")
            print("[WARNING] Cannot auto-connect without password. Please connect manually or set REGULAR_WIFI_SSID in config.")
            return False
        
        print("[WARNING] No regular WiFi networks found")
        return False
    
    def disconnect_current(self) -> bool:
        """
        Disconnect from current WiFi network.
        
        Returns:
            True if disconnection successful, False otherwise
        """
        if not self.is_windows:
            return False
        
        try:
            current_ssid = self.get_current_wifi_network()
            if not current_ssid:
                return True  # Already disconnected
            
            print(f"[INFO] Disconnecting from {current_ssid}...")
            
            result = subprocess.run(
                ['netsh', 'wlan', 'disconnect'],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                self.current_network = None
                print(f"[OK] Disconnected from {current_ssid}")
                return True
            else:
                print(f"[WARNING] Disconnect result: {result.stderr}")
                return False
                
        except Exception as e:
            print(f"[ERROR] Error disconnecting: {e}")
            return False
    
    def ensure_mochi_connected(self) -> bool:
        """
        Ensure we're connected to Mochi network.
        If not connected, attempts to connect.
        
        Returns:
            True if connected to Mochi network, False otherwise
        """
        current = self.get_current_wifi_network()
        if current == self.mochi_ssid:
            return True
        
        return self.connect_to_mochi_network()
    
    def ensure_internet_wifi(self, preferred_ssid: str = None) -> bool:
        """
        Ensure we're connected to a regular WiFi network (for internet access).
        
        Args:
            preferred_ssid: Preferred WiFi network SSID (optional)
        
        Returns:
            True if connected to regular WiFi, False otherwise
        """
        current = self.get_current_wifi_network()
        
        # If already connected to a non-Mochi network, we're good
        if current and current != self.mochi_ssid:
            return True
        
        # Otherwise, switch to regular WiFi
        return self.switch_to_regular_wifi(preferred_ssid)


# Global WiFi manager instance
_wifi_manager: Optional[WiFiManager] = None


def get_wifi_manager() -> WiFiManager:
    """Get or create the global WiFi manager instance."""
    global _wifi_manager
    if _wifi_manager is None:
        # Try to load from config
        try:
            from config import MOCHI_SSID, MOCHI_PASSWORD
            _wifi_manager = WiFiManager(
                mochi_ssid=MOCHI_SSID,
                mochi_password=MOCHI_PASSWORD
            )
        except:
            _wifi_manager = WiFiManager()
    
    return _wifi_manager


def connect_to_mochi_on_startup() -> bool:
    """
    Connect to Mochi network on startup and fetch all data from server.
    Call this function at the beginning of main.py
    
    Returns:
        True if connection successful or attempted, False otherwise
    """
    try:
        manager = get_wifi_manager()
        print("\n" + "=" * 50)
        print("[INFO] WiFi Manager: Connecting to Mochi network...")
        result = manager.connect_to_mochi_network()
        
        if result:
            # After connecting, fetch all data from Mochi server
            try:
                from config import ENABLE_MOCHI_DATA_FETCH
                if ENABLE_MOCHI_DATA_FETCH:
                    print("\n[INFO] Mochi Client: Fetching sensor data from server...")
                    from utils.mochi_client import fetch_mochi_data, get_mochi_summary
                    
                    # Wait a moment for network to stabilize
                    import time
                    time.sleep(3)
                    
                    # Fetch data from server
                    data = fetch_mochi_data()
                    if data:
                        print("\n" + get_mochi_summary())
                        print("\n[OK] Successfully connected to Mochi and fetched all sensor data!")
                    else:
                        print("\n[WARNING] Connected to Mochi network but could not fetch sensor data.")
                        print("   The server might need a moment to start, or check the connection.")
            except Exception as e:
                print(f"\n[WARNING] Error fetching Mochi data: {e}")
        
        print("=" * 50 + "\n")
        return result
    except Exception as e:
        print(f"[WARNING] WiFi Manager startup error: {e}")
        return False


def check_internet_connectivity(max_wait: int = 30) -> bool:
    """
    Check if internet connectivity is available, with retry logic.
    
    Args:
        max_wait: Maximum time to wait for connectivity (seconds)
    
    Returns:
        True if internet is available, False otherwise
    """
    import time
    import socket
    
    start_time = time.time()
    attempts = 0
    max_attempts = max_wait // 2  # Check every 2 seconds
    
    while time.time() - start_time < max_wait:
        attempts += 1
        try:
            # Try to connect to Google DNS
            socket.create_connection(("8.8.8.8", 53), timeout=3)
            # Also try HTTP connection to verify full internet
            socket.create_connection(("www.google.com", 80), timeout=3)
            if attempts > 1:
                print(f"[OK] Internet connectivity established after {attempts * 2} seconds")
            return True
        except (OSError, socket.timeout, socket.gaierror):
            if attempts == 1:
                print("[INFO] Waiting for internet connectivity...")
            time.sleep(2)  # Wait 2 seconds between attempts
    
    print(f"[WARNING] Internet connectivity not available after {max_wait} seconds")
    return False


def switch_to_internet_wifi(preferred_ssid: str = None, wait_for_internet: bool = True) -> bool:
    """
    Switch to regular WiFi before internet operations (browser/search).
    Call this before browser automation or web search operations.
    
    Args:
        preferred_ssid: Preferred WiFi network SSID (optional)
        wait_for_internet: Whether to wait for internet connectivity after switching (default: True)
    
    Returns:
        True if switch successful and internet available (if wait_for_internet), False otherwise
    """
    try:
        manager = get_wifi_manager()
        current = manager.get_current_wifi_network()
        
        # If already on a non-Mochi network, check internet
        if current and current != manager.mochi_ssid:
            print(f"[OK] Already on regular WiFi: {current}")
            if wait_for_internet:
                if check_internet_connectivity(max_wait=5):  # Quick check
                    return True
                else:
                    print("[WARNING] Already on regular WiFi but no internet connection")
                    # Don't fail yet - might be temporary
                    # Let the search function handle the retry
                    return True  # Return True so search can proceed and check internet itself
            else:
                return True
        
        print("\n" + "=" * 50)
        print("[INFO] WiFi Manager: Switching to regular WiFi for internet access...")
        result = manager.switch_to_regular_wifi(preferred_ssid)
        
        if result and wait_for_internet:
            print("[INFO] Waiting for internet connectivity to be established...")
            import time
            time.sleep(3)  # Initial wait for network to connect
            internet_available = check_internet_connectivity(max_wait=30)
            if internet_available:
                print("[OK] Successfully switched to regular WiFi with internet access")
                print("=" * 50 + "\n")
                return True
            else:
                print("[WARNING] WiFi connected but internet not available yet")
                print("[INFO] Proceeding anyway - search will retry connectivity")
                print("=" * 50 + "\n")
                return True  # Return True so search can try anyway
        
        # If switch failed, still return True to allow search to proceed
        # The search function will handle the internet check
        if not result:
            print("[WARNING] WiFi switch failed, but proceeding - will check internet in search")
            print("=" * 50 + "\n")
            return True  # Don't block search - let it check internet itself
        
        print("=" * 50 + "\n")
        return result
    except Exception as e:
        print(f"[WARNING] WiFi Manager switch error: {e}")
        print("[INFO] Proceeding anyway - search will check connectivity")
        return True  # Don't block search on WiFi errors


def reconnect_to_mochi() -> bool:
    """
    Reconnect to Mochi network after internet operations.
    Call this after browser/search operations complete.
    
    Returns:
        True if reconnection successful, False otherwise
    """
    try:
        manager = get_wifi_manager()
        print("\n" + "=" * 50)
        print("[INFO] WiFi Manager: Reconnecting to Mochi network...")
        result = manager.connect_to_mochi_network()
        print("=" * 50 + "\n")
        return result
    except Exception as e:
        print(f"[WARNING] WiFi Manager reconnection error: {e}")
        return False


if __name__ == "__main__":
    # Test WiFi manager
    manager = WiFiManager()
    print("Current WiFi:", manager.get_current_wifi_network())
    print("Available networks:", manager.list_available_networks())
