from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def safe_path(p: str) -> Path:
	"""Ensure path is within project root for security."""
	candidate = (ROOT / p).resolve()
	try:
		candidate.relative_to(ROOT)
	except ValueError:
		raise ValueError("Access outside project root is not allowed")
	return candidate


def read_text_file(path: str) -> str:
	"""Read a text file from within the repository."""
	try:
		pp = safe_path(path)
		content = pp.read_text(encoding="utf-8")
		return f"File content ({len(content)} chars):\n{content[:2000]}{'...' if len(content) > 2000 else ''}"
	except Exception as e:
		return f"Error reading file: {e}"


def write_text_file(path: str, content: str) -> str:
	"""Write a text file within the repository (creates directories if needed)."""
	try:
		pp = safe_path(path)
		pp.parent.mkdir(parents=True, exist_ok=True)
		pp.write_text(content, encoding="utf-8")
		return f"Successfully wrote {len(content)} characters to {pp.relative_to(ROOT)}"
	except Exception as e:
		return f"Error writing file: {e}"


