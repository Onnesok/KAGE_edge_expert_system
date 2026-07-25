"""
Async Real Browser Control for Agentic Vision
============================================

This module provides async real browser control using Playwright Async API,
compatible with asyncio environments like web servers.
"""

import time
import json
import asyncio
from typing import Dict, List, Optional, Any
from urllib.parse import urlencode, quote
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Try to import Playwright Async API
try:
    from playwright.async_api import async_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    print("Playwright not available. Install with: pip install playwright && playwright install")

# Try to import BeautifulSoup
try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False
    print("BeautifulSoup not available. Install with: pip install beautifulsoup4")


class AsyncRealBrowser:
    """Async real browser control using Playwright Async API."""
    
    def __init__(self):
        self.playwright = None
        self.browser = None
        self.page = None
        self.is_initialized = False
        self.user_data_dir = "./browser_data"
        
        # Create user data directory
        os.makedirs(self.user_data_dir, exist_ok=True)
    
    async def cleanup(self):
        """Clean up any existing browser instances."""
        try:
            if self.page:
                try:
                    await self.page.close()
                except:
                    pass
                self.page = None
            
            if self.browser:
                try:
                    await self.browser.close()
                except:
                    pass
                self.browser = None
            
            if self.playwright:
                try:
                    await self.playwright.stop()
                except:
                    pass
                self.playwright = None
            
            self.is_initialized = False
            print("Cleaned up existing browser instances")
        except Exception as e:
            print(f"Error during cleanup: {e}")
    
    async def initialize(self):
        """Initialize a fresh async browser instance."""
        if not PLAYWRIGHT_AVAILABLE:
            print("Error: Playwright not available. Install with: pip install playwright && playwright install")
            return False
        
        try:
            print("Initializing fresh async real browser...")
            
            # Clean up any existing instances first
            await self.cleanup()
            
            # Start Playwright with timeout
            try:
                self.playwright = await asyncio.wait_for(async_playwright().start(), timeout=30)
                print("Playwright started successfully")
            except asyncio.TimeoutError:
                raise Exception("Playwright startup timed out after 30 seconds")
            
            # Try different browser launch strategies
            browser_launched = False
            
            # Strategy 1: Try with persistent context
            try:
                print("Trying persistent context launch...")
                self.browser = await self.playwright.chromium.launch_persistent_context(
                    user_data_dir=self.user_data_dir,
                    headless=False,
                    args=[
                        '--disable-blink-features=AutomationControlled',
                        '--disable-web-security',
                        '--disable-features=VizDisplayCompositor',
                        '--no-sandbox',
                        '--disable-dev-shm-usage'
                    ]
                )
                browser_launched = True
                print("Persistent context launched successfully")
            except Exception as e1:
                print(f"Persistent context failed: {e1}")
                
                # Strategy 2: Try regular launch
                try:
                    print("Trying regular browser launch...")
                    self.browser = await self.playwright.chromium.launch(
                        headless=False,
                        args=[
                            '--disable-blink-features=AutomationControlled',
                            '--disable-web-security',
                            '--disable-features=VizDisplayCompositor',
                            '--no-sandbox',
                            '--disable-dev-shm-usage'
                        ]
                    )
                    browser_launched = True
                    print("Regular browser launched successfully")
                except Exception as e2:
                    print(f"Regular launch failed: {e2}")
                    
                    # Strategy 3: Try headless mode
                    try:
                        print("Trying headless mode...")
                        self.browser = await self.playwright.chromium.launch(
                            headless=True,
                            args=[
                                '--no-sandbox',
                                '--disable-dev-shm-usage'
                            ]
                        )
                        browser_launched = True
                        print("Headless browser launched successfully")
                    except Exception as e3:
                        print(f"Headless launch failed: {e3}")
                        raise Exception(f"All browser launch strategies failed. Last error: {e3}")
            
            if not browser_launched:
                raise Exception("Failed to launch browser with any strategy")
            
            # Create new page
            self.page = await self.browser.new_page()
            print("New page created successfully")
            
            # Set user agent
            await self.page.set_extra_http_headers({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            })
            print("User agent set successfully")
            
            self.is_initialized = True
            print("Async real browser initialized successfully")
            return True
            
        except Exception as e:
            print(f"Failed to initialize async browser: {e}")
            print(f"Error type: {type(e).__name__}")
            # Clean up on failure
            try:
                if self.browser:
                    await self.browser.close()
                if self.playwright:
                    await self.playwright.stop()
            except:
                pass
            return False
    
    async def close(self):
        """Close the browser and reset state."""
        try:
            print("Closing async browser...")
            
            # Close page first
            if self.page:
                try:
                    await self.page.close()
                    print("Page closed")
                except Exception as e:
                    print(f"Error closing page: {e}")
                finally:
                    self.page = None
            
            # Close browser
            if self.browser:
                try:
                    await self.browser.close()
                    print("Browser closed")
                except Exception as e:
                    print(f"Error closing browser: {e}")
                finally:
                    self.browser = None
            
            # Stop playwright
            if self.playwright:
                try:
                    await self.playwright.stop()
                    print("Playwright stopped")
                except Exception as e:
                    print(f"Error stopping playwright: {e}")
                finally:
                    self.playwright = None
            
            # Reset state
            self.is_initialized = False
            print("Async browser closed and reset successfully")
            
        except Exception as e:
            print(f"Error closing async browser: {e}")
            # Force reset state even if close failed
            self.page = None
            self.browser = None
            self.playwright = None
            self.is_initialized = False
    
    async def navigate_to(self, url: str) -> bool:
        """Navigate to a URL with fresh browser instance."""
        if not self.is_initialized:
            if not await self.initialize():
                return False
        
        try:
            print(f"Navigating to: {url}")
            
            # Try different navigation strategies
            try:
                # First try with networkidle
                await self.page.goto(url, wait_until='networkidle', timeout=20000)
            except Exception as e1:
                print(f"Networkidle failed: {e1}, trying domcontentloaded...")
                try:
                    # Fallback to domcontentloaded
                    await self.page.goto(url, wait_until='domcontentloaded', timeout=15000)
                except Exception as e2:
                    print(f"Domcontentloaded failed: {e2}, trying load...")
                    # Final fallback to load
                    await self.page.goto(url, wait_until='load', timeout=10000)
            
            await asyncio.sleep(3)  # Wait for page to fully load
            return True
            
        except Exception as e:
            print(f"Navigation failed: {e}")
            return False
    
    async def get_page_content(self) -> str:
        """Get the current page content."""
        if not self.is_initialized or not self.page:
            return ""
        
        try:
            content = await self.page.content()
            return content
        except Exception as e:
            print(f"Failed to get page content: {e}")
            return ""
    
    async def search_duckduckgo(self, query: str) -> Dict[str, Any]:
        """Search using DuckDuckGo with Google fallback."""
        try:
            print(f"Real DuckDuckGo search for: {query}")
            
            # Navigate to DuckDuckGo
            search_url = f"https://duckduckgo.com/?q={quote(query)}"
            if not await self.navigate_to(search_url):
                print("DuckDuckGo failed, trying Google...")
                return await self.search_google(query)
            
            # Wait for search results
            await asyncio.sleep(3)
            
            # Get page content
            content = await self.get_page_content()
            if not content:
                print("No content from DuckDuckGo, trying Google...")
                return await self.search_google(query)
            
            print(f"Info: DuckDuckGo content length: {len(content)}")
            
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
                
                if (href.startswith('http') and 
                    'duckduckgo.com' not in href and 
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
            
            print(f"Info: Found {len(results)} DuckDuckGo results")
            
            # If no results found, try Google
            if len(results) == 0:
                print("No results from DuckDuckGo, trying Google...")
                return await self.search_google(query)
            
            return {
                "success": True,
                "results": results[:10],
                "content": content
            }
            
        except Exception as e:
            print(f"DuckDuckGo search failed: {e}, trying Google...")
            return await self.search_google(query)
    
    async def search_google(self, query: str) -> Dict[str, Any]:
        """Search using Google as fallback."""
        try:
            print(f"Real Google search for: {query}")
            
            # Navigate to Google
            search_url = f"https://www.google.com/search?q={quote(query)}"
            if not await self.navigate_to(search_url):
                return {"success": False, "error": "Failed to navigate to Google"}
            
            # Wait for search results
            await asyncio.sleep(3)
            
            # Get page content
            content = await self.get_page_content()
            if not content:
                return {"success": False, "error": "Failed to get page content"}
            
            print(f"Info: Google content length: {len(content)}")
            
            if not BS4_AVAILABLE:
                return {"success": False, "error": "BeautifulSoup not available"}
            
            # Parse search results
            soup = BeautifulSoup(content, 'html.parser')
            results = []
            seen_urls = set()
            
            # Extract search result links (Google specific selectors)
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
            
            print(f"Info: Found {len(results)} Google results")
            return {
                "success": True,
                "results": results[:10],
                "content": content
            }
            
        except Exception as e:
            return {"success": False, "error": f"Google search failed: {e}"}
    
    def select_best_link_heuristic(self, query: str, links: List[Dict]) -> Optional[str]:
        """Use improved heuristic to select the most relevant link."""
        if not links:
            return None
        
        print(f"Using improved heuristic to select best link for: {query}")
        
        # More balanced scoring system
        best_link = links[0]
        best_score = 0
        
        for i, link in enumerate(links):
            score = 0
            url_lower = link['url'].lower()
            title_lower = link['title'].lower()
            
            # Base score for position (first results are generally better)
            score += max(0, 5 - i)
            
            # Query relevance in title (most important)
            query_words = query.lower().split()
            title_matches = 0
            for word in query_words:
                if word in title_lower:
                    title_matches += 1
            score += title_matches * 3  # High weight for title relevance
            
            # Query relevance in URL
            url_matches = 0
            for word in query_words:
                if word in url_lower:
                    url_matches += 1
            score += url_matches * 2  # Medium weight for URL relevance
            
            # Domain quality scoring (more balanced)
            if 'wikipedia.org' in url_lower:
                score += 2  # Wikipedia is good but not always best
            elif any(domain in url_lower for domain in ['.edu', '.gov', '.org']):
                score += 3  # Official domains are very good
            elif any(domain in url_lower for domain in ['github.com', 'stackoverflow.com', 'docs.python.org']):
                score += 4  # Technical resources are excellent
            elif any(domain in url_lower for domain in ['.com', '.net']):
                score += 1  # Commercial sites are okay
            
            # Penalize certain domains
            if any(bad in url_lower for bad in ['facebook.com', 'twitter.com', 'linkedin.com', 'youtube.com']):
                score -= 2
            
            # Bonus for exact matches
            if query.lower() in title_lower:
                score += 5
            
            # Bonus for official/official-looking sites
            if any(official in title_lower for official in ['official', 'documentation', 'docs', 'guide', 'tutorial']):
                score += 2
            
            print(f"  Link {i+1}: {link['title'][:50]}... (score: {score})")
            
            if score > best_score:
                best_score = score
                best_link = link
        
        print(f"Selected: {best_link['title']} (score: {best_score})")
        return best_link['url']
    
    async def analyze_page_content(self, url: str) -> Dict[str, Any]:
        """Navigate to URL and analyze content."""
        try:
            if not await self.navigate_to(url):
                return {"success": False, "error": "Failed to navigate to URL"}
            
            content = await self.get_page_content()
            if not content:
                return {"success": False, "error": "Failed to get page content"}
            
            if not BS4_AVAILABLE:
                return {"success": False, "error": "BeautifulSoup not available"}
            
            # Extract meaningful content
            soup = BeautifulSoup(content, 'html.parser')
            
            # Remove unwanted elements
            for element in soup(["script", "style", "nav", "header", "footer", "aside", "noscript"]):
                element.decompose()
            
            # Try to find the main content area
            main_content = None
            
            # Look for common content selectors
            content_selectors = [
                'main',
                'article',
                '.mw-content-container',
                '.mw-parser-output',
                '#content',
                '.content',
                '.main-content',
                '.article-content',
                '.post-content',
                '.entry-content'
            ]
            
            for selector in content_selectors:
                main_content = soup.select_one(selector)
                if main_content:
                    break
            
            # If no main content found, use the body
            if not main_content:
                main_content = soup.find('body')
            
            if main_content:
                # Extract text from main content
                text_content = main_content.get_text()
            else:
                # Fallback to full page text
                text_content = soup.get_text()
            
            # Clean up text - remove excessive whitespace and empty lines
            lines = []
            for line in text_content.splitlines():
                line = line.strip()
                if line and len(line) > 10:  # Only keep substantial lines
                    lines.append(line)
            
            # Join lines and limit length
            text_content = '\n'.join(lines)
            
            # If content is too long, try to get the most relevant part
            if len(text_content) > 5000:
                # Split into paragraphs and take the first few substantial ones
                paragraphs = text_content.split('\n\n')
                relevant_paragraphs = []
                total_length = 0
                
                for para in paragraphs:
                    if len(para.strip()) > 50:  # Only substantial paragraphs
                        relevant_paragraphs.append(para.strip())
                        total_length += len(para)
                        if total_length > 4000:  # Stop when we have enough content
                            break
                
                text_content = '\n\n'.join(relevant_paragraphs)
            
            return {
                "success": True,
                "url": url,
                "content": text_content,  # Use the cleaned content
                "title": soup.title.string if soup.title else "No title"
            }
            
        except Exception as e:
            return {"success": False, "error": f"Page analysis failed: {e}"}
    

    async def intelligent_search(self, query: str) -> str:
        """Perform intelligent search with fresh browser instance."""
        try:
            # Switch to regular WiFi for internet access
            try:
                from config import ENABLE_WIFI_AUTO_SWITCH, REGULAR_WIFI_SSID
                if ENABLE_WIFI_AUTO_SWITCH:
                    from utils.wifi_manager import switch_to_internet_wifi
                    switch_to_internet_wifi(REGULAR_WIFI_SSID if REGULAR_WIFI_SSID else None)
            except Exception as e:
                print(f"[WARNING] WiFi switch warning: {e}")
            
            print(f"Starting intelligent search with fresh browser for: {query}")
            
            # Always start with a fresh browser instance
            await self.cleanup()  # Clean up any existing instances
            if not await self.initialize():
                print("Fresh browser initialization failed, using fallback search...")
                return await self.fallback_search(query)
            
            # Search using DuckDuckGo
            search_result = await self.search_duckduckgo(query)
            
            if not search_result["success"]:
                print("Browser search failed, using fallback...")
                return await self.fallback_search(query)
            
            if not search_result.get("results"):
                print("No search results found, using fallback...")
                return await self.fallback_search(query)
            
            print(f"Found {len(search_result['results'])} search results")
            
            # Try up to 3 different results to find good content
            results_to_try = search_result["results"][:3]  # Try top 3 results
            best_analysis = None
            
            for i, result_item in enumerate(results_to_try):
                print(f"Trying result {i+1}: {result_item['title'][:50]}...")
                
                analysis_result = await self.analyze_page_content(result_item['url'])
                
                if analysis_result["success"]:
                    # Check if this result has substantial content
                    content_length = len(analysis_result.get('content', ''))
                    if content_length > 200:  # Has substantial content
                        best_analysis = analysis_result
                        print(f"Good content found ({content_length} chars) from: {result_item['title'][:50]}...")
                        break
                    else:
                        print(f"Limited content ({content_length} chars), trying next result...")
                else:
                    print(f"Failed to analyze: {analysis_result.get('error', 'Unknown error')}")
            
            if not best_analysis:
                print("No suitable content found, using fallback...")
                return await self.fallback_search(query)
            
            # Format the result
            result = f"""Search Results for: {query}

Selected Result:
Title: {best_analysis.get('title', 'No title')}
URL: {best_analysis['url']}

Content:
{best_analysis['content']}

Other Search Results:
"""
            
            for i, result_item in enumerate(search_result["results"][:5], 1):
                result += f"{i}. {result_item['title']}\n   {result_item['url']}\n"
            
            # Clean up browser after successful search
            await self.cleanup()
            print("Browser cleaned up after successful search")
            
            return result
            
        except Exception as e:
            print(f"Intelligent search failed: {e}, using fallback...")
            # Clean up browser even if search failed
            await self.cleanup()
            return await self.fallback_search(query)
    
    async def fallback_search(self, query: str) -> str:
        """Fallback search when browser fails."""
        try:
            import requests
            from urllib.parse import quote
            
            print(f"Using fallback search for: {query}")
            
            # Try to get search results from a simple API or return basic info
            search_url = f"https://duckduckgo.com/html/?q={quote(query)}"
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            response = requests.get(search_url, headers=headers, timeout=10)
            
            if response.status_code == 200:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(response.text, 'html.parser')
                
                results = []
                for link in soup.find_all('a', class_='result__a'):
                    href = link.get('href', '')
                    title = link.get_text().strip()
                    if href and title:
                        results.append({'title': title, 'url': href})
                
                if results:
                    result_text = f"""Fallback Search Results for: {query}

Top Results:
"""
                    for i, result in enumerate(results[:5], 1):
                        result_text += f"{i}. {result['title']}\n   {result['url']}\n"
                    
                    return result_text
            
            # If all else fails, return basic search info
            return f"""Search Results for: {query}

Note: Browser search is currently unavailable. 
Please try again later or use a different search method.

Query: {query}
Search attempted at: {time.strftime('%Y-%m-%d %H:%M:%S')}
"""
            
        except Exception as e:
            return f"""Search Results for: {query}

Error: Search service is currently unavailable.
Error details: {str(e)}

Please try again later.
"""


# Global async browser instance
_async_browser_instance = None

async def get_async_browser():
    """Get fresh async browser instance for each search."""
    global _async_browser_instance
    # Always create a fresh instance
    if _async_browser_instance:
        try:
            await _async_browser_instance.cleanup()
        except:
            pass
    _async_browser_instance = AsyncRealBrowser()
    return _async_browser_instance

async def reset_async_browser():
    """Force reset the global browser instance."""
    global _async_browser_instance
    if _async_browser_instance:
        try:
            await _async_browser_instance.close()
        except:
            pass
    _async_browser_instance = None
    print("Global browser instance reset")

# Async wrapper functions
async def async_real_web_search(query: str) -> str:
    """Async wrapper for real web search."""
    try:
        browser = await get_async_browser()
        return await browser.intelligent_search(query)
    except Exception as e:
        return f"Async real web search failed: {e}"

async def async_real_navigate(url: str) -> str:
    """Async wrapper for real navigate."""
    try:
        browser = await get_async_browser()
        if await browser.navigate_to(url):
            return f"Successfully navigated to: {url}"
        else:
            return f"Failed to navigate to: {url}"
    except Exception as e:
        return f"Async real navigate failed: {e}"

async def async_real_get_content() -> str:
    """Async wrapper for real get content."""
    try:
        browser = await get_async_browser()
        content = await browser.get_page_content()
        return content[:2000] if content else "No content available"
    except Exception as e:
        return f"Async real get content failed: {e}"

async def async_real_close_browser() -> str:
    """Async wrapper for real close browser."""
    try:
        global _async_browser_instance
        if _async_browser_instance:
            await _async_browser_instance.close()
            _async_browser_instance = None
            print("Global browser instance closed and reset")
        return "Async browser closed successfully"
    except Exception as e:
        print(f"Error closing global browser instance: {e}")
        # Force reset even if close failed
        _async_browser_instance = None
        return f"Error closing async browser: {e}"

# Synchronous wrapper functions for compatibility
def real_web_search(query: str) -> str:
    """Synchronous wrapper for async real web search."""
    try:
        return asyncio.run(async_real_web_search(query))
    except Exception as e:
        return f"Real web search failed: {e}"

def real_navigate(url: str) -> str:
    """Synchronous wrapper for async real navigate."""
    try:
        return asyncio.run(async_real_navigate(url))
    except Exception as e:
        return f"Real navigate failed: {e}"

def real_get_content() -> str:
    """Synchronous wrapper for async real get content."""
    try:
        return asyncio.run(async_real_get_content())
    except Exception as e:
        return f"Real get content failed: {e}"

def real_close_browser() -> str:
    """Synchronous wrapper for async real close browser."""
    try:
        return asyncio.run(async_real_close_browser())
    except Exception as e:
        return f"Error closing real browser: {e}"

if __name__ == "__main__":
    # Test the async real browser
    async def test():
        print("Testing Async Real Browser")
        print("=" * 30)
        
        result = await async_real_web_search("python machine learning")
        print(result)
        
        # Close browser
        await async_real_close_browser()
    
    asyncio.run(test())
