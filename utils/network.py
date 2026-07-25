"""
Network utility functions for getting IP addresses and network information
"""

import socket
import subprocess
import platform
import re
from typing import Optional, List

def get_local_ip() -> Optional[str]:
    """
    Get the local IP address of the machine.
    Returns the first non-loopback IPv4 address found.
    """
    try:
        # Method 1: Connect to a remote address to determine local IP
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            # Connect to a remote address (doesn't actually send data)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            return local_ip
    except Exception:
        pass
    
    try:
        # Method 2: Get hostname and resolve it
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
        if local_ip != "127.0.0.1":
            return local_ip
    except Exception:
        pass
    
    return None

def get_all_local_ips() -> List[str]:
    """
    Get all local IP addresses of the machine.
    Returns a list of IPv4 addresses.
    """
    ips = []
    
    try:
        # Method 1: Use socket to get all interfaces
        hostname = socket.gethostname()
        for addr_info in socket.getaddrinfo(hostname, None):
            if addr_info[0] == socket.AF_INET:  # IPv4
                ip = addr_info[4][0]
                if not ip.startswith('127.'):  # Skip loopback
                    ips.append(ip)
    except Exception:
        pass
    
    # Method 2: Use system commands for more comprehensive results
    try:
        if platform.system() == "Windows":
            result = subprocess.run(['ipconfig'], capture_output=True, text=True, shell=True)
            if result.returncode == 0:
                # Parse Windows ipconfig output
                lines = result.stdout.split('\n')
                for line in lines:
                    if 'IPv4 Address' in line and '192.168.' in line:
                        match = re.search(r'(\d+\.\d+\.\d+\.\d+)', line)
                        if match:
                            ip = match.group(1)
                            if ip not in ips:
                                ips.append(ip)
        else:
            # Linux/Mac
            result = subprocess.run(['hostname', '-I'], capture_output=True, text=True)
            if result.returncode == 0:
                for ip in result.stdout.strip().split():
                    if not ip.startswith('127.'):
                        if ip not in ips:
                            ips.append(ip)
    except Exception:
        pass
    
    return ips

def get_primary_local_ip() -> Optional[str]:
    """
    Get the primary local IP address, preferring Wi-Fi/Ethernet over VM adapters.
    """
    all_ips = get_all_local_ips()
    
    if not all_ips:
        return get_local_ip()
    
    # Prefer common home network ranges
    preferred_ranges = ['192.168.1.', '192.168.0.', '10.0.', '172.16.']
    
    for preferred in preferred_ranges:
        for ip in all_ips:
            if ip.startswith(preferred):
                return ip
    
    # Return the first non-VM adapter IP
    for ip in all_ips:
        if not ip.startswith('192.168.253.') and not ip.startswith('192.168.110.'):
            return ip
    
    # Fallback to first IP
    return all_ips[0] if all_ips else None

def format_web_url(port: int = 3000, protocol: str = "http") -> str:
    """
    Format a web URL with the current local IP address.
    """
    ip = get_primary_local_ip()
    if ip:
        return f"{protocol}://{ip}:{port}"
    else:
        return f"{protocol}://localhost:{port}"

def format_websocket_url(port: int = 8765, protocol: str = "ws") -> str:
    """
    Format a WebSocket URL with the current local IP address.
    """
    ip = get_primary_local_ip()
    if ip:
        return f"{protocol}://{ip}:{port}"
    else:
        return f"{protocol}://localhost:{port}"

if __name__ == "__main__":
    # Test the functions
    print("Local IP:", get_local_ip())
    print("All IPs:", get_all_local_ips())
    print("Primary IP:", get_primary_local_ip())
    print("Web URL:", format_web_url())
    print("WebSocket URL:", format_websocket_url())
