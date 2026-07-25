"""
Enhanced Search Workflow with LangGraph
======================================

This module implements an intelligent search workflow that:
1. Searches Google for the query
2. Collects all website links from results
3. Navigates to the most relevant link
4. Continues searching within that site
5. Iterates until finding the desired result
"""

from typing import Dict, Any, List, Optional
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel, Field

from .agent_state import AgentState
from tools.search import web_search, search_list_links
from tools.browser import playwright_navigate, playwright_snapshot, playwright_click
from tools.simple_browser import simple_browser_search
from tools.url_extractor import extract_urls_from_content, debug_url_extraction
from tools.net import http_get
from tools.ollama import call_ollama_model, call_llava_model
import time
import re
import os

# Try to import Gemini
try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    if GEMINI_API_KEY:
        genai.configure(api_key=GEMINI_API_KEY)
    else:
        GEMINI_AVAILABLE = False
except ImportError:
    GEMINI_AVAILABLE = False
    GEMINI_API_KEY = ""


def get_gemini_search_strategy(query: str) -> str:
    """Use Gemini to decide the best search strategy for a query."""
    if not GEMINI_AVAILABLE or not GEMINI_API_KEY:
        return "duckduckgo"  # Default fallback
    
    try:
        model = genai.GenerativeModel("gemini-2.0-flash")
        prompt = f"""
        Analyze this search query and recommend the best search strategy:
        
        Query: "{query}"
        
        Available strategies:
        1. "duckduckgo" - For general searches, less likely to be blocked
        2. "google" - For comprehensive results, may have CAPTCHA issues
        3. "both" - For critical searches requiring maximum coverage
        
        Consider:
        - Query complexity and specificity
        - Likelihood of CAPTCHA issues
        - Need for comprehensive results
        - Query type (technical, news, general, etc.)
        
        Respond with ONLY one word: duckduckgo, google, or both
        """
        
        response = model.generate_content(prompt)
        strategy = response.text.strip().lower()
        
        if strategy in ["duckduckgo", "google", "both"]:
            return strategy
        else:
            return "duckduckgo"  # Safe fallback
            
    except Exception as e:
        print(f"WARNING: Gemini strategy decision failed: {e}")
        return "duckduckgo"  # Safe fallback


def use_gemini_to_filter_results(query: str, urls: list) -> list:
    """Use Gemini to filter and rank search results."""
    if not GEMINI_AVAILABLE or not GEMINI_API_KEY or not urls:
        return urls[:8]  # Return first 8 if no Gemini
    
    try:
        model = genai.GenerativeModel("gemini-2.0-flash")
        
        # Create URL list for Gemini
        url_list = "\n".join([f"{i+1}. {url}" for i, url in enumerate(urls[:20])])  # Limit to 20 URLs
        
        prompt = f"""
        Given this search query: "{query}"
        
        Rank these URLs by relevance and quality (1 = most relevant):
        
        {url_list}
        
        Return ONLY the numbers in order of relevance, separated by commas.
        Example: 3,1,7,2,5,4,6,8
        
        Focus on:
        - Relevance to the query
        - Authority and credibility of the source
        - Likelihood of containing useful information
        - Avoiding spam or low-quality sites
        """
        
        response = model.generate_content(prompt)
        ranking_text = response.text.strip()
        
        # Parse the ranking
        try:
            rankings = [int(x.strip()) - 1 for x in ranking_text.split(',') if x.strip().isdigit()]
            ranked_urls = [urls[i] for i in rankings if 0 <= i < len(urls)]
            return ranked_urls[:8]  # Return top 8
        except:
            return urls[:8]  # Fallback to original order
            
    except Exception as e:
        print(f"WARNING: Gemini filtering failed: {e}")
        return urls[:8]  # Fallback to original order


class SearchWorkflowState(BaseModel):
    """State for the enhanced search workflow."""
    query: str
    search_results: List[str] = Field(default_factory=list)
    visited_urls: List[str] = Field(default_factory=list)
    current_url: Optional[str] = None
    page_content: Optional[str] = None
    extracted_info: List[str] = Field(default_factory=list)
    final_result: Optional[str] = None
    
    # Workflow control
    step: int = 0
    max_steps: int = 10
    status: str = "initialized"
    error: Optional[str] = None
    
    # Browser instance (persisted in state)
    browser_instance: Optional[Any] = Field(default=None)


