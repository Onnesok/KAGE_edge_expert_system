# Tool registry
from tools.fs import read_text_file, write_text_file
from tools.search import web_search, search_list_links
from tools.net import http_get
from tools.browser import open_browser, playwright_navigate, playwright_snapshot, playwright_click, playwright_type
# from tools.direct_browser import direct_web_search, direct_navigate, direct_get_content, direct_close_browser  # Module doesn't exist
from tools.real_browser import real_web_search, real_navigate, real_get_content, real_close_browser
from tools.async_real_browser import async_real_web_search, async_real_navigate, async_real_get_content, async_real_close_browser
from utils.research import research_google_iterative
from utils.calculator import calculator
from pydantic import BaseModel, Field
from typing import Optional
import asyncio
import inspect

# Async-aware wrapper functions
def is_async_context():
    """Check if we're running in an async context."""
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False

async def async_aware_real_web_search(query: str) -> str:
    """Async-aware real web search."""
    if is_async_context():
        return await async_real_web_search(query)
    else:
        # Run in new event loop for sync context
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = await async_real_web_search(query)
            loop.close()
            return result
        except Exception as e:
            return f"Async web search failed: {e}"

async def async_aware_real_navigate(url: str) -> str:
    """Async-aware real navigate."""
    if is_async_context():
        return await async_real_navigate(url)
    else:
        return real_navigate(url)

async def async_aware_real_get_content() -> str:
    """Async-aware real get content."""
    if is_async_context():
        return await async_real_get_content()
    else:
        return real_get_content()

async def async_aware_real_close_browser() -> str:
    """Async-aware real close browser."""
    if is_async_context():
        return await async_real_close_browser()
    else:
        return real_close_browser()

# Pydantic models for tool arguments
class ReadFileArgs(BaseModel):
    path: str

class WriteFileArgs(BaseModel):
    path: str
    content: str

class WebSearchArgs(BaseModel):
    query: str

class HttpGetArgs(BaseModel):
    url: str

class CalculatorArgs(BaseModel):
    expression: str

class PlaywrightNavigateArgs(BaseModel):
    url: str

class PlaywrightSnapshotArgs(BaseModel):
    pass

class PlaywrightClickArgs(BaseModel):
    element_description: str

class PlaywrightTypeArgs(BaseModel):
    text: str
    element_description: str

class DirectNavigateArgs(BaseModel):
    url: str

class AnalyzeImageArgs(BaseModel):
    image_path: str
    prompt: str = "Analyze this image in detail."

class LLaVARealtimeVisionArgs(BaseModel):
    duration: int = 0
    analysis_interval: float = 3.0

class AnomalyDetectionArgs(BaseModel):
    source: str = "0"  # webcam index or video path
    threshold_scale: float = 5.0

class BatchAnomalyDetectionArgs(BaseModel):
    threshold_scale: float = Field(5.0, description="Threshold multiplier (default: 5.0)")

class TranscribeAudioArgs(BaseModel):
    file_path: str
    model_name: str = "base"

class SetWhisperModelArgs(BaseModel):
    model_name: str

