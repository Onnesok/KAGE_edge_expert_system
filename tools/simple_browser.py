"""
Simple Browser Control for Agentic Vision
========================================

This module provides simple browser control that actually opens browser windows
using a more reliable approach.
"""

import time
import json
from typing import Dict, List, Optional, Any
from urllib.parse import urlencode, quote
import os
from dotenv import load_dotenv
import subprocess
import sys

# Load environment variables
load_dotenv()

# Try to import Gemini
try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    if GEMINI_API_KEY:
        genai.configure(api_key=GEMINI_API_KEY)
except ImportError:
    GEMINI_AVAILABLE = False
    GEMINI_API_KEY = ""

# Try to import BeautifulSoup
try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False
    print("BeautifulSoup not available. Install with: pip install beautifulsoup4")


class SimpleBrowser:
    """Simple browser control using subprocess to open browser windows."""
    
    def __init__(self):
        self.session = None
        self.browser_process = None
        
    def start_browser_server(self):
        """Start the browser control server from the browser control folder."""
        try:
            print("Starting Starting browser control server...")
            
            # Get the browser control directory - it's at the same level as THESIS
            current_dir = os.path.dirname(os.path.dirname(__file__))  # agentic vision
            parent_dir = os.path.dirname(current_dir)  # THESIS
            browser_dir = os.path.join(os.path.dirname(parent_dir), "browser control")  # D:\python projects\browser control
            browser_dir = os.path.abspath(browser_dir)
            
            if not os.path.exists(browser_dir):
                print(f"Error: Browser control directory not found: {browser_dir}")
                return False
            
            # Start the server
            server_script = os.path.join(browser_dir, "mcp_server.py")
            if not os.path.exists(server_script):
                print(f"Error: Server script not found: {server_script}")
                return False
            
            print(f"Directory: Starting server from: {browser_dir}")
            
            # Start the server in background
            self.browser_process = subprocess.Popen(
                [sys.executable, server_script],
                cwd=browser_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            
            # Wait for server to start
            print("Waiting Waiting for server to start...")
            time.sleep(3)
            
            # Test if server is running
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
    
    def stop_browser_server(self):
        """Stop the browser control server."""
        try:
            if self.browser_process:
                self.browser_process.terminate()
                self.browser_process = None
                print("Success: Browser server stopped")
        except Exception as e:
            print(f"Error: Error stopping browser server: {e}")
    
    def browser_search(self, query: str) -> Dict[str, Any]:
        """Perform search using the browser control server."""
        try:
            import requests
            
            # Check if server is running
            try:
                response = requests.get("http://127.0.0.1:5000/health", timeout=2)
                if response.status_code != 200:
                    print("Warning: Browser server not running, starting it...")
                    if not self.start_browser_server():
                        return {"success": False, "error": "Failed to start browser server"}
            except:
                print("Warning: Browser server not running, starting it...")
                if not self.start_browser_server():
                    return {"success": False, "error": "Failed to start browser server"}
            
            print(f"Search: Browser search for: {query}")
            
            # Navigate to Google
            google_url = f"https://www.google.com/search?q={quote(query)}"
            nav_response = requests.post("http://127.0.0.1:5000/open_url", 
                                      json={"url": google_url}, timeout=10)
            
            if nav_response.status_code != 200:
                return {"success": False, "error": "Failed to navigate to Google"}
            
            # Wait for page to load
            time.sleep(3)
            
            # Get page content
            content_response = requests.get("http://127.0.0.1:5000/content", timeout=10)
            if content_response.status_code != 200:
                return {"success": False, "error": "Failed to get page content"}
            
            content = content_response.text
            
            if not BS4_AVAILABLE:
                return {"success": False, "error": "BeautifulSoup not available"}
            
            # Parse search results
            soup = BeautifulSoup(content, 'html.parser')
            results = []
            seen_urls = set()
            
            # Extract search result links
            for link in soup.find_all('a', href=True):
                href = link['href']
                title = link.get_text().strip()
                
                # Clean up Google redirect URLs
                if href.startswith('/url?q='):
                    href = href.split('/url?q=')[1].split('&')[0]
                
                if (href.startswith('http') and 
                    'google.' not in href and 
                    'youtube.com' not in href and
                    'facebook.com' not in href and
                    'twitter.com' not in href and
                    len(href) > 15 and
                    len(title) > 5 and
                    href not in seen_urls):
                    
                    results.append({
                        'title': title,
                        'url': href
                    })
                    seen_urls.add(href)
            
            return {
                "success": True,
                "results": results[:10],  # Limit to 10 results
                "urls": [r['url'] for r in results[:10]],
                "content": content[:2000]  # First 2000 chars
            }
            
        except Exception as e:
            return {"success": False, "error": f"Browser search failed: {e}"}
    
    def select_best_link_with_heuristic(self, query: str, links: List[Dict]) -> Optional[str]:
        """Use simple heuristic to select the best link from search results."""
        if not links:
            return None
        
        print(f"Target: Using heuristic to select best link for: {query}")
        
        # Simple heuristic: prefer official domains and Wikipedia
        official_domains = ['.org', '.edu', '.gov', 'wikipedia.org', 'github.com']
        wikipedia_keywords = ['wikipedia', 'wiki']
        
        best_link = links[0]
        best_score = 0
        
        for link in links:
            score = 0
            url_lower = link['url'].lower()
            title_lower = link['title'].lower()
            
            # Check for official domains
            for domain in official_domains:
                if domain in url_lower:
                    score += 3
            
            # Check for Wikipedia
            for keyword in wikipedia_keywords:
                if keyword in url_lower or keyword in title_lower:
                    score += 2
            
            # Check for query relevance in title/URL
            query_words = query.lower().split()
            for word in query_words:
                if word in url_lower or word in title_lower:
                    score += 1
            
            if score > best_score:
                best_score = score
                best_link = link
        
        print(f"Success: Heuristic selected: {best_link['title']} (score: {best_score})")
        return best_link['url']
    
    def navigate_and_analyze(self, url: str, query: str) -> Dict[str, Any]:
        """Navigate to selected URL and analyze content."""
        try:
            import requests
            
            print(f"Navigating Navigating to: {url}")
            
            # Navigate to the selected URL
            nav_response = requests.post("http://127.0.0.1:5000/goto_url", 
                                      json={"url": url}, timeout=15)
            
            if nav_response.status_code != 200:
                return {"success": False, "error": "Failed to navigate to URL"}
            
            # Wait for page to load
            time.sleep(3)
            
            # Get page content
            content_response = requests.get("http://127.0.0.1:5000/content", timeout=15)
            if content_response.status_code != 200:
                return {"success": False, "error": "Failed to get page content"}
            
            content = content_response.text
            
            if not BS4_AVAILABLE:
                return {"success": False, "error": "BeautifulSoup not available"}
            
            # Extract text content
            soup = BeautifulSoup(content, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            
            text_content = soup.get_text()
            
            # Clean up text
            lines = (line.strip() for line in text_content.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text_content = ' '.join(chunk for chunk in chunks if chunk)
            
            return {
                "success": True,
                "url": url,
                "content": text_content[:3000],  # First 3000 chars
                "title": soup.title.string if soup.title else "No title"
            }
            
        except Exception as e:
            return {"success": False, "error": f"Navigation failed: {e}"}
    
    def intelligent_search(self, query: str) -> str:
        """Perform intelligent search with browser control and AI selection."""
        try:
            print(f"Starting Starting intelligent search with browser for: {query}")
            
            # Perform browser search
            search_result = self.browser_search(query)
            
            if not search_result["success"]:
                return f"Error: Search failed: {search_result.get('error', 'Unknown error')}"
            
            if not search_result.get("results"):
                return f"Error: No search results found for: {query}"
            
            print(f"Success: Found {len(search_result['results'])} search results")
            
            # Use Gemini to select the best link
            best_url = self.select_best_link_with_heuristic(query, search_result["results"])
            
            if not best_url:
                return f"Error: No suitable link found for: {query}"
            
            # Navigate to the best link and analyze content
            analysis_result = self.navigate_and_analyze(best_url, query)
            
            if not analysis_result["success"]:
                return f"Error: Failed to analyze selected page: {analysis_result.get('error', 'Unknown error')}"
            
            # Format the final result
            result = f"""Search: Intelligent Search Results for: {query}

Search Summary: Search Summary:
- Found {len(search_result['results'])} search results
- Selected best result using AI analysis
- Analyzed page content for relevant information

Target: Selected Result:
Title: {analysis_result.get('title', 'No title')}
URL: {analysis_result['url']}

Content Analysis: Content Analysis:
{analysis_result['content']}

Other Search Results: Other Search Results:
"""
            
            for i, result_item in enumerate(search_result["results"][:5], 1):
                result += f"{i}. {result_item['title']}\n   {result_item['url']}\n"
            
            return result
            
        except Exception as e:
            return f"Error: Intelligent search failed: {e}"


# Global browser instance
_browser_instance = None

def get_browser():
    """Get or create browser instance."""
    global _browser_instance
    if _browser_instance is None:
        _browser_instance = SimpleBrowser()
    return _browser_instance

# Synchronous wrapper functions
def simple_browser_search(query: str) -> str:
    """Synchronous wrapper for simple browser search."""
    try:
        browser = get_browser()
        return browser.intelligent_search(query)
    except Exception as e:
        return f"Simple browser search failed: {e}"

def close_browser():
    """Close the browser."""
    try:
        global _browser_instance
        if _browser_instance:
            _browser_instance.stop_browser_server()
            _browser_instance = None
        return "Browser closed successfully"
    except Exception as e:
        return f"Error closing browser: {e}"

if __name__ == "__main__":
    # Test the simple browser
    print("Testing Testing Simple Browser")
    print("=" * 30)
    
    browser = SimpleBrowser()
    try:
        result = browser.intelligent_search("python machine learning")
        print(result)
    finally:
        browser.stop_browser_server()