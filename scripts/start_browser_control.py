#!/usr/bin/env python3
"""
Start the local browser control MCP server.
This script starts the Flask-based MCP server that provides browser automation.
"""

import subprocess
import sys
import os
from pathlib import Path

def start_browser_control_server():
    """Start the browser control MCP server."""
    # Repo root is parent of scripts/; Flask server lives in browser control/
    browser_control_dir = Path(__file__).resolve().parent.parent / "browser control"
    
    if not browser_control_dir.exists():
        print("Error: Browser control directory not found!")
        print(f"Expected: {browser_control_dir}")
        return False
    
    # Change to the browser control directory
    os.chdir(browser_control_dir)
    
    print("Starting Starting browser control MCP server...")
    print(f"Directory: Working directory: {browser_control_dir}")
    print("Server: Server will be available at: http://127.0.0.1:5000")
    print("Stop:  Press Ctrl+C to stop the server")
    print("-" * 50)
    
    try:
        # Start the MCP server
        subprocess.run([sys.executable, "mcp_server.py"], check=True)
    except KeyboardInterrupt:
        print("\nStopped Server stopped by user")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error: Failed to start server: {e}")
        return False
    except Exception as e:
        print(f"Error: Unexpected error: {e}")
        return False

if __name__ == "__main__":
    success = start_browser_control_server()
    sys.exit(0 if success else 1)
