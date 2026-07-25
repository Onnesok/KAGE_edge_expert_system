"""
Efficient Web Search
==================

A streamlined, fast web search system that prioritizes speed and reliability.
Uses direct API calls and minimal browser automation for maximum efficiency.
"""

import requests
import json
import time
from typing import Dict, List, Optional, Any
from urllib.parse import quote, urljoin
import re
from bs4 import BeautifulSoup
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Try to import Ollama for smart filtering with Llama3
try:
    import ollama
    OLLAMA_AVAILABLE = True
    OLLAMA_MODEL = "llama3"  # Use Llama3 for decision making
except ImportError:
    OLLAMA_AVAILABLE = False
    OLLAMA_MODEL = None


class EfficientSearch:
    """Fast and efficient web search with minimal overhead."""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
    
    def search_duckduckgo_api(self, query: str, max_results: int = 10) -> Dict[str, Any]:
        """Enhanced DuckDuckGo API search with multiple query variations."""
        try:
            # Try multiple query variations to get better results
            query_variations = [
                query,  # Original query
                query.replace(' from ', ' '),  # Remove "from" for broader search
                query.replace(' gra ', ' '),  # Remove "gra" if it's not essential
                f'"{query}"',  # Exact phrase search
            ]
            
            all_results = []
            
            for variation in query_variations:
                if len(all_results) >= max_results:
                    break
                    
                url = "https://api.duckduckgo.com/"
                params = {
                    "q": variation,
                    "format": "json",
                    "no_html": "1",
                    "skip_disambig": "1",
                    "t": "agentic_vision"
                }
                
                response = self.session.get(url, params=params, timeout=10)
                response.raise_for_status()
                data = response.json()
                
                # Get instant answers first
                if data.get('Abstract'):
                    all_results.append({
                        'title': data.get('Heading', 'Instant Answer'),
                        'url': data.get('AbstractURL', ''),
                        'snippet': data.get('Abstract', '')[:200]
                    })
                
                # Get related topics
                for result in data.get('RelatedTopics', [])[:max_results]:
                    if isinstance(result, dict) and 'FirstURL' in result and 'Text' in result:
                        all_results.append({
                            'title': result.get('Text', '')[:100],
                            'url': result['FirstURL'],
                            'snippet': result.get('Text', '')[:200]
                        })
                
                # Get definition if available
                if data.get('Definition'):
                    all_results.append({
                        'title': f"Definition: {variation}",
                        'url': data.get('DefinitionURL', ''),
                        'snippet': data.get('Definition', '')[:200]
                    })
                
                # Get answer if available
                if data.get('Answer'):
                    all_results.append({
                        'title': f"Answer: {variation}",
                        'url': data.get('AnswerURL', ''),
                        'snippet': data.get('Answer', '')[:200]
                    })
            
            # Remove duplicates based on URL
            seen_urls = set()
            unique_results = []
            for result in all_results:
                if result['url'] and result['url'] not in seen_urls:
                    seen_urls.add(result['url'])
                    unique_results.append(result)
            
            return {
                "success": True,
                "results": unique_results[:max_results],
                "urls": [r['url'] for r in unique_results[:max_results]],
                "source": "duckduckgo_api"
            }
            
        except Exception as e:
            return {"success": False, "error": f"DuckDuckGo API failed: {e}"}
    
    def search_duckduckgo_html(self, query: str, max_results: int = 10) -> Dict[str, Any]:
        """Enhanced DuckDuckGo HTML search for better results."""
        try:
            # Use DuckDuckGo HTML search instead of API for more comprehensive results
            search_url = f"https://html.duckduckgo.com/html/?q={quote(query)}"
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate',
                'DNT': '1',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1',
            }
            
            response = self.session.get(search_url, headers=headers, timeout=15)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            results = []
            
            # Try multiple selectors for DuckDuckGo HTML results
            selectors = [
                'div.result',  # Standard DuckDuckGo results
                'div.web-result',  # Web results
                'div[data-result]',  # Results with data attributes
                'div.links_main',  # Main links
                'div.result__body',  # Result body
            ]
            
            for selector in selectors:
                for result in soup.select(selector)[:max_results]:
                    title_elem = result.select_one('h2.result__title a, .result__title a, h2 a, .result__title, a.result__a')
                    link_elem = result.select_one('a[href]')
                    snippet_elem = result.select_one('.result__snippet, .result__body, .snippet, .result__snippet__body')
                    
                    if title_elem and link_elem:
                        title = title_elem.get_text().strip()
                        url = link_elem.get('href', '')
                        snippet = snippet_elem.get_text().strip() if snippet_elem else ''
                        
                        # Clean URLs
                        if url.startswith('//'):
                            url = 'https:' + url
                        elif url.startswith('/'):
                            continue  # Skip internal links
                        
                        if url.startswith('http') and len(title) > 3:
                            results.append({
                                'title': title,
                                'url': url,
                                'snippet': snippet[:200]
                            })
            
            # Remove duplicates
            seen_urls = set()
            unique_results = []
            for result in results:
                if result['url'] not in seen_urls:
                    seen_urls.add(result['url'])
                    unique_results.append(result)
            
            return {
                "success": True,
                "results": unique_results[:max_results],
                "urls": [r['url'] for r in unique_results[:max_results]],
                "source": "duckduckgo_html"
            }
            
        except Exception as e:
            return {"success": False, "error": f"DuckDuckGo HTML failed: {e}"}
    
    def search_bing_api(self, query: str, max_results: int = 10) -> Dict[str, Any]:
        """Fast Bing API search (if API key available)."""
        try:
            api_key = os.getenv("BING_API_KEY")
            if not api_key:
                return {"success": False, "error": "Bing API key not available"}
            
            url = "https://api.bing.microsoft.com/v7.0/search"
            headers = {"Ocp-Apim-Subscription-Key": api_key}
            params = {"q": query, "count": max_results}
            
            response = self.session.get(url, headers=headers, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            results = []
            for item in data.get('webPages', {}).get('value', [])[:max_results]:
                results.append({
                    'title': item.get('name', ''),
                    'url': item.get('url', ''),
                    'snippet': item.get('snippet', '')[:200]
                })
            
            return {
                "success": True,
                "results": results,
                "urls": [r['url'] for r in results],
                "source": "bing_api"
            }
            
        except Exception as e:
            return {"success": False, "error": f"Bing API failed: {e}"}
    
    def smart_filter_results(self, query: str, results: List[Dict], max_results: int = 5) -> List[Dict]:
        """Use Llama3 to intelligently filter and rank results."""
        if not OLLAMA_AVAILABLE or len(results) <= max_results:
            return results[:max_results]
        
        try:
            # Prepare results for AI analysis
            results_text = "\n".join([
                f"{i+1}. {r['title']} - {r['url']}\n   {r.get('snippet', '')[:150]}"
                for i, r in enumerate(results)
            ])
            
            prompt = f"""You are a search result analyzer. Given this search query: "{query}"

And these search results:
{results_text}

Select the top {max_results} most relevant results. Return ONLY the numbers (1, 2, 3, etc.) separated by commas, nothing else.

Example: 1, 3, 5, 7, 9"""
            
            # Use Llama3 for decision making
            response = ollama.chat(
                model=OLLAMA_MODEL,
                messages=[
                    {
                        "role": "system", 
                        "content": "You are a search result analyzer. Analyze search results and return only the most relevant ones by their numbers."
                    },
                    {"role": "user", "content": prompt}
                ]
            )
            
            selected_indices = []
            
            # Parse the response
            if response and 'message' in response and 'content' in response['message']:
                response_text = response['message']['content'].strip()
                try:
                    # Extract numbers from the response
                    import re
                    numbers = re.findall(r'\d+', response_text)
                    selected_indices = [int(x) - 1 for x in numbers if x.isdigit() and 1 <= int(x) <= len(results)]
                except:
                    selected_indices = list(range(min(max_results, len(results))))
            else:
                selected_indices = list(range(min(max_results, len(results))))
            
            # Return selected results
            filtered_results = []
            for idx in selected_indices:
                if 0 <= idx < len(results):
                    filtered_results.append(results[idx])
            
            return filtered_results[:max_results] if filtered_results else results[:max_results]
            
        except Exception as e:
            print(f"WARNING: Llama3 filtering failed: {e}")
            return results[:max_results]
    
    def get_page_content(self, url: str, max_length: int = 2000) -> Dict[str, Any]:
        """Quickly extract content from a webpage."""
        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            
            # Get text content
            text = soup.get_text()
            
            # Clean up text
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text = ' '.join(chunk for chunk in chunks if chunk)
            
            # Get title
            title = soup.title.string if soup.title else url
            
            return {
                "success": True,
                "title": title,
                "content": text[:max_length],
                "url": url,
                "length": len(text)
            }
            
        except Exception as e:
            return {"success": False, "error": f"Failed to get content: {e}"}
    
    def generate_comprehensive_summary(self, query: str, extracted_contents: List[Dict]) -> str:
        """Generate a comprehensive summary from multiple extracted contents using Llama3."""
        try:
            if not extracted_contents:
                return "No content available for summarization."
            
            # Prepare content for AI analysis
            content_text = ""
            for i, content in enumerate(extracted_contents, 1):
                content_text += f"\n--- Source {i}: {content['title']} ---\n"
                content_text += f"URL: {content['url']}\n"
                content_text += f"Content: {content['content'][:2000]}...\n"  # Limit content length
            
            # Use Llama3 to generate comprehensive summary
            if OLLAMA_AVAILABLE:
                try:
                    prompt = f"""
Based on the following search query and extracted content from multiple websites, provide a comprehensive summary that answers the user's question.

Query: "{query}"

Content from multiple sources:
{content_text}

Please provide:
1. A clear answer to the user's query
2. Key information from each source
3. Important details and facts
4. Any relevant insights or connections

Keep the summary informative but concise (300-500 words).
"""
                    
                    response = ollama.chat(
                        model=OLLAMA_MODEL,
                        messages=[{
                            'role': 'user',
                            'content': prompt
                        }]
                    )
                    
                    return response['message']['content']
                    
                except Exception as e:
                    print(f"WARNING: Llama3 summary failed: {e}")
            
            # Fallback: Simple summary
            summary_parts = [f"Based on the search for '{query}', here's what I found:"]
            
            for i, content in enumerate(extracted_contents, 1):
                summary_parts.append(f"\n{i}. {content['title']}:")
                summary_parts.append(f"   {content['content'][:300]}...")
            
            return "\n".join(summary_parts)
            
        except Exception as e:
            return f"Could not generate comprehensive summary: {e}"

    def search_fallback(self, query: str, max_results: int = 5) -> Dict[str, Any]:
        """Fallback search using simple web search approach."""
        try:
            # Create some basic results based on common patterns
            results = []
            
            # Add Wikipedia as a fallback
            wiki_url = f"https://en.wikipedia.org/wiki/{query.replace(' ', '_')}"
            results.append({
                'title': f"Wikipedia: {query}",
                'url': wiki_url,
                'snippet': f"Wikipedia article about {query}"
            })
            
            # Add DuckDuckGo search as fallback
            ddg_url = f"https://duckduckgo.com/?q={quote(query)}"
            results.append({
                'title': f"DuckDuckGo Search: {query}",
                'url': ddg_url,
                'snippet': f"Search results for {query} on DuckDuckGo"
            })
            
            # Add Google search as fallback
            google_url = f"https://www.google.com/search?q={quote(query)}"
            results.append({
                'title': f"Google Search: {query}",
                'url': google_url,
                'snippet': f"Search results for {query} on Google"
            })
            
            return {
                "success": True,
                "results": results[:max_results],
                "urls": [r['url'] for r in results[:max_results]],
                "source": "fallback"
            }
            
        except Exception as e:
            return {"success": False, "error": f"Fallback search failed: {e}"}

    def intelligent_search(self, query: str, max_results: int = 5) -> Dict[str, Any]:
        """Perform intelligent search using multiple sources and AI filtering."""
        print(f"[SEARCH] Efficient search for: {query}")
        
        all_results = []
        sources_used = []
        
        # Try DuckDuckGo API first (fastest)
        print("[SEARCH] Trying DuckDuckGo API...")
        ddg_result = self.search_duckduckgo_api(query, max_results * 2)
        if ddg_result["success"] and ddg_result["results"]:
            all_results.extend(ddg_result["results"])
            sources_used.append("DuckDuckGo API")
            print(f"SUCCESS: DuckDuckGo: {len(ddg_result['results'])} results")
        
        # Try DuckDuckGo HTML if we need more results
        if len(all_results) < max_results:
            print("[SEARCH] Trying DuckDuckGo HTML...")
            ddg_html_result = self.search_duckduckgo_html(query, max_results * 2)
            if ddg_html_result["success"] and ddg_html_result["results"]:
                all_results.extend(ddg_html_result["results"])
                sources_used.append("DuckDuckGo HTML")
                print(f"SUCCESS: DuckDuckGo HTML: {len(ddg_html_result['results'])} results")
        
        # Try Bing API if available and we need more results
        if len(all_results) < max_results:
            print("[SEARCH] Trying Bing API...")
            bing_result = self.search_bing_api(query, max_results * 2)
            if bing_result["success"] and bing_result["results"]:
                all_results.extend(bing_result["results"])
                sources_used.append("Bing API")
                print(f"SUCCESS: Bing: {len(bing_result['results'])} results")
        
        # Use fallback if no results found
        if not all_results:
            from utils.loading import print_loading_dots
            print_loading_dots("Using fallback search...")
            fallback_result = self.search_fallback(query, max_results)
            if fallback_result["success"]:
                all_results.extend(fallback_result["results"])
                sources_used.append("Fallback")
                print(f"SUCCESS: Fallback: {len(fallback_result['results'])} results")
        
        if not all_results:
            return {
                "success": False,
                "error": "All search methods failed",
                "sources_tried": sources_used
            }
        
        # Remove duplicates based on URL
        seen_urls = set()
        unique_results = []
        for result in all_results:
            if result['url'] not in seen_urls and result['url']:
                seen_urls.add(result['url'])
                unique_results.append(result)
        
        print(f"[INFO] Total unique results: {len(unique_results)}")
        
        # Use Llama3 to filter and rank results if we have Ollama available
        if len(unique_results) > max_results and OLLAMA_AVAILABLE:
            print("[AI] Using Llama3 to filter results...")
            filtered_results = self.smart_filter_results(query, unique_results, max_results)
        else:
            filtered_results = unique_results[:max_results]
        
        print(f"SUCCESS: Final results: {len(filtered_results)} from {', '.join(sources_used)}")
        
        return {
            "success": True,
            "results": filtered_results,
            "urls": [r['url'] for r in filtered_results],
            "sources_used": sources_used,
            "total_found": len(unique_results)
        }
    
    def search_and_analyze(self, query: str, max_results: int = 3) -> str:
        """Complete search and analysis workflow."""
        try:
            # Perform intelligent search
            search_result = self.intelligent_search(query, max_results)
            
            if not search_result["success"]:
                return f"ERROR: Search failed: {search_result['error']}"
            
            results = search_result["results"]
            if not results:
                return f"ERROR: No results found for: {query}"
            
            # Analyze top results
            analysis_parts = []
            analysis_parts.append(f"**Search Results for: {query}**")
            analysis_parts.append(f"Found {len(results)} results from {', '.join(search_result['sources_used'])}")
            analysis_parts.append("")
            
            for i, result in enumerate(results, 1):
                analysis_parts.append(f"**{i}. {result['title']}**")
                analysis_parts.append(f"Link: {result['url']}")
                if result.get('snippet'):
                    analysis_parts.append(f"Snippet: {result['snippet']}")
                analysis_parts.append("")
            
            # Extract content from multiple top results (up to 3)
            extracted_contents = []
            analysis_parts.append("---")
            analysis_parts.append("**Detailed Content Analysis:**")
            analysis_parts.append("")
            
            for i, result in enumerate(results[:3], 1):
                print(f"Extracting content from {i}: {result['url']}")
                content_result = self.get_page_content(result['url'])
                
                if content_result["success"]:
                    content = content_result["content"]
                    title = content_result["title"]
                    
                    # Store for comprehensive summary
                    extracted_contents.append({
                        'title': title,
                        'url': result['url'],
                        'content': content,
                        'snippet': result.get('snippet', '')
                    })
                    
                    analysis_parts.append(f"**{i}. {title}**")
                    analysis_parts.append(f"Link: {result['url']}")
                    analysis_parts.append("")
                    analysis_parts.append(content[:1000] + "..." if len(content) > 1000 else content)
                    analysis_parts.append("")
                else:
                    analysis_parts.append(f"WARNING: Could not extract content from {result['title']}")
                    analysis_parts.append("")
            
            # Generate comprehensive summary from all extracted content
            if extracted_contents:
                analysis_parts.append("---")
                analysis_parts.append("**Comprehensive Summary:**")
                comprehensive_summary = self.generate_comprehensive_summary(query, extracted_contents)
                analysis_parts.append(comprehensive_summary)
            else:
                analysis_parts.append("---")
                analysis_parts.append("WARNING: Could not extract content from any sources")
            
            return "\n".join(analysis_parts)
            
        except Exception as e:
            return f"ERROR: Search and analysis failed: {e}"


def efficient_web_search(query: str) -> str:
    """Main entry point for efficient web search."""
    searcher = EfficientSearch()
    result = searcher.search_and_analyze(query)
    
    # Auto-generate and speak summary
    try:
        from .search import generate_and_speak_summary
        generate_and_speak_summary(query, result)
    except Exception as e:
        print(f"WARNING: Could not generate auto-summary: {e}")
    
    return result


def create_efficient_search_readme(query: str, result: str) -> str:
    """Create a README for efficient search results."""
    try:
        from datetime import datetime
        
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        safe_query = "".join(c for c in query if c.isalnum() or c in (' ', '-', '_')).rstrip()
        safe_query = safe_query.replace(' ', '_').lower()
        filename = f"efficient_search_{safe_query}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        
        readme_content = f"""# Efficient Search Results: {query}

**Generated:** {timestamp}  
**Query:** {query}  
**Search Type:** Efficient Multi-Source Search

---

## Search Results

{result}

---

## Performance Features

- **Multi-Source Search**: DuckDuckGo API, Google SERP, Bing API
- **Llama3-Powered Filtering**: Smart result ranking and selection using Llama3
- **Fast Response**: Optimized for speed and reliability
- **Minimal Overhead**: Direct API calls, no heavy browser automation

---

*Generated by Agentic Vision Efficient Search System*  
**Timestamp:** {timestamp}
"""
        
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(readme_content)
        
        print(f"Efficient search README saved: {filename}")
        return filename
        
    except Exception as e:
        print(f"WARNING: Could not create efficient search README: {e}")
        return ""