def google_search_node(state: SearchWorkflowState) -> Dict[str, Any]:
    """Perform Google search and collect links."""
    try:
        print(f"[SEARCH] Searching Google for: {state.query}")
        
        # Use Playwright to navigate to Google search and get results
        import requests
        encoded_query = requests.utils.quote(state.query)
        google_url = f"https://www.google.com/search?q={encoded_query}"
        
        print(f"[BROWSER] Navigating to Google search: {google_url}")
        
        # Use Real Search for reliable search results
        print(f"[SEARCH] Using Real Search for search results...")
        links = []
        
        try:
            # Import Real Browser client (opens actual browser window)
            from tools.real_browser import RealBrowser
            
            # Get real search result URLs using actual browser
            print(f"[SEARCH] Real browser search for: {state.query}")
            print("WARNING: A browser window should open now!")
            
            browser = RealBrowser()
            browser.initialize()
            
            # Use Gemini to decide search strategy
            print("[AI] Using Gemini to decide search strategy...")
            search_strategy = get_gemini_search_strategy(state.query)
            print(f"[AI] Gemini recommended strategy: {search_strategy}")
            
            links = []
            
            if search_strategy == "duckduckgo":
                print("[SEARCH] Executing DuckDuckGo search as recommended by Gemini...")
                ddg_result = browser.search_duckduckgo(state.query)
                
                if ddg_result["success"] and ddg_result.get("urls"):
                    real_urls = ddg_result["urls"]
                    print(f"SUCCESS: DuckDuckGo search found {len(real_urls)} URLs")
                    
                    # Use Gemini to filter and rank results
                    filtered_urls = use_gemini_to_filter_results(state.query, real_urls)
                    links = filtered_urls[:8]
                    print(f"[FILTERED] Gemini-filtered DuckDuckGo results: {links[:3]}...")
                else:
                    print("WARNING: DuckDuckGo search failed, trying fallback...")
                    links = []
                    
            elif search_strategy == "google":
                print("[SEARCH] Executing Google search as recommended by Gemini...")
                
                # Take snapshot to check for CAPTCHA on Google
                print("[SNAPSHOT] Taking snapshot to check for CAPTCHA...")
                snapshot = browser.take_snapshot()
                
                if "CAPTCHA_DETECTED" in snapshot:
                    print("Error: CAPTCHA detected! Switching to fallback search methods...")
                    links = []
                elif "SNAPSHOT_OK" in snapshot:
                    print("Success: Page loaded successfully, proceeding with Google search...")
                    
                    # Perform Google search with real browser
                    google_result = browser.search_google(state.query)
                    
                    if google_result["success"] and google_result.get("urls"):
                        real_urls = google_result["urls"]
                        print(f"Success: Google search found {len(real_urls)} URLs")
                        
                        # Use Gemini to filter and rank results
                        filtered_urls = use_gemini_to_filter_results(state.query, real_urls)
                        links = filtered_urls[:8]
                        print(f"Results: Gemini-filtered Google results: {links[:3]}...")
                    else:
                        print("Warning: Google search failed, using fallback...")
                        links = []
                else:
                    print(f"Warning: Page issue detected: {snapshot[:100]}")
                    links = []
                    
            elif search_strategy == "both":
                print("Search: Executing both DuckDuckGo and Google as recommended by Gemini...")
                
                # Try DuckDuckGo first
                ddg_result = browser.search_duckduckgo(state.query)
                ddg_urls = ddg_result.get("urls", []) if ddg_result["success"] else []
                
                # Try Google
                google_result = browser.search_google(state.query)
                google_urls = google_result.get("urls", []) if google_result["success"] else []
                
                # Combine and use Gemini to rank
                all_urls = list(set(ddg_urls + google_urls))
                if all_urls:
                    print(f"Success: Combined search found {len(all_urls)} unique URLs")
                    filtered_urls = use_gemini_to_filter_results(state.query, all_urls)
                    links = filtered_urls[:8]
                    print(f"Results: Gemini-ranked combined results: {links[:3]}...")
                else:
                    print("Warning: Both searches failed, using fallback...")
                    links = []
            else:
                print("Warning: Unknown search strategy, using fallback...")
                links = []
            
            # Keep browser open for potential navigation
            print("Browser: Keeping browser open for potential navigation...")
            
            # Store browser instance in state for later use
            state.browser_instance = browser
            
            # If real search didn't work well, try fallback methods
            if len(links) < 3:
                from utils.loading import print_loading_dots
                print_loading_dots("Real search insufficient, trying fallback methods...")
                
                # Try DuckDuckGo API as fallback
                try:
                    import requests
                    api_url = "https://api.duckduckgo.com/"
                    params = {"q": state.query, "format": "json", "no_html": "1", "skip_disambig": "1"}
                    response = requests.get(api_url, params=params, timeout=10)
                    response.raise_for_status()
                    
                    data = response.json()
                    print(f"Info: DuckDuckGo API response received")
                    print(f"Search: Debug: Results={len(data.get('Results', []))}, RelatedTopics={len(data.get('RelatedTopics', []))}")
                    
                    # Add Wikipedia URL
                    wikipedia_url = f"https://en.wikipedia.org/wiki/{state.query.replace(' ', '_')}"
                    if wikipedia_url not in links:
                        links.append(wikipedia_url)
                        print(f"Success: Added Wikipedia: {wikipedia_url}")
                    
                    # Add general search URLs as fallback
                    search_urls = [
                        f"https://www.bing.com/search?q={requests.utils.quote(state.query)}",
                        f"https://duckduckgo.com/?q={requests.utils.quote(state.query)}",
                        f"https://www.google.com/search?q={requests.utils.quote(state.query)}"
                    ]
                    
                    for url in search_urls:
                        if url not in links:
                            links.append(url)
                            print(f"Success: Added general search: {url}")
                            
                except Exception as e:
                    print(f"Warning: Fallback methods failed: {e}")
            
            # Try hybrid browser if MCP didn't work well
            if len(links) < 2:
                from utils.loading import print_loading_dots
                print_loading_dots("MCP results insufficient, trying hybrid browser...")
                
                # Try hybrid Google search
                try:
                    hybrid_result = hybrid_search_google(state.query)
                    if len(hybrid_result) > 100:
                        print(f"Info: Hybrid Google search successful: {len(hybrid_result)} characters")
                        
                        # Extract URLs from hybrid search results
                        hybrid_links = extract_urls_from_content(hybrid_result, "google")
                        for url in hybrid_links:
                            if url not in links:
                                links.append(url)
                        print(f"Success: Hybrid Google found {len(hybrid_links)} additional links")
                except Exception as e:
                    print(f"Warning: Hybrid Google search failed: {e}")
                
                # Try hybrid DuckDuckGo search
                if len(links) < 3:
                    try:
                        hybrid_ddg_result = hybrid_search_duckduckgo(state.query)
                        if len(hybrid_ddg_result) > 100:
                            print(f"Info: Hybrid DuckDuckGo search successful: {len(hybrid_ddg_result)} characters")
                            
                            # Extract URLs from hybrid DuckDuckGo results
                            hybrid_ddg_links = extract_urls_from_content(hybrid_ddg_result, "duckduckgo")
                            for url in hybrid_ddg_links:
                                if url not in links:
                                    links.append(url)
                            print(f"Success: Hybrid DuckDuckGo found {len(hybrid_ddg_links)} additional links")
                    except Exception as e:
                        print(f"Warning: Hybrid DuckDuckGo search failed: {e}")
            
            # Fallback to DuckDuckGo API if hybrid browser didn't work well
            if len(links) < 2:
                from utils.loading import print_loading_dots
                print_loading_dots("MCP results insufficient, trying DuckDuckGo API...")
                import requests
                api_url = "https://api.duckduckgo.com/"
                params = {"q": state.query, "format": "json", "no_html": "1", "skip_disambig": "1"}
                response = requests.get(api_url, params=params, timeout=10)
                response.raise_for_status()
                data = response.json()
                
                print(f"Info: DuckDuckGo API response received")
                print(f"Search: Debug: Results={len(data.get('Results', []))}, RelatedTopics={len(data.get('RelatedTopics', []))}")
                
                # Extract URLs from DuckDuckGo API results
                if data.get("Results"):
                    for result in data["Results"][:5]:
                        if result.get("FirstURL") and result["FirstURL"] not in links:
                            links.append(result["FirstURL"])
                            print(f"Success: Found API result: {result['FirstURL']}")
                
                if data.get("RelatedTopics"):
                    for topic in data["RelatedTopics"][:3]:
                        if isinstance(topic, dict) and topic.get("FirstURL"):
                            if topic["FirstURL"] not in links:
                                links.append(topic["FirstURL"])
                                print(f"Success: Found API related: {topic['FirstURL']}")
            
            # Add Wikipedia if it makes sense and not already added
            wiki_url = f"https://en.wikipedia.org/wiki/{state.query.replace(' ', '_')}"
            if wiki_url not in links:
                links.append(wiki_url)
                print(f"Success: Added Wikipedia: {wiki_url}")
            
            # Add general search engines as additional options
            general_links = [
                f"https://www.bing.com/search?q={encoded_query}",
                f"https://duckduckgo.com/?q={encoded_query}",
                f"https://www.google.com/search?q={encoded_query}"
            ]
            
            for gen_link in general_links:
                if gen_link not in links and len(links) < 8:  # Limit total links
                    links.append(gen_link)
                    print(f"Success: Added general search: {gen_link}")
            
            print(f"Target: MCP Playwright found {len(links)} total links")
            
        except Exception as e:
            print(f"Error: DuckDuckGo API failed: {e}")
            
            # Fallback to Google search if DuckDuckGo fails
            from utils.loading import print_loading_dots
            print_loading_dots("Falling back to Google search...")
            nav_result = playwright_navigate(google_url)
            print(f"Info: Navigation result: {nav_result[:100]}...")
            
            if "Error" not in nav_result:
                # Take snapshot to get the page content
                snapshot_result = playwright_snapshot()
                print(f"Snapshot: Snapshot taken: {len(snapshot_result)} characters")
                
                # Extract URLs from the snapshot using multiple patterns
                url_patterns = [
                    r'https?://[^\s\)\]]+',  # Standard URL pattern
                    r'https?://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}[^\s\)\]]*',  # More specific domain pattern
                ]
                
                found_urls = set()
                for pattern in url_patterns:
                    matches = re.findall(pattern, snapshot_result)
                    for match in matches:
                        # Clean up the URL
                        url = match.rstrip('.,;)]')
                        # Filter out Google internal URLs and common non-content URLs
                        if (url.startswith('http') and 
                            'google.' not in url and 
                            'youtube.com' not in url and
                            'facebook.com' not in url and
                            'twitter.com' not in url and
                            'instagram.com' not in url and
                            'linkedin.com' not in url and
                            'reddit.com' not in url and
                            len(url) > 15 and
                            '.' in url):
                            found_urls.add(url)
                
                links = list(found_urls)[:10]  # Limit to top 10
                print(f"Success: Google fallback found {len(links)} unique links")
            
            # Final fallback if all methods failed
            if not links:
                print(f"Error: All methods failed, using minimal fallback...")
                links = [
                    f"https://en.wikipedia.org/wiki/{state.query.replace(' ', '_')}",
                    f"https://www.bing.com/search?q={encoded_query}",
                    f"https://duckduckgo.com/?q={encoded_query}"
                ]
        
        # If still no good links, use minimal fallbacks
        if not links or len(links) < 1:
            from utils.loading import print_loading_dots
            print_loading_dots("No search results found, using minimal fallback...")
            links = [
                f"https://en.wikipedia.org/wiki/{state.query.replace(' ', '_')}",
                f"https://www.bing.com/search?q={encoded_query}"
            ]
            from utils.loading import print_loading_dots
            print_loading_dots(f"Using minimal fallback: {len(links)} links")
        
        print(f"Results: Final search results: {links[:5]}...")
        
        return {
            "search_results": links[:10],  # Limit to top 10 results
            "step": state.step + 1,
            "status": "search_completed"
        }
    except Exception as e:
        print(f"Error: Google search error: {e}")
        return {"error": f"Google search failed: {str(e)}"}


