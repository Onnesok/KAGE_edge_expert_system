import re
import requests


def http_get(url: str) -> str:
	"""Fetch a web page via HTTP GET and return text content (truncated)."""
	if not re.match(r"^https?://", url):
		return "Error: Only http(s) URLs are allowed"
	try:
		response = requests.get(url, timeout=10)
		response.raise_for_status()
		content = response.text[:3000]
		return f"HTTP {response.status_code} - {len(content)} chars:\n{content}"
	except Exception as e:
		return f"HTTP error: {e}"


