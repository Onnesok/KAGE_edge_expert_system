import io
from pathlib import Path

import requests
from PIL import Image

from .fs import write_text_file


ROOT = Path(__file__).resolve().parents[1]


def take_screenshot(filename: str = "screenshot.png") -> str:
	"""Take a screenshot and save it to the project directory."""
	try:
		import mss
		pp = (ROOT / filename).resolve()
		with mss.mss() as sct:
			shot = sct.shot(mon=-1, output=str(pp))
		return f"Screenshot saved to {pp.relative_to(ROOT)}"
	except Exception as e:
		return f"Error taking screenshot: {e}"


def analyze_screenshot(analyze_func, prompt: str = "Describe what you see in this screenshot.") -> str:
	"""Take a screenshot and analyze it with provided analyze_func(image_path, prompt)."""
	try:
		filename = "screenshot.png"
		res = take_screenshot(filename)
		if not res.lower().startswith("screenshot saved"):
			return res
		return analyze_func(filename, prompt)
	except Exception as e:
		return f"Error analyzing screenshot: {e}"


def download_and_analyze_image(url: str, analyze_func, prompt: str = "Describe what you see in this image.") -> str:
	"""Download an image from URL and analyze it with provided analyze_func(image_path, prompt)."""
	try:
		r = requests.get(url, timeout=15)
		r.raise_for_status()
		img = Image.open(io.BytesIO(r.content)).convert("RGB")
		path = ROOT / "images" / "downloaded_6866.jpg"
		path.parent.mkdir(parents=True, exist_ok=True)
		img.save(path)
		return analyze_func(str(path.relative_to(ROOT)), prompt)
	except Exception as e:
		return f"Error downloading/analyzing image: {e}"