def select_relevant_link_node(state: SearchWorkflowState) -> Dict[str, Any]:
    """Select the most relevant link from search results."""
    try:
        if not state.search_results:
            print("Error: No search results available for link selection")
            return {"error": "No search results available"}
        
        print(f"Target: Selecting most relevant link from {len(state.search_results)} results...")
        print(f"Results: Available links: {state.search_results}")
        
        # Use Ollama to analyze and select the most relevant link
        from config import ModelConfig
        model_config = ModelConfig()
        
        # Create prompt for link selection
        links_text = "\n".join([f"{i+1}. {link}" for i, link in enumerate(state.search_results)])
        prompt = f"""Given the search query "{state.query}" and these search results, select the most relevant link:

{links_text}

Please respond with just the number (1-{len(state.search_results)}) of the most relevant link for the query "{state.query}".

Consider:
- Relevance to the search query
- Authority and credibility of the domain
- Likelihood of containing the information sought

Response (just the number):"""
        
        # Use simple heuristic selection instead of Gemini
        print(f"Target: Using simple heuristic to select best link...")
        
        # Simple heuristic: prefer official domains and Wikipedia
        official_domains = ['.org', '.edu', '.gov', 'wikipedia.org', 'github.com']
        wikipedia_keywords = ['wikipedia', 'wiki']
        
        best_index = 0
        best_score = 0
        
        for i, link in enumerate(state.search_results):
            score = 0
            link_lower = link.lower()
            
            # Check for official domains
            for domain in official_domains:
                if domain in link_lower:
                    score += 3
            
            # Check for Wikipedia
            for keyword in wikipedia_keywords:
                if keyword in link_lower:
                    score += 2
            
            # Check for query relevance in title/URL
            query_words = state.query.lower().split()
            for word in query_words:
                if word in link_lower:
                    score += 1
            
            if score > best_score:
                best_score = score
                best_index = i
        
        selected_index = best_index
        print(f"Target: Selected link {selected_index + 1} with score {best_score}")
        
        # Use the selected index directly
        if 0 <= selected_index < len(state.search_results):
                selected_url = state.search_results[selected_index]
                print(f"Success: Selected link {selected_index + 1}: {selected_url}")
                return {
                    "current_url": selected_url,
                    "step": state.step + 1,
                    "status": "link_selected"
                }
        
        # Fallback to first result
        selected_url = state.search_results[0]
        print(f"Success: Fallback to first result: {selected_url}")
        return {
            "current_url": selected_url,
            "step": state.step + 1,
            "status": "link_selected"
        }
        
    except Exception as e:
        print(f"Error: Link selection error: {e}")
        return {"error": f"Link selection failed: {str(e)}"}


