"""
Conversation Workflow with LangGraph
===================================

This module implements a LangGraph workflow for conversation handling
including intent recognition, tool selection, and response generation.
"""

from typing import Dict, Any, List
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from .agent_state import ConversationWorkflowState
from tools.ollama import call_ollama_model
from tools.search import web_search, search_list_links
from tools.net import http_get
from tools.fs import read_text_file, write_text_file
from tools.voice import speak_text_async
from utils.calculator import calculator
import re
import time


def _clean_ollama_response(response: str) -> str:
    """Clean up Ollama response by removing thinking tags and extra formatting."""
    # Remove <think> tags and their content
    response = re.sub(r'<think>.*?</think>', '', response, flags=re.DOTALL)
    
    # Remove any remaining thinking-related text
    response = re.sub(r'<think>.*', '', response, flags=re.DOTALL)
    
    # Clean up extra whitespace and newlines
    response = response.strip()
    
    # Remove any leading/trailing empty lines
    lines = response.split('\n')
    cleaned_lines = []
    for line in lines:
        line = line.strip()
        if line:  # Only keep non-empty lines
            cleaned_lines.append(line)
    
    return '\n'.join(cleaned_lines)


def intent_recognition_node(state: ConversationWorkflowState) -> Dict[str, Any]:
    """Recognize user intent and determine if tools are needed."""
    try:
        print("Analysis: Analyzing user intent...")
        
        user_message = state.user_message.lower()
        
        # Define intent patterns
        intents = {
            "camera": ["camera", "photo", "picture", "take photo", "camera stream", "see", "look", "vision"],
            "search": ["search", "find", "look up", "google", "web search"],
            "web": ["browse", "navigate", "go to", "visit", "open website"],
            "file": ["read file", "write file", "save", "open file", "create file"],
            "calculate": ["calculate", "compute", "math", "add", "subtract", "multiply", "divide"],
            "voice": ["speak", "say", "voice", "listen", "hear"],
            "help": ["help", "what can you do", "commands", "tools"],
            "general": ["hello", "hi", "how are you", "what's up", "thanks", "thank you"]
        }
        
        # Determine intent
        detected_intent = "general"
        for intent, keywords in intents.items():
            if any(keyword in user_message for keyword in keywords):
                detected_intent = intent
                break
        
        # Determine if tools are needed
        requires_tools = detected_intent in ["camera", "search", "web", "file", "calculate", "voice"]
        
        # Extract entities (simple keyword extraction)
        entities = []
        for intent, keywords in intents.items():
            for keyword in keywords:
                if keyword in user_message:
                    entities.append(keyword)
        
        return {
            "intent": detected_intent,
            "requires_tools": requires_tools,
            "entities": entities,
            "step": state.step + 1,
            "status": "intent_recognized"
        }
    except Exception as e:
        return {"error": f"Intent recognition failed: {str(e)}"}


