import requests
from bs4 import BeautifulSoup

html = requests.get("http://127.0.0.1:5000/content").text
soup = BeautifulSoup(html, "html.parser")
for inp in soup.find_all("input"):
    print(inp) 