import json
import re
import subprocess
import os
import requests
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def open_browser(url: str) -> str:
	"""Open the default web browser to the specified URL immediately."""
	try:
		import webbrowser
		if not re.match(r"^https?://", url):
			url = "https://" + url
		ok = webbrowser.open(url, new=2)
		return f"Opened browser to {url}" if ok else f"Attempted to open browser to {url}"
	except Exception as e:
		return f"Error opening browser: {e}"


def _mcp_unavailable() -> bool:
	# Check if local MCP server is available
	try:
		response = requests.get("http://127.0.0.1:5000/health", timeout=5)
		return response.status_code != 200
	except Exception:
		return True


def playwright_navigate(url: str) -> str:
	"""Navigate to a URL using local MCP server."""
	if _mcp_unavailable():
		return (
			"Legacy Flask browser (:5000) is not running. "
			"Use mcp__playwright__browser_navigate from the Playwright MCP instead."
		)
	try:
		# Use local MCP server instead of external MCP
		response = requests.post("http://127.0.0.1:5000/open_url", 
								json={"url": url}, timeout=30)
		if response.status_code == 200:
			return f"Successfully navigated to {url} using local MCP server"
		else:
			print(f"Warning: Local MCP failed: {response.text}")
			return f"Local MCP navigation failed, falling back to system browser: {open_browser(url)}"
	except Exception as e:
		print(f"Warning: Local MCP error: {e}")
		return f"Local MCP navigation error, using system browser: {open_browser(url)}"


def playwright_snapshot() -> str:
	"""Take a snapshot of the current page using local MCP server."""
	if _mcp_unavailable():
		return (
			"Legacy Flask browser (:5000) is not running. "
			"Use mcp__playwright__browser_snapshot from the Playwright MCP instead."
		)
	try:
		# Get page content from local MCP server
		response = requests.get("http://127.0.0.1:5000/content", timeout=30)
		if response.status_code == 200:
			content = response.text
			return f"Page snapshot taken: {content[:500]}..." if len(content) > 500 else f"Page snapshot taken: {content}"
		else:
			print(f"Warning: Local MCP snapshot failed: {response.text}")
			return f"Failed to take snapshot: {response.text}"
	except Exception as e:
		print(f"Warning: Local MCP snapshot error: {e}")
		return f"Local MCP snapshot error: {e}"


def playwright_click(element_description: str) -> str:
	"""Click on an element using local MCP server."""
	if _mcp_unavailable():
		return (
			"Legacy Flask browser (:5000) is not running. "
			"Use mcp__playwright__browser_* tools instead."
		)
	try:
		# Use local MCP server for clicking
		response = requests.post("http://127.0.0.1:5000/click", 
								json={"selector": element_description}, timeout=30)
		if response.status_code == 200:
			return f"Successfully clicked on: {element_description}"
		else:
			print(f"Warning: Local MCP click failed: {response.text}")
			return f"Failed to click on {element_description}: {response.text}"
	except Exception as e:
		print(f"Warning: Local MCP click error: {e}")
		return f"Local MCP click error: {e}"


def playwright_type(text: str, element_description: str = "input field") -> str:
	"""Type text into an element using local MCP server."""
	if _mcp_unavailable():
		return (
			"Legacy Flask browser (:5000) is not running. "
			"Use mcp__playwright__browser_* tools instead."
		)
	try:
		# Use local MCP server for typing
		response = requests.post("http://127.0.0.1:5000/type", 
								json={"selector": element_description, "text": text}, timeout=30)
		if response.status_code == 200:
			return f"Successfully typed '{text}' into {element_description}"
		else:
			print(f"Warning: Local MCP type failed: {response.text}")
			return f"Failed to type into {element_description}: {response.text}"
	except Exception as e:
		print(f"Warning: Local MCP type error: {e}")
		return f"Local MCP type error: {e}"


def playwright_press_key(key: str) -> str:
	"""Press a key using local MCP server."""
	if _mcp_unavailable():
		return (
			"Legacy Flask browser (:5000) is not running. "
			"Use mcp__playwright__browser_* tools instead."
		)
	try:
		response = requests.post("http://127.0.0.1:5000/press_key", 
								json={"key": key}, timeout=30)
		if response.status_code == 200:
			return f"Successfully pressed key: {key}"
		else:
			print(f"Warning: Local MCP press_key failed: {response.text}")
			return f"Failed to press key {key}: {response.text}"
	except Exception as e:
		print(f"Warning: Local MCP press_key error: {e}")
		return f"Local MCP press_key error: {e}"


def playwright_goto_url(url: str) -> str:
	"""Navigate to a URL in the current page using local MCP server."""
	if _mcp_unavailable():
		return (
			"Legacy Flask browser (:5000) is not running. "
			"Use mcp__playwright__browser_* tools instead."
		)
	try:
		response = requests.post("http://127.0.0.1:5000/goto_url", 
								json={"url": url}, timeout=30)
		if response.status_code == 200:
			return f"Successfully navigated to {url} using local MCP server"
		else:
			print(f"Warning: Local MCP goto_url failed: {response.text}")
			return f"Failed to navigate to {url}: {response.text}"
	except Exception as e:
		print(f"Warning: Local MCP goto_url error: {e}")
		return f"Local MCP goto_url error: {e}"


def playwright_close() -> str:
	"""Close the browser using local MCP server."""
	if _mcp_unavailable():
		return (
			"Legacy Flask browser (:5000) is not running. "
			"Use mcp__playwright__browser_* tools instead."
		)
	try:
		response = requests.post("http://127.0.0.1:5000/close", timeout=30)
		if response.status_code == 200:
			return "Successfully closed browser using local MCP server"
		else:
			print(f"Warning: Local MCP close failed: {response.text}")
			return f"Failed to close browser: {response.text}"
	except Exception as e:
		print(f"Warning: Local MCP close error: {e}")
		return f"Local MCP close error: {e}"


def playwright_screenshot() -> str:
	"""Take a screenshot using local MCP server."""
	if _mcp_unavailable():
		return (
			"Legacy Flask browser (:5000) is not running. "
			"Use mcp__playwright__browser_* tools instead."
		)
	try:
		response = requests.get("http://127.0.0.1:5000/screenshot", timeout=30)
		if response.status_code == 200:
			return "Successfully took screenshot using local MCP server"
		else:
			print(f"Warning: Local MCP screenshot failed: {response.text}")
			return f"Failed to take screenshot: {response.text}"
	except Exception as e:
		print(f"Warning: Local MCP screenshot error: {e}")
		return f"Local MCP screenshot error: {e}"