def tool_selection_node(state: ConversationWorkflowState) -> Dict[str, Any]:
    """Select and prepare tools based on intent."""
    try:
        if not state.requires_tools:
            return {"step": state.step + 1}
        
        print(f"Tools: Selecting tools for intent: {state.intent}")
        
        tool_calls = []
        
        if state.intent == "camera":
            # Check if user wants continuous real-time object recognition
            if any(keyword in state.user_message.lower() for keyword in ["realtime recognition", "continuous recognition", "object recognition", "start recognition"]):
                tool_calls.append({
                    "tool": "start_realtime_object_recognition",
                    "params": {
                        "confidence_threshold": 0.5,
                        "analysis_interval": 3.0
                    }
                })
            # Check if user wants DeepSeek camera stream
            elif any(keyword in state.user_message.lower() for keyword in ["deepseek", "deep seek", "with deepseek"]):
                tool_calls.append({
                    "tool": "start_camera_stream_deepseek",
                    "params": {
                        "duration": 0,  # 0 = no time limit - runs until window closed
                        "analysis_interval": 15,  # DeepSeek analysis every 15 seconds
                        "use_deepseek": True
                    }
                })
            # Check if user wants Gemini camera stream
            elif any(keyword in state.user_message.lower() for keyword in ["gemini", "with gemini"]):
                tool_calls.append({
                    "tool": "start_camera_stream_gemini",
                    "params": {
                        "duration": 0,  # 0 = no time limit - runs until window closed
                        "analysis_interval": 15,  # Gemini analysis every 15 seconds
                        "use_gemini": True
                    }
                })
            # Check if user wants interactive camera stream with custom prompts
            elif any(keyword in state.user_message.lower() for keyword in ["camera stream with llm", "interactive camera", "camera stream llm", "prompt camera"]):
                tool_calls.append({
                    "tool": "start_interactive_camera_stream_with_llm",
                    "params": {
                        "duration": 0  # No time limit by default
                    }
                })
            # Check if user wants real-time camera stream with window
            elif any(keyword in state.user_message.lower() for keyword in ["realtime", "real-time", "window", "live"]):
                tool_calls.append({
                    "tool": "start_realtime_camera_stream",
                    "params": {
                        "duration": 30,  # 30 seconds default
                        "analysis_interval": 3
                    }
                })
            # Check if user wants simple camera analysis (non-blocking) - show model selection
            elif any(keyword in state.user_message.lower() for keyword in ["stream", "start camera", "camera stream", "analyze"]):
                tool_calls.append({
                    "tool": "start_camera_stream_with_model_selection",
                    "params": {}
                })
            # Check if user wants background monitoring
            elif any(keyword in state.user_message.lower() for keyword in ["continuous", "monitor"]):
                tool_calls.append({
                    "tool": "realtime_camera_workflow",
                    "params": {
                        "confidence_threshold": 0.5,
                        "analysis_interval": 2.0
                    }
                })
            else:
                tool_calls.append({
                    "tool": "camera_workflow",
                    "params": {
                        "analysis_prompt": state.user_message
                    }
                })
        
        elif state.intent == "status" or "status" in state.user_message.lower():
            # Check for recognition status commands
            if any(keyword in state.user_message.lower() for keyword in ["recognition status", "get status", "system status"]):
                tool_calls.append({
                    "tool": "get_recognition_status",
                    "params": {}
                })
            elif any(keyword in state.user_message.lower() for keyword in ["recent analysis", "get analysis", "analysis results"]):
                tool_calls.append({
                    "tool": "get_recent_analysis",
                    "params": {}
                })
            elif any(keyword in state.user_message.lower() for keyword in ["stop recognition", "stop realtime"]):
                tool_calls.append({
                    "tool": "stop_realtime_object_recognition",
                    "params": {}
                })
        
        elif state.intent == "search":
            # Extract search query
            query = state.user_message
            if "search" in query.lower():
                query = query.lower().replace("search", "").strip()
            tool_calls.append({
                "tool": "enhanced_search",
                "params": {"query": query}
            })
        
        elif state.intent == "web":
            # Extract URL or search for navigation
            if "http" in state.user_message:
                url = re.search(r'https?://[^\s]+', state.user_message)
                if url:
                    tool_calls.append({
                        "tool": "http_get",
                        "params": {"url": url.group()}
                    })
            else:
                tool_calls.append({
                    "tool": "web_search",
                    "params": {"query": state.user_message}
                })
        
        elif state.intent == "file":
            if "read" in state.user_message.lower():
                # Extract file path
                path_match = re.search(r'["\']([^"\']+)["\']', state.user_message)
                if path_match:
                    tool_calls.append({
                        "tool": "read_file",
                        "params": {"path": path_match.group(1)}
                    })
            elif "write" in state.user_message.lower() or "save" in state.user_message.lower():
                # This would need more sophisticated parsing
                tool_calls.append({
                    "tool": "write_file",
                    "params": {"path": "temp.txt", "content": "File created from conversation"}
                })
        
        elif state.intent == "calculate":
            # Extract mathematical expression
            math_expr = re.search(r'[\d\+\-\*\/\(\)\s]+', state.user_message)
            if math_expr:
                tool_calls.append({
                    "tool": "calculator",
                    "params": {"expression": math_expr.group().strip()}
                })
        
        return {
            "tool_calls": tool_calls,
            "step": state.step + 1,
            "status": "tools_selected"
        }
    except Exception as e:
        return {"error": f"Tool selection failed: {str(e)}"}