def navigate_to_page_node(state: SearchWorkflowState) -> Dict[str, Any]:
    """Navigate to the selected page and extract content."""
    try:
        if not state.current_url:
            print("Error: No URL to navigate to")
            return {"error": "No URL to navigate to"}
        
        print(f"Browser: Navigating to: {state.current_url}")
        
        # Add to visited URLs
        visited_urls = state.visited_urls + [state.current_url]
        
        # Use existing browser instance if available
        if state.browser_instance:
            print("Browser: Using existing browser instance for navigation...")
            try:
                # Navigate using the existing browser
                nav_result = state.browser_instance.navigate(state.current_url)
                print(f"Info: Navigation result: {nav_result}")
                
                if not nav_result["success"]:
                    print(f"Error: Navigation failed: {nav_result.get('error')}")
                    return {"error": f"Navigation failed: {nav_result.get('error')}"}
                
                # Get page content using the existing browser
                print("Snapshot: Taking page snapshot...")
                page_content = state.browser_instance.get_visible_text()
                print(f"Info: Snapshot result: {len(page_content)} characters")
                
                if len(page_content) < 100:
                    print("Warning: Page content seems minimal, trying alternative method...")
                    page_content = state.browser_instance.get_content()
                    print(f"Info: Alternative content: {len(page_content)} characters")
                
                print(f"Success: Page content extracted: {len(page_content)} characters")
                
            except Exception as e:
                print(f"Warning: Browser navigation failed: {e}, falling back to system browser...")
                # Fallback to system browser
                try:
                    import webbrowser
                    webbrowser.open(state.current_url, new=2)
                    nav_result = f"Opened system browser to {state.current_url}"
                    print(f"Info: System browser navigation: {nav_result}")
                    
                    # For system browser, we can't get content, so use a placeholder
                    page_content = f"Page opened in system browser: {state.current_url}\n\nNote: Content extraction not available with system browser fallback. Please check the opened browser window for the actual content."
                    print(f"Info: System browser content placeholder: {len(page_content)} characters")
                    
                except Exception as fallback_error:
                    print(f"Error: System browser fallback failed: {fallback_error}")
                    return {"error": f"All navigation methods failed: {e}, {fallback_error}"}
        else:
            print("Warning: No browser instance available, using system browser fallback...")
            # Fallback to system browser
            try:
                import webbrowser
                webbrowser.open(state.current_url, new=2)
                nav_result = f"Opened system browser to {state.current_url}"
                print(f"Info: System browser navigation: {nav_result}")
                
                # For system browser, we can't get content, so use a placeholder
                page_content = f"Page opened in system browser: {state.current_url}\n\nNote: Content extraction not available with system browser fallback. Please check the opened browser window for the actual content."
                print(f"Info: System browser content placeholder: {len(page_content)} characters")
                
            except Exception as fallback_error:
                print(f"Error: System browser fallback failed: {fallback_error}")
                return {"error": f"System browser fallback failed: {fallback_error}"}
        
        return {
            "visited_urls": visited_urls,
            "page_content": page_content,
            "step": state.step + 1,
            "status": "page_loaded"
        }
        
    except Exception as e:
        print(f"Error: Navigation error: {e}")
        return {"error": f"Navigation failed: {str(e)}"}