TOOLS = {
    "read_file": {
        "description": "Read a text file from within the repository",
        "args_schema": ReadFileArgs,
        "func": lambda args: read_text_file(args.path),
    },
    "write_file": {
        "description": "Write a text file within the repository (creates directories if needed)",
        "args_schema": WriteFileArgs,
        "func": lambda args: write_text_file(args.path, args.content),
    },
    "web_search": {
        "description": "Search the web for information using DuckDuckGo API",
        "args_schema": WebSearchArgs,
        "func": lambda args: web_search(args.query),
    },
    "search_list_links": {
        "description": "Parse SERP HTML and return available result links (URLs)",
        "args_schema": WebSearchArgs,
        "func": lambda args: search_list_links(args.query),
    },
    "http_get": {
        "description": "Fetch a web page via HTTP GET",
        "args_schema": HttpGetArgs,
        "func": lambda args: http_get(args.url),
    },
    "calculator": {
        "description": "Perform mathematical calculations",
        "args_schema": CalculatorArgs,
        "func": lambda args: calculator(args.expression),
    },
    "stop_lightning_camera": {
        "description": "Stop the lightning camera window running in background thread",
        "args_schema": None,
        "func": lambda args: __import__('main').stop_lightning_camera_window(),
    },
    "start_yolo_detection": {
        "description": "Start YOLO detection window with bounding boxes in background thread",
        "args_schema": None,
        "func": lambda args: __import__('main').start_yolo_detection_window(),
    },
    "start_anomaly_detection": {
        "description": "Start real-time anomaly detection using trained model (defaults to supervised classifier)",
        "args_schema": AnomalyDetectionArgs,
        "func": lambda args: __import__('main').start_anomaly_detection_window(args.source, args.threshold_scale),
    },
    "stop_anomaly_detection": {
        "description": "Stop real-time anomaly detection",
        "args_schema": None,
        "func": lambda args: __import__('main').stop_anomaly_detection_window(),
    },
    "batch_detect_videos": {
        "description": "Run anomaly detection on all training videos and show accuracy results",
        "args_schema": BatchAnomalyDetectionArgs,
        "func": lambda args: __import__('tools.batch_anomaly_detection', fromlist=['batch_detect_videos']).batch_detect_videos(threshold_scale=args.threshold_scale),
    },
    "analyze_image_deepseek": {
        "description": "Analyze an image using DeepSeek R1 model",
        "args_schema": AnalyzeImageArgs,
        "func": lambda args: __import__('main').analyze_image_with_deepseek(args.image_path, args.prompt),
    },
    "analyze_image_gemini": {
        "description": "Analyze an image using Gemini 2.0 Flash model",
        "args_schema": AnalyzeImageArgs,
        "func": lambda args: __import__('main').analyze_image_with_gemini(args.image_path, args.prompt),
    },
    "research_google_iterative": {
        "description": "Iteratively search Google with Playwright MCP guided by DeepSeek until target found",
        "args_schema": WebSearchArgs,
        "func": lambda args: research_google_iterative(args.query),
    },
    "open_browser": {
        "description": "Open the default web browser to a URL",
        "args_schema": PlaywrightNavigateArgs,
        "func": lambda args: open_browser(args.url),
    },
    "playwright_navigate": {
        "description": "Navigate to a URL using Playwright MCP server",
        "args_schema": PlaywrightNavigateArgs,
        "func": lambda args: playwright_navigate(args.url),
    },
    "playwright_snapshot": {
        "description": "Take a snapshot of the current page using Playwright MCP server",
        "args_schema": PlaywrightSnapshotArgs,
        "func": lambda args: playwright_snapshot(),
    },
    "playwright_click": {
        "description": "Click on an element using Playwright MCP server",
        "args_schema": PlaywrightClickArgs,
        "func": lambda args: playwright_click(args.element_description),
    },
    "playwright_type": {
        "description": "Type text into an element using Playwright MCP server",
        "args_schema": PlaywrightTypeArgs,
        "func": lambda args: playwright_type(args.text, args.element_description),
    },
    "direct_web_search": {
        "description": "Perform intelligent web search using real browser control with AI-powered link selection",
        "args_schema": WebSearchArgs,
        "func": lambda args: asyncio.run(async_aware_real_web_search(args.query)),
    },
    "direct_navigate": {
        "description": "Navigate to a URL using real browser control",
        "args_schema": DirectNavigateArgs,
        "func": lambda args: real_navigate(args.url),
    },
    "direct_get_content": {
        "description": "Get visible text content from the current browser page",
        "args_schema": None,
        "func": lambda args: real_get_content(),
    },
    "direct_close_browser": {
        "description": "Close the real browser instance",
        "args_schema": None,
        "func": lambda args: real_close_browser(),
    },
    "real_web_search": {
        "description": "Perform intelligent web search using real browser window with AI-powered link selection",
        "args_schema": WebSearchArgs,
        "func": lambda args: real_web_search(args.query),
    },
    "real_navigate": {
        "description": "Navigate to a URL using real browser window",
        "args_schema": DirectNavigateArgs,
        "func": lambda args: real_navigate(args.url),
    },
    "real_get_content": {
        "description": "Get visible text content from the current real browser page",
        "args_schema": None,
        "func": lambda args: real_get_content(),
    },
    "real_close_browser": {
        "description": "Close the real browser window",
        "args_schema": None,
        "func": lambda args: real_close_browser(),
    },
    "start_camera_stream": {
        "description": "Start real-time camera stream with YOLO detection and analysis",
        "args_schema": None,
        "func": lambda args: __import__('main').start_camera_stream(),
    },
    "start_camera_stream_with_model_selection": {
        "description": "Start camera stream with model selection",
        "args_schema": None,
        "func": lambda args: __import__('main').start_camera_stream_with_model_selection(),
    },
    "start_interactive_camera_stream": {
        "description": "Start interactive camera stream with custom prompt input",
        "args_schema": None,
        "func": lambda args: __import__('main').start_interactive_camera_stream(),
    },
    "start_interactive_camera_stream_with_llm": {
        "description": "Start interactive camera stream where you can input custom prompts for LLM analysis",
        "args_schema": None,
        "func": lambda args: __import__('main').start_interactive_camera_stream_with_llm(),
    },
    "start_llava_realtime_vision": {
        "description": "Start real-time camera stream with LLaVA 7B v1.6 analysis only (no YOLO required)",
        "args_schema": LLaVARealtimeVisionArgs,
        "func": lambda args: __import__('main').start_llava_realtime_vision(args.duration, args.analysis_interval),
    },
    "transcribe_audio_file": {
        "description": "Transcribe an audio file using Whisper for enhanced speech recognition",
        "args_schema": TranscribeAudioArgs,
        "func": lambda args: __import__('tools.voice').transcribe_audio_file(args.file_path, args.model_name),
    },
    "set_whisper_model": {
        "description": "Set the Whisper model for speech recognition (tiny, base, small, medium, large)",
        "args_schema": SetWhisperModelArgs,
        "func": lambda args: __import__('tools.voice').set_whisper_model(args.model_name),
    },
    "get_whisper_model_info": {
        "description": "Get information about the current Whisper model",
        "args_schema": None,
        "func": lambda args: __import__('tools.voice').get_whisper_model_info(),
    },
}
