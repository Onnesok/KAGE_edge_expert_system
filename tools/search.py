import re
from typing import List

import requests

from .browser import playwright_navigate, playwright_snapshot
from .fs import write_text_file


def _check_internet_connectivity() -> bool:
	"""Check if internet connectivity is available."""
	try:
		import socket
		socket.create_connection(("8.8.8.8", 53), timeout=3)
		return True
	except OSError:
		return False

def _offline_search_fallback(query: str) -> str:
	"""Provide offline search fallback when internet is not available."""
	return f""" Offline Search Results for: {query}

 **No Internet Connection Detected**

Since you don't have internet connectivity, I cannot perform web searches. However, I can help you with:

📚 **Local Knowledge:**
- General information about {query}
- Basic explanations and concepts
- Suggestions for offline research

**Suggestions:**
1. Check your internet connection
2. Try using a different network
3. Use offline resources like local files or documentation
4. Ask me specific questions that don't require web search

**Technical Note:**
The MCP Chromium instance is being blocked due to network connectivity issues. This is a common issue when:
- No internet connection is available
- Firewall is blocking browser automation
- Network proxy settings are interfering

Would you like me to help you with something else that doesn't require internet access?"""

def generate_and_speak_summary(query: str, result_text: str) -> None:
	"""Generate and speak a summary of search results."""
	try:
		print(f" Generating summary for: {query}")
		
		# Extract key information from results
		lines = result_text.split('\n')
		summary_parts = []
		
		# Add query context
		summary_parts.append(f"Search completed for: {query}")
		
		# Count results
		result_count = 0
		key_findings = []
		
		for line in lines:
			line = line.strip()
			if line.startswith('**') and line.endswith('**'):
				# This is a result title
				result_count += 1
				title = line.replace('**', '').strip()
				if title and not title.startswith('Search Results for'):
					key_findings.append(title)
			elif line.startswith('📝') and len(line) > 10:
				# This is a snippet
				snippet = line.replace('📝', '').strip()
				if snippet and len(snippet) > 20:
					key_findings.append(snippet[:100] + "..." if len(snippet) > 100 else snippet)
		
		# Build summary
		if result_count > 0:
			summary_parts.append(f"Found {result_count} relevant results")
			if key_findings:
				summary_parts.append("Key findings include:")
				for finding in key_findings[:3]:  # Top 3 findings
					summary_parts.append(f"- {finding}")
		else:
			summary_parts.append("No specific results found")
		
		# Create final summary
		summary = ". ".join(summary_parts) + "."
		print(f" Generated summary: {summary}")
		
		# Speak the summary
		try:
			from .voice import speak_text, get_default_voice_provider
			print(" Speaking summary...")
			provider = get_default_voice_provider()
			speak_text(summary, provider=provider)
			print("SUCCESS: Summary spoken successfully")
		except Exception as e:
			print(f" Could not speak summary: {e}")
			print(f" Summary: {summary}")
			
	except Exception as e:
		print(f" Could not generate summary: {e}")
		# Fallback: speak basic info
		try:
			from .voice import speak_text, get_default_voice_provider
			provider = get_default_voice_provider()
			speak_text(f"Search completed for {query}", provider=provider)
		except:
			pass


def web_search(query: str) -> str:
	"""Efficient web search — ddgs library + optional Botasaurus page fetch."""
	try:
		import sys
		from pathlib import Path
		api_dir = Path(__file__).resolve().parents[1] / "kage-api"
		if str(api_dir) not in sys.path:
			sys.path.insert(0, str(api_dir))
		from services.search_service import search_web_comprehensive
		return search_web_comprehensive(query)
	except Exception as primary_err:
		print(f"[SEARCH] Standard search failed, using legacy fallbacks: {primary_err}")

	return _legacy_web_search(query)