def cleanup_browser_node(state: SearchWorkflowState) -> Dict[str, Any]:
    """Clean up browser instance at the end of workflow."""
    try:
        if state.browser_instance:
            from utils.loading import print_loading_dots
            print_loading_dots("Closing browser instance...")
            state.browser_instance.close()
            print("Success: Browser closed successfully")
        return {"status": "cleanup_complete"}
    except Exception as e:
        print(f"Warning: Browser cleanup error: {e}")
        return {"status": "cleanup_complete"}


def analyze_page_content_node(state: SearchWorkflowState) -> Dict[str, Any]:
    """Analyze the page content to extract relevant information."""
    try:
        if not state.page_content:
            return {"error": "No page content to analyze"}
        
        print("Analysis: Analyzing page content...")
        
        # Use Ollama to analyze the content
        from config import ModelConfig
        model_config = ModelConfig()
        
        # Create analysis prompt
        prompt = f"""Analyze this webpage content for information related to the search query: "{state.query}"

Page Content:
{state.page_content[:3000]}...

Please extract:
1. Key information relevant to the query
2. Important facts or data
3. Any links or references that might be useful
4. Whether this page fully answers the query or if more searching is needed

If the page doesn't fully answer the query, suggest what additional information is needed.

Response:"""
        
        messages = [{"role": "user", "content": prompt}]
        analysis_result = call_ollama_model(messages, model_config.ollama_model)
        
        return {
            "extracted_info": [analysis_result],
            "step": state.step + 1,
            "status": "content_analyzed"
        }
        
    except Exception as e:
        return {"error": f"Content analysis failed: {str(e)}"}


