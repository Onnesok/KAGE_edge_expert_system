"""
URL Extraction from Search Results
=================================

This module provides intelligent URL extraction from search result content.
"""

import re
import urllib.parse
from typing import List, Set


def extract_urls_from_content(content: str, search_engine: str = "google") -> List[str]:
    """
    Extract meaningful URLs from search result content.
    
    Args:
        content: The text content from search results
        search_engine: The search engine used (google, duckduckgo, etc.)
    
    Returns:
        List of extracted URLs
    """
    if not content or len(content) < 50:
        return []
    
    print(f"Extracting Extracting URLs from {len(content)} characters of {search_engine} content")
    
    # Different patterns for different search engines
    if search_engine.lower() == "google":
        return _extract_google_urls(content)
    elif search_engine.lower() == "duckduckgo":
        return _extract_duckduckgo_urls(content)
    else:
        return _extract_generic_urls(content)


def _extract_google_urls(content: str) -> List[str]:
    """Extract URLs from Google search results."""
    urls = set()
    
    # Pattern 1: Look for URLs in the content
    url_patterns = [
        r'https?://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s\)\]]*)?',  # Standard URLs
        r'www\.[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s\)\]]*)?',      # www URLs
    ]
    
    for pattern in url_patterns:
        matches = re.findall(pattern, content, re.IGNORECASE)
        for match in matches:
            url = _clean_url(match)
            if _is_valid_search_result_url(url):
                urls.add(url)
    
    # Pattern 2: Look for Google search result patterns
    # Google often shows results with specific formatting
    result_patterns = [
        r'https://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s\)\]]*)?(?=\s|$|\))',
        r'http://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s\)\]]*)?(?=\s|$|\))',
    ]
    
    for pattern in result_patterns:
        matches = re.findall(pattern, content, re.IGNORECASE)
        for match in matches:
            url = _clean_url(match)
            if _is_valid_search_result_url(url):
                urls.add(url)
    
    # Pattern 3: Look for domain names that might be clickable results
    domain_pattern = r'([a-zA-Z0-9.-]+\.(?:com|org|net|edu|gov|io|co|uk|de|fr|ca|au|jp|cn|in|br|ru|es|it|nl|se|no|dk|fi|pl|tr|za|mx|ar|cl|pe|ve|co\.uk|com\.au|com\.br|co\.in|co\.jp|co\.kr|co\.za|com\.mx|com\.ar|com\.cl|com\.pe|com\.ve))'
    
    matches = re.findall(domain_pattern, content, re.IGNORECASE)
    for match in matches:
        url = f"https://{match}"
        if _is_valid_search_result_url(url):
            urls.add(url)
    
    # Convert to list and limit results
    result_urls = list(urls)[:10]
    print(f"Success: Extracted {len(result_urls)} URLs from Google content")
    return result_urls


def _extract_duckduckgo_urls(content: str) -> List[str]:
    """Extract URLs from DuckDuckGo search results."""
    urls = set()
    
    # DuckDuckGo has similar patterns to Google
    url_patterns = [
        r'https?://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s\)\]]*)?',
        r'www\.[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s\)\]]*)?',
    ]
    
    for pattern in url_patterns:
        matches = re.findall(pattern, content, re.IGNORECASE)
        for match in matches:
            url = _clean_url(match)
            if _is_valid_search_result_url(url):
                urls.add(url)
    
    result_urls = list(urls)[:10]
    print(f"Success: Extracted {len(result_urls)} URLs from DuckDuckGo content")
    return result_urls


def _extract_generic_urls(content: str) -> List[str]:
    """Extract URLs from generic content."""
    urls = set()
    
    url_patterns = [
        r'https?://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s\)\]]*)?',
        r'www\.[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s\)\]]*)?',
    ]
    
    for pattern in url_patterns:
        matches = re.findall(pattern, content, re.IGNORECASE)
        for match in matches:
            url = _clean_url(match)
            if _is_valid_search_result_url(url):
                urls.add(url)
    
    result_urls = list(urls)[:10]
    print(f"Success: Extracted {len(result_urls)} URLs from generic content")
    return result_urls


def _clean_url(url: str) -> str:
    """Clean and normalize a URL."""
    if not url:
        return ""
    
    # Remove trailing punctuation
    url = url.rstrip('.,;)]}')
    
    # Add protocol if missing
    if url.startswith('www.'):
        url = f"https://{url}"
    elif not url.startswith(('http://', 'https://')):
        url = f"https://{url}"
    
    # Parse and reconstruct to normalize
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.netloc:
            return urllib.parse.urlunparse(parsed)
    except:
        pass
    
    return url


def _is_valid_search_result_url(url: str) -> bool:
    """Check if a URL is a valid search result URL."""
    if not url or len(url) < 10:
        return False
    
    # Must be HTTP/HTTPS
    if not url.startswith(('http://', 'https://')):
        return False
    
    # Exclude common non-content domains
    excluded_domains = [
        'google.', 'youtube.com', 'facebook.com', 'twitter.com', 'instagram.com',
        'linkedin.com', 'reddit.com', 'pinterest.com', 'tumblr.com', 'snapchat.com',
        'tiktok.com', 'whatsapp.com', 'telegram.org', 'discord.com', 'slack.com',
        'zoom.us', 'skype.com', 'microsoft.com', 'apple.com', 'amazon.com',
        'ebay.com', 'etsy.com', 'shopify.com', 'paypal.com', 'stripe.com',
        'github.com', 'stackoverflow.com', 'wikipedia.org', 'wikimedia.org'
    ]
    
    url_lower = url.lower()
    for domain in excluded_domains:
        if domain in url_lower:
            return False
    
    # Must have a valid domain structure
    try:
        parsed = urllib.parse.urlparse(url)
        if not parsed.netloc or '.' not in parsed.netloc:
            return False
        
        # Must have a TLD
        parts = parsed.netloc.split('.')
        if len(parts) < 2:
            return False
        
        # TLD should be at least 2 characters
        if len(parts[-1]) < 2:
            return False
            
    except:
        return False
    
    return True


def debug_url_extraction(content: str, search_engine: str = "google") -> dict:
    """
    Debug URL extraction to see what's happening.
    
    Returns:
        Dictionary with debug information
    """
    debug_info = {
        "content_length": len(content),
        "search_engine": search_engine,
        "content_preview": content[:200] + "..." if len(content) > 200 else content,
        "urls_found": [],
        "raw_matches": []
    }
    
    # Show raw URL matches
    url_patterns = [
        r'https?://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s\)\]]*)?',
        r'www\.[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s\)\]]*)?',
    ]
    
    for pattern in url_patterns:
        matches = re.findall(pattern, content, re.IGNORECASE)
        debug_info["raw_matches"].extend(matches)
    
    # Extract URLs normally
    debug_info["urls_found"] = extract_urls_from_content(content, search_engine)
    
    return debug_info


if __name__ == "__main__":
    # Test the URL extractor
    test_content = """
    Here are some search results:
    https://www.example.com/page1
    https://en.wikipedia.org/wiki/Example
    www.test.org/article
    https://github.com/user/repo
    https://stackoverflow.com/questions/123
    """
    
    urls = extract_urls_from_content(test_content, "google")
    print(f"Extracted URLs: {urls}")
    
    debug_info = debug_url_extraction(test_content, "google")
    print(f"Debug info: {debug_info}")