def tool_execution_node(state: ConversationWorkflowState) -> Dict[str, Any]:
    """Execute the selected tools."""
    try:
        if not state.tool_calls:
            return {"step": state.step + 1}
        
        print(f"Executing: Executing {len(state.tool_calls)} tools...")
        
        tool_results = []
        
        for tool_call in state.tool_calls:
            tool_name = tool_call["tool"]
            params = tool_call["params"]
            
            try:
                if tool_name == "start_camera_stream_with_model_selection":
                    from main import start_camera_stream_with_model_selection
                    result = start_camera_stream_with_model_selection()
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "start_camera_stream":
                    from main import start_camera_stream
                    result = start_camera_stream(
                        duration=params.get("duration", 10),
                        analysis_interval=params.get("analysis_interval", 3),
                        use_deepseek=params.get("use_deepseek", False)
                    )
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "start_camera_stream_deepseek":
                    from main import start_camera_stream
                    result = start_camera_stream(
                        duration=params.get("duration", 0),
                        analysis_interval=params.get("analysis_interval", 15),
                        use_deepseek=True
                    )
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "start_camera_stream_gemini":
                    from main import start_camera_stream
                    result = start_camera_stream(
                        duration=params.get("duration", 0),
                        analysis_interval=params.get("analysis_interval", 15),
                        use_deepseek=False  # Use Gemini instead
                    )
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "start_interactive_camera_stream_with_llm":
                    from main import start_interactive_camera_stream_with_llm
                    result = start_interactive_camera_stream_with_llm(
                        duration=params.get("duration", 0)
                    )
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "start_realtime_camera_stream":
                    from main import start_realtime_camera_stream
                    result = start_realtime_camera_stream(
                        duration=params.get("duration", 30),
                        analysis_interval=params.get("analysis_interval", 3)
                    )
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "start_realtime_object_recognition":
                    from main import start_realtime_object_recognition
                    result = start_realtime_object_recognition(
                        confidence_threshold=params.get("confidence_threshold", 0.5),
                        analysis_interval=params.get("analysis_interval", 3.0)
                    )
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "get_recognition_status":
                    from main import get_recognition_status
                    result = get_recognition_status()
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "get_recent_analysis":
                    from main import get_recent_analysis
                    result = get_recent_analysis()
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "stop_realtime_object_recognition":
                    from main import stop_realtime_object_recognition
                    result = stop_realtime_object_recognition()
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "camera_workflow":
                    from .camera_workflow import run_camera_workflow
                    result = run_camera_workflow(
                        analysis_prompt=params.get("analysis_prompt", "Describe what you see.")
                    )
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "realtime_camera_workflow":
                    from .realtime_camera_workflow import run_realtime_camera_workflow
                    result = run_realtime_camera_workflow(
                        confidence_threshold=params.get("confidence_threshold", 0.5),
                        analysis_interval=params.get("analysis_interval", 2.0)
                    )
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "enhanced_search":
                    from .search_workflow import run_enhanced_search_workflow
                    result = run_enhanced_search_workflow(params["query"])
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "web_search":
                    result = web_search(params["query"])
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "http_get":
                    result = http_get(params["url"])
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "read_file":
                    result = read_text_file(params["path"])
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "write_file":
                    result = write_text_file(params["path"], params["content"])
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
                elif tool_name == "calculator":
                    result = calculator(params["expression"])
                    tool_results.append({
                        "tool": tool_name,
                        "result": result,
                        "success": True
                    })
                
            except Exception as e:
                tool_results.append({
                    "tool": tool_name,
                    "result": f"Error: {str(e)}",
                    "success": False
                })
        
        return {
            "tool_results": tool_results,
            "step": state.step + 1,
            "status": "tools_executed"
        }
    except Exception as e:
        return {"error": f"Tool execution failed: {str(e)}"}


def response_generation_node(state: ConversationWorkflowState) -> Dict[str, Any]:
    """Generate response using Ollama."""
    try:
        print("Response: Generating response...")
        
        # Prepare context for Ollama
        context_parts = []
        
        # Add user message
        context_parts.append(f"User: {state.user_message}")
        
        # Add tool results if any
        if state.tool_results:
            context_parts.append("Tool Results:")
            for result in state.tool_results:
                if result["success"]:
                    context_parts.append(f"- {result['tool']}: {result['result'][:200]}...")
                else:
                    context_parts.append(f"- {result['tool']}: {result['result']}")
        
        # Add conversation history
        if state.conversation_context:
            context_parts.append("Previous conversation:")
            for msg in state.conversation_context[-3:]:  # Last 3 messages
                context_parts.append(f"{msg['role']}: {msg['content']}")
        
        # Create prompt
        context = "\n".join(context_parts)
        prompt = f"""You are Ratul Hasan, a helpful AI assistant. Respond naturally to the user's request.

Context:
{context}

Instructions:
- Be helpful and conversational
- If camera tools were used, base your response ONLY on the actual analysis results provided
- Do NOT make assumptions about what the camera sees - use only the tool results
- Keep responses concise but informative
- If there were errors, explain them helpfully
- Always be friendly and professional
- NEVER use <think> tags or show your thinking process

Response:"""
        
        # Call Ollama
        from config import ModelConfig
        model_config = ModelConfig()
        
        messages = [
            {"role": "user", "content": prompt}
        ]
        
        response = call_ollama_model(messages, model_config.ollama_model)
        
        # Clean up response by removing <think> tags
        response = _clean_ollama_response(response)
        
        return {
            "ollama_response": response,
            "step": state.step + 1,
            "status": "response_generated"
        }
    except Exception as e:
        return {"error": f"Response generation failed: {str(e)}"}