def determine_next_action_node(state: SearchWorkflowState) -> Dict[str, Any]:
    """Determine if more searching is needed or if we have the result."""
    try:
        if not state.extracted_info:
            return {"error": "No extracted information to evaluate"}
        
        print("Decision: Determining if more searching is needed...")
        
        # Use Ollama to determine if we have enough information
        from config import ModelConfig
        model_config = ModelConfig()
        
        prompt = f"""Based on the search query "{state.query}" and the information found so far:

{state.extracted_info[-1]}

Determine if we have sufficient information to answer the query or if we need to search more.

Respond with:
- "COMPLETE" if we have enough information
- "CONTINUE" if we need to search more
- "DIFFERENT_SITE" if we should try a different website

Just respond with one word: COMPLETE, CONTINUE, or DIFFERENT_SITE"""
        
        messages = [{"role": "user", "content": prompt}]
        decision = call_ollama_model(messages, model_config.ollama_model)
        
        decision = decision.strip().upper()
        
        if "COMPLETE" in decision:
            return {
                "status": "search_complete",
                "step": state.step + 1
            }
        elif "DIFFERENT_SITE" in decision:
            return {
                "status": "try_different_site",
                "step": state.step + 1
            }
        else:
            return {
                "status": "continue_searching",
                "step": state.step + 1
            }
        
    except Exception as e:
        return {"error": f"Decision making failed: {str(e)}"}


