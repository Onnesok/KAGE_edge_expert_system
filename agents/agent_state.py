"""
Agent State Models for LangGraph Workflows
==========================================

This module defines the state models used by LangGraph workflows
for the agentic vision system.
"""

from typing import List, Dict, Any, Optional, Literal
from pydantic import BaseModel, Field
from datetime import datetime


class CameraData(BaseModel):
    """Camera and image analysis data."""
    image_path: Optional[str] = None
    detected_objects: List[str] = Field(default_factory=list)
    confidence_scores: List[float] = Field(default_factory=list)
    bounding_boxes: List[Dict[str, float]] = Field(default_factory=list)
    analysis_result: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.now)


class VoiceData(BaseModel):
    """Voice input/output data."""
    text_input: Optional[str] = None
    audio_path: Optional[str] = None
    speech_recognized: bool = False
    tts_enabled: bool = False
    voice_response: Optional[str] = None


class WebData(BaseModel):
    """Web search and navigation data."""
    search_query: Optional[str] = None
    search_results: List[str] = Field(default_factory=list)
    current_url: Optional[str] = None
    page_content: Optional[str] = None
    navigation_history: List[str] = Field(default_factory=list)


class FileData(BaseModel):
    """File operation data."""
    file_path: Optional[str] = None
    file_content: Optional[str] = None
    operation_type: Literal["read", "write", "create", "delete"] = "read"
    success: bool = False
    error_message: Optional[str] = None


class AgentState(BaseModel):
    """Main agent state for LangGraph workflows."""
    
    # Core state
    user_input: str = ""
    current_task: str = ""
    conversation_history: List[Dict[str, str]] = Field(default_factory=list)
    
    # Agent status
    status: Literal["idle", "processing", "waiting", "error", "completed"] = "idle"
    error_message: Optional[str] = None
    
    # Specialized data
    camera: CameraData = Field(default_factory=CameraData)
    voice: VoiceData = Field(default_factory=VoiceData)
    web: WebData = Field(default_factory=WebData)
    file: FileData = Field(default_factory=FileData)
    
    # Workflow control
    next_action: Optional[str] = None
    requires_human_input: bool = False
    workflow_step: int = 0
    max_steps: int = 10
    
    # Results
    final_response: Optional[str] = None
    tools_used: List[str] = Field(default_factory=list)
    execution_time: Optional[float] = None
    
    class Config:
        arbitrary_types_allowed = True


class CameraWorkflowState(BaseModel):
    """State specifically for camera workflows."""
    image_path: str
    confidence_threshold: float = 0.5
    analysis_prompt: str = "Describe what you see in this image."
    
    # Detection results
    yolo_results: Optional[str] = None
    detected_objects: List[str] = Field(default_factory=list)
    
    # Analysis results
    ollama_analysis: Optional[str] = None
    final_description: Optional[str] = None
    
    # Workflow control
    step: int = 0
    max_steps: int = 5
    status: str = "initialized"
    error: Optional[str] = None


class ConversationWorkflowState(BaseModel):
    """State specifically for conversation workflows."""
    user_message: str
    conversation_context: List[Dict[str, str]] = Field(default_factory=list)
    
    # Processing
    intent: Optional[str] = None
    entities: List[str] = Field(default_factory=list)
    requires_tools: bool = False
    
    # Response generation
    ollama_response: Optional[str] = None
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)
    tool_results: List[Dict[str, Any]] = Field(default_factory=list)
    
    # Final output
    final_response: Optional[str] = None
    voice_output: bool = False
    
    # Workflow control
    step: int = 0
    max_steps: int = 8
    status: str = "initialized"
    error: Optional[str] = None
