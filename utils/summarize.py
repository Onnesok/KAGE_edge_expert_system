def summarize_text_with_ollama(text: str, query: str = "") -> str:
	"""Summarize long page text using Ollama if available; fallback to simple truncation."""
	try:
		from main import OLLAMA_AVAILABLE, model_config
		if OLLAMA_AVAILABLE:
			import ollama
			prompt = (
				"Summarize the following webpage content concisely for a user query.\n"
				f"User query: {query}\n\n"
				"Return: 1-2 sentence overview and 3-6 bullet points with the most important facts.\n\n"
				"Content:\n" + text[:12000]
			)
			resp = ollama.generate(model=model_config.ollama_model if 'model_config' in globals() else "llama3.2:3b", prompt=prompt)
			out = resp.get('response') if isinstance(resp, dict) else None
			if out:
				return out.strip()
		# Fallback: heuristic summary
		import re as _re
		sentences = _re.split(r"(?<=[.!?])\s+", text)
		overview = " ".join(sentences[:2]).strip()
		bullets = "\n".join(f"- {s.strip()}" for s in sentences[2:7])
		return (overview + ("\n" + bullets if bullets else "")).strip()[:2000]
	except Exception:
		return text[:1000]