def voice_output_node(state: ConversationWorkflowState) -> Dict[str, Any]:
    """Handle voice output if requested."""
    try:
        if state.ollama_response and len(state.ollama_response) < 500:  # Only for short responses
            print("Voice: Speaking response...")
            from tools.voice import get_default_voice_provider
            provider = get_default_voice_provider()
            speak_text_async(state.ollama_response, provider=provider)
            return {
                "voice_output": True,
                "step": state.step + 1
            }
        else:
            return {
                "voice_output": False,
                "step": state.step + 1
            }
    except Exception as e:
        print(f"Voice output failed: {e}")
        return {
            "voice_output": False,
            "step": state.step + 1
        }


def should_continue_conversation(state: ConversationWorkflowState) -> str:
    """Determine the next step in the conversation workflow."""
    if state.error:
        return "error"
    elif state.step >= state.max_steps:
        return "end"
    elif state.status == "intent_recognized":
        return "tool_selection"
    elif state.status == "tools_selected":
        return "tool_execution"
    elif state.status == "tools_executed":
        return "response_generation"
    elif state.status == "response_generated":
        return "voice_output"
    elif state.status == "initialized":
        return "intent_recognition"
    else:
        return "end"


def error_handler_conversation(state: ConversationWorkflowState) -> Dict[str, Any]:
    """Handle errors in the conversation workflow."""
    return {
        "final_response": f"Sorry, I encountered an error: {state.error}",
        "status": "error"
    }


def create_conversation_workflow() -> StateGraph:
    """Create the conversation workflow graph."""
    
    # Create the workflow
    workflow = StateGraph(ConversationWorkflowState)
    
    # Add nodes
    workflow.add_node("intent_recognition", intent_recognition_node)
    workflow.add_node("tool_selection", tool_selection_node)
    workflow.add_node("tool_execution", tool_execution_node)
    workflow.add_node("response_generation", response_generation_node)
    workflow.add_node("voice_output", voice_output_node)
    workflow.add_node("error_handler", error_handler_conversation)
    
    # Add edges
    workflow.add_edge("intent_recognition", "tool_selection")
    workflow.add_edge("tool_selection", "tool_execution")
    workflow.add_edge("tool_execution", "response_generation")
    workflow.add_edge("response_generation", "voice_output")
    workflow.add_edge("voice_output", END)
    workflow.add_edge("error_handler", END)
    
    # Set entry point
    workflow.set_entry_point("intent_recognition")
    
    return workflow


def run_conversation_workflow(
    user_message: str,
    conversation_history: List[Dict[str, str]] = None
) -> str:
    """Run the complete conversation workflow."""
    
    # Create workflow
    workflow = create_conversation_workflow()
    
    # Add memory for state persistence with configuration
    memory = MemorySaver()
    app = workflow.compile(checkpointer=memory)
    
    # Initial state
    initial_state = ConversationWorkflowState(
        user_message=user_message,
        conversation_context=conversation_history or []
    )
    
    # Configuration for checkpointer
    config = {
        "configurable": {
            "thread_id": "conversation_thread",
            "checkpoint_ns": "conversation_checkpoint"
        }
    }
    
    # Run workflow
    start_time = time.time()
    
    try:
        result = app.invoke(initial_state, config=config)
        execution_time = time.time() - start_time
        
        print(f"Success: Conversation workflow completed in {execution_time:.2f} seconds")
        return result.get("ollama_response", "No response generated.")
        
    except Exception as e:
        print(f"Error: Conversation workflow failed: {e}")
        return f"Sorry, I encountered an error: {str(e)}"