def _legacy_web_search(query: str) -> str:
	"""Legacy multi-fallback search (browser automation, DuckDuckGo API, etc.)."""
	
	# Track if we switched away from Mochi to reconnect later
	was_on_mochi = False
	try:
		from utils.wifi_manager import get_wifi_manager
		manager = get_wifi_manager()
		current_network = manager.get_current_wifi_network()
		if current_network == manager.mochi_ssid:
			was_on_mochi = True
	except:
		pass
	
	# Switch to regular WiFi for internet access and wait for connectivity
	wifi_switched = False
	try:
		from config import ENABLE_WIFI_AUTO_SWITCH, REGULAR_WIFI_SSID
		if ENABLE_WIFI_AUTO_SWITCH:
			from utils.wifi_manager import switch_to_internet_wifi
			wifi_switched = switch_to_internet_wifi(
				REGULAR_WIFI_SSID if REGULAR_WIFI_SSID else None,
				wait_for_internet=True  # Wait for internet before proceeding
			)
			if not wifi_switched:
				print("[WARNING] Could not establish internet connection after WiFi switch")
	except Exception as e:
		print(f"[WARNING] WiFi switch warning: {e}")
	
	# Verify internet connectivity (with retry if we just switched)
	import time
	if wifi_switched:
		# Already verified during switch, but double-check
		time.sleep(2)
	
	if not _check_internet_connectivity():
		# Give it one more chance after a short wait
		time.sleep(3)
		if not _check_internet_connectivity():
			# Reconnect to Mochi even if offline
			if was_on_mochi:
				try:
					from config import ENABLE_WIFI_AUTO_SWITCH
					if ENABLE_WIFI_AUTO_SWITCH:
						from utils.wifi_manager import reconnect_to_mochi
						print("\n[INFO] Reconnecting to Mochi network...")
						reconnect_to_mochi()
				except Exception as e:
					print(f"[WARNING] Could not reconnect to Mochi: {e}")
			return _offline_search_fallback(query)
	
	try:
		# Try efficient search first (fastest and most reliable)
		from .efficient_search import efficient_web_search, create_efficient_search_readme
		print(f"⚡ Using efficient search for: {query}")
		result = efficient_web_search(query)
		
		# If efficient search worked, return the result
		if result and "[X]" not in result and "failed" not in result.lower():
			# Create an efficient search README
			create_efficient_search_readme(query, result)
			# Reconnect to Mochi if needed
			if was_on_mochi:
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
		print(f" Efficient search failed: {e}")
	
	# Fallback to real browser search (bypasses MCP Chromium blocking)
	try:
		from .real_browser import real_web_search
		from utils.loading import print_loading_dots
		print_loading_dots(f"Falling back to real browser search for: {query}")
		print("  A browser window should open now!")
		result = real_web_search(query)
		
		# If real browser search worked, return the result
		if result and "[X]" not in result and "failed" not in result.lower():
			# Create a simple README for the search
			create_simple_search_readme(query, result)
			# Reconnect to Mochi if needed
			if was_on_mochi:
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
		print(f" Real browser search failed: {e}")
	
	# Fallback to real browser search (bypasses MCP completely)
	try:
		from .real_browser import real_web_search
		from utils.loading import print_loading_dots
		print_loading_dots(f"Falling back to real browser search for: {query}")
		result = real_web_search(query)
		
		# If real browser search worked, return the result
		if result and "[X]" not in result and "failed" not in result.lower():
			# Create a simple README for the search
			create_simple_search_readme(query, result)
			# Reconnect to Mochi if needed
			if was_on_mochi:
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
		print(f" Real browser search failed: {e}")
	
	# Fallback to simple browser search (uses your browser control server)
	try:
		from .simple_browser import simple_browser_search
		from utils.loading import print_loading_dots
		print_loading_dots(f"Falling back to simple browser search for: {query}")
		result = simple_browser_search(query)
		
		# If simple browser search worked, return the result
		if result and "[X]" not in result and "failed" not in result.lower():
			# Create a simple README for the search
			create_simple_search_readme(query, result)
			return result
		
	except Exception as e:
		print(f" Simple browser search failed: {e}")
	
	# Final fallback: Basic DuckDuckGo API (bypasses all browser automation)
	try:
		api_url = "https://api.duckduckgo.com/"
		params = {"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"}
		response = requests.get(api_url, params=params, timeout=5)
		response.raise_for_status()
		data = response.json()
		
		results = []
		
		# Add abstract if available
		if data.get("Abstract"):
			results.append(f"Summary: {data['Abstract']}")
			if data.get("AbstractURL"):
				results.append(f"Source: {data['AbstractURL']}")
		
		# Add direct results
		if data.get("Results"):
			results.append("\nSearch Results:")
			for result in data["Results"][:5]:
				if result.get("Text") and result.get("FirstURL"):
					results.append(f"- {result['Text'][:100]}...")
					results.append(f"  URL: {result['FirstURL']}")
		
		# Add related topics
		if data.get("RelatedTopics"):
			results.append("\nRelated Topics:")
			for topic in data["RelatedTopics"][:3]:
				if isinstance(topic, dict) and topic.get("Text"):
					results.append(f"- {topic['Text'][:100]}...")
		
		if results:
			result_text = f"Search results for '{query}':\n\n" + "\n".join(results)
			# Auto-generate and speak summary
			generate_and_speak_summary(query, result_text)
			# Reconnect to Mochi if needed
			if was_on_mochi:
				try:
					from config import ENABLE_WIFI_AUTO_SWITCH
					if ENABLE_WIFI_AUTO_SWITCH:
						from utils.wifi_manager import reconnect_to_mochi
						print("\n[INFO] Reconnecting to Mochi network after search...")
						reconnect_to_mochi()
				except Exception as e:
					print(f"[WARNING] Could not reconnect to Mochi: {e}")
			return result_text
		else:
			no_results = f"No results found for '{query}'"
			# Auto-generate and speak summary even for no results
			generate_and_speak_summary(query, no_results)
			# Reconnect to Mochi if needed
			if was_on_mochi:
				try:
					from config import ENABLE_WIFI_AUTO_SWITCH
					if ENABLE_WIFI_AUTO_SWITCH:
						from utils.wifi_manager import reconnect_to_mochi
						print("\n[INFO] Reconnecting to Mochi network after search...")
						reconnect_to_mochi()
				except Exception as e:
					print(f"[WARNING] Could not reconnect to Mochi: {e}")
			return no_results
			
	except Exception as e:
		error_msg = f"Search failed: {e}"
		print(f"DuckDuckGo API failed: {e}")
		# Auto-generate and speak summary for errors too
		generate_and_speak_summary(query, error_msg)
		# Reconnect to Mochi even on error
		if was_on_mochi:
			try:
				from config import ENABLE_WIFI_AUTO_SWITCH
				if ENABLE_WIFI_AUTO_SWITCH:
					from utils.wifi_manager import reconnect_to_mochi
					print("\n[INFO] Reconnecting to Mochi network after search...")
					reconnect_to_mochi()
			except Exception as e2:
				print(f"[WARNING] Could not reconnect to Mochi: {e2}")
		return error_msg


