"""
Real Browser Control for Agentic Vision
======================================

This module provides real browser control using Playwright, integrated
directly into the agentic vision system - actually opens a browser window.
"""

import time
import json
from typing import Dict, List, Optional, Any
from urllib.parse import urlencode, quote
import os
from dotenv import load_dotenv
import threading

# Load environment variables
load_dotenv()

# Try to import Playwright
try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    print("Playwright not available. Install with: pip install playwright && playwright install")

# Gemini imports removed - using heuristic selection instead

# Try to import BeautifulSoup
try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False
    print("BeautifulSoup not available. Install with: pip install beautifulsoup4")


class RealBrowser:
    """Real browser control using Playwright - actually opens browser windows."""
    
    def __init__(self):
        self.playwright = None
        self.browser = None
        self.page = None
        self.is_initialized = False
        self.user_data_dir = "./browser_data"
        
        # Create user data directory
        os.makedirs(self.user_data_dir, exist_ok=True)
    
    def initialize(self):
        """Initialize Playwright browser."""
        if not PLAYWRIGHT_AVAILABLE:
            raise Exception("Playwright not available. Install with: pip install playwright && playwright install")
        
        try:
            print("Initializing real browser...")
            self.playwright = sync_playwright().start()
            
            # Launch browser with better configuration for web scraping
            self.browser = self.playwright.chromium.launch(
                headless=False,  # Show browser window
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-infobars",
                    "--disable-dev-shm-usage",
                    "--no-sandbox",
                    "--disable-gpu",
                    "--disable-web-security",
                    "--disable-features=VizDisplayCompositor",
                    "--disable-extensions",
                    "--disable-plugins",
                    "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "--disable-background-timer-throttling",
                    "--disable-backgrounding-occluded-windows",
                    "--disable-renderer-backgrounding",
                    "--disable-hang-monitor",
                    "--disable-prompt-on-repost",
                    "--disable-sync",
                    "--disable-translate",
                    "--disable-logging",
                    "--disable-default-apps",
                    "--disable-client-side-phishing-detection",
                    "--disable-component-extensions-with-background-pages",
                    "--disable-background-networking",
                    "--disable-background-timer-throttling",
                    "--disable-renderer-backgrounding",
                    "--disable-backgrounding-occluded-windows",
                    "--disable-ipc-flooding-protection"
                ]
            )
            
            # Create a new page
            self.page = self.browser.new_page()
            
            # Set viewport
            self.page.set_viewport_size({"width": 1280, "height": 800})
            
            # Set user agent
            self.page.set_extra_http_headers({
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            })
            
            self.is_initialized = True
            print(" Real browser initialized successfully")
            print("Browser window should be open now!")
            
        except Exception as e:
            print(f"Error: Browser initialization failed: {e}")
            raise
    
    def navigate(self, url: str) -> Dict[str, Any]:
        """Navigate to a URL."""
        if not self.is_initialized:
            self.initialize()
        
        try:
            print(f" Navigating to: {url}")
            
            # Navigate with better waiting and longer timeout
            self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
            
            # Wait a bit more for content to load
            import time
            time.sleep(2)
            
            # Check if page loaded properly
            content = self.page.content()
            if len(content) < 1000:
                print("Warning: Page content seems minimal, trying networkidle...")
                self.page.wait_for_load_state("networkidle", timeout=10000)
                time.sleep(3)
                content = self.page.content()
            
            print(f"Info: Page loaded: {len(content)} characters")
            return {"success": True, "url": url, "content_length": len(content)}
        except Exception as e:
            print(f"Error: Navigation error: {e}")
            return {"success": False, "error": str(e)}
    
    def get_content(self) -> str:
        """Get page content."""
        if not self.is_initialized:
            self.initialize()
        
        try:
            content = self.page.content()
            return content
        except Exception as e:
            return f"Error getting content: {e}"
    
    def get_visible_text(self) -> str:
        """Get visible text from the page."""
        if not self.is_initialized:
            self.initialize()
        
        try:
            # Get visible text using Playwright's built-in method
            text = self.page.evaluate("() => document.body.innerText")
            return text
        except Exception as e:
            return f"Error getting visible text: {e}"
    
    def take_snapshot(self) -> str:
        """Take a snapshot of the current page and detect issues."""
        if not self.is_initialized:
            self.initialize()
        
        try:
            # Get page content
            content = self.page.content()
            
            # Check for CAPTCHA
            captcha_indicators = [
                "captcha", "recaptcha", "hcaptcha", "cloudflare",
                "verify you are human", "prove you're not a robot",
                "security check", "unusual traffic"
            ]
            
            content_lower = content.lower()
            for indicator in captcha_indicators:
                if indicator in content_lower:
                    print(f"Warning: CAPTCHA detected: {indicator}")
                    return f"CAPTCHA_DETECTED: {indicator}"
            
            # Get visible text
            visible_text = self.get_visible_text()
            
            # Check if page loaded properly
            if len(visible_text) < 100:
                print("Warning: Page content seems minimal, might be blocked")
                return f"MINIMAL_CONTENT: {visible_text[:200]}"
            
            return f"SNAPSHOT_OK: {visible_text[:1000]}"
            
        except Exception as e:
            return f"Error taking snapshot: {e}"
    
    def click(self, selector: str) -> Dict[str, Any]:
        """Click on an element."""
        if not self.is_initialized:
            self.initialize()
        
        try:
            self.page.wait_for_selector(selector, timeout=10000)
            self.page.click(selector)
            return {"success": True, "selector": selector}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def type_text(self, selector: str, text: str) -> Dict[str, Any]:
        """Type text into an element."""
        if not self.is_initialized:
            self.initialize()
        
        try:
            self.page.wait_for_selector(selector, timeout=10000)
            self.page.fill(selector, text)
            return {"success": True, "selector": selector, "text": text}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def press_key(self, key: str) -> Dict[str, Any]:
        """Press a key."""
        if not self.is_initialized:
            self.initialize()
        
        try:
            self.page.keyboard.press(key)
            return {"success": True, "key": key}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def search_google(self, query: str) -> Dict[str, Any]:
        """Perform Google search using real browser."""
        try:
            print(f" Real Google search for: {query}")
            
            # Navigate to Google
            google_url = f"https://www.google.com/search?q={quote(query)}"
            nav_result = self.navigate(google_url)
            
            if not nav_result["success"]:
                return {"success": False, "error": "Failed to navigate to Google"}
            
            # Wait for page to load
            time.sleep(3)
            
            # Get page content
            content = self.get_content()
            
            if not BS4_AVAILABLE:
                return {"success": False, "error": "BeautifulSoup not available"}
            
            # Parse search results
            soup = BeautifulSoup(content, 'html.parser')
            results = []
            seen_urls = set()
            
            # Extract search result links with multiple selectors
            selectors = [
                'div.g a[href]',  # Standard search results
                'div[data-ved] a[href]',  # Google's data attributes
                'a[jsname][href]',  # JavaScript links
                'a[href^="/url?q="]',  # Redirect URLs
            ]
            
            for selector in selectors:
                for link in soup.select(selector):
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
            
            if not results:
                print("Warning: No search results found, trying alternative selectors...")
                # Try alternative selectors for Google
                alt_selectors = [
                    'h3 a[href]',  # Alternative heading links
                    'div[data-ved] h3 a[href]',  # More specific
                    'a[href^="http"]:not([href*="google"])',  # Any external links
                ]
                
                for selector in alt_selectors:
                    for link in soup.select(selector):
                        href = link.get('href', '')
                        title = link.get_text().strip()
                        
                        if (href.startswith('http') and 
                            'google.' not in href and 
                            len(href) > 15 and
                            len(title) > 5 and
                            href not in seen_urls):
                            
                            results.append({
                                'title': title,
                                'url': href
                            })
                            seen_urls.add(href)
                
                if not results:
                    print("Error: No search results found with any selector")
                    return {"success": False, "error": "No search results found"}
            
            print(f" Found {len(results)} Google search results")
            return {
                "success": True,
                "results": results[:10],  # Limit to 10 results
                "urls": [r['url'] for r in results[:10]],
                "content": content[:2000]  # First 2000 chars
            }
            
        except Exception as e:
            return {"success": False, "error": f"Google search failed: {e}"}
    
    def search_duckduckgo(self, query: str) -> Dict[str, Any]:
        """Perform DuckDuckGo search using real browser."""
        try:
            print(f" Real DuckDuckGo search for: {query}")
            
            # Navigate to DuckDuckGo with retry mechanism
            ddg_url = f"https://duckduckgo.com/?q={quote(query)}"
            
            # Try navigation with retry
            nav_result = None
            for attempt in range(3):
                try:
                    print(f" Attempt {attempt + 1}: Navigating to DuckDuckGo...")
                    nav_result = self.navigate(ddg_url)
                    if nav_result["success"]:
                        break
                except Exception as e:
                    print(f"Warning: Attempt {attempt + 1} failed: {e}")
                    if attempt < 2:  # Not the last attempt
                        time.sleep(2)
                        continue
                    else:
                        return {"success": False, "error": f"Failed to navigate to DuckDuckGo after 3 attempts: {e}"}
            
            if not nav_result or not nav_result["success"]:
                return {"success": False, "error": "Failed to navigate to DuckDuckGo"}
            
            # Wait for page to load and check content
            import time
            time.sleep(3)
            
            # Wait for search results to load
            try:
                # Wait for search results to appear
                self.page.wait_for_selector('a[href*="http"]', timeout=10000)
                print(" Search results loaded")
            except:
                print("Warning: Search results selector not found, continuing...")
            
            time.sleep(2)
            
            # Get page content
            content = self.get_content()
            print(f"Info: DuckDuckGo content length: {len(content)}")
            
            # If content is too short, try to get it after JavaScript execution
            if len(content) < 1000:
                print("Warning: Content seems short, waiting for JavaScript...")
                time.sleep(5)
                content = self.get_content()
                print(f"Info: After JS wait content length: {len(content)}")
                
                # Try to scroll to load more content
                try:
                    self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    time.sleep(2)
                    content = self.get_content()
                    print(f"Info: After scroll content length: {len(content)}")
                except:
                    pass
            
            if not BS4_AVAILABLE:
                return {"success": False, "error": "BeautifulSoup not available"}
            
            # Parse search results with multiple selectors
            soup = BeautifulSoup(content, 'html.parser')
            results = []
            seen_urls = set()
            
            # Debug: Check what's actually on the page
            print(f" Debug: Page title: {soup.title.string if soup.title else 'No title'}")
            all_links = soup.find_all('a', href=True)
            print(f" Debug: Found {len(all_links)} total links on page")
            
            # Show first few links for debugging
            for i, link in enumerate(all_links[:5]):
                href = link.get('href', '')
                title = link.get_text().strip()
                print(f" Debug link {i+1}: {title[:30]}... -> {href[:50]}...")
            
            # Try multiple selectors for DuckDuckGo results
            selectors = [
                'a[data-testid="result-title-a"]',  # DuckDuckGo result links
                'a[href*="uddg="]',  # DuckDuckGo redirect links
                'a[href^="http"]',  # Any HTTP links
                'h2 a[href]',  # Links in headings
                'a[href*="://"]',  # Any protocol links
                'a[href]',  # Any links
                '.result__title a',  # DuckDuckGo result titles
                '.result__url',  # DuckDuckGo result URLs
                'a[href*="http"]',  # HTTP links
                'a[target="_blank"]',  # External links
                'a[rel="noopener"]'  # External links with noopener
            ]
            
            for selector in selectors:
                for link in soup.select(selector):
                    href = link.get('href', '')
                    title = link.get_text().strip()
                    
                    # Clean up DuckDuckGo redirect URLs
                    if 'uddg=' in href:
                        try:
                            from urllib.parse import unquote
                            href = unquote(href.split('uddg=')[1].split('&')[0])
                        except:
                            pass
                    
                    if (href.startswith('http') and 
                        'duckduckgo.' not in href and
                        'bing.com' not in href and
                        'google.com' not in href and
                        'youtube.com' not in href and
                        'facebook.com' not in href and
                        'twitter.com' not in href and
                        'instagram.com' not in href and
                        len(href) > 15 and
                        len(title) > 3 and
                        href not in seen_urls):
                        
                        results.append({
                            'title': title,
                            'url': href
                        })
                        seen_urls.add(href)
                        print(f" Found result: {title[:50]}...")
            
            if not results:
                print("Warning: No DuckDuckGo results found, trying alternative approach...")
                # Try to find any external links
                all_links = soup.find_all('a', href=True)
                for link in all_links:
                    href = link.get('href', '')
                    title = link.get_text().strip()
                    
                    if (href.startswith('http') and 
                        'duckduckgo.' not in href and
                        len(href) > 15 and
                        len(title) > 3 and
                        href not in seen_urls):
                        
                        results.append({
                            'title': title,
                            'url': href
                        })
                        seen_urls.add(href)
                        print(f" Found alternative result: {title[:50]}...")
                
                if not results:
                    print("Error: No search results found with any method")
                    return {"success": False, "error": "No search results found"}
            
            print(f"Info: Found {len(results)} DuckDuckGo results")
            
            return {
                "success": True,
                "results": results[:10],  # Limit to 10 results
                "urls": [r['url'] for r in results[:10]],
                "content": content[:2000]  # First 2000 chars
            }
            
        except Exception as e:
            print(f"Error: DuckDuckGo search error: {e}")
            return {"success": False, "error": f"DuckDuckGo search failed: {e}"}
    
    def select_best_link_with_heuristic(self, query: str, links: List[Dict]) -> Optional[str]:
        """Use simple heuristic to select the best link from search results."""
        if not links:
            return None
        
        print(f" Using heuristic to select best link for: {query}")
        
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
        
        print(f" Heuristic selected: {best_link['title']} (score: {best_score})")
        return best_link['url']
    
    def navigate_and_analyze(self, url: str, query: str) -> Dict[str, Any]:
        """Navigate to selected URL and analyze content."""
        try:
            print(f" Navigating to: {url}")
            
            # Navigate to the selected URL
            nav_result = self.navigate(url)
            
            if not nav_result["success"]:
                return {"success": False, "error": "Failed to navigate to URL"}
            
            # Wait for page to load
            time.sleep(3)
            
            # Get page content
            content = self.get_content()
            
            if not BS4_AVAILABLE:
                return {"success": False, "error": "BeautifulSoup not available"}
            
            # Extract text content with better filtering
            soup = BeautifulSoup(content, 'html.parser')
            
            # Remove unwanted elements (navigation, headers, footers, etc.)
            for unwanted in soup(["script", "style", "nav", "header", "footer", "aside", "menu", "sidebar"]):
                unwanted.decompose()
            
            # Try to find main content areas first
            main_content = ""
            
            # Look for common main content selectors
            content_selectors = [
                'main', 'article', '.content', '.main-content', '.post-content', 
                '.article-content', '.entry-content', '.story-content', '.news-content',
                '[role="main"]', '.container .row', '.page-content'
            ]
            
            for selector in content_selectors:
                content_elem = soup.select_one(selector)
                if content_elem:
                    # Extract text from main content area
                    main_text = content_elem.get_text()
                    if len(main_text.strip()) > 200:  # Only use if substantial content
                        main_content = main_text
                        break
            
            # If no main content found, try to extract paragraphs
            if not main_content:
                paragraphs = soup.find_all('p')
                if paragraphs:
                    main_content = ' '.join([p.get_text().strip() for p in paragraphs])
            
            # Fallback to all text if still no content
            if not main_content:
                main_content = soup.get_text()
            
            # Clean up text
            lines = (line.strip() for line in main_content.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text_content = ' '.join(chunk for chunk in chunks if chunk)
            
            # Remove common navigation words and phrases
            navigation_words = [
                'skip to main content', 'apply now', 'make a donation', 'academic dates',
                'transport', 'library', 'career', 'faculty and staff', 'students', 'alumni',
                'contact', 'about', 'mission and vision', 'founder', 'leadership',
                'affiliations', 'academics', 'schools and departments', 'institutes',
                'centres', 'offices', 'admissions', 'research', 'student life',
                'menu', 'home', 'search', 'login', 'register', 'subscribe', 'follow us',
                'navigation', 'breadcrumb', 'back to top'
            ]
            
            # Filter out navigation text
            words = text_content.split()
            filtered_words = []
            for word in words:
                word_lower = word.lower()
                if not any(nav_word in word_lower for nav_word in navigation_words):
                    filtered_words.append(word)
            
            text_content = ' '.join(filtered_words)
            
            return {
                "success": True,
                "url": url,
                "content": text_content[:5000],  # First 5000 chars for better content
                "title": soup.title.string if soup.title else "No title"
            }
            
        except Exception as e:
            return {"success": False, "error": f"Navigation failed: {e}"}
    
    def intelligent_search(self, query: str) -> str:
        """Perform intelligent search with real browser and AI selection."""
        try:
            print(f"Starting Starting intelligent search with real browser for: {query}")
            
            # Initialize browser if not already done
            if not self.is_initialized:
                self.initialize()
            
            # Try DuckDuckGo first (less likely to show CAPTCHA)
            print(" Trying DuckDuckGo first (CAPTCHA-avoiding)...")
            ddg_result = self.search_duckduckgo(query)
            
            if not ddg_result["success"]:
                print("Warning: DuckDuckGo search failed, trying Google...")
                google_result = self.search_google(query)
                
                if not google_result["success"]:
                    print("Error: Both DuckDuckGo and Google search failed")
                    return f"Error: Search failed: DuckDuckGo error: {ddg_result.get('error', 'Unknown error')}, Google error: {google_result.get('error', 'Unknown error')}"
                
                search_result = google_result
            else:
                search_result = ddg_result
            
            if not search_result.get("results"):
                return f"Error: No search results found for: {query}"
            
            print(f" Found {len(search_result['results'])} search results")
            
            # Use heuristic scoring to select the best link
            best_url = self.select_best_link_with_heuristic(query, search_result["results"])
            
            if not best_url:
                return f"Error: No suitable link found for: {query}"
            
            # Navigate to the best link and analyze content
            analysis_result = self.navigate_and_analyze(best_url, query)
            
            if not analysis_result["success"]:
                return f"Error: Failed to analyze selected page: {analysis_result.get('error', 'Unknown error')}"
            
            # Format the final result
            result = f""" Intelligent Search Results for: {query}

Search Summary: Search Summary:
- Found {len(search_result['results'])} search results
- Selected best result using AI analysis
- Analyzed page content for relevant information

 Selected Result:
Title: {analysis_result.get('title', 'No title')}
URL: {analysis_result['url']}

 Content Analysis:
{analysis_result['content']}

Other Search Results: Other Search Results:
"""
            
            for i, result_item in enumerate(search_result["results"][:5], 1):
                result += f"{i}. {result_item['title']}\n   {result_item['url']}\n"
            
            # Reconnect to Mochi network after search
            try:
                from config import ENABLE_WIFI_AUTO_SWITCH
                if ENABLE_WIFI_AUTO_SWITCH:
                    from utils.wifi_manager import reconnect_to_mochi
                    print("\n[INFO] Reconnecting to Mochi network after search...")
                    reconnect_to_mochi()
            except Exception as e:
                print(f"[WARNING] Could not reconnect to Mochi: {e}")
            
            return result
            
        except Exception as e:
            # Try to reconnect even on error
            try:
                from config import ENABLE_WIFI_AUTO_SWITCH
                if ENABLE_WIFI_AUTO_SWITCH:
                    from utils.wifi_manager import reconnect_to_mochi
                    reconnect_to_mochi()
            except:
                pass
            return f"Error: Intelligent search failed: {e}"
    
    def search_with_multiple_links(self, query: str, max_links: int = 3, summarize: bool = True) -> str:
        """Search and collect data from multiple result links, then summarize (optional)."""
        try:
            # Switch to regular WiFi for internet access and wait for connectivity
            try:
                from config import ENABLE_WIFI_AUTO_SWITCH, REGULAR_WIFI_SSID
                if ENABLE_WIFI_AUTO_SWITCH:
                    from utils.wifi_manager import switch_to_internet_wifi
                    wifi_ok = switch_to_internet_wifi(
                        REGULAR_WIFI_SSID if REGULAR_WIFI_SSID else None,
                        wait_for_internet=True  # Wait for internet before proceeding
                    )
                    if not wifi_ok:
                        return "Error: Could not establish internet connection. WiFi switched but no internet access available."
            except Exception as e:
                print(f"[WARNING] WiFi switch warning: {e}")
            
            print(f"Starting multi-link search with real browser for: {query}")
            
            # Initialize browser if not already done
            if not self.is_initialized:
                self.initialize()
            
            # Try DuckDuckGo first (less likely to show CAPTCHA)
            print(" Trying DuckDuckGo first (CAPTCHA-avoiding)...")
            ddg_result = self.search_duckduckgo(query)
            
            if not ddg_result["success"]:
                print("Warning: DuckDuckGo search failed, trying Google...")
                google_result = self.search_google(query)
                
                if not google_result["success"]:
                    print("Error: Both DuckDuckGo and Google search failed")
                    return f"Error: Search failed: DuckDuckGo error: {ddg_result.get('error', 'Unknown error')}, Google error: {google_result.get('error', 'Unknown error')}"
                
                search_result = google_result
            else:
                search_result = ddg_result
            
            if not search_result.get("results"):
                return f"Error: No search results found for: {query}"
            
            print(f" Found {len(search_result['results'])} search results")
            
            # Select top links using heuristic
            selected_links = self.select_top_links_with_heuristic(query, search_result["results"], max_links)
            
            if not selected_links:
                return f"Error: No suitable links found for: {query}"
            
            print(f" Selected {len(selected_links)} links for data collection")
            
            # Collect data from each selected link
            collected_data = []
            for i, link in enumerate(selected_links, 1):
                print(f" Collecting data from link {i}/{len(selected_links)}: {link['title']}")
                try:
                    analysis_result = self.navigate_and_analyze(link['url'], query)
                    if analysis_result["success"]:
                        collected_data.append({
                            'title': link['title'],
                            'url': link['url'],
                            'content': analysis_result.get('content', ''),
                            'summary': analysis_result.get('summary', '')
                        })
                        print(f" Successfully collected data from: {link['title']}")
                    else:
                        print(f"Warning: Failed to collect data from: {link['title']}")
                except Exception as e:
                    print(f"Error: Error collecting data from {link['title']}: {e}")
                    continue
            
            if not collected_data:
                return f"Error: Failed to collect data from any links for: {query}"
            
            summary = ""
            if summarize:
                # Generate comprehensive summary
                print("Calling generate_comprehensive_summary...")
                summary = self.generate_comprehensive_summary(query, collected_data)
                print(f"Summary received: {len(summary)} characters")
            
            # Also show the raw extracted content for debugging
            content_preview = ""
            for i, data in enumerate(collected_data, 1):
                content_preview += f"\n--- Page {i}: {data['title']} ---\n"
                content_preview += f"URL: {data['url']}\n"
                content_preview += f"Content Preview: {data['content'][:800]}...\n"
            
            # Format the final result
            result = f""" Multi-Link Search Results for: {query}

Search Summary:
- Found {len(search_result['results'])} total search results
- Selected {len(selected_links)} top links for analysis
- Successfully collected data from {len(collected_data)} links

Comprehensive Analysis:
{summary if summary else '(skipped)'}

Extracted Page Content:
{content_preview}

Analyzed Links:
"""
            
            for i, data in enumerate(collected_data, 1):
                result += f"{i}. {data['title']}\n   {data['url']}\n"
            
            # Reconnect to Mochi network after search
            try:
                from config import ENABLE_WIFI_AUTO_SWITCH
                if ENABLE_WIFI_AUTO_SWITCH:
                    from utils.wifi_manager import reconnect_to_mochi
                    print("\n[INFO] Reconnecting to Mochi network after search...")
                    reconnect_to_mochi()
            except Exception as e:
                print(f"[WARNING] Could not reconnect to Mochi: {e}")
            
            return result
            
        except Exception as e:
            # Try to reconnect even on error
            try:
                from config import ENABLE_WIFI_AUTO_SWITCH
                if ENABLE_WIFI_AUTO_SWITCH:
                    from utils.wifi_manager import reconnect_to_mochi
                    reconnect_to_mochi()
            except:
                pass
            return f"Error: Multi-link search failed: {e}"
    
    def select_top_links_with_heuristic(self, query: str, links: List[Dict], max_links: int = 5) -> List[Dict]:
        """Select top links using improved heuristic scoring with relevance filtering."""
        if not links:
            return []
        
        print(f" Using improved heuristic to select top {max_links} relevant links for: {query}")
        
        # Enhanced heuristic scoring
        official_domains = ['.org', '.edu', '.gov', 'wikipedia.org', 'github.com']
        wikipedia_keywords = ['wikipedia', 'wiki']
        query_words = [word.lower() for word in query.split() if len(word) > 2]  # Filter out short words
        
        # Score all links with improved algorithm
        scored_links = []
        for link in links:
            score = 0
            url_lower = link['url'].lower()
            title_lower = link['title'].lower()
            
            # High priority: Exact query match in title
            if query.lower() in title_lower:
                score += 10
            
            # High priority: All query words in title
            if all(word in title_lower for word in query_words):
                score += 8
            
            # Medium priority: Most query words in title
            matching_words = sum(1 for word in query_words if word in title_lower)
            if matching_words > 0:
                score += matching_words * 2
            
            # High priority: Official domains
            for domain in official_domains:
                if domain in url_lower:
                    score += 5
                    break  # Only count once
            
            # Medium priority: Wikipedia
            for keyword in wikipedia_keywords:
                if keyword in url_lower or keyword in title_lower:
                    score += 3
                    break  # Only count once
            
            # Medium priority: Query words in URL
            url_matching_words = sum(1 for word in query_words if word in url_lower)
            if url_matching_words > 0:
                score += url_matching_words
            
            # Low priority: Partial matches
            if any(word in title_lower or word in url_lower for word in query_words):
                score += 1
            
            # Penalty for irrelevant content
            irrelevant_keywords = ['download', 'login', 'register', 'contact', 'about', 'home', 'menu']
            if any(keyword in title_lower for keyword in irrelevant_keywords):
                score -= 2
            
            scored_links.append((link, score))
        
        # Filter out low-relevance links (score < 2)
        relevant_links = [(link, score) for link, score in scored_links if score >= 2]
        
        if not relevant_links:
            print("Warning: No highly relevant links found, using best available")
            relevant_links = scored_links[:3]  # Take top 3 even if low relevance
        
        # Sort by score (descending) and take top max_links
        relevant_links.sort(key=lambda x: x[1], reverse=True)
        selected_links = [link for link, score in relevant_links[:max_links]]
        
        print(f" Selected {len(selected_links)} relevant links with scores: {[score for _, score in relevant_links[:max_links]]}")
        return selected_links
    
    def generate_comprehensive_summary(self, query: str, collected_data: List[Dict]) -> str:
        """Generate a comprehensive summary from collected data using Llama3."""
        try:
            if not collected_data:
                return "No content available for summarization."
            
            # Extract and clean content from all sources
            all_content = []
            for data in collected_data:
                content = data.get('content', '')
                title = data.get('title', '')
                url = data.get('url', '')
                
                if not content:
                    continue
                
                # Clean the content
                cleaned_content = self.clean_content(content)
                if cleaned_content:
                    all_content.append({
                        'title': title,
                        'url': url,
                        'content': cleaned_content
                    })
            
            if not all_content:
                return "No relevant information found in the collected data."
            
            # Prepare content for Llama3 analysis
            content_text = ""
            for i, source in enumerate(all_content, 1):
                content_text += f"\n--- Source {i}: {source['title']} ---\n"
                content_text += f"URL: {source['url']}\n"
                # Get more content and clean it better
                raw_content = source['content']
                # Remove excessive whitespace and clean up - reduced for faster processing
                cleaned_content = ' '.join(raw_content.split())[:2000]  # 2000 chars of cleaned content
                content_text += f"Content: {cleaned_content}\n"
            
            # Use configured model to generate comprehensive summary
            try:
                import ollama
                import threading
                import queue
                from config import ModelConfig
                
                # Get model configuration
                model_config = ModelConfig()
                model_name = model_config.ollama_model
                
                prompt = f"""Analyze these search results for "{query}":

{content_text}

Provide a comprehensive summary (300-500 words) with key facts and details from the content."""
                
                print(f"Generating comprehensive summary using {model_name}...")
                
                # Use threading with timeout
                result_queue = queue.Queue()
                
                def call_ollama():
                    try:
                        # Try primary model first
                        response = ollama.chat(
                            model=model_name,
                            messages=[{
                                'role': 'user',
                                'content': prompt
                            }]
                        )
                        result_queue.put(('success', response['message']['content']))
                    except Exception as e:
                        # Try fallback models if primary fails
                        fallback_models = ['llama3.2:3b', 'llama3.2:1b', 'phi3']
                        for fallback_model in fallback_models:
                            try:
                                print(f"Trying fallback model: {fallback_model}")
                                response = ollama.chat(
                                    model=fallback_model,
                                    messages=[{
                                        'role': 'user',
                                        'content': prompt
                                    }]
                                )
                                result_queue.put(('success', response['message']['content']))
                                return
                            except Exception as fallback_e:
                                print(f"Fallback model {fallback_model} failed: {fallback_e}")
                                continue
                        result_queue.put(('error', str(e)))
                
                # Start model call in separate thread
                thread = threading.Thread(target=call_ollama)
                thread.start()
                thread.join(timeout=120)  # 2 minute timeout for better processing
                
                if thread.is_alive():
                    print(f"{model_name} call timed out after 120 seconds")
                    return self._generate_simple_summary(query, all_content)
                
                if result_queue.empty():
                    print(f"{model_name} call failed - no result")
                    return self._generate_simple_summary(query, all_content)
                
                status, result = result_queue.get()
                if status == 'success':
                    print(f"{model_name} summary generated: {len(result)} characters")
                    return result
                else:
                    print(f"{model_name} call failed: {result}")
                    return self._generate_simple_summary(query, all_content)
                
            except Exception as e:
                print(f"{model_name} summary failed: {e}")
                # Fallback: Simple summary
                return self._generate_simple_summary(query, all_content)
            
        except Exception as e:
            return f"Error generating summary: {e}"
    
    def _generate_simple_summary(self, query: str, all_content: List[Dict]) -> str:
        """Fallback simple summary when Llama3 is not available."""
        summary_parts = [f"Based on the search for '{query}', here's what I found from the actual page content:"]
        
        for i, source in enumerate(all_content, 1):
            title = source['title']
            url = source['url']
            content = source['content']
            
            # Clean and extract meaningful content
            cleaned_content = ' '.join(content.split())[:1000]  # First 1000 words
            
            summary_parts.append(f"\n{i}. {title}")
            summary_parts.append(f"   URL: {url}")
            summary_parts.append(f"   Page Content: {cleaned_content}")
        
        summary_parts.append(f"\n--- Summary ---")
        summary_parts.append(f"Total pages analyzed: {len(all_content)}")
        summary_parts.append(f"Query: {query}")
        summary_parts.append("Note: This is a fallback summary showing the actual page content extracted from each website.")
        
        return "\n".join(summary_parts)
    
    def clean_content(self, content: str) -> str:
        """Clean HTML content and extract meaningful text."""
        try:
            import re
            
            # Remove HTML tags
            content = re.sub(r'<[^>]+>', ' ', content)
            
            # Remove excessive whitespace
            content = re.sub(r'\s+', ' ', content)
            
            # Remove common navigation and menu text
            navigation_patterns = [
                r'Skip to main content', r'Apply Now', r'Make a Donation', r'Academic Dates',
                r'Transport', r'Library', r'Career', r'Faculty and Staff', r'Students',
                r'Alumni', r'Contact', r'About', r'Login', r'Register', r'Open sidebar',
                r'Course list', r'OBE Curriculum', r'People', r'Faculty & staff',
                r'Former / On Leave', r'Advising', r'Thesis/ Projects', r'Thesis Supervisors',
                r'Synopsis', r'Thesis Registration', r'Thesis Response', r'Workshop/ Seminar',
                r'Career', r'Forms', r'General Forms', r'Evaluation Form', r'Academic Calendar',
                r'BRACU CSE', r'Course', r'Courses', r'OBE Curriculum', r'Faculty & staff',
                r'Former / On Leave', r'Advising', r'Thesis Supervisors', r'Synopsis',
                r'Thesis Registration', r'Thesis Response', r'Workshop/ Seminar', r'Career',
                r'General Forms', r'Evaluation Form', r'Dismiss alert', r'Follow',
                r'Overview', r'Repositories', r'Projects', r'Packages', r'Stars',
                r'Search code', r'repositories', r'users', r'issues', r'pull requests',
                r'You must be signed in', r'change notification settings', r'Fork', r'Star',
                r'Block or Report', r'Block user', r'Prevent this user', r'notifications',
                r'Sign in', r'Sign up', r'Menu', r'Navigation', r'Home', r'About',
                r'Contact', r'Privacy', r'Terms', r'Cookie', r'Policy'
            ]
            
            for pattern in navigation_patterns:
                content = re.sub(pattern, '', content, flags=re.IGNORECASE)
            
            # Remove very short lines and clean up
            lines = content.split('\n')
            cleaned_lines = []
            for line in lines:
                line = line.strip()
                if len(line) > 20 and not any(word in line.lower() for word in ['click', 'menu', 'navigation', 'skip', 'apply', 'login', 'register']):
                    cleaned_lines.append(line)
            
            return ' '.join(cleaned_lines).strip()
            
        except Exception as e:
            return content  # Return original if cleaning fails
    
    def extract_relevant_sentences(self, content: str, query_words: List[str]) -> List[str]:
        """Extract sentences most relevant to the query."""
        try:
            # Split into sentences
            import re
            sentences = re.split(r'[.!?]+', content)
            sentences = [s.strip() for s in sentences if s.strip() and len(s.strip()) > 20]
            
            # Score sentences based on relevance
            scored_sentences = []
            for sentence in sentences:
                score = 0
                sentence_lower = sentence.lower()
                
                # Skip very short sentences
                if len(sentence) < 20:
                    continue
                
                # Skip navigation-like sentences
                if any(word in sentence_lower for word in ['click', 'menu', 'navigation', 'skip', 'apply', 'login', 'register', 'sign in', 'sign up']):
                    continue
                
                # High score for exact query match
                if any(word in sentence_lower for word in query_words):
                    score += 10
                
                # Medium score for partial matches
                matching_words = sum(1 for word in query_words if word in sentence_lower)
                score += matching_words * 3
                
                # Bonus for longer, more informative sentences
                if len(sentence) > 50:
                    score += 2
                
                # Bonus for sentences with professional content
                if any(word in sentence_lower for word in ['professor', 'phd', 'research', 'university', 'department', 'faculty', 'academic', 'education', 'teaching', 'co-founder', 'founder', 'developer', 'engineer', 'software', 'technology']):
                    score += 3
                
                # Penalty for very short sentences
                if sentence.count(' ') < 3:
                    score -= 2
                
                if score > 0:
                    scored_sentences.append((sentence, score))
            
            # Sort by score and return top sentences
            scored_sentences.sort(key=lambda x: x[1], reverse=True)
            return [sentence for sentence, score in scored_sentences[:2]]  # Top 2 sentences
            
        except Exception as e:
            return []
    
    def close(self):
        """Close the browser."""
        try:
            if self.browser:
                self.browser.close()
            if self.playwright:
                self.playwright.stop()
            self.is_initialized = False
            print(" Browser closed")
        except Exception as e:
            print(f"Error: Error closing browser: {e}")


class RealBrowserSearch:
    """Wrapper class for RealBrowser with search functionality."""
    
    def __init__(self):
        self.browser = None
    
    def search_with_multiple_links(self, query: str, max_links: int = 3, summarize: bool = True) -> str:
        """Search and collect data from multiple result links, then summarize (optional)."""
        try:
            # Switch to regular WiFi for internet access and wait for connectivity
            try:
                from config import ENABLE_WIFI_AUTO_SWITCH, REGULAR_WIFI_SSID
                if ENABLE_WIFI_AUTO_SWITCH:
                    from utils.wifi_manager import switch_to_internet_wifi
                    wifi_ok = switch_to_internet_wifi(
                        REGULAR_WIFI_SSID if REGULAR_WIFI_SSID else None,
                        wait_for_internet=True  # Wait for internet before proceeding
                    )
                    if not wifi_ok:
                        return "Error: Could not establish internet connection. WiFi switched but no internet access available."
            except Exception as e:
                print(f"[WARNING] WiFi switch warning: {e}")
            
            if not self.browser:
                self.browser = RealBrowser()
            
            # Run browser operations in a separate thread to avoid async conflicts
            import threading
            import queue
            
            result_queue = queue.Queue()
            
            def run_browser_search():
                try:
                    result = self.browser.search_with_multiple_links(query, max_links, summarize)
                    result_queue.put(('success', result))
                except Exception as e:
                    result_queue.put(('error', str(e)))
            
            # Start browser search in separate thread
            thread = threading.Thread(target=run_browser_search)
            thread.start()
            thread.join(timeout=120)  # 2 minute timeout
            
            if thread.is_alive():
                return "Error: Browser search timed out"
            
            if result_queue.empty():
                return "Error: Browser search failed - no result"
            
            status, result = result_queue.get()
            if status == 'success':
                return result
            else:
                return f"Error: Browser search failed: {result}"
                
        except Exception as e:
            return f"Error: Browser search failed: {e}"


# Global browser instance
_browser_instance = None

def get_browser():
    """Get or create browser instance."""
    global _browser_instance
    if _browser_instance is None:
        _browser_instance = RealBrowser()
    return _browser_instance

# Synchronous wrapper functions
def real_web_search(query: str) -> str:
    """Synchronous wrapper for real web search."""
    try:
        # Switch to regular WiFi for internet access and wait for connectivity
        try:
            from config import ENABLE_WIFI_AUTO_SWITCH, REGULAR_WIFI_SSID
            if ENABLE_WIFI_AUTO_SWITCH:
                from utils.wifi_manager import switch_to_internet_wifi
                wifi_ok = switch_to_internet_wifi(
                    REGULAR_WIFI_SSID if REGULAR_WIFI_SSID else None,
                    wait_for_internet=True  # Wait for internet before proceeding
                )
                if not wifi_ok:
                    return "Error: Could not establish internet connection. WiFi switched but no internet access available."
        except Exception as e:
            print(f"⚠️  WiFi switch warning: {e}")
        
        browser = get_browser()
        result = browser.intelligent_search(query)
        
        # Reconnect to Mochi network after search
        try:
            from config import ENABLE_WIFI_AUTO_SWITCH
            if ENABLE_WIFI_AUTO_SWITCH:
                from utils.wifi_manager import reconnect_to_mochi
                print("\n[INFO] Reconnecting to Mochi network after search...")
                reconnect_to_mochi()
        except Exception as e:
            print(f"[WARNING] Could not reconnect to Mochi: {e}")
        
        return result
    except Exception as e:
        # Try to reconnect even on error
        try:
            from config import ENABLE_WIFI_AUTO_SWITCH
            if ENABLE_WIFI_AUTO_SWITCH:
                from utils.wifi_manager import reconnect_to_mochi
                reconnect_to_mochi()
        except:
            pass
        return f"Real search failed: {e}"

def real_navigate(url: str) -> str:
    """Synchronous wrapper for navigation."""
    try:
        browser = get_browser()
        result = browser.navigate(url)
        return f"Navigation: {result}"
    except Exception as e:
        return f"Navigation failed: {e}"

def real_get_content() -> str:
    """Synchronous wrapper for getting content."""
    try:
        browser = get_browser()
        return browser.get_visible_text()
    except Exception as e:
        return f"Content retrieval failed: {e}"

def real_close_browser():
    """Synchronous wrapper for closing browser."""
    try:
        global _browser_instance
        if _browser_instance:
            _browser_instance.close()
            _browser_instance = None
        return "Browser closed successfully"
    except Exception as e:
        return f"Error closing browser: {e}"

if __name__ == "__main__":
    # Test the real browser
    print("Testing Testing Real Browser")
    print("=" * 30)
    
    browser = RealBrowser()
    try:
        browser.initialize()
        result = browser.intelligent_search("python machine learning")
        print(result)
    finally:
        browser.close()
