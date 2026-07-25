import requests
import time
from bs4 import BeautifulSoup
from urllib.parse import urlparse, parse_qs, unquote
import os
from dotenv import load_dotenv
import google.generativeai as genai

load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=GEMINI_API_KEY)

BASE_URL = "http://127.0.0.1:5000"

# 1. Open a URL
def open_url(url):
    resp = requests.post(f"{BASE_URL}/open_url", json={"url": url})
    print("open_url:", resp.json())

# 2. Click an element
def click(selector):
    resp = requests.post(f"{BASE_URL}/click", json={"selector": selector})
    try:
        print(f"click ({selector}):", resp.json())
        return resp.json()
    except Exception:
        print(f"click ({selector}): (non-JSON response)", resp.text)
        return None

# 2b. Click if exists (for consent dialog)
def click_if_exists(selector):
    resp = requests.post(f"{BASE_URL}/click", json={"selector": selector})
    try:
        data = resp.json()
        print(f"click_if_exists ({selector}):", data)
        return data
    except Exception:
        print(f"click_if_exists ({selector}): (non-JSON response)", resp.text)
        return None

# 3. Type into an element
def type_text(selector, text):
    resp = requests.post(f"{BASE_URL}/type", json={"selector": selector, "text": text})
    try:
        print(f"type_text ({selector}):", resp.json())
        return resp.json()
    except Exception:
        print(f"type_text ({selector}): (non-JSON response)", resp.text)
        return None

# 4. Close the browser
def close():
    resp = requests.post(f"{BASE_URL}/close")
    print("close:", resp.json())

# 5. Scrape page content (new endpoint needed)
def get_content():
    resp = requests.get(f"{BASE_URL}/content")
    return resp.text

def get_screenshot():
    resp = requests.get(f"{BASE_URL}/screenshot")
    if resp.status_code == 200:
        with open("debug_screenshot.png", "wb") as f:
            f.write(resp.content)
        print("Screenshot saved as debug_screenshot.png")
    else:
        print("Failed to get screenshot")

def detect_language(html):
    if "বাংলা" in html or "ভাষা" in html:
        return "bengali"
    return "english"

def js_type(selector, text):
    resp = requests.post(f"{BASE_URL}/js_type", json={"selector": selector, "text": text})
    try:
        print(f"js_type ({selector}):", resp.json())
        return resp.json()
    except Exception:
        print(f"js_type ({selector}): (non-JSON response)", resp.text)
        return None

def js_submit(selector):
    resp = requests.post(f"{BASE_URL}/js_submit", json={"selector": selector})
    try:
        print(f"js_submit ({selector}):", resp.json())
        return resp.json()
    except Exception:
        print(f"js_submit ({selector}): (non-JSON response)", resp.text)
        return None

def print_iframes():
    resp = requests.get(f"{BASE_URL}/iframes")
    print("\n--- Iframes Info ---\n")
    print(resp.text)

# Add a function to press Enter after typing
def press_key(key):
    resp = requests.post(f"{BASE_URL}/press_key", json={"key": key})
    try:
        print(f"press_key ({key}):", resp.json())
        return resp.json()
    except Exception:
        print(f"press_key ({key}): (non-JSON response)", resp.text)
        return None

def goto_url(url):
    resp = requests.post(f"{BASE_URL}/goto_url", json={"url": url})
    try:
        print(f"goto_url ({url}):", resp.json())
        return resp.json()
    except Exception:
        print(f"goto_url ({url}): (non-JSON response)", resp.text)
        return None

def select_link_with_gemini(query, links):
    try:
        model = genai.GenerativeModel("gemini-2.0-flash")
        prompt = (
            f"You are a helpful assistant. Given the search query: '{query}', "
            "choose the most relevant link from the following list. "
            "Return ONLY the URL, nothing else.\n\n"
            "Links:\n"
        )
        for idx, (href, text) in enumerate(links):
            prompt += f"{idx+1}. {href} | {text[:60]}\n"
        response = model.generate_content(prompt)
        url = response.text.strip().split()[0]
        return url
    except Exception as e:
        print(f"[Gemini API error: {e}] Falling back to heuristic selection.")
        # Fallback: pick first link containing 'gra'
        for href, text in links:
            if href and ("gra" in href.lower() or "gra" in text.lower()):
                return href
        # If none, pick the first external link
        for href, text in links:
            if href and (href.startswith("http://") or href.startswith("https://")):
                return href
        return None

def generate_readme_from_content(page_text, query):
    model = genai.GenerativeModel("gemini-2.0-flash")
    prompt = (
        f"You are an expert technical writer. "
        f"Given the following web page content, generate a professional README.md file. "
        f"Summarize the main information, include any relevant sections, links, and a short description. "
        f"Query: {query}\n\n"
        f"Web page content:\n{page_text[:6000]}\n"  # Limit to 6k chars for free tier
    )
    response = model.generate_content(prompt)
    return response.text

if __name__ == "__main__":
    query = "who is gra sir bracu"
    open_url("https://duckduckgo.com")
    time.sleep(3)
    click("input[name='q']")
    type_text("input[name='q']", query + "\n")
    press_key("Enter")
    time.sleep(4)
    content = get_content()
    soup = BeautifulSoup(content, 'html.parser')
    all_links = soup.find_all('a')
    print("\n--- All <a> tags ---")
    external_links = []
    for idx, link in enumerate(all_links):
        href = link.get('href')
        text = link.get_text().strip()
        print(f"{idx}: {href} | {text[:60]}")
        if href and (href.startswith('http://') or href.startswith('https://')):
            external_links.append((href, text))
        elif href and href.startswith('/l/?'):
            parsed = urlparse(href)
            qs = parse_qs(parsed.query)
            uddg = qs.get('uddg', [None])[0]
            if uddg:
                external_links.append((unquote(uddg), text))

    if external_links:
        best_url = select_link_with_gemini(query, external_links)
        print(f"\nGemini selected: {best_url}")
        goto_url(best_url)
        time.sleep(4)
        content = get_content()
        soup = BeautifulSoup(content, 'html.parser')
        print("\n--- Page Text (first 1000 chars) ---\n")
        print(soup.get_text()[:1000])
        # Generate README.md from the scraped page
        page_text = soup.get_text()
        readme_md = generate_readme_from_content(page_text, query)
        with open("README_from_result.md", "w", encoding="utf-8") as f:
            f.write(readme_md)
        print("\nREADME_from_result.md generated from the search result!")
    else:
        print("No external links found.")
    # close() 