def create_simple_search_readme(query: str, result: str) -> str:
	"""Create a simple README file for search results."""
	try:
		from datetime import datetime
		
		# Get current timestamp
		timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
		
		# Create filename
		safe_query = "".join(c for c in query if c.isalnum() or c in (' ', '-', '_')).rstrip()
		safe_query = safe_query.replace(' ', '_').lower()
		filename = f"search_results_{safe_query}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
		
		# Create README content
		readme_content = f"""# Search Results: {query}

**Generated:** {timestamp}  
**Query:** {query}

---

##  Search Results

{result}

---

##  Summary

This document contains the search results for "{query}" generated by the Agentic Vision AI Search System.

**Generated on:** {timestamp}  
**Search Query:** {query}

---

*This document was automatically generated by the Agentic Vision AI Search System.*
"""
		
		# Save to file
		with open(filename, 'w', encoding='utf-8') as f:
			f.write(readme_content)
		
		print(f" README saved: {filename}")
		return filename
		
	except Exception as e:
		print(f" Could not create README: {e}")
		return ""


def search_list_links(query: str, max_links: int = 100) -> str:
	"""Parse Google SERP HTML and return up to max_links website URLs."""
	try:
		from bs4 import BeautifulSoup  # type: ignore
		from urllib.parse import unquote
		import time
		
		headers = {
			"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36",
			"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
			"Accept-Language": "en-US,en;q=0.5",
			"Accept-Encoding": "gzip, deflate",
			"DNT": "1",
			"Connection": "keep-alive",
			"Upgrade-Insecure-Requests": "1",
		}
		candidates: List[str] = []
		seen: set[str] = set()
		
		for start in range(0, max_links, 10):
			g_url = f"https://www.google.com/search?q={requests.utils.quote(query)}&hl=en&num=10&start={start}"
			print(f" Fetching: {g_url}")
			
			try:
				gr = requests.get(g_url, headers=headers, timeout=15)
				if not gr.ok:
					print(f"ERROR: HTTP {gr.status_code} for {g_url}")
					break
				
				soup = BeautifulSoup(gr.text, "html.parser")
				new_links = 0
				
				# Try multiple selectors for different Google layouts
				selectors = [
					'div.yuRUbf > a[href]',  # Standard search results
					'div.g a[href]',  # General search results
					'a[jsname][href]',  # JavaScript links
					'a[href^="/url?q="]',  # Redirect URLs
					'h3 + div a[href]',  # Alternative layout
					'div[data-ved] a[href]',  # Google's data attributes
				]
				
				for selector in selectors:
					for a in soup.select(selector):
						href = a.get("href")
						if not href:
							continue
							
						# Handle different URL formats
						if href.startswith("/url?q="):
							url = unquote(href.split("/url?q=")[1].split("&")[0])
						elif href.startswith("/search?"):
							continue  # Skip internal Google search links
						elif href.startswith("http"):
							url = href
						else:
							continue
							
						# Filter URLs
						if (url.startswith("http") and 
							"google." not in url and 
							"youtube.com" not in url and
							"facebook.com" not in url and
							"twitter.com" not in url and
							"instagram.com" not in url and
							"linkedin.com" not in url and
							len(url) > 15 and
							url not in seen):
							candidates.append(url)
							seen.add(url)
							new_links += 1
							print(f"SUCCESS: Found: {url}")
							
						if len(candidates) >= max_links:
							break
					
					if len(candidates) >= max_links:
						break
				
				print(f"[INFO] Found {new_links} new links on page {start//10 + 1}")
				
				if new_links == 0:
					print("ERROR: No new links found, stopping")
					break
				if len(candidates) >= max_links:
					break
					
				# Small delay to be respectful
				time.sleep(1)
				
			except requests.RequestException as e:
				print(f"ERROR: Request error: {e}")
				break
			except Exception as e:
				print(f"ERROR: Parsing error: {e}")
				break
		
		if not candidates:
			return f"No links parsed for query: {query}"
			
		print(f"[RESULT] Total unique links found: {len(candidates)}")
		listing = "\n".join(f"{i+1}. {u}" for i, u in enumerate(candidates))
		
		try:
			write_text_file("result.md", f"# Google Links for: {query}\n\n" + listing + "\n")
		except Exception:
			pass
		return listing
		
	except Exception as e:
		return f"Error listing links: {e}"


