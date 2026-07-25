"""KAGE agentic core — web-first, agentic-first framework.

A single-process Gateway that runs an LLM-driven ReAct loop over a unified tool
registry (built-in tools + uploadable Skills + MCP servers). Provider-agnostic
(Ollama / Gemini / OpenRouter), with composed prompts, a permission gate, and
cooperative cancellation.
"""

__all__ = ["config", "schemas", "session", "runtime", "permissions"]
