"""
Persistent Memory System for VisionAI
====================================

A database-based persistent memory system similar to ChatGPT's approach.
Stores conversations, user preferences, and context across sessions.

Features:
- SQLite database for reliability and portability
- Conversation threads with message history
- User preferences and settings
- Context summaries for long-term memory
- Automatic memory management and cleanup
"""

import sqlite3
import json
import os
import time
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
import hashlib


class PersistentMemory:
    """Database-based persistent memory system for VisionAI."""
    
    def __init__(self, db_path: str = "data/memory.db"):
        """Initialize the persistent memory system."""
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Current session info
        self.current_user_id = "default_user"  # Can be extended for multi-user support
        
        # Initialize database
        self._init_database()
        
        # Get or create current thread
        self.current_thread_id = self._get_or_create_current_thread()
        
    def _init_database(self):
        """Initialize the database with required tables."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Conversations table - stores individual messages
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    thread_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    role TEXT NOT NULL,  -- 'user' or 'assistant'
                    content TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    metadata TEXT,  -- JSON string for additional data
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Threads table - stores conversation threads
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS threads (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT,
                    summary TEXT,
                    last_activity REAL NOT NULL,
                    message_count INTEGER DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # User preferences table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS user_preferences (
                    user_id TEXT PRIMARY KEY,
                    voice_mode BOOLEAN DEFAULT FALSE,
                    voice_provider TEXT DEFAULT 'edge',
                    voice_rate INTEGER DEFAULT 200,
                    preferred_model TEXT DEFAULT 'llama3',
                    auto_save_conversations BOOLEAN DEFAULT TRUE,
                    max_conversation_length INTEGER DEFAULT 100,
                    settings TEXT,  -- JSON string for additional settings
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Context summaries table - for long-term memory
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS context_summaries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    thread_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    key_topics TEXT,  -- JSON array of key topics
                    importance_score REAL DEFAULT 1.0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (thread_id) REFERENCES threads (id)
                )
            """)
            
            # Create indexes for better performance
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_conversations_thread_id ON conversations(thread_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_conversations_timestamp ON conversations(timestamp)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_threads_user_id ON threads(user_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_threads_last_activity ON threads(last_activity)")
            
            conn.commit()
    
    def _get_or_create_current_thread(self) -> str:
        """Get or create the current conversation thread."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Try to get the most recent thread
            cursor.execute("""
                SELECT id FROM threads 
                WHERE user_id = ? 
                ORDER BY last_activity DESC 
                LIMIT 1
            """, (self.current_user_id,))
            
            result = cursor.fetchone()
            if result:
                return result[0]
            
            # Create new thread
            thread_id = f"thread_{int(time.time())}_{hashlib.md5(str(time.time()).encode()).hexdigest()[:8]}"
            cursor.execute("""
                INSERT INTO threads (id, user_id, title, last_activity, message_count)
                VALUES (?, ?, ?, ?, ?)
            """, (thread_id, self.current_user_id, "New Conversation", time.time(), 0))
            
            conn.commit()
            return thread_id
    
    def add_message(self, role: str, content: str, metadata: Dict[str, Any] = None) -> int:
        """Add a message to the current conversation thread."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Insert message
            cursor.execute("""
                INSERT INTO conversations (thread_id, user_id, role, content, timestamp, metadata)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                self.current_thread_id,
                self.current_user_id,
                role,
                content,
                time.time(),
                json.dumps(metadata) if metadata else None
            ))
            
            message_id = cursor.lastrowid
            
            # Update thread activity and message count
            cursor.execute("""
                UPDATE threads 
                SET last_activity = ?, message_count = message_count + 1, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (time.time(), self.current_thread_id))
            
            # Auto-generate title if this is the first user message
            cursor.execute("""
                SELECT COUNT(*) FROM conversations 
                WHERE thread_id = ? AND role = 'user'
            """, (self.current_thread_id,))
            
            user_message_count = cursor.fetchone()[0]
            if user_message_count == 1 and role == 'user':
                # Generate title from first user message
                title = content[:50] + "..." if len(content) > 50 else content
                cursor.execute("""
                    UPDATE threads SET title = ? WHERE id = ?
                """, (title, self.current_thread_id))
            
            conn.commit()
            return message_id
    
    def get_conversation_history(self, limit: int = 20, thread_id: str = None) -> List[Dict[str, Any]]:
        """Get conversation history for the current or specified thread."""
        target_thread = thread_id or self.current_thread_id
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Get conversation history in chronological order (oldest first)
            cursor.execute("""
                SELECT role, content, timestamp, metadata
                FROM conversations 
                WHERE thread_id = ?
                ORDER BY timestamp ASC
                LIMIT ?
            """, (target_thread, limit))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'role': row[0],
                    'content': row[1],
                    'timestamp': row[2],
                    'metadata': json.loads(row[3]) if row[3] else {}
                })
            
            return results
    
    def get_context_for_current_message(self, current_user_input: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Get conversation history excluding the current user message to avoid duplication."""
        target_thread = self.current_thread_id
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Get conversation history in reverse chronological order (most recent first), excluding current message
            cursor.execute("""
                SELECT role, content, timestamp, metadata
                FROM conversations 
                WHERE thread_id = ? AND NOT (role = 'user' AND content = ?)
                ORDER BY timestamp DESC
                LIMIT ?
            """, (target_thread, current_user_input, limit))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'role': row[0],
                    'content': row[1],
                    'timestamp': row[2],
                    'metadata': json.loads(row[3]) if row[3] else {}
                })
            
            # Reverse to get chronological order (oldest first) for the AI
            return results[::-1]
    
    def get_recent_conversations(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent conversation threads."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT id, title, summary, last_activity, message_count, created_at
                FROM threads 
                WHERE user_id = ?
                ORDER BY last_activity DESC
                LIMIT ?
            """, (self.current_user_id, limit))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'thread_id': row[0],  # This is the thread_id
                    'id': row[0],
                    'title': row[1],
                    'summary': row[2],
                    'last_activity': row[3],  # Fixed: was using row[2] twice
                    'message_count': row[4],
                    'created_at': row[5]
                })
            
            return results
    
    def create_new_thread(self, title: str = None) -> str:
        """Create a new conversation thread."""
        thread_id = f"thread_{int(time.time())}_{hashlib.md5(str(time.time()).encode()).hexdigest()[:8]}"
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO threads (id, user_id, title, last_activity, message_count)
                VALUES (?, ?, ?, ?, ?)
            """, (thread_id, self.current_user_id, title or "New Conversation", time.time(), 0))
            
            conn.commit()
        
        self.current_thread_id = thread_id
        return thread_id
    
    def switch_thread(self, thread_id: str) -> bool:
        """Switch to a different conversation thread."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT id FROM threads WHERE id = ? AND user_id = ?
            """, (thread_id, self.current_user_id))
            
            if cursor.fetchone():
                self.current_thread_id = thread_id
                return True
            return False
    
    def save_user_preferences(self, preferences: Dict[str, Any]):
        """Save user preferences."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Extract common preferences
            voice_mode = preferences.get('voice_mode', False)
            voice_provider = preferences.get('voice_provider', 'edge')
            voice_rate = preferences.get('voice_rate', 200)
            preferred_model = preferences.get('preferred_model', 'llama3')
            auto_save = preferences.get('auto_save_conversations', True)
            max_length = preferences.get('max_conversation_length', 100)
            
            # Store additional settings as JSON
            additional_settings = {k: v for k, v in preferences.items() 
                                 if k not in ['voice_mode', 'voice_provider', 'voice_rate', 
                                            'preferred_model', 'auto_save_conversations', 'max_conversation_length']}
            
            cursor.execute("""
                INSERT OR REPLACE INTO user_preferences 
                (user_id, voice_mode, voice_provider, voice_rate, preferred_model, 
                 auto_save_conversations, max_conversation_length, settings, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (
                self.current_user_id, voice_mode, voice_provider, voice_rate,
                preferred_model, auto_save, max_length, json.dumps(additional_settings)
            ))
            
            conn.commit()
    
    def get_user_preferences(self) -> Dict[str, Any]:
        """Get user preferences."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT voice_mode, voice_provider, voice_rate, preferred_model,
                       auto_save_conversations, max_conversation_length, settings
                FROM user_preferences WHERE user_id = ?
            """, (self.current_user_id,))
            
            result = cursor.fetchone()
            if result:
                preferences = {
                    'voice_mode': bool(result[0]),
                    'voice_provider': result[1],
                    'voice_rate': result[2],
                    'preferred_model': result[3],
                    'auto_save_conversations': bool(result[4]),
                    'max_conversation_length': result[5]
                }
                
                # Add additional settings
                if result[6]:
                    additional = json.loads(result[6])
                    preferences.update(additional)
                
                return preferences
            
            # Return default preferences if none exist
            return {
                'voice_mode': False,
                'voice_provider': 'edge',
                'voice_rate': 200,
                'preferred_model': 'llama3',
                'auto_save_conversations': True,
                'max_conversation_length': 100
            }
    
    def add_context_summary(self, summary: str, key_topics: List[str] = None, importance_score: float = 1.0):
        """Add a context summary for long-term memory."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO context_summaries (thread_id, user_id, summary, key_topics, importance_score)
                VALUES (?, ?, ?, ?, ?)
            """, (
                self.current_thread_id,
                self.current_user_id,
                summary,
                json.dumps(key_topics) if key_topics else None,
                importance_score
            ))
            
            conn.commit()
    
    def get_relevant_context(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Get relevant context summaries based on a query."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Simple keyword matching for now (can be enhanced with embeddings)
            query_words = query.lower().split()
            
            cursor.execute("""
                SELECT summary, key_topics, importance_score, created_at
                FROM context_summaries 
                WHERE user_id = ?
                ORDER BY importance_score DESC, created_at DESC
                LIMIT ?
            """, (self.current_user_id, limit * 2))  # Get more to filter
            
            results = []
            for row in cursor.fetchall():
                summary = row[0]
                key_topics = json.loads(row[1]) if row[1] else []
                
                # Simple relevance scoring
                relevance_score = 0
                summary_lower = summary.lower()
                for word in query_words:
                    if word in summary_lower:
                        relevance_score += 1
                    for topic in key_topics:
                        if word in topic.lower():
                            relevance_score += 2
                
                if relevance_score > 0:
                    results.append({
                        'summary': summary,
                        'key_topics': key_topics,
                        'importance_score': row[2],
                        'relevance_score': relevance_score,
                        'created_at': row[3]
                    })
            
            # Sort by relevance and return top results
            results.sort(key=lambda x: x['relevance_score'], reverse=True)
            return results[:limit]
    
    def cleanup_old_data(self, days_to_keep: int = 30):
        """Clean up old conversation data to manage database size."""
        cutoff_time = time.time() - (days_to_keep * 24 * 60 * 60)
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Delete old conversations
            cursor.execute("""
                DELETE FROM conversations 
                WHERE timestamp < ? AND thread_id NOT IN (
                    SELECT id FROM threads WHERE last_activity >= ?
                )
            """, (cutoff_time, cutoff_time))
            
            # Delete old threads with no recent activity
            cursor.execute("""
                DELETE FROM threads 
                WHERE last_activity < ? AND message_count = 0
            """, (cutoff_time,))
            
            # Delete old context summaries
            cursor.execute("""
                DELETE FROM context_summaries 
                WHERE created_at < datetime('now', '-{} days')
            """.format(days_to_keep))
            
            conn.commit()
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """Get memory usage statistics."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Count messages
            cursor.execute("SELECT COUNT(*) FROM conversations WHERE user_id = ?", (self.current_user_id,))
            message_count = cursor.fetchone()[0]
            
            # Count threads
            cursor.execute("SELECT COUNT(*) FROM threads WHERE user_id = ?", (self.current_user_id,))
            thread_count = cursor.fetchone()[0]
            
            # Count context summaries
            cursor.execute("SELECT COUNT(*) FROM context_summaries WHERE user_id = ?", (self.current_user_id,))
            summary_count = cursor.fetchone()[0]
            
            # Database size
            db_size = self.db_path.stat().st_size if self.db_path.exists() else 0
            
            return {
                'message_count': message_count,
                'thread_count': thread_count,
                'summary_count': summary_count,
                'database_size_mb': round(db_size / (1024 * 1024), 2),
                'current_thread_id': self.current_thread_id
            }
    
    def export_conversation(self, thread_id: str = None) -> Dict[str, Any]:
        """Export a conversation thread to JSON format."""
        target_thread = thread_id or self.current_thread_id
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Get thread info
            cursor.execute("""
                SELECT title, summary, created_at, updated_at, message_count
                FROM threads WHERE id = ?
            """, (target_thread,))
            
            thread_info = cursor.fetchone()
            if not thread_info:
                return None
            
            # Get messages
            cursor.execute("""
                SELECT role, content, timestamp, metadata
                FROM conversations 
                WHERE thread_id = ?
                ORDER BY timestamp ASC
            """, (target_thread,))
            
            messages = []
            for row in cursor.fetchall():
                messages.append({
                    'role': row[0],
                    'content': row[1],
                    'timestamp': row[2],
                    'metadata': json.loads(row[3]) if row[3] else {}
                })
            
            return {
                'thread_id': target_thread,
                'title': thread_info[0],
                'summary': thread_info[1],
                'created_at': thread_info[2],
                'updated_at': thread_info[3],
                'message_count': thread_info[4],
                'messages': messages
            }


# Global memory instance
_memory_instance = None

def get_memory() -> PersistentMemory:
    """Get the global memory instance."""
    global _memory_instance
    if _memory_instance is None:
        _memory_instance = PersistentMemory()
    return _memory_instance

def initialize_memory(db_path: str = "data/memory.db") -> PersistentMemory:
    """Initialize the global memory instance."""
    global _memory_instance
    _memory_instance = PersistentMemory(db_path)
    return _memory_instance