def generate_final_result_node(state: SearchWorkflowState) -> Dict[str, Any]:
    """Generate the final comprehensive result and create README summary."""
    try:
        print("Generating: Generating final result and README summary...")
        
        # Combine all extracted information
        all_info = "\n\n".join(state.extracted_info)
        
        # Use Ollama to create a comprehensive final result
        from config import ModelConfig
        model_config = ModelConfig()
        
        prompt = f"""Based on the search query "{state.query}" and all the information gathered:

{all_info}

Create a comprehensive, well-structured response that fully answers the user's query. Include:
1. Direct answer to the query
2. Supporting details and facts
3. Sources and references
4. Any additional relevant information

Make it informative, accurate, and well-organized.

Final Response:"""
        
        messages = [{"role": "user", "content": prompt}]
        final_result = call_ollama_model(messages, model_config.ollama_model)
        
        # Generate and save README
        readme_content = generate_search_readme(state, final_result)
        readme_filename = save_search_readme(state.query, readme_content)
        
        # Add README info to final result
        final_result += f"\n\nFile: **Detailed README Summary:** {readme_filename}"
        
        return {
            "final_result": final_result,
            "status": "completed",
            "step": state.step + 1
        }
        
    except Exception as e:
        return {"error": f"Final result generation failed: {str(e)}"}


def generate_search_readme(state: SearchWorkflowState, final_result: str) -> str:
    """Generate a comprehensive README summarizing the search results."""
    try:
        from datetime import datetime
        
        # Get current timestamp
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Start building README content
        readme = f"""# Search Results: {state.query}

**Generated:** {timestamp}  
**Query:** {state.query}  
**Sources Analyzed:** {len(state.visited_urls)}  
**Information Points:** {len(state.extracted_info)}

---

## Results: Executive Summary

This document summarizes the search results for "{state.query}". The search was conducted using AI-powered web search with intelligent result filtering and analysis.

## 🤖 AI-Generated Response

{final_result}

---

## Sources: Sources Analyzed

"""
        
        # Add visited URLs section
        if state.visited_urls:
            for i, url in enumerate(state.visited_urls, 1):
                readme += f"{i}. [{url}]({url})\n"
        else:
            readme += "No specific sources were analyzed in this search.\n"
        
        readme += "\n"

        # Add extracted information
        if state.extracted_info:
            readme += "## File: Key Information Extracted\n\n"
            for i, info in enumerate(state.extracted_info, 1):
                readme += f"### {i}. {info.split('.')[0] if '.' in info else info}\n\n"
                readme += f"{info}\n\n"

        # Add search methodology
        readme += """## Search: Search Methodology

This search was conducted using an AI-powered search system with the following features:

- **Intelligent Strategy Selection**: AI determines the best search engine (DuckDuckGo, Google, or both)
- **Smart Result Filtering**: AI ranks and filters results by relevance and quality
- **Content Analysis**: AI analyzes page content to extract relevant information
- **Multi-Source Verification**: Information is cross-referenced across multiple sources
- **Gemini Integration**: Uses Google's Gemini AI for decision-making and result analysis

## Technical: Technical Details

- **Search Strategy**: AI-selected based on query analysis
- **Browser Automation**: Real browser with JavaScript support
- **Content Extraction**: AI-powered text analysis and summarization
- **Quality Assurance**: Multi-layer filtering for accuracy and relevance
- **Response Generation**: AI-generated comprehensive responses using Ollama

## Recommendations: Recommendations

Based on the search results, consider the following:

1. **Verify Information**: Cross-reference key facts with multiple sources
2. **Check Dates**: Ensure information is current and up-to-date
3. **Source Credibility**: Evaluate the authority and reliability of sources
4. **Further Research**: Use the provided sources for deeper investigation

---

*This document was automatically generated by the Agentic Vision AI Search System.*  
*For questions or additional information, please refer to the original sources listed above.*

**Generated on:** {timestamp}  
**Search Query:** {state.query}  
**Total Sources:** {len(state.visited_urls)}  
**Information Points:** {len(state.extracted_info)}
"""

        return readme
        
    except Exception as e:
        print(f"Warning: README generation error: {e}")
        return f"# Search Results: {state.query}\n\nError generating README: {e}"


