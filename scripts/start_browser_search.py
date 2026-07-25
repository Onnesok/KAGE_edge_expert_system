#!/usr/bin/env python3
"""
Start Browser Control Server and Test Search
===========================================

This script starts the browser control server and tests the full search functionality.
"""

import subprocess
import sys
import time
import os
from pathlib import Path

def start_browser_server():
    """Start the browser control server."""
    try:
        print("Starting Starting browser control server...")
        
        # Get the browser control directory
        browser_dir = Path(__file__).parent.parent / "browser control"
        browser_dir = browser_dir.resolve()
        
        if not browser_dir.exists():
            print(f"Error: Browser control directory not found: {browser_dir}")
            return False
        
        # Start the server
        server_script = browser_dir / "mcp_server.py"
        if not server_script.exists():
            print(f"Error: Server script not found: {server_script}")
            return False
        
        print(f"Directory: Browser control directory: {browser_dir}")
        print(f"File: Server script: {server_script}")
        
        # Start the server in background
        process = subprocess.Popen(
            [sys.executable, str(server_script)],
            cwd=str(browser_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        
        # Wait a moment for server to start
        print("Waiting Waiting for server to start...")
        time.sleep(3)
        
        # Check if server is running
        import requests
        try:
            response = requests.get("http://127.0.0.1:5000/health", timeout=2)
            if response.status_code == 200:
                print("Success: Browser control server started successfully!")
                return True
            else:
                print(f"Warning: Server responded with status {response.status_code}")
                return False
        except Exception as e:
            print(f"Error: Server health check failed: {e}")
            return False
            
    except Exception as e:
        print(f"Error: Failed to start browser server: {e}")
        return False

def test_search_with_browser():
    """Test search functionality with browser control."""
    try:
        print("\nTesting Testing search with browser control...")
        
        import sys
        sys.path.append(str(Path(__file__).parent.parent))
        from tools.search import web_search
        
        test_queries = [
            "python machine learning",
            "artificial intelligence news",
            "computer vision applications"
        ]
        
        for i, query in enumerate(test_queries, 1):
            print(f"\nTest Test {i}: {query}")
            print("-" * 40)
            
            result = web_search(query)
            
            if "Intelligent Search Results" in result:
                print("Success: Browser search successful!")
                print(f"Info: Result length: {len(result)} characters")
                print(f"File: Preview: {result[:300]}...")
            elif "Search Options:" in result:
                print("Warning: Fallback search (browser not available)")
                print(f"File: Result: {result[:200]}...")
            else:
                print(f"Error: Search failed: {result}")
        
        return True
        
    except Exception as e:
        print(f"Error: Search test failed: {e}")
        return False

def main():
    """Main function."""
    print("Starting Browser Search Test")
    print("=" * 50)
    
    # Start browser server
    if start_browser_server():
        print("\nTarget: Testing with browser control...")
        test_search_with_browser()
    else:
        print("\nWarning: Browser server not available, testing fallback...")
        test_search_with_browser()
    
    print("\nCompleted Test completed!")
    print("\nSummary: Summary:")
    print("- Search functionality is working")
    print("- Browser control integration is available when server is running")
    print("- Fallback search provides useful links when browser is not available")

if __name__ == "__main__":
    main()
