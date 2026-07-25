#!/usr/bin/env python3
"""
Loading Animation Utilities
==========================

Provides various loading animations for terminal output.
"""

import sys
import time
import threading
from typing import Optional

class LoadingAnimation:
    """A simple loading animation that can be started and stopped."""
    
    def __init__(self, message: str = "Loading", style: str = "dots"):
        self.message = message
        self.style = style
        self.running = False
        self.thread = None
        
        # Animation styles
        self.styles = {
            "dots": ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"],
            "bars": ["▁", "▂", "▃", "▄", "▅", "▆", "▇", "█", "▇", "▆", "▅", "▄", "▃", "▂"],
            "spinner": ["|", "/", "-", "\\"],
            "bounce": ["⠁", "⠂", "⠄", "⠂"],
            "pulse": ["●", "○", "●", "○"],
            "arrow": ["←", "↖", "↑", "↗", "→", "↘", "↓", "↙"]
        }
    
    def _animate(self):
        """Internal animation loop."""
        frames = self.styles.get(self.style, self.styles["dots"])
        frame_count = len(frames)
        i = 0
        
        while self.running:
            # Clear the line and print the animation
            sys.stdout.write(f"\r{self.message} {frames[i % frame_count]}")
            sys.stdout.flush()
            i += 1
            time.sleep(0.1)
    
    def start(self):
        """Start the loading animation."""
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._animate, daemon=True)
            self.thread.start()
    
    def stop(self, final_message: str = ""):
        """Stop the loading animation and optionally print a final message."""
        if self.running:
            self.running = False
            if self.thread:
                self.thread.join()
            # Clear the line and print final message
            sys.stdout.write(f"\r{' ' * 50}\r")  # Clear the line
            if final_message:
                print(f"\r{final_message}")
            sys.stdout.flush()

def loading_animation(message: str = "Loading", style: str = "dots", duration: float = 0.5):
    """
    Show a loading animation for a specified duration.
    
    Args:
        message: The message to display with the animation
        style: Animation style (dots, bars, spinner, bounce, pulse, arrow)
        duration: How long to show the animation (seconds)
    """
    loader = LoadingAnimation(message, style)
    loader.start()
    time.sleep(duration)
    loader.stop()

def print_loading(message: str, style: str = "dots", duration: float = 1.0):
    """
    Print a loading message with animation.
    
    Args:
        message: The message to display
        style: Animation style
        duration: How long to animate (seconds)
    """
    frames = {
        "dots": ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"],
        "bars": ["▁", "▂", "▃", "▄", "▅", "▆", "▇", "█", "▇", "▆", "▅", "▄", "▃", "▂"],
        "spinner": ["|", "/", "-", "\\"],
        "bounce": ["⠁", "⠂", "⠄", "⠂"],
        "pulse": ["●", "○", "●", "○"],
        "arrow": ["←", "↖", "↑", "↗", "→", "↘", "↓", "↙"]
    }
    
    frame_list = frames.get(style, frames["dots"])
    frame_count = len(frame_list)
    
    # Animate for the specified duration
    start_time = time.time()
    i = 0
    
    while time.time() - start_time < duration:
        frame = frame_list[i % frame_count]
        sys.stdout.write(f"\r{message} {frame}")
        sys.stdout.flush()
        i += 1
        time.sleep(0.15)  # Slightly slower for better visibility
    
    # Show completion message
    sys.stdout.write(f"\r{message} Done!\n")
    sys.stdout.flush()

def print_processing(message: str, duration: float = 1.5):
    """Print a processing message with dots animation."""
    print_loading(message, "dots", duration)

def print_switching(message: str, duration: float = 1.0):
    """Print a switching message with dots animation."""
    print_loading(message, "dots", duration)

def print_loading_dots(message: str, duration: float = 2.0):
    """Print a loading message with dots animation."""
    print_loading(message, "dots", duration)

def print_loading_bars(message: str, duration: float = 0.5):
    """Print a loading message with dots animation."""
    print_loading(message, "dots", duration)

def print_loading_pulse(message: str, duration: float = 0.5):
    """Print a loading message with dots animation."""
    print_loading(message, "dots", duration)

def print_loading_bounce(message: str, duration: float = 0.5):
    """Print a loading message with dots animation."""
    print_loading(message, "dots", duration)

def print_loading_arrow(message: str, duration: float = 0.5):
    """Print a loading message with dots animation."""
    print_loading(message, "dots", duration)

# Context manager for loading animations
class LoadingContext:
    """Context manager for loading animations."""
    
    def __init__(self, message: str, style: str = "dots", final_message: str = ""):
        self.loader = LoadingAnimation(message, style)
        self.final_message = final_message
    
    def __enter__(self):
        self.loader.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.loader.stop(self.final_message)

# Convenience functions for common use cases
def with_loading(message: str, style: str = "dots", final_message: str = ""):
    """Create a loading context manager."""
    return LoadingContext(message, style, final_message)

def show_loading(message: str, style: str = "dots", duration: float = 0.5):
    """Show a loading animation for a specified duration."""
    loading_animation(message, style, duration)

# Global loading state for persistent loading
_active_loader = None

def start_persistent_loading(message: str, style: str = "dots"):
    """Start a persistent loading animation that continues until manually stopped."""
    global _active_loader
    stop_persistent_loading()  # Stop any existing loader
    _active_loader = LoadingAnimation(message, style)
    _active_loader.start()

def stop_persistent_loading(final_message: str = ""):
    """Stop the persistent loading animation."""
    global _active_loader
    if _active_loader:
        _active_loader.stop(final_message)
        _active_loader = None

def loading_until_complete(message: str, style: str = "dots"):
    """Context manager for loading that continues until operation completes."""
    return LoadingContext(message, style, "Done!")