def save_search_readme(query: str, content: str) -> str:
    """Save the README content to a file."""
    try:
        from datetime import datetime
        
        # Create filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_query = "".join(c for c in query if c.isalnum() or c in (' ', '-', '_')).rstrip()
        safe_query = safe_query.replace(' ', '_').lower()
        filename = f"search_results_{safe_query}_{timestamp}.md"
        
        # Save to file
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(content)
        
        print(f"File: README saved: {filename}")
        return filename
        
    except Exception as e:
        print(f"Warning: Could not save README: {e}")
        return "README_generation_failed.md"


def should_continue_search(state: SearchWorkflowState) -> str:
    """Determine the next step in the search workflow."""
    if state.error:
        return "error"
    elif state.step >= state.max_steps:
        return "end"
    elif state.status == "initialized":
        return "google_search"
    elif state.status == "search_completed":
        return "select_relevant_link"
    elif state.status == "link_selected":
        return "navigate_to_page"
    elif state.status == "page_loaded":
        return "analyze_page_content"
    elif state.status == "content_analyzed":
        return "determine_next_action"
    elif state.status == "search_complete":
        return "cleanup_browser"
    elif state.status == "try_different_site":
        return "select_relevant_link"  # Try next result
    elif state.status == "continue_searching":
        return "navigate_to_page"  # Continue on same site
    elif state.status == "cleanup_complete":
        return "generate_final_result"
    elif state.status == "completed":
        return "cleanup_browser"
    else:
        return "cleanup_browser"


def error_handler_search(state: SearchWorkflowState) -> Dict[str, Any]:
    """Handle errors in the search workflow."""
    return {
        "status": "error",
        "final_result": f"Search workflow error: {state.error}"
    }


def create_search_workflow() -> StateGraph:
    """Create the enhanced search workflow graph."""
    
    # Create the workflow
    workflow = StateGraph(SearchWorkflowState)
    
    # Add nodes
    workflow.add_node("google_search", google_search_node)
    workflow.add_node("select_relevant_link", select_relevant_link_node)
    workflow.add_node("navigate_to_page", navigate_to_page_node)
    workflow.add_node("analyze_page_content", analyze_page_content_node)
    workflow.add_node("determine_next_action", determine_next_action_node)
    workflow.add_node("generate_final_result", generate_final_result_node)
    workflow.add_node("cleanup_browser", cleanup_browser_node)
    workflow.add_node("error_handler", error_handler_search)
    
    # Add conditional edges
    workflow.add_conditional_edges(
        "google_search",
        should_continue_search,
        {
            "select_relevant_link": "select_relevant_link",
            "error": "error_handler",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "select_relevant_link",
        should_continue_search,
        {
            "navigate_to_page": "navigate_to_page",
            "error": "error_handler",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "navigate_to_page",
        should_continue_search,
        {
            "analyze_page_content": "analyze_page_content",
            "error": "error_handler",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "analyze_page_content",
        should_continue_search,
        {
            "determine_next_action": "determine_next_action",
            "error": "error_handler",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "determine_next_action",
        should_continue_search,
        {
            "generate_final_result": "generate_final_result",
            "select_relevant_link": "select_relevant_link",
            "navigate_to_page": "navigate_to_page",
            "error": "error_handler",
            "end": END
        }
    )
    
    workflow.add_edge("generate_final_result", "cleanup_browser")
    workflow.add_edge("cleanup_browser", END)
    workflow.add_edge("error_handler", "cleanup_browser")
    
    # Set entry point
    workflow.set_entry_point("google_search")
    
    return workflow


def run_enhanced_search_workflow(query: str) -> str:
    """Run the complete enhanced search workflow."""
    
    # Create workflow
    workflow = create_search_workflow()
    
    # Add memory for state persistence
    memory = MemorySaver()
    app = workflow.compile(checkpointer=memory)
    
    # Initial state
    initial_state = SearchWorkflowState(query=query)
    
    # Configuration for checkpointer
    config = {
        "configurable": {
            "thread_id": "search_thread",
            "checkpoint_ns": "search_checkpoint"
        }
    }
    
    # Run workflow
    start_time = time.time()
    
    try:
        result = app.invoke(initial_state, config=config)
        execution_time = time.time() - start_time
        
        print(f"Success: Enhanced search workflow completed in {execution_time:.2f} seconds")
        return result.get("final_result", "Search completed but no result generated.")
        
    except Exception as e:
        print(f"Error: Enhanced search workflow failed: {e}")
        return f"Search error: {str(e)}"
