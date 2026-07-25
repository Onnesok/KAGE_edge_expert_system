from typing import List, Dict

import requests

from tools.search import search_list_links
from tools.browser import playwright_snapshot
from tools.net import http_get
from tools.fs import write_text_file as write_file


def research_google_iterative(
	query: str,
	target_keyword: str | None = None,
	max_steps: int = 5,
	use_snapshots: bool = True,
	write_result: bool = True,
	result_filename: str = "result.md",
) -> str:
	"""Iteratively search and navigate results until target is found."""
	try:
		if target_keyword is None:
			target_keyword = query
		# Seed candidates via DuckDuckGo API
		api_url = "https://api.duckduckgo.com/"
		params = {"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"}
		r = requests.get(api_url, params=params, timeout=10)
		r.raise_for_status()
		data = r.json()
		candidates: List[str] = []
		if data.get("AbstractURL"):
			candidates.append(data["AbstractURL"])
		for t in data.get("RelatedTopics", [])[:10]:
			if isinstance(t, dict) and t.get("FirstURL"):
				candidates.append(t["FirstURL"])
		if not candidates:
			# Fallback to parsing Google SERP
			links_listing = search_list_links(query, max_links=20)
			if isinstance(links_listing, str):
				for line in links_listing.splitlines():
					if ". " in line:
						url = line.split(". ", 1)[1].strip()
						candidates.append(url)
		checked: List[str] = []
		visit_summaries: List[Dict[str, str | bool | int]] = []
		from .summarize import summarize_text_with_ollama
		for i, url in enumerate(candidates[:max_steps], start=1):
			page = http_get(url)
			snap_excerpt = None
			if use_snapshots:
				try:
					snap = playwright_snapshot()
					snap_excerpt = str(snap)[:800]
				except Exception:
					snap_excerpt = None
			checked.append(url)
			page_text = page if isinstance(page, str) else str(page)
			try:
				from bs4 import BeautifulSoup  # type: ignore
				soup = BeautifulSoup(page_text, 'html.parser')
				texts = []
				title = soup.title.string.strip() if soup.title and soup.title.string else ""
				if title:
					texts.append(title)
				desc = soup.find('meta', attrs={'name': 'description'})
				if desc and desc.get('content'):
					texts.append(desc['content'])
				for tag in soup.select('h1, h2'):
					t = tag.get_text(separator=' ', strip=True)
					if t:
						texts.append(t)
				main_text = soup.get_text(separator=' ', strip=True)
				if main_text:
					texts.append(main_text[:8000])
				combined_text = '\n'.join(texts)
			except Exception:
				combined_text = page_text
			haystack = combined_text
			if snap_excerpt:
				haystack += "\n" + snap_excerpt
			matched = target_keyword.lower() in haystack.lower()
			summary = summarize_text_with_ollama(combined_text, query)
			visit_summaries.append({"step": i, "url": url, "matched": matched, "summary": summary})
			if matched:
				from tools.voice import speak_text_async as announce, get_default_voice_provider
				provider = get_default_voice_provider()
				announce(f"Found {target_keyword}", provider=provider)
		def _is_search_url(u: str) -> bool:
			low = u.lower()
			return ("google." in low) or ("duckduckgo." in low) or ("bing.com" in low) or ("yahoo." in low)
		chosen = next((v for v in visit_summaries if v["matched"] and not _is_search_url(v["url"])), None)
		if chosen is None:
			chosen = next((v for v in visit_summaries if v["matched"]), None)
		if chosen is not None:
			url = str(chosen["url"])
			summary = str(chosen["summary"])
			result_text = (
				f"Visited {len(visit_summaries)} pages. Best match at step {int(chosen['step'])}.\n"
				f"URL: {url}\n\nSummary:\n{summary}"
			)
			if write_result:
				md = (
					f"# Search Result (Aggregated)\n\n"
					f"- **Query**: {query}\n\n"
					f"- **Target**: {target_keyword}\n\n"
					f"- **Chosen URL**: {url}\n\n"
					f"## Chosen Summary\n\n{summary}\n\n"
					f"## All Visits\n\n" + "\n\n".join(
						f"### Step {v['step']}\nURL: {v['url']}\nMatched: {v['matched']}\n\n{v['summary']}" for v in visit_summaries
					)
				)
				try:
					write_file(result_filename, md)
				except Exception:
					pass
			return result_text
		summary = (
			f"Searched {len(checked)} results without confirming target '{target_keyword}'.\n"
			f"Checked:\n- " + "\n- ".join(checked)
		)
		if write_result:
			md = (
				f"# Search Result (Not Found)\n\n"
				f"- **Query**: {query}\n\n"
				f"- **Target**: {target_keyword}\n\n"
				f"## Checked URLs\n\n" + "\n".join(f"- {u}" for u in checked)
			)
			try:
				write_file(result_filename, md)
			except Exception:
				pass
		return summary
	except Exception as e:
		return f"Error in iterative research: {e}"